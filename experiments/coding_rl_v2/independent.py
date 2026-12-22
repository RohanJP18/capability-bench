"""Extra validation of the two development finalists on new small inputs outside their tests."""

import json
from itertools import groupby
from random import Random

from . import engine, pipeline, quality
from .package import digest
from .systems.oracle import accepted_answers


def minutes(request):
    """Small burst contract audit, deliberately expand one entry per clock minute."""
    result = []
    for cut, pool, left, right, target in request["quotes"]:
        latest = {}
        for i, row in enumerate(request["bookings"]):
            when, version, supplier, booking, *service = row
            if when <= cut:
                key = (supplier, booking)
                latest[key] = max(latest.get(key, ()), (version, when, i, *service))
        loads = [
            sum(
                q for _, _, _, account, a, b, q in latest.values() if pool == account and a <= t < b
            )
            for t in range(left, right)
        ]
        maximum = max(loads)
        start = left
        periods = []
        for load, seq in groupby(loads):
            width = len(list(seq))
            if load == maximum:
                periods.append((width, -start))
            start += width
        length, negative = max(periods)
        blocks = sum((d + 14) // 15 for d, _ in periods)
        result.append(
            [
                sum(loads),
                maximum,
                loads.count(maximum),
                -negative,
                length - negative,
                blocks * max(0, maximum - target),
            ]
        )
    return result


def histories(rng):
    readings = []
    for _ in range(28):
        a = rng.randrange(48)
        readings.append(
            [
                rng.randrange(6),
                rng.randrange(4),
                rng.randrange(3),
                rng.randrange(4),
                rng.randrange(2),
                a,
                rng.randrange(a + 1, 70),
                rng.randrange(10),
            ]
        )
    quotes = [
        [
            rng.randrange(6),
            rng.randrange(2),
            rng.randrange(25),
            rng.randrange(26, 76),
            rng.randrange(12),
        ]
        for _ in range(12)
    ]
    return dict(bookings=readings, quotes=quotes)


def cluster(rng):
    zones = [7, 7, 101, 1000000000]
    events = []
    t = 0
    for _ in range(10):
        t += rng.randrange(3)
        changes = []
        for key in rng.sample(range(6), rng.randrange(1, 4)):
            src = rng.randrange(len(zones))
            dst = rng.choice([i for i, z in enumerate(zones) if z != zones[src]])
            changes.append(
                [key]
                if rng.randrange(5) == 0
                else [key, src, dst, rng.randrange(1, 8), rng.randrange(1, 10), rng.randrange(5)]
            )
        events.append([t, changes])
    return dict(
        zone=zones,
        limit=[[rng.randrange(6, 20), rng.randrange(6, 18)] for _ in zones],
        events=events,
    )


def outputs(task, view, batch):
    out, _, _ = quality.run(task[view], quality.encode(batch))
    return [json.loads(line) for line in out.splitlines()]


def challenge(n=128):
    if not __debug__ or not 0 < n <= 512:
        raise ValueError("bounded challenge requires assertions")
    seed = 990413
    rng = Random(seed)
    jobs = list(engine.proposals(2, pipeline.COHORT))
    gateway, bill = [engine.module(j).make(*engine.args(j)) for j in jobs]
    usage = [histories(rng) for _ in range(n)]
    logs = [cluster(rng) for _ in range(n)]
    prices = [minutes(q) for q in usage]
    invoice, validator = {}, {}
    exec(bill["judge"], invoice)
    exec(gateway["judge"], validator)
    for view in ("reference", "alternative"):
        if outputs(bill, view, usage) != prices:
            raise ValueError(f"billing mismatch for {view}")
    for q, answer in zip(usage, prices, strict=True):
        if invoice["replay"](q) != answer or invoice["tiled"](q) != answer:
            raise ValueError("billing verifier mismatch")
        invoice["check"](q, answer)
    reference = outputs(gateway, "reference", logs)
    alt = outputs(gateway, "alternative", logs)
    counts = [0, 0]
    for q, correct, other in zip(logs, reference, alt, strict=True):
        allowed = accepted_answers(q, gateway["rules"])
        for prediction in (correct, other):
            validator["check"](q, prediction)
            if not all(
                (None if x is None else tuple(x)) in valid
                for x, valid in zip(prediction, allowed, strict=True)
            ):
                raise ValueError("gateway oracle mismatch")
        for i, valid in enumerate(allowed):
            probes = [
                None,
                *[(node, zone) for node in range(4) for zone in [-1, 7, 101, 1000000000]],
            ]
            for choice in probes:
                reply = correct.copy()
                reply[i] = None if choice is None else list(choice)
                accepted = True
                try:
                    validator["check"](q, reply)
                except AssertionError:
                    accepted = False
                if accepted != (choice in valid):
                    raise ValueError("certificate mismatch")
                counts[int(accepted)] += 1
    return dict(
        seed=seed,
        n_per_family=n,
        versions=[digest(gateway), digest(bill)],
        billing_quotes=sum(map(len, prices)),
        gateway_transactions=sum(map(len, reference)),
        valid_certificate_trials=counts[1],
        invalid_certificate_trials=counts[0],
        discrepancies=0,
        workloads=digest([usage, logs]),
    )
