"""Synthetic, paired outage histories. Only RecoveryEnv observations go to a policy."""

import hashlib
import json
from dataclasses import dataclass
from random import Random

CELLS = ((12, "burst"), (48, "burst"), (192, "burst"), (48, "window"), (192, "window"))
ROLES = ("A", "B", "C")
VERSION = "recovery-s1-v1"


def encode(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Event:
    seq: int
    owner: str
    job: str
    timeout: bool


@dataclass(frozen=True, slots=True)
class Case:
    lineage: str
    kind: str
    events: tuple[Event, ...]

    def shard(self, role):
        return tuple(e for e in self.events if e.owner == role)


def pair(index: int, *, seed: int = 4619, split: str = "dev") -> tuple[Case, Case]:
    """Swap two event positions. Preserve each actor's jobs and the leader's entire view."""
    if any(type(x) is not int or not 0 <= x < 2**32 for x in (index, seed)):
        raise ValueError("Expected uint32 index and seed")
    if split not in ("train", "dev", "test"):
        raise ValueError("Unknown split")
    lineage = digest([seed, VERSION, split, index])
    rng = Random(int(lineage[:16], 16))
    n, kind = CELLS[index % len(CELLS)]
    # Zero-based positions. No earlier 20-event window can contain four timeouts.
    timeouts = {rng.randrange(i, i + 5) for i in range(0, n - 45, 25)}
    if kind == "burst":
        inside = n - rng.choice((2, 3))
        outside = n - rng.randint(4, min(11, n))
        timeouts.update({n - 1, n - 2, n - 3} - {inside})
    else:
        inside, outside = n - 20, n - 21
        timeouts.update((n - 1, n - rng.randint(4, 9), n - rng.randint(12, 17)))
    owners = [rng.choice(ROLES) for _ in range(n)]
    owners[-1] = "A"
    if kind == "burst":
        owners[n - 2 if inside == n - 3 else n - 3] = "A"
    owners[outside], owners[inside] = rng.sample(("B", "C"), 2)
    jobs = [f"J{x:06x}" for x in rng.sample(range(2**24), n)]
    rows = [(owners[i], jobs[i], i in timeouts or i == outside) for i in range(n)]

    def snapshot():
        return Case(lineage, kind, tuple(Event(i, *r) for i, r in enumerate(rows, 1)))

    control = snapshot()
    rows[inside], rows[outside] = rows[outside], rows[inside]
    intervention = snapshot()
    return (control, intervention) if rng.getrandbits(1) else (intervention, control)
