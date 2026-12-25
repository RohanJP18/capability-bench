def test_trace_binding():
    from experiments.full_application_rl.v13.local_generation import tracing as t

    assert callable(getattr(t, "Trace", None))
    from experiments.full_application_rl.v13.local_generation import runtime

    from .test_runtime import load_source

    source = load_source()
    ans = runtime.execute(source, trace=True)
    raw = ans["data"]
    assert not raw["error"] and raw["trace"] and raw["trace"]["lines"]
    assert all(
        n in raw["nodes"] and p in ans["request"]["production"] for n, p, i in raw["trace"]["lines"]
    )
    assert raw["trace"]["calls"]


def test_flow_identity():
    from experiments.full_application_rl.v13.local_generation import tracing as t

    assert callable(getattr(t, "joins", None))

    def call(i, x, parent=1):
        return [
            i,
            parent,
            "node",
            "mod" + str(i % 2) + ".py",
            "f",
            2,
            [4, 4, 10, 20],
            {"x": ["int", x]},
            ["int", x],
        ]

    a, b = call(2, 1), call(3, 1)
    assert not t.joins([a, b])
    b[6] = [4, 4, 3, 21]
    assert t.joins([a, b]) == [(2, 3, "x")]
    assert not t.joins([call(4, 1), a, b])
    assert not t.joins([a, call(3, 1, 55)])
    b[7] = {"x": ["bool", True]}
    assert not t.joins([a, b])


def test_causal_operand():
    from experiments.full_application_rl.v13.local_generation import tracing as t

    assert callable(getattr(t, "causal", None))
    prod = "def f(x): return x if x<=3 else 4"
    con = "def g(v): return v<=3"
    endpoint = "def run(x): return g(f(x))"
    rows = []
    for n in (2, 3):
        for mask in range(4):
            ok = n < 3 or mask == 3
            value = 4 if n == 3 and not mask & 1 else n
            rows.append((mask, n, value, value, ok, ok))
    assert t.causal(prod, con, endpoint, rows)
    assert not t.causal(prod, con, "def run(x):return (g(f(x))|(x==3))&(f(x)<=3)&g(x)", rows)
    assert not t.causal(
        "def f(x): return [x<=3,x]", "def g(v):return [v[0],v[1]<=3]", endpoint, rows
    )
    assert not t.causal(prod, con, endpoint, rows[:-1])
    assert not t.causal(prod, con, endpoint, rows[:-1] + [(3, 3, 3, 3, True, False)])
    assert not t.causal(prod, con, endpoint, rows[:-1] + [(3, 3, 3, True, True, True)])


def test_unwind_is_not_none():
    import sys

    import pytest

    from experiments.full_application_rl.v13.local_generation import oracle as o
    from experiments.full_application_rl.v13.local_generation import tracing as t

    def returned():
        return None

    def escaped():
        raise ValueError("do not serialize")

    def recovered():
        try:
            raise ValueError("caught")
        except ValueError:
            return None

    log = t.Trace({"production": [__file__]})
    log.node = "case"
    prev = sys.gettrace()
    try:
        sys.settrace(log.track)
        returned()
        try:
            escaped()
        except ValueError:
            pass
        recovered()
    finally:
        sys.settrace(prev)
    rows = [c[8] for c in log.calls if c[4].split(".")[-1] in ("returned", "escaped", "recovered")]
    assert rows == [["none", None], ["exception", "builtins.ValueError"], ["none", None]]
    assert o.unframe(rows[1], declared=("builtins.ValueError",)) == o.Raised("builtins.ValueError")
    assert o.unframe(rows[1], declared=("builtins.ValueError",)) != (
        "exception",
        "builtins.ValueError",
    )
    for val in (rows[1], ["exception", "x.y"], ["exception", None]):
        with pytest.raises(ValueError):
            o.unframe(val)
    with pytest.raises(ValueError):
        o.unframe(["exception", "other.ValueError"], declared=("builtins.ValueError",))


def test_annotation_effect():
    from experiments.full_application_rl.v13.local_generation import tracing as t

    f, g, h = (
        "def f(x): return x if x<=3 else 4",
        "def g(v): return v<=3",
        "def run(x): return g(f(x))",
    )
    table = []
    for x in (2, 3):
        for m in range(4):
            v = x if x == 2 or m & 1 else 4
            y = x == 2 or m == 3
            table.append((m, x, v, v, y, y))
    assert t.causal(f, g, h, table)
    assert not t.causal(f.replace("f(x)", "f(x: side())"), g, h, table)
    assert not t.causal(f, g.replace("):", ") -> side():"), h, table)
    assert not t.causal(f, g, h.replace("run(x)", "run(x: side())"), table)
