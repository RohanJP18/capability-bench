"""Read the frozen development pool and capture linked public evidence once."""

import sqlite3
from collections import Counter
from contextlib import closing
from functools import lru_cache

from experiments.full_application_rl.v13.local_generation_v3 import (
    decode,
    key,
    need,
    require,
)
from experiments.full_application_rl.v13.local_generation_v3 import h10_requests as requests
from tools import lg3_h9 as h9

ROOT = h9.ROOT.parent / "h-v10"
ARCHIVE = ROOT / "_requests"
SCAN_ID = "a42711985c7bf5ea2127a2ffd61e6031fd3420d7f4d4c361975cecadc8aed00e"
REG_ID = "f4b4348e47d701e61fdc236f0a91fd4b042e0fd0005caa527e0ea7fe71d8e14a"
EXAMPLE = "20c7517055a5eac309f9c0e10b4295ff9aada2c2"


def reader(root):
    path = root / "study.sqlite3"
    need(path.is_file(), "source evidence absent")
    return closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True))


def completed(conn, kind, slot="v1"):
    row = conn.execute(
        "select request,state,result,proof from jobs where kind=? and slot=?", (kind, slot)
    ).fetchone()
    need(row and row[1] == "complete", "missing committed " + kind)
    req, _, result, proof = row
    data = decode(result)
    require(
        key("h8/v1/job", [kind, slot, decode(req), "complete", data]) == proof, "changed authority"
    )
    return data


def base():
    with reader(h9.ROOT / "all-01") as db:
        reg = completed(db, "registration")
        scan = completed(db, "scan")
    payload = {k: v for k, v in reg.items() if k not in ("id", "created_ns")}
    require(
        reg["id"] == REG_ID == h9.identity("edition", ["all-01", payload])
        and h9.identity("counts", scan) == SCAN_ID,
        "different H9 registration or cohort",
    )
    require(reg["producer"] == h9.producer(), "changed inherited producer")
    return reg, scan


@lru_cache(maxsize=1)
def catalog():
    return h9.history.h8_sources.catalog()


def message(row):
    path = h9.history.repo(catalog()[row["origin"]])
    return (
        h9.history._git(path, "log", "-1", "--format=%B", row["child"], "--")[:32768]
        .decode(errors="replace")
        .strip()
    )


def capture(db, row):
    msg = message(row)
    origin = row["origin"]
    params = dict(origin=origin, child=row["child"], message=h9.digest(msg.encode()))

    def fetch(o, n):
        def retrieve():
            try:
                return dict(value=requests.github(o, n))
            except (OSError, requests.subprocess.SubprocessError) as exc:
                return dict(loss=type(exc).__name__)

        saved = db.perform(
            "github", h9.identity("h10/issue", [o, n]), dict(origin=o, number=n), retrieve
        )
        if "loss" in saved:
            raise OSError(saved["loss"])
        return saved["value"]

    return db.perform("request", row["id"], params, lambda: requests.snapshot(origin, msg, fetch))


def read(conn, row):
    msg = message(row)
    packet = completed(conn, "request", row["id"])
    linked = requests.verified(packet, row["origin"], msg)
    for r in linked:
        raw = completed(conn, "github", h9.identity("h10/issue", [row["origin"], r["number"]]))
        require(raw.get("value") == r, "mismatched remote record")
    return msg, linked, packet["id"]


def main():
    _, scan = base()
    healthy = set(h9.history.healthy())
    rows = sorted(scan["leads"], key=lambda r: (r["child"] != EXAMPLE, r["origin"] not in healthy))
    with h9.h8_store.Store(ARCHIVE, limit=256 << 20) as db:
        results = Counter()
        for i, row in enumerate(rows, 1):
            packet = capture(db, row)
            results.update(item["kind"] for item in packet["records"])
            results["unavailable"] += len(packet["losses"])
            if i % 50 == 0 or i == len(rows):
                print(i, dict(results), flush=True)
        data = [read(db.conn, row)[2] for row in scan["leads"]]
        print(
            db.perform(
                "archive",
                "v1",
                dict(scan=SCAN_ID),
                lambda: dict(id=h9.identity("h10/archive", data), count=len(data)),
            )
        )


if __name__ == "__main__":
    main()
