"""New isolated student runtime handoffs and metamorphic strict-output challenges."""

import time
from collections import Counter

from .catalog import publish, read, stream
from .core import digest, raw
from .generation import factory as f
from .sandbox import grade, score
from .store import Ledger


def accept(checks):
    return len(checks) == 3 and {(r["mask"], r["reason"], r["reward"]) for r in checks} == {
        (0, "pass", 1),
        (8, "pass", 1),
        (7, "mismatch", 0),
    }


def matches(t, meta):
    return meta["id"] == t["id"] and meta["private"] == digest(t)


def compare(out):
    if len(out) < 2:
        raise ValueError("two cases needed")
    canonical = [raw(x) for x in out]
    valid = "\n".join(canonical) + "\n"
    distinct = next(i for i, x in enumerate(canonical) if x != canonical[0])
    swapped = canonical.copy()
    swapped[0], swapped[distinct] = swapped[distinct], swapped[0]
    bad = "null" if canonical[0] != "null" else "false"
    trials = [
        (1, valid),
        (1, "\n".join(" " + s + " " for s in canonical)),
        (0, "\n".join(canonical[:-1])),
        (0, valid + "null\n"),
        (0, "\n".join([bad, *canonical[1:]])),
        (0, "\n".join([*canonical[:-1], "[]" if canonical[-1] != "[]" else "false"])),
        (0, "\n".join(swapped)),
        (0, valid + "\n"),
        (0, "NaN\n" + valid),
        (0, ""),
    ]

    def altered(text):
        lines = text.splitlines()
        exact = [a.strip() == b for a, b in zip(lines, canonical, strict=False)]
        return {
            "always accept": True,
            "always reject": False,
            "prefix": all(exact),
            "any case": any(exact),
            "ignore first": len(lines) == len(canonical) and all(exact[1:]),
            "ignore last": len(lines) == len(canonical) and all(exact[:-1]),
            "count only": len(lines) == len(canonical),
            "literal bytes": text == valid,
            "unordered": sorted(x.strip() for x in lines) == sorted(canonical),
        }

    errors = []
    exposed = set()
    for j, (label, text) in enumerate(trials):
        if score(out, text) != label:
            errors.append(j)
        exposed.update(k for k, v in altered(text).items() if int(v) != label)
    return dict(tested=len(trials), errors=errors, exposed=sorted(exposed))


def one(row):
    t = f.get(row["family"], row["index"])
    if not matches(t, row):
        raise ValueError("case drift")
    checks = []
    for m in (0, 8, 7):
        files = f.apply(t, m)
        check = grade(files, t["cases"], t["expected"])
        checks.append(dict(mask=m, identity=digest(files), **check))
    return dict(
        id=t["id"], checks=checks, accepted=accept(checks), comparison=compare(t["expected"])
    )


def run():
    rows = read()
    begin = time.monotonic()
    prefix = "isolated-"
    details = []
    with Ledger() as db:
        todo = []
        for r in rows:
            key = prefix + r["id"]
            prev = db.get(key)
            if prev:
                details.append(prev)
            else:
                todo.append(r)
        for j, res, elapsed in stream(4, todo, one):
            source = todo[j]
            name = prefix + source["id"]
            db.start(name, dict(private=source["private"]))
            db.finish(name, dict(**res, elapsed=elapsed))
            details.append(db.get(name))
            if len(details) % 100 == 0:
                print("isolated", len(details), flush=True)
        details.sort(key=lambda x: x["id"])
        failed = [r["id"] for r in details if not r["accepted"] or r["comparison"]["errors"]]
        mutants = Counter(m for r in details for m in r["comparison"]["exposed"])
        key = "runtime-audit"
        if db.get(key) is None:
            db.start(key, dict(manifest=digest(rows), workers=4))
            db.finish(
                key,
                dict(
                    wall=time.monotonic() - begin,
                    issued=len(todo),
                    failed=failed,
                    controls=3 * len(details),
                    probes=sum(r["comparison"]["tested"] for r in details),
                    mutants=dict(mutants),
                    records=digest(details),
                ),
            )
        summary = db.get(key)
        publish("isolated.json", details)
        publish("quality.json", summary)
        print(summary, flush=True)
        if failed or len(mutants) != 9:
            raise ValueError("isolated controls")


if __name__ == "__main__":
    run()
