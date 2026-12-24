"""Export observable scripted supervision with message weights. No tokenizer or training."""

import json
import re
from collections import Counter

from .evaluation import replay
from .sources import ROOT, dump, sha, snapshot_id
from .verification import connect, read, replace

SENSITIVE = re.compile(
    r"(?i)(bearer\s+\S{10,}|sk-[a-z0-9_-]{12,}|-----begin [^-]*private key|"
    r"(?:password|api[_-]?key|secret)\s*[:=]\s*\S+)"
)
ACTIONS = {"read", "test", "edit", "restore", "submit"}


def messages(row):
    conversation = [dict(role="user", content=row["prompt"])]
    mask = [0]
    pending = None
    for event in row["events"]:
        action = event["action"]
        args = event.get("arguments", {})
        if action == "edit":
            pending = len(mask)
        if action == "restore" and pending is not None:
            # Keep failed attempts as context. Do not teach their edit as a target.
            mask[pending] = 0
            pending = None
        conversation.extend(
            [
                dict(role="assistant", content=dump({"action": action, "arguments": args})),
                dict(role="tool", content=event["observation"]),
            ]
        )
        mask.extend([1, 0])
    return dict(
        task_id=row["task"],
        source=row["author"],
        policy=row["policy"],
        protocol=row.get("protocol", ""),
        functions=row["functions"],
        messages=conversation,
        loss_mask=mask,
        kind="recovery" if any(e["action"] == "restore" for e in row["events"]) else "direct",
    )


def reason(r):
    if r["author"] != "scripted" or r["policy"] != "search":
        return "other_policy"
    if r["split"] != "train":
        return "held_out"
    if r["status"] != "graded" or r["reward"] != 1:
        return "unsolved"
    events = r["events"]
    actions = [e.get("action") for e in events]
    if (
        not actions
        or actions[0] != "read"
        or actions[-1] != "submit"
        or actions.count("submit") != 1
    ):
        return "incomplete"
    if not set(actions) <= ACTIONS or not {"edit", "test"} <= set(actions):
        return "missing_edit"
    if not re.fullmatch(
        r"(?:read test (?:edit test restore )*edit test )+submit", " ".join(actions)
    ):
        return "invalid_order"
    if any(not isinstance(e.get("observation"), str) for e in events):
        return "incomplete"
    if len(events) > 104 or len(dump(events)) > 80000:
        return "budget"
    if SENSITIVE.search(r["prompt"] + dump(events)):
        return "sensitive"
    return None


def curate(rows, quota=5):
    exclusions = Counter()
    counts = Counter()
    selected = []
    seen = set()
    for r in sorted(rows, key=lambda a: (len(a["events"]), a["id"])):
        label = reason(r)
        digest = snapshot_id(r["events"])
        group = tuple(sorted(r["functions"]))
        if not label and digest in seen:
            label = "duplicate"
        if not label and counts[group] >= quota:
            label = "quota"
        if label:
            exclusions[label] += 1
            continue
        seen.add(digest)
        counts[group] += 1
        selected.append(messages(r))
    return selected, exclusions


def export():
    import pyarrow as pa
    import pyarrow.parquet as pq

    db = connect()
    protocol = json.loads((ROOT / "protocol.json").read_text())["id"]
    config = read(db, "protocol/" + protocol)["frozen"]
    partition = read(db, "partition")
    if snapshot_id(config) != protocol or snapshot_id(partition) != config["partition"]:
        raise ValueError("stale protocol")
    attempts = read(db, "attempts/" + protocol)
    gates = read(db, "native/" + protocol)
    runs = read(db, "runs/" + protocol)
    if len(attempts) != 2 * len(config["ids"]):
        raise ValueError("incomplete campaign")
    for row in attempts.values():
        if row["reward"] != 1 or row["policy"] != "search":
            continue
        t = row["task"]
        if (
            row["split"] != partition[t]["split"]
            or row["protocol"] != protocol
            or not gates[row["native"]]["pass"]
        ):
            raise ValueError("unverified provenance")
        if (
            snapshot_id(replay(partition[t], row["events"])) != runs[t]["submission"]
            or row["events"] != runs[t]["events"]
        ):
            raise ValueError("non-replayable events")
    selected, exclusions = curate(attempts.values())
    if not selected:
        raise ValueError("zero curated scripts")
    replace(db, "curated/" + protocol, {r["task_id"]: r for r in selected})
    destination = ROOT / "scripted" / protocol
    destination.mkdir(exist_ok=True, parents=True)
    jsonl = destination / "train.jsonl"
    parquet = destination / "train.parquet"
    rows = list(read(db, "curated/" + protocol).values())
    jsonl.write_bytes("".join(dump(r) + "\n" for r in rows).encode())
    pq.write_table(pa.Table.from_pylist(rows), parquet, compression="zstd")
    if [json.loads(line) for line in jsonl.read_text().splitlines()] != rows or pq.read_table(
        parquet
    ).to_pylist() != rows:
        raise ValueError("export mismatch")
    manifest = dict(
        protocol=protocol,
        source="public-only scripted discovery",
        rows=len(rows),
        expert_rows=0,
        exclusions=exclusions,
        kinds=Counter(r["kind"] for r in rows),
        repositories=Counter(partition[r["task_id"]]["repo"] for r in rows),
        assistant_targets=sum(sum(r["loss_mask"]) for r in rows),
        pyarrow=pa.__version__,
        files={path.name: sha(path.read_bytes()) for path in [jsonl, parquet]},
    )
    replace(db, "export/" + protocol, {"manifest": manifest})
    (destination / "manifest.json").write_text(dump(manifest))
    print(dump(manifest))
    db.close()


if __name__ == "__main__":
    export()
