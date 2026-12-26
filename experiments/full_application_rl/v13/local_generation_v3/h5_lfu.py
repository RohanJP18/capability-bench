"""Private H5 controls for the pinned cachetools LFU tie-order repair."""

from . import h5_workloads

# These checks are test_h5_stage.py in the V12 worker.
_CHECKS = """from cachetools import LFUCache


def test_fresh_survivors():
    cache = LFUCache(2)
    cache[6] = "first"
    cache[1] = "second"
    assert 6 in cache
    cache[3] = "third"
    assert cache.currsize == 2
    assert dict(cache) == {1: "second", 3: "third"}


def test_promoted_victim():
    cache = LFUCache(2)
    cache[1] = "old"
    cache[2] = "B"
    assert cache[2] == "B"
    cache[1] = "new"
    assert 2 in cache
    assert cache.popitem() == (2, "B")
    assert cache.popitem() == (1, "new")

    cache = LFUCache(2)
    cache[1] = "A"
    cache[2] = "B"
    assert cache[2] == "B"
    assert cache[1] == "A"
    cache[3] = "C"
    assert set(cache) == {1, 3}
    assert cache.popitem() == (3, "C")
    assert cache.popitem() == (1, "A")


def test_both():
    cache = LFUCache(3)
    cache[2] = "old"
    assert cache[2] == "old"
    cache[3] = "first"
    cache[5] = "second"
    del cache[2]
    assert 2 not in cache
    cache[2] = "fresh"
    cache[1] = "last"
    survivors = set(cache)

    # Promote exactly the survivors. Losing 2 early changes the next victim.
    reads = {key: cache[key] for key in (2, 3) if key in survivors}
    cache[5] = "updated"
    assert cache[1] == "last"
    victim = cache.popitem()
    assert victim == (2, "fresh"), f"survivors {sorted(survivors)}, evicted {victim!r}"
    assert survivors == {1, 2, 5}
    assert reads == {2: "fresh"}
    assert set(cache) == {1, 5}
    assert cache.popitem() == (5, "updated")
    assert cache.popitem() == (1, "last")
    assert len(cache) == cache.currsize == 0
"""


def _partial(starter, *, fresh):
    """Restore ordering at one of the two entry points into a frequency bucket.

    The historical set and OrderedDict have different removal APIs. Both
    partials must also move a singleton across the 1 -> 2 boundary instead
    of relabeling its bucket and retaining the wrong container type.
    """
    before, after = h5_workloads._parts(starter)
    body = starter[len(before) : -len(after)]
    ordered = b"count == 1" if fresh else b"count > 1"
    body = body.replace(
        b"self.keys = set()",
        b"self.keys = collections.OrderedDict() if " + ordered + b" else set()",
    )
    if fresh:
        body = body.replace(b"link.keys.add(key)", b"link.keys[key] = None")
    else:
        body = body.replace(b"curr.keys.add(key)", b"curr.keys[key] = None")
    body = body.replace(
        b"        link.keys.remove(key)",
        b"        if isinstance(link.keys, set):\n"
        b"            link.keys.remove(key)\n"
        b"        else:\n"
        b"            del link.keys[key]",
    )
    body = body.replace(b"if len(link.keys) == 1:", b"if link.count > 1 and len(link.keys) == 1:")
    return before + body + after


def design(task) -> dict:
    """Describe the surviving entries and their subsequent promotion in one cache."""
    h5_workloads._check_task(task)
    path = h5_workloads._MODULE
    starter = task["starter_files"][path]
    return {
        "units": [[path], [path]],
        "stages": [
            {
                "function": "cachetools.LFUCache.__setitem__",
                "path": path,
                "effect": "surviving entries after capacity eviction of a fresh tie",
                "test": "test_fresh_survivors",
            },
            {
                "function": "cachetools.LFUCache.__touch",
                "path": path,
                "effect": "popitem pair after promoting the surviving entries",
                "test": "test_promoted_victim",
            },
        ],
        "checks": _CHECKS,
        "partials": [{path: _partial(starter, fresh=fresh)} for fresh in (True, False)],
        # This LFU implementation keeps a deleted key's prior use count.
        "shortcut": {path: h5_workloads._control(task, "stale")[path]},
        "effect_witness": "test_both",
    }
