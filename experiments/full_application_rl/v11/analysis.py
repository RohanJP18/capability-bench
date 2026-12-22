"""Reconstruct each sealed sample and grade. Development estimates only."""

import json
import math
import random
import statistics
import sys
from collections import Counter, defaultdict

from .. import evidence, replay
from ..core import digest, raw
from ..replay import require
from . import calibrate as c
from . import diversity, scoring
from . import submission as s
from .journal import Journal


def window(values):
    if len(values) != 4 or any(
        x is not None and (type(x) is not int or x not in (0, 1)) for x in values
    ):
        raise ValueError("bad group")
    n = 4 - values.count(None)
    k = values.count(1)
    ci = None
    if n:
        z = 1.959963984540054
        p = k / n
        d = 1 + z * z / n
        center = (p + z * z / (2 * n)) / d
        radius = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
        ci = [max(0, center - radius), min(1, center + radius)]
    return dict(
        n=n,
        k=k,
        wilson=ci,
        mixed=(0 < k < 4) if n == 4 else None,
        any4=k > 0 if n == 4 else None,
        bounds=[k / 4, (k + 4 - n) / 4],
    )


def confirm(one, two, stress):
    return bool(one["mixed"] and two["mixed"] and stress and all(x == 1 for x in stress))


def paired(domains):
    if not domains or any(not v or None in v for v in domains.values()):
        return dict(mean=None, ci=None)
    mu = statistics.mean
    est = mu(mu(v) for v in domains.values())
    ci = None
    if any(len(set(v)) > 1 for v in domains.values()):
        g = random.Random(112511)
        samples = sorted(
            sum(sum(g.choices(v, k=len(v))) / len(v) for v in domains.values()) / len(domains)
            for _ in range(5000)
        )
        ci = [samples[124], samples[4874]]
    return dict(mean=est, ci=ci)


def verify_grade(t, files, seed, status, g):
    v = g["verdict"]
    require(
        g["status"] == status
        and g["contract_key"] == s.key(t, seed, files)
        and g["snapshot"] == digest(files),
        "grade identity",
    )
    expected = {
        "candidate_exit": 0,
        "deadline": 0,
        "pass": 1,
        "mismatch": 0,
        "infrastructure": None,
    }[v["reason"]]
    from .. import dataset, runtime

    require(v["key"] == dataset.key(t, files), "runtime key")
    require(
        status
        in {"invalid", "submitted", "turn_limit", "token_limit", "cancelled", "infrastructure"}
        and (g["official"] is None or type(g["official"]) is int)
        and (v.get("exit") is None or type(v["exit"]) is int),
        "grade types",
    )
    reason = runtime.classify(v.get("exit"))
    if v["reason"] in ("pass", "mismatch"):
        require(
            reason == "executed" and (v["reason"] != "pass" or v.get("cases") is not None),
            "successful execution",
        )
    else:
        require(reason == v["reason"] and v.get("cases") is None, "exit classification")
    require(g["semantic"] == v["reward"] == expected, "semantic verdict")
    if expected is not None:
        require(type(g["semantic"]) is int and type(v["reward"]) is int, "binary type")
    if v.get("cases") is not None:
        require(
            len(v["cases"]) == len(t["cases"])
            and all(type(m) is int and m in (0, 1) for m in v["cases"])
            and all(v["cases"]) == bool(expected),
            "case vector",
        )
    require(
        g["official"]
        == (
            None
            if status in ("cancelled", "infrastructure") or expected is None
            else expected
            if status == "submitted"
            else 0
        ),
        "submission verdict",
    )
    return g["official"]


def replay_inputs(tok, prompt, data):
    prefix = tok.apply_chat_template(
        [dict(role="user", content=prompt)],
        tokenize=True,
        enable_thinking=False,
        add_generation_prompt=True,
    )
    require(prefix == data["prefix"], "template drift")
    if data["mask"] is not None:
        require(
            [[k] for k in data["mask"]]
            == [tok.encode(t, add_special_tokens=False) for t in "ABCD"],
            "mask",
        )
    for row in data["rows"]:
        ids = row["tokens"]
        if data["mask"] is None:
            done = ids[-1] == tok.eos_token_id
            require(tok.eos_token_id not in ids[:-1] and row["complete"] == done, "eos")
            if done:
                ids = ids[:-1]
        require(tok.decode(ids, skip_special_tokens=False) == row["text"], "detokenization")


def reconstruct(lock, samples, grades, tok):
    seal = digest(lock)
    receipts = {}
    per_batch = []
    rows = []
    roster = {r["name"]: r for r in samples.db.execute("SELECT * FROM jobs")}
    require(set(roster) == {j["name"] for j in lock["jobs"]}, "roster")
    require(
        samples.db.execute("SELECT count(*) FROM attempts").fetchone()[0] == len(roster), "attempts"
    )
    for job in lock["jobs"]:
        name = job["name"]
        t, view, menu, prompt = c.material(job)
        signature = diversity.signatures(t)
        scoring.lock_check(job, lock)
        header = dict(
            task=t["id"],
            index=job["index"],
            family=t["family"],
            mode=job["mode"],
            policy=job["policy"],
            window=job["window"],
            job=name,
            repair=signature["repair"],
            shape=signature["shape"],
            rule=t["semantic"],
        )
        j = roster[name]
        require(
            j["config"] == raw(dict(freeze=seal, job=job))
            and j["count"] == j["lim"] == 1
            and j["current"] == digest([name, j["config"], 1]),
            "job identity",
        )
        if j["state"] == "dead":
            error = samples.db.execute(
                "select error from attempts where id=?", (j["current"],)
            ).fetchone()[0]
            require(bool(error), "reason")
            for slot in range(len(job["keys"])):
                rows.append(dict(**header, slot=slot, reward=None, status="missing", result=error))
            continue
        data = samples.get(name)
        c.validate(job, data)
        if tok:
            replay_inputs(tok, prompt, data)
        per_batch.append(
            dict(
                name=name,
                members=len(data["rows"]),
                tokens=len(data["prefix"]),
                **{
                    k: data[k]
                    for k in ("elapsed", "allocated", "reserved", "first", "free", "padded")
                },
            )
        )
        for slot, r in enumerate(data["rows"]):
            k, cfg = scoring.claim(job, r, seal)
            evidence.config(grades, k, cfg)
            result = grades.get(k)
            receipts[k] = digest(result)
            task, files, status = scoring.workspace(job, r)
            verdict = result["primary"]
            score = verify_grade(task, files, s.SEEDS[0], status, verdict)
            extra = None
            if score == 1:
                second = c.tasks.build(job["index"], seed=s.SEEDS[1])
                extra = verify_grade(second, files, s.SEEDS[1], status, result["secondary"])
            else:
                require(result["secondary"] is None, "unexpected secondary")
            file, line = s.location(t, view)

            matched = files[file].splitlines()[line - 1] != view.files[file].splitlines()[line - 1]

            rows.append(
                dict(
                    **header,
                    slot=slot,
                    rng=r["rng"],
                    grade=k,
                    reward=score,
                    second=extra,
                    terminal=verdict["semantic"],
                    result=verdict["verdict"]["reason"],
                    status=status,
                    targeted=matched,
                    changed=files != view.files,
                    tokens=len(r["tokens"]),
                    complete=r["complete"],
                    logp=sum(r["lp"]),
                    entropy=statistics.mean(r["entropy"]),
                    text_hash=digest(r["text"]),
                    snapshot=digest(files),
                )
            )
    require(
        len(rows) == 648
        and {k[0] for k in grades.db.execute("select name from runs")} == set(receipts),
        "reconciliation",
    )
    return rows, per_batch, digest(receipts)


def summarize(group):
    n = len(group)
    k = sum(r["reward"] == 1 for r in group)
    m = sum(r["reward"] is None for r in group)
    by = defaultdict(list)
    ticket = defaultdict(list)
    for r in group:
        by[r["repair"]].append(r["reward"])
        values = ticket[r["index"]]
        if r["reward"] is not None:
            values.append(r["reward"])
    measured = [sum(v) / len(v) for v in ticket.values() if v]
    return dict(
        issued=n,
        passed=k,
        missing=m,
        scored=n - m,
        rate=statistics.mean(measured) if len(measured) == len(ticket) else None,
        cluster_rate=None if m else statistics.mean(statistics.mean(v) for v in by.values()),
        bounds=[k / n, (k + m) / n],
        submitted=sum(r["status"] == "submitted" for r in group),
        tokens=sum(r.get("tokens", 0) for r in group),
        targeted=sum(r.get("targeted", 0) for r in group),
        incomplete=sum(not r.get("complete", True) for r in group),
        second=sum(r.get("second") == 1 for r in group),
        reasons=dict(Counter(r["result"] for r in group)),
    )


def aggregates(rows):
    tables = {}
    by_domain = {}
    lookup = {
        (r["mode"], r["index"], r["policy"], r["window"], r["slot"]): r["reward"] for r in rows
    }
    require(len(lookup) == 648, "overlap")
    per_task = {}
    stats = {}
    for mode in s.MODES:
        items = [r for r in rows if r["mode"] == mode]
        base = [r for r in items if r["policy"] == "base"]
        sub = {
            "base1": [r for r in base if r["window"] == 1],
            "base2": [r for r in base if r["window"] == 2],
            "first": [r for r in base if r["window"] == 1 and not r["slot"]],
            "clean": [r for r in items if r["policy"] == "clean-17"],
        }
        tables[mode] = {k: summarize(v) for k, v in sub.items()}
        by_domain[mode] = {
            k: {f: summarize([r for r in v if r["family"] == f]) for f in ("hike", "wallet")}
            for k, v in sub.items()
        }
        pool = []
        for i in range(24):
            group = [r for r in base if r["index"] == i]
            first, second = [
                window([lookup[(mode, i, "base", j, z)] for z in range(4)]) for j in (1, 2)
            ]
            extra = [r["second"] for r in group if r["reward"] == 1]
            pool.append(
                dict(
                    task=group[0]["task"],
                    index=i,
                    first=first,
                    second=second,
                    distinct=len({r["text_hash"] for r in group if "text_hash" in r}),
                    confirmed=confirm(first, second, extra),
                    repair=group[0]["repair"],
                    tokens=sum(r.get("tokens", 0) for r in group),
                )
            )
        per_task[mode] = pool
        stats[mode] = dict(
            confirmed=sum(r["confirmed"] for r in pool),
            mechanisms=len({r["repair"] for r in pool if r["confirmed"]}),
            mixed=[sum(r[k]["mixed"] is True for r in pool) for k in ("first", "second")],
            incomplete=[sum(r[k]["mixed"] is None for r in pool) for k in ("first", "second")],
            any4=[sum(r[k]["any4"] is True for r in pool) for k in ("first", "second")],
        )
    contrasts = {}
    for label, lhs, rhs in [
        ("located minus open", ("located", "base"), ("open", "base")),
        ("clean minus base", ("open", "clean-17"), ("open", "base")),
    ]:
        groups = defaultdict(list)
        for i in range(24):

            def value(pair, index=i):
                return lookup[(pair[0], index, pair[1], 1, 0)]

            a, b = value(lhs), value(rhs)
            groups[c.tasks.build(i)["family"]].append(a - b if None not in (a, b) else None)
        contrasts[label] = paired(groups)
    return dict(
        summary=tables,
        domain=by_domain,
        per_task=per_task,
        signal=stats,
        contrasts=contrasts,
        primary_signal=stats["open"]["mechanisms"] >= 2,
        optimizer_updates=0,
    )


def run(local=False):
    cfg = json.loads((c.OUT / "lock.json").read_bytes())
    if local:
        require(cfg == c.configuration(), "configuration")
    tok = replay.tokenizer() if local else None
    with Journal(c.OUT / "samples.sqlite") as samples, evidence.Archive(c.OUT / "grades") as grades:
        rows, batches, seal = reconstruct(cfg, samples, grades, tok)
        start, end = samples.db.execute(
            "select min(started),max(finished) from attempts"
        ).fetchone()
        begin, finish = grades.db.execute("select min(started),max(finished) from runs").fetchone()
        assert end - start <= cfg["cap"]
        result = dict(
            **aggregates(rows),
            receipt=seal,
            freeze=digest(cfg),
            generation_seconds=sum(x["elapsed"] for x in batches),
            batch_times=batches,
            sampling_span=end - start,
            grading_span=finish - begin,
            span=max(end, finish) - min(start, begin),
            tokens=sum(x.get("tokens", 0) for x in rows),
        )
        c.persist(c.OUT / "analysis.json", result)
        path = c.OUT / "outcomes.jsonl"
        body = "".join(raw(r) + "\n" for r in rows)
        if path.exists():
            require(body == path.read_text(encoding="utf8"), "outcomes drift")
        else:
            with path.open("x", encoding="utf8", newline="\n") as stream:
                stream.write(body)
        print(seal, len(rows), len(batches), result["signal"], round(result["span"], 3))


if __name__ == "__main__":
    run("--local" in sys.argv)
