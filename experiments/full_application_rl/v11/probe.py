"""GPU fixture outside the evaluation set. Compare keyed draws after a restart."""

import json
import time

from .. import policy
from ..core import digest
from ..store import Ledger
from .draw import streams
from .inference import serve
from .journal import Worker
from .submission import ROOT, sha


def run(name="base", repeats=2):
    identity = (
        digest(policy.base())
        if name == "base"
        else json.loads((ROOT.parent / "v10/evaluation-lock.json").read_bytes())["policies"][name]
    )
    prompt = "A function must return 2*x. Write its return statement. No other text."
    seeds = streams(-1, 0, 4)
    results = []
    with Ledger(ROOT / "probe") as db:
        for repeat in range(repeats):
            job = f"{name}-{repeat}"
            cfg = dict(
                name=name,
                identity=identity,
                prompt=prompt,
                keys=seeds,
                draw=sha(__file__.replace("probe.py", "draw.py")),
                limit=32,
            )
            db.start(job, cfg)
            begin = time.monotonic()
            with Worker(serve, (name, identity), 180) as w:
                startup = time.monotonic() - begin
                samples = []
                for n in [1, 4, 2, 4] if repeat == 0 else [4, 2, 4, 1]:
                    samples.append(w.call((prompt, seeds[:n], False, 32), 60))
            results.append(dict(startup=startup, samples=samples))
            db.finish(job, results[-1])
            print(
                name,
                repeat,
                round(startup, 3),
                [
                    (len(r["rows"]), round(r["elapsed"], 3), r["rows"][0]["text"][:70])
                    for r in samples
                ],
                flush=True,
            )
    return results


if __name__ == "__main__":
    import sys

    run(*sys.argv[1:])
