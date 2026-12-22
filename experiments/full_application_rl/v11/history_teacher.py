"""Post hoc privileged corrections. Only the policy context is sampled, never its labels."""

from pathlib import Path

from .. import core, dataset, policy, replay, runtime, sandbox
from ..core import digest
from ..generation import factory
from ..replay import require
from ..store import Ledger
from .history import ROOT, archive, identity, task_for
from .history_metrics import write

# Deliberately selected from V9 training groups, one distinct ticket per branch.
# Clock-censored failures and an already successful trajectory are excluded.
SELECTION = [
    ("group-17-0-0", 6, "doubled cleanup", ["diff"]),
    ("group-17-1-0", 4, "extra argument", ["test", "diff"]),
    ("group-17-2-0", 7, "repeated no-change", ["read clearing.py"]),
    ("group-17-3-1", 6, "undefined variable", ["test"]),
    ("group-29-4-0", 8, "observed syntax error", []),
    ("group-29-5-1", 8, "regression in unrelated file", []),
]


def prefix(task, record, length):
    require(
        task["split"] == "train"
        and factory.SPLITS.get(task["family"]) == "train"
        and record.get("split") == "train"
        and record["id"].startswith("group-"),
        "training groups only",
    )
    require(
        record["reward"] == 0 and record.get("reason") != "agent_deadline",
        "only failed complete episodes",
    )
    require(0 < length < len(record["log"]), "prefix length")
    e = core.reset(factory.expose(task), 0)
    require(digest(vars(e.start)) == record["prompt"], "prompt drift")
    for event in record["log"][:length]:
        replay.advance(e, event)
    require(not e.done, "terminal prefix")
    return e


def corrections(task, files):
    """Explicitly privileged line-diff teacher, limited to same-shape line edits."""
    require(task["split"] == "train" and files.keys() == task["files"].keys(), "train repair")
    starter = factory.apply(task, 7)
    moves = []
    for name, reference in sorted(task["files"].items()):
        lines = zip(
            files[name].splitlines(),
            reference.splitlines(),
            starter[name].splitlines(),
            strict=True,
        )
        for i, (current, target, original) in enumerate(lines, 1):
            if current == target:
                continue
            require(
                target.strip()
                and len(current) - len(current.lstrip()) == len(target) - len(target.lstrip()),
                "unreachable line",
            )
            # Undo policy-introduced damage first. Skip any already corrected faults.
            moves.append((current == original, f"edit {name} {i} {target.strip()}"))
    return [command for _, command in sorted(moves)]


def branch(task, record, length, inspect):
    e = prefix(task, record, length)
    commands = inspect + corrections(task, e.files)
    if length + len(commands) < core.MAX_TURNS - 1:
        commands.append("test")
    commands.append("submit")
    require(length + len(commands) <= core.MAX_TURNS, "horizon")
    return e, commands


def teach(task, record, length, inspect, tok, replay_log=None):
    e, commands = branch(task, record, length, inspect)
    e.execute = sandbox.execute
    labels = []
    if replay_log is not None:
        require(len(replay_log) == len(commands), "teacher count")
    for j, cmd in enumerate(commands):
        tokens = tok.encode(cmd, add_special_tokens=False) + [tok.eos_token_id]
        require(
            len(tokens) <= policy.PER_TURN and tok.decode(tokens, skip_special_tokens=True) == cmd,
            "target overflow",
        )
        labels.append(
            dict(id=record["id"], turn=length + j + 1, prefix=policy.observe(tok, e), label=tokens)
        )
        if replay_log is None:
            step = e.step(cmd, len(tokens))
        else:
            step = replay.advance(e, replay_log[j])
            require(step["action"] == cmd and step["generated"] == len(tokens), "wrong label")
        require(
            step["status"] in {"edited", "executed", "candidate_exit", "submitted", "diff", "read"},
            "failed teacher command",
        )
        if step["status"] == "candidate_exit":
            require(j == 0 and cmd == "test", "unrepaired application")
    require(e.tokens <= 2040 and e.submit() == task["files"], "incomplete teacher repair")
    return e, labels


def proof(task, files):
    grades = []
    for seed in (8191, 781231):
        panel = factory.get(task["family"], task["index"], seed=seed)
        require(files == panel["files"], "changed reference")
        grade = runtime.grade(files, panel["cases"], panel["expected"])
        require(
            grade["reward"] == 1
            and grade["cases"] == [1] * len(panel["cases"])
            and grade["key"] == dataset.key(panel, files),
            "teacher verification failed",
        )
        key = identity(panel, files)
        key.update(version="teacher-1", supervisor=digest(runtime.SUPERVISOR))
        grades.append(dict(seed=seed, identity=key, result=grade))
    require(grades[0]["identity"]["panel"] != grades[1]["identity"]["panel"], "duplicate panel")
    return grades


def run():
    sandbox.ROOT = ROOT
    weights = policy.base()
    tok = replay.tokenizer()
    all_labels, examples = [], []
    with archive(core.ROOT / "v9") as src, Ledger(ROOT) as db:
        roster = {item["id"]: item["private"] for item in src.get("roster")["rl"]}
        for name, length, failure, inspect in SELECTION:
            group, idx = name.rsplit("-", 1)
            data = src.get(group)
            t = task_for(data["task"])
            record = data["group"][int(idx)]
            require(
                record["id"] == name and digest(t) == data["private"] == roster[t["id"]],
                "unexpected source",
            )
            episode, commands = branch(t, record, length, inspect)
            key = digest(identity(t, episode.files))
            prior = db.get("grade-" + key)
            require(prior and prior["reward"] == 0, "prefix was not verified wrong")
            config = dict(
                kind="privileged_correction",
                split="train",
                task=t["id"],
                policy_prefix=length,
                sampled_id=name,
                sampled_trace=digest(record),
                snapshot=digest(episode.files),
                before_key=key,
                source_policy=record["policy"],
                failure=failure,
                actions=commands,
                tokenizer=weights["rev"],
                teacher=policy.sha(Path(__file__)),
            )
            job = "teacher-" + digest(config)
            item = db.get(job)
            if item is None:
                db.start(job, config)
                e, labels = teach(t, record, length, inspect, tok)
                result = dict(
                    config=config,
                    log=e.log[length:],
                    labels=labels,
                    verification=proof(t, e.submit()),
                    snapshot=digest(e.submit()),
                )
                db.finish(job, result)
                item = db.get(job)
            require(item["config"] == config, "teacher provenance")
            replayed, labels = teach(t, record, length, inspect, tok, item["log"])
            require(
                labels == item["labels"]
                and digest(replayed.submit()) == item["snapshot"]
                and len(item["verification"]) == 2
                and all(g["result"]["reward"] == 1 for g in item["verification"]),
                "teacher replay",
            )
            examples.append({k: v for k, v in item.items() if k != "labels"})
            all_labels.extend(labels)
        require({x["config"]["task"] for x in examples} == roster.keys(), "training coverage")
    write("teacher.json", examples)
    write("teacher-targets.jsonl", all_labels)
    print(
        len(examples),
        "branches",
        len(all_labels),
        "targets",
        sum(len(row["label"]) for row in all_labels),
        "label tokens",
        max(len(row["prefix"]) for row in all_labels),
        "max context",
        digest(all_labels),
    )


if __name__ == "__main__":
    run()
