from experiments.full_application_rl.v13.local_generation_v3.h8_trace import collect


def example():
    files = {
        "pkg.py": b"def common(n):\n    return n+1\n"
        b"def update(n):\n    return common(n)*2\n"
        b"def other(n):\n    return common(n)\n"
    }
    names = ["t::test_feature[1]", "t::test_feature[2]", "t::test_other"]
    events = {
        n: {
            "call": {
                "lines": {"pkg.py:1:common": [2], "pkg.py:3:update": [4]},
                "edges": [["pkg.py:3:update", "pkg.py:1:common"]],
            }
        }
        for n in names[:2]
    }
    events[names[2]] = {
        "call": {"lines": {"pkg.py:1:common": [2], "pkg.py:5:other": [6]}, "edges": []}
    }
    return collect(events, names, files), files


def test_call_maps():
    index, _ = example()
    assert len(index["groups"]) == 2
    assert len(index["users"]["pkg.py:1:common"]) == 2


def test_thread_work_protects_shared_dependencies():
    sample = {"lines": {"pkg.py:1:increment": [2]}, "edges": []}
    events = {
        "t::test_one": {"call": sample},
        "t::test_two": {"call": sample, "background": sample},
    }
    idx = collect(events, list(events), {"pkg.py": b"def increment(n):\n    return n+1\n"})
    assert "@fixture" in idx["users"]["pkg.py:1:increment"]
    assert idx["blocked"] == {"t::test_two"}
