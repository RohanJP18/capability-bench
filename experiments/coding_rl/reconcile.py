"""Explicitly exclude one interrupted request after confirming the sender has exited."""

import json
import sqlite3
import sys
from contextlib import closing

from . import live


def exclude_interrupted(db, plan, expected):
    spec = live.digest(plan)
    with db:
        db.execute("begin immediate")
        if db.execute("select id,phase,reserved from calls where row is null").fetchall() != [
            (expected, plan["phase"], live.HOLD)
        ]:
            raise RuntimeError("unexpected pending request")
        ids = [
            row[0]
            for row in db.execute(
                "select id from calls where phase=? order by rowid", (plan["phase"],)
            )
        ]
        if (
            ids != [live.digest([spec, *x]) for x in plan["order"][: len(ids)]]
            or ids[-1] != expected
        ):
            raise RuntimeError("prefix mismatch")
        i, j = plan["order"][len(ids) - 1]
        task = plan["tasks"][i]
        r = {
            "task": task["task"],
            "index": i,
            "repeat": j,
            "protocol": spec,
            "cell": task["job"]["family"] + str(task["job"]["level"]),
            "reward": None,
            "reason": "interrupted_unknown",
            "spend": 0,
            "unresolved_nano": live.HOLD,
        }
        db.execute("update calls set row=? where id=? and row is null", (live.encode(r), expected))


if __name__ == "__main__":
    plan = json.loads((live.ROOT / "confirmation.json").read_text())
    if plan["source"] != live.policy_files():
        raise RuntimeError("source drift")
    with closing(sqlite3.connect(live.ROOT / "receipts.sqlite3")) as db:
        with closing(
            sqlite3.connect(live.ROOT / ("before-" + live.digest(sys.argv[1]) + ".sqlite3"))
        ) as backup:
            db.backup(backup)
        exclude_interrupted(db, plan, sys.argv[1])
