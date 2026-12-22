"""Final admission on the revised worker runtime. Every grade here uses a fresh container."""

import time

from . import runtime
from .catalog import publish, read, stream
from .core import digest
from .generation import factory as f
from .independent import accept, matches
from .store import Ledger


def profile(rows):
    misleading = [sum(0 not in r["fails"][j] for j in range(1, 7)) for r in rows]
    return dict(
        variants_with_misleading_partial=sum(k > 0 for k in misleading),
        partial_public_pass=sum(misleading),
        partial_count=6 * len(rows),
        signatures=len({r["edit_profile"] for r in rows}),
    )


def admit(row, grade=runtime.grade):
    t = f.get(row["family"], row["index"])
    if not matches(t, row):
        raise ValueError("private version changed")
    results = []
    for mask in (0, 8, 7):
        files = f.apply(t, mask)
        ev = grade(files, t["cases"], t["expected"])
        results.append(dict(**ev, mask=mask, identity=digest(files)))
    return dict(
        id=row["id"],
        records=results,
        ok="fails" in row
        and accept(results)
        and all(
            r.get("cases") is not None
            and [j for j, v in enumerate(r["cases"]) if v == 0] == row["fails"][r["mask"]]
            for r in results
        ),
    )


def run():
    catalog = read()
    lock = digest([runtime.SUPERVISOR, digest(catalog)])
    start = time.monotonic()
    with Ledger() as db:
        todo = []
        rows = []
        for item in catalog:
            key = "runtime2-" + item["id"]
            r = db.get(key)
            if r:
                if r["lock"] != lock:
                    raise ValueError("runtime changed")
                rows.append(r)
            else:
                todo.append(item)
        for j, result, elapsed in stream(4, todo, admit):
            key = "runtime2-" + result["id"]
            db.start(key, dict(task=todo[j]["private"], version=lock))
            db.finish(key, dict(**result, elapsed=elapsed, lock=lock))
            rows.append(db.get(key))
            if len(rows) % 100 == 0:
                print("runtime2", len(rows), flush=True)
        rows.sort(key=lambda r: r["id"])
        failures = [r["id"] for r in rows if not r["ok"]]
        name = "final-admission"
        if db.get(name) is None:
            db.start(name, dict(lock=lock))
            db.finish(
                name,
                dict(
                    count=len(rows),
                    controls=len(rows) * 3,
                    failures=failures,
                    lock=lock,
                    issued=len(todo),
                    elapsed=time.monotonic() - start,
                    hash=digest(rows),
                    **profile(catalog),
                ),
            )
        data = db.get(name)
        publish("admission.json", data)
        publish("executions.json", rows)
        print(data, flush=True)
        if failures:
            raise ValueError("quarantine required")


if __name__ == "__main__":
    run()
