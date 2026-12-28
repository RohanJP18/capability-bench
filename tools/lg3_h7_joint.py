"""Verify the historical LFU feature and cost controls in an isolated worker."""

import sqlite3
import sys
from contextlib import closing

from experiments.full_application_rl.v13.local_generation_v3 import (
    decode,
    digest,
    encode,
    need,
    require,
)
from experiments.full_application_rl.v13.local_generation_v3 import h7_joint as joint

LEGACY_DB = joint.ROOT / "h-v7" / "joint" / "controls.sqlite"
# The first joint-v2 attempt stopped on an indeterminate alternative. It
# predates durable holds, so never resume it by filling its missing slot.
DB = joint.ROOT / "h-v7" / "joint-v2-isolated" / "controls.sqlite"


def controls(data, write=False):
    """Read legacy evidence only via controls(joint.prepare(legacy=True))."""
    require(not (write and data["legacy"]), "diagnostic replay only")
    path = LEGACY_DB if data["legacy"] else DB
    if write:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    need(write or path.is_file(), "missing joint controls")
    require(not path.is_symlink(), "linked joint evidence")
    ids = set()
    inventories = {}
    mode = "rwc" if write else "ro"
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=" + mode, uri=True)) as db:
        if write:
            db.execute(
                "CREATE TABLE IF NOT EXISTS controls(edition TEXT, stage INT, role TEXT,"
                "draw INT, body BLOB, checksum TEXT, PRIMARY KEY(edition,stage,role,draw))"
            )
        for draw in (1, 2):
            for stage in (1, 2, 3):
                for role, files in data["controls"].items():
                    if stage < 3 and role in ("slow", "shortcut"):
                        continue
                    slot = (data["case"].grader_id, stage, role, draw)
                    saved = db.execute(
                        "SELECT body,checksum FROM controls WHERE "
                        "edition=? AND stage=? AND role=? AND draw=?",
                        slot,
                    ).fetchone()
                    if saved:
                        body, checksum = saved
                        require(digest(body) == checksum, "control evidence changed")
                        result = decode(body)
                    else:
                        need(write, "missing control receipt")
                        result = joint.measure(data, stage, files, stage == 3, control=True)
                        body = encode(result)
                        with db:
                            db.execute(
                                "INSERT INTO controls VALUES(?,?,?,?,?,?)",
                                (*slot, body, digest(body)),
                            )
                    checks = result["checks"]
                    expected = (
                        role in ("expert", "alternative", "slow")
                        or (stage == 1 and role == "tie_only")
                        or (stage < 3 and role == "deep_only")
                    )
                    print(
                        draw,
                        stage,
                        role,
                        sum(not b for b in checks.values()),
                        result["cost"],
                        file=sys.stderr,
                        flush=True,
                    )
                    need(result["cost"] != "hold", "timing indeterminate")
                    joint.replay(data, stage, files, stage == 3, result)
                    for run in [result, result["cpu"]] if "cpu" in result else [result]:
                        need(run["run_id"] not in ids, "reused grade")
                        ids.add(run["run_id"])
                    need(
                        inventories.setdefault(stage, result["native"]["collected"])
                        == result["native"]["collected"],
                        "coverage loss",
                    )
                    need(all(checks.values()) == expected, "control outcome")
                    if stage == 3 and expected:
                        need(
                            result["cost"] == ("slow" if role == "slow" else "pass"), "cost control"
                        )
    return inventories


if __name__ == "__main__":
    controls(joint.prepare(), write=True)
