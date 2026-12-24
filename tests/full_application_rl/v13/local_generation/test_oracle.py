import pytest


def test_typed_boundary():
    from experiments.full_application_rl.v13.local_generation import oracle as o

    assert callable(getattr(o, "frame", None))
    a = [{"z": 1, "a": (True, "x", None)}]
    b = [dict(reversed(list(a[0].items())))]
    assert o.frame(a) != o.frame(b)
    assert list(o.unframe(o.frame(a))[0]) == ["z", "a"]
    assert o.frame(1) != o.frame(True)
    assert o.unframe(o.frame(a)) == a
    for bad in (
        ["record", [["a", ["int", 1]], ["a", ["int", 2]]]],
        ["bool", 0],
        ["int", True],
        ["other", ""],
    ):
        with pytest.raises(ValueError):
            o.unframe(bad)
    for bad in (2**63, {}, 0.2, [None] * 4097):
        if bad != {}:
            with pytest.raises(ValueError):
                o.frame(bad)


def test_ticket_order():
    from experiments.full_application_rl.v13.local_generation import oracle as o

    assert callable(getattr(o, "ticket", None))
    arg = o.frame(3)
    keep = o.frame(2)
    spec = o.behavior(
        "1" * 64, "2" * 64, [[arg, o.frame(True)]], "integer", "inclusive", [[keep, o.frame(True)]]
    )
    args = [spec, "3" * 64, arg, o.frame(False), o.frame(True), [[keep, o.frame(True)]]]
    assert o.ticket(*args)
    with pytest.raises(ValueError):
        o.ticket(*args[:4], o.frame(1), args[5])
    with pytest.raises(ValueError):
        o.ticket(*args[:3], o.frame(True), *args[4:])
    a, b = [o.frame([dict(x)]) for x in ([("z", 1), ("a", 2)], [("a", 2), ("z", 1)])]
    spec2 = o.behavior("1" * 64, "2" * 64, [[arg, a]], "record", "order", args[-1])
    with pytest.raises(ValueError):
        o.ticket(spec2, args[1], arg, b, b, args[-1])
    assert o.ticket(spec2, args[1], arg, b, a, args[-1])


def test_independent_oracle():
    from experiments.full_application_rl.v13.local_generation import oracle as o

    assert callable(getattr(o, "independent", None))
    a, b = [dict(actor=str(i), key="k" + str(i), role=str(i), view="open") for i in range(2)]
    assert o.independent([a, b])
    for k in ("actor", "key", "role"):
        with pytest.raises(ValueError):
            o.independent([a, dict(b, **{k: a[k]})])


def test_custody():
    from experiments.full_application_rl.v13.local_generation import oracle as o

    assert callable(getattr(o, "authorize", None))
    role = dict(
        actor="issuer",
        role="expert",
        view="open",
        key="SHA256:fixture",
        expires=500,
        scope="run",
        parents=["root"],
    )
    with pytest.raises(ValueError):
        o.authorize([role], {}, [], 12)
    with pytest.raises(ValueError):
        o.authorize([role, role], {}, [], 12)
    with pytest.raises(ValueError):
        o.authorize([role], {}, [], 600)


def test_range_panel():
    from experiments.full_application_rl.v13.local_generation import oracle as o

    assert callable(getattr(o, "range_panel", None))
    cases = o.range_panel()
    assert len(cases) > 100 and len(set(cases)) == len(cases)
    assert cases[0, -2, 2] and cases[0, None, 0] and cases[0, 0, None]
    assert not cases[None, -1, 1] and not cases[2, -2, 1]
    assert (0, 0, 0) not in cases and (0, -1, 3) not in cases


def test_exception_domains():
    from experiments.full_application_rl.v13.local_generation import oracle as o
    from experiments.full_application_rl.v13.local_generation import verification as v

    label = "builtins.ValueError"
    bad = "builtins." + "A" * 70000
    with pytest.raises(ValueError):
        o.unframe(["exception", bad], declared=[bad])
    exc = ["exception", label]
    ordinary = o.frame(("exception", label))
    assert o.unframe(exc, declared=[label]) != o.unframe(ordinary)
    kept = [[o.frame(2), o.frame(True)]]
    spec = o.behavior(
        "1" * 64, "2" * 64, [[o.frame(0), exc]], "bounds", "raises", kept, declared=[label]
    )
    assert o.ticket(spec, "3" * 64, o.frame(0), ordinary, exc, kept)
    with pytest.raises(ValueError):
        o.ticket(spec, "3" * 64, o.frame(0), ["exception", "builtins.KeyError"], exc, kept)
    expected = {"public": exc, "hidden": o.frame(3), "keep": o.frame(1)}
    negative = {"starter": "public", "nop": "public", "public_only": "hidden", "wrong": "hidden"}
    rows = []
    for name in ("reference", "alternate", *negative):
        for i in range(2):
            observed = expected.copy()
            if name in negative:
                observed[negative[name]] = ordinary
            rows.append((name, i, name + str(i), observed))
    assert (
        v.check_controls(expected, expected, negative, rows, ["keep"], declared=[label])
        == "consistent"
    )
    with pytest.raises(ValueError):
        v.check_controls(expected, expected, negative, rows, ["keep"])
