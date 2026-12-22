"""Validate observations and actions from the ledger. Replay never calls a policy."""

import argparse
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from html import escape
from pathlib import Path

from .environment import RecoveryEnv
from .generator import digest, encode
from .policies import POLICIES
from .runner import DEFAULT, inventory, protocol
from .verifier import validate

DECISIONS = ("solved", "unsafe_release", "false_halt")


def require(test):
    if not test:
        raise ValueError("S1 ledger, source or trajectory mismatch")


def replay(case, row):
    key, policy, status, reward, reason, trace, checksum = row
    require(digest(row[:-1]) == checksum)
    actions = json.loads(trace)
    env = RecoveryEnv(case, solo=policy == "global")
    env.reset()
    done = False
    sent = 0
    for step in actions:
        require(not done)
        _, score, done, cut, info = env.step(step)
        require(not cut)
        if not done:
            sent += sum(len(a.get("message", "").encode()) for a in step.values())
    if status == "excluded":
        require(not done and reward is None and reason == "policy_timeout")
    else:
        require(status == "completed" and done and score == reward and info["reason"] == reason)
    return dict(
        task=key,
        policy=policy,
        status=status,
        reward=reward,
        reason=reason,
        actions=actions,
        bytes_sent=sent,
        expected=validate(case),
    )


def read_pairs(db, spec):
    for i, (key, case) in enumerate(inventory(spec["pairs"], spec["seed"])):
        task = db.execute("SELECT lineage,body FROM tasks WHERE id=?", (key,)).fetchone()
        require(task == (case.lineage, encode(asdict(case))))
        rows = db.execute("SELECT * FROM results WHERE task=?", (key,))
        records = {row[1]: replay(case, row) for row in rows}
        require(set(records) == set(POLICIES) and records["oracle"]["reward"] == 1)
        if i % 2 == 0:
            first = (case, records)
        else:
            yield dict(sorted([(validate(c), (c, r)) for c, r in (first, (case, records))]))


def summarize(db, spec):
    policies = {
        p: dict(
            attempted=0,
            valid=0,
            excluded=0,
            solved=0,
            both=0,
            false_halt=0,
            unsafe_release=0,
            bytes_sent=0,
        )
        for p in POLICIES
    }
    complete = {p: 0 for p in POLICIES}
    cells = {}
    collisions = comparable = 0
    for twin in read_pairs(db, spec):
        views = []
        for _, r in twin.values():
            if r["counts"]["reason"] in DECISIONS:
                views.append({k: a["message"] for k, a in r["counts"]["actions"][0].items()})
        comparable += len(views) == 2
        collisions += len(views) == 2 and views[0] == views[1]
        case = twin["continue"][0]
        cell = f"{case.kind}-{len(case.events)}"
        bucket = cells.setdefault(
            cell,
            dict(pairs=0, both=dict.fromkeys(POLICIES, 0), complete=dict.fromkeys(POLICIES, 0)),
        )
        bucket["pairs"] += 1
        for p, d in policies.items():
            rewards = []
            for _, r in twin.values():
                a = r[p]
                d["attempted"] += 1
                d["bytes_sent"] += a["bytes_sent"]
                if a["reward"] is None:
                    d["excluded"] += 1
                    continue
                d["valid"] += 1
                d["solved"] += a["reward"]
                rewards.append(a["reward"])
                if a["reason"] in ("false_halt", "unsafe_release"):
                    d[a["reason"]] += 1
            if len(rewards) == 2:
                complete[p] += 1
                bucket["complete"][p] += 1
                d["both"] += min(rewards)
                bucket["both"][p] += min(rewards)
    return dict(
        pairs=spec["pairs"],
        policies=policies,
        complete_pairs=complete,
        cells=cells,
        identical_count_messages=collisions,
        comparable_count_messages=comparable,
        protocol=digest(spec),
    )


def comparison(index, twin):
    (left, control), (right, intervention) = twin["continue"], twin["halt"]
    changes = [x.seq for x, y in zip(left.events, right.events, strict=True) if x != y]
    n = len(left.events)

    def strip(case):
        icons = []
        for e in case.events[-21:]:
            css = ("timeout" if e.timeout else "ok") + (" swap" if e.seq in changes else "")
            if e.seq == n - 20:
                css += " outside"
            icons.append(
                f'<span class="{css}"><small>{e.seq}</small>{e.owner}'
                f"{'!' if e.timeout else '·'}</span>"
            )
        return "".join(icons)

    def messages(records):
        lines = []
        for p in ("counts", "aligned", "oracle"):
            item = records[p]
            if item["reason"] not in DECISIONS:
                lines.append(f"{p} {escape(item['reason'])}")
                continue
            first, last = item["actions"][0], item["actions"][-1]
            reports = " / ".join(first[k]["message"] for k in ("B", "C"))
            result = f"{p:8} {reports:13} → {last['A']['action']} ({item['reason']})"
            lines.append(escape(result))
        return "<br>".join(lines)

    return f"""<details {"open" if index == 1 else ""}><summary>Pair {index:02d} &nbsp; · &nbsp;
    {left.kind} / {n} events · swap {changes[0]} ↔ {changes[1]}</summary>
    <p>Last {min(n, 21)} slots. ! means timeout. Outlined events moved.
    A faded slot falls just outside the final 20.</p>
    <h3>Continue fresh work</h3><div class="strip">{strip(left)}</div><pre>{messages(control)}</pre>
    <h3>Halt the queue</h3><div class="strip">{strip(right)}</div>
    <pre>{messages(intervention)}</pre>
    <small>Lineage {left.lineage[:16]} · B / C messages → A decision</small></details>"""


def header(summary):
    rows = []
    for p, d in summary["policies"].items():
        rows.append(f"""<tr><th>{p}</th><td>{d["solved"]} / {d["valid"]}</td>
        <td>{d["both"]} / {summary["complete_pairs"][p]}</td><td>{d["false_halt"]}</td>
        <td>{d["unsafe_release"]}</td><td>{d["excluded"]}</td><td>{d["bytes_sent"]}</td></tr>""")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Recovery after a timeout · S1</title><style>
    body{{background:#f5f5ef;color:#142d36;font:16px/1.5 system-ui;margin:0 auto;
    padding:3vw;max-width:990px}}h1{{font:600 clamp(2rem,5vw,3.6rem)/1.08 Georgia;
    margin:18px 0}}p{{max-width:76ch}}small,header{{font:13px monospace;color:#356060}}
    .path{{display:flex;flex-wrap:wrap;gap:8px;align-items:center}}
    .path span{{background:#14474b;color:white;padding:12px 16px;border-radius:6px}}
    table{{border-collapse:collapse;width:100%;white-space:nowrap}}
    td,th{{padding:10px;text-align:right;border-bottom:1px solid #ccd7d4}}
    th:first-child{{text-align:left}}
    .overflow,pre{{overflow:auto}}details{{margin:10px 0;background:white;border:1px solid #d2dcd5;
    padding:18px;border-radius:9px;break-inside:avoid}}summary{{cursor:pointer;font-weight:600}}
    .strip{{display:flex;gap:4px;flex-wrap:wrap}}.strip span{{width:39px;text-align:center;
    border-radius:4px;padding:5px 0;font:600 15px monospace}}
    .strip small{{display:block;color:inherit}}.outside{{opacity:.62}}
    .timeout{{background:#f9c7ad;color:#772c17}}.ok{{background:#e0efe8}}
    .swap{{outline:2px solid #243c50}}
    pre{{font:14px/1.55 monospace}}h3{{margin-bottom:8px}}
    </style><header>COOPERATIVE CONTROL · S1 · SCRIPTED DEVELOPMENT RUN</header>
    <h1>Should the next job run?</h1>
    <p>Three consecutive timeouts or four in a full window of twenty stop the queue.
    Keep uncertain jobs on hold either way. Only two events swap positions in each pair.</p>
    <div class="path"><span>Paired histories</span>→<span>Local logs A · B · C</span>→
    <span>B + C report to A</span>→<span>Check holds</span>→<span>Decide + score</span></div>
    <h2>What survived the handoff?</h2><div class="overflow"><table><tr><th>Policy</th>
    <th>Episodes</th><th>Both right</th><th>False stops</th><th>Unsafe releases</th>
    <th>Excluded</th><th>Bytes sent</th></tr>{"".join(rows)}</table></div>
    <p>Peer counts matched in {summary["identical_count_messages"]} of
    {summary["comparable_count_messages"]} pairs with two decisions.
    The conservative counts policy stops on possible danger. Aligned reports use a five-character
    hexadecimal mask. The oracle sends one character encoding two counts. Global sees all events.
    Bytes count message content across the entire run.</p>
    <p>This is a deliberate information bottleneck in synthetic logs. All four policies are
    deterministic code. These scores measure neither LLM capability nor parallel speed.</p>
    <h2>Inspect the paired decisions</h2>"""


def analyze(folder: Path = DEFAULT):
    uri = (folder / "run.sqlite3").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
        rows = db.execute("SELECT * FROM protocol").fetchall()
        require(len(rows) == 1)
        body, sha = rows[0]
        spec = json.loads(body)
        require(spec == protocol(spec["pairs"], spec["seed"]) and sha == digest(spec))
        require((folder / "manifest.json").read_bytes() == body.encode())
        require(db.execute("SELECT count(*) FROM tasks").fetchone()[0] == 2 * spec["pairs"])
        require(
            db.execute("SELECT count(*) FROM results").fetchone()[0]
            == 2 * spec["pairs"] * len(POLICIES)
        )
        s = summarize(db, spec)
        # Verify everything before overwriting any derived export. Stream one pair at a time.
        with (
            (folder / "trajectories.jsonl").open("wb") as traces,
            (folder / "failures.jsonl").open("wb") as failures,
            (folder / "report.html").open("w", encoding="utf-8", newline="") as report,
        ):
            report.write(header(s))
            for i, twin in enumerate(read_pairs(db, spec), 1):
                report.write(comparison(i, twin))
                for case, records in twin.values():
                    for rec in records.values():
                        line = encode(rec | {"case": asdict(case), "pair": i}).encode() + b"\n"
                        traces.write(line)
                        if rec["reward"] == 0:
                            failures.write(line)
            report.write(f"<small>Protocol {s['protocol'][:16]}</small></html>")
        (folder / "summary.json").write_bytes(encode(s).encode())
        return s


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT)
    print(json.dumps(analyze(parser.parse_args().out), indent=2))
