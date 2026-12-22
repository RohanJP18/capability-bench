"""Audit the separate six Harbor controls and twelve one-action requests."""

import hashlib
import json

from ..pilot import ROOT, SOL, SOURCE, Ledger, apply, digest, public, tree_hash
from ..rollouts.harbor import _receipt
from .evidence import require, save


def summarize(rows):
    require(all(t["record"] for t in rows), "pending requests")
    return dict(
        requests=len(rows),
        complete=sum(bool(r["answer"] and r["answer"]["completed"]) for r in rows),
        graded=sum(r["record"]["status"] == "graded" for r in rows),
        invalid_action=sum(r["record"]["status"] == "invalid_action" for r in rows),
        unscored=sum(r["record"]["reward"] is None for r in rows),
        passed=sum(r["record"]["reward"] == 1 for r in rows),
        failed=sum(r["record"]["reward"] == 0 for r in rows),
    )


def receipt(n, i, files):
    root = ROOT / "harbor" / n
    app = digest({k: hashlib.sha256(v.encode()).hexdigest() for k, v in files.items()})
    data = _receipt(root, app, f"task-{i}")
    return dict(data, app=app)


def controls():
    result = {}
    tasks = json.loads((SOURCE.parents[1] / "frozen.json").read_bytes())
    for i in (1, 2):
        _, starter = public(i)
        source = SOURCE / f"task-{i}"
        alt = SOURCE.parents[1] / "controls" / source.name
        require(tree_hash(alt) == tasks[i - 1]["alternate"], "alternate digest")
        for version, repo in [("nop", None), ("alt", alt), ("ref", source)]:
            name = f"{version}{i}"
            files = starter.copy()
            if repo:
                files.update(
                    {f.name: f.read_bytes().decode() for f in (repo / "solution/app").glob("*.py")}
                )
            ev = receipt(name, i, files)
            require(ev["reward"] == int(repo is not None), "Harbor control")
            result[name] = ev
    return result


def report():
    gates = controls()
    rows = []
    with Ledger() as db:
        items = db.db.execute(
            "SELECT id,policy,prompt,reserved,answer,record FROM runs ORDER BY id"
        ).fetchall()
    require(
        {x[0] for x in items} == {"q1", "q2"} | {f"s{i}{k}" for i in (1, 2) for k in range(5)},
        "grid",
    )
    for name, policy, ticket, reserved, a, b in items:
        i = int(name[1])
        prompt, files = public(i)
        require(ticket == prompt and b is not None, "pending or changed prompt")
        answer = json.loads(a) if a else None
        record = json.loads(b)
        if record["status"] == "graded":
            edits = apply(files, answer["output"])
            actual = receipt(name, i, files | edits)
            require(
                digest(edits) == record["edits"] and all(record[k] == v for k, v in actual.items()),
                "Harbor evidence",
            )
        elif record["status"] == "invalid_action":
            try:
                apply(files, answer["output"])
            except ValueError as err:
                require(str(err) == record["reason"] and record["reward"] == 0, "format outcome")
            else:
                raise ValueError("wrong format label")
        else:
            require(record["reward"] is None, "unscored")
        rows.append(
            dict(
                id=name,
                policy=policy,
                task=i,
                prompt=prompt,
                reservation=reserved,
                answer=answer,
                record=record,
            )
        )
    costed = [r["answer"] for r in rows if r["policy"] == SOL and r["answer"]]
    require(len({a["provider_id"] for a in costed}) == len(costed), "provider id reuse")
    cost = (
        sum(
            (a["input_tokens"] - a["cached_input"]) * 2
            + a["cached_input"] * 0.10
            + a["output_tokens"] * 10
            for a in costed
        )
        / 1e6
    )
    summary = dict(
        harbor=gates,
        by_task={
            f"{p}-{i}": summarize([r for r in rows if r["task"] == i and r["policy"] == p])
            for p in ("Qwen3-1.7B", SOL)
            for i in (1, 2)
        },
        priced_responses=len(costed),
        est_usd=cost,
        unknown_usd_reserved=(10 - len(costed)) * 0.5,
        reserved_usd=sum(r["reservation"] for r in rows),
    )
    save("diagnostics.json", summary)
    save("diagnostic-traces.jsonl", rows)
    print(summary["by_task"], cost)


if __name__ == "__main__":
    report()
