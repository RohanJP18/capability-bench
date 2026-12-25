from dataclasses import replace

import pytest

from experiments.full_application_rl.v13.history import Change

A = b"def scale(n):\n    return n\n"
B = b"def scale(n):\n    return n * 2\n"
C = b"def present(n):\n    return n\n"
D = b"from util import scale\n\ndef present(n):\n    return scale(n)\n"
TEST = b"from display import present\ndef test_scale():\n    assert present(2)==4\n"
FIRST = Change("a" * 40, "b" * 40, {"util.py": A}, {"util.py": B}, {}, {})
LAST = Change("b" * 40, "c" * 40, {"display.py": C}, {"display.py": D}, {}, {"test_api.py": TEST})


def test_reverse_and_reapply():
    from experiments.full_application_rl.v13 import features

    result = features.isolate((FIRST, LAST))
    assert result.starter == {"util.py": A, "display.py": C}
    assert result.restored == {"util.py": B, "display.py": D}
    assert result.order == ("util.scale", "display.present")
    assert result.tests == ("test_api.test_scale",)
    assert result.parent == FIRST.parent and result.child == LAST.child
    assert "test_api.py" not in result.starter
    with pytest.raises(ValueError):
        features.apply((FIRST, LAST), {**result.starter, "util.py": A + b"\n"})


@pytest.mark.parametrize(
    "last",
    [
        replace(LAST, parent="d" * 40),
        replace(LAST, after={"display.py": D + b"\ndef unrelated(): return 3\n"}),
        replace(LAST, after={"display.py": D + b"\nDEBUG=True\n"}),
        replace(LAST, after={"display.py": D.replace(b"scale(n)", b"unknown(n)")}),
        replace(LAST, tests_before=LAST.tests_after),
        replace(LAST, tests_after={"test_api.py": TEST.replace(b"present(2)", b"external(2)")}),
    ],
)
def test_reject_unlinked_or_mixed(last):
    from experiments.full_application_rl.v13 import features

    with pytest.raises(ValueError):
        features.isolate((FIRST, last))


def test_unrelated_test_and_change_cannot_ride_along():
    from experiments.full_application_rl.v13 import features

    second = replace(
        LAST,
        after={"display.py": D + b"\ndef extra(): return 42\n"},
        tests_after={
            "test_api.py": TEST + b"from display import extra\ndef test_extra(): assert extra()\n"
        },
    )
    with pytest.raises(ValueError):
        features.isolate((FIRST, second))


def test_keyword_experiment_checks_preservation_and_restoration():
    from experiments.full_application_rl.v13 import features as f

    parent = ["{'_': (1,)}", "{'m': ((1, 'c'), 2)}"]
    child = ["{'_': {None: (1,), 2: (2,), 3: ((2, 'c'), 3)}}", parent[1]]
    assert f._keyword_results([parent, child, parent, child])
    for bad in [parent, ["exception", parent[1]], [child[0], "broken"]]:
        with pytest.raises(ValueError):
            f._keyword_results([parent, child, parent, bad])
    with pytest.raises(ValueError):
        f._keyword_results([parent, parent, parent, parent])
    with pytest.raises(ValueError):
        f._keyword_source({"babel/messages/frontend.py": b"def parse_keywords(): pass"}, 0)


def regression(prefix, body="assert convert(-2)==2"):
    return Change(
        "a" * 40,
        "b" * 40,
        {"foo.py": b"def convert(x): return x"},
        {"foo.py": b"def convert(x): return -x"},
        {"test_api.py": prefix.encode()},
        {"test_api.py": (prefix + "def test_convert():\n    " + body + "\n").encode()},
    )


@pytest.mark.parametrize(
    "shadow",
    [
        "convert = abs",
        "convert, _ = abs, 0",
        "convert: object = abs",
        "if True:\n    convert = abs",
        "del convert",
        "import math as convert",
        "class convert: pass",
        "from test_stub import *",
        "try:\n    value = 1\nexcept Exception as convert:\n    pass",
        "match 1:\n    case convert: pass",
        "def rebind():\n    global convert\n    convert = abs\nrebind()",
        "class Rebind:\n    global convert\n    convert = abs",
    ],
)
def test_unchanged_test_module_rebinding_is_not_regression_evidence(shadow):
    from experiments.full_application_rl.v13 import features

    change = regression("from foo import convert\n" + shadow + "\n")
    with pytest.raises(ValueError):
        features.isolate((change,))


def test_unshadowed_regression_stays_a_static_lead():
    from experiments.full_application_rl.v13 import features

    for prefix in (
        "from foo import convert\n",
        "from foo import convert\nunrelated=abs\n",
        "from foo import convert\ndef other():\n    convert=abs\n    return convert\n",
    ):
        lead = features.isolate((regression(prefix),))
        assert lead.order == ("foo.convert",) and lead.tests == ("test_api.test_convert",)


@pytest.mark.parametrize(
    "source",
    [
        "def convert(x): return UNBOUND_CONSTANT + x",
        "def convert(x=UNBOUND): return x",
        "def convert(x: UNBOUND): return x",
        "def convert(x):\n    out = x+missing\n    return out",
        "def convert(x):\n    out = x+y\n    y=3\n    return out",
        "def convert(x):\n    if False: y=3\n    return y+x",
        "def convert(x):\n    y=3\n    del y\n    return y+x",
        "def convert(x):\n    y+=x\n    return y",
        "def convert(x):\n    unused=unknown(x)\n    return -x",
    ],
)
def test_feature_rejects_unresolved_name_loads(source):
    from experiments.full_application_rl.v13 import features

    change = regression("from foo import convert\n")
    with pytest.raises(ValueError):
        features.isolate((replace(change, after={"foo.py": source.encode()}),))


def test_unresolved_unchanged_prerequisite_is_not_closed():
    from experiments.full_application_rl.v13 import features

    change = regression("from foo import convert\n")
    helper = b"def helper(x): return x+UNBOUND\n"
    change = replace(
        change,
        before={"foo.py": helper + b"def convert(x):return x"},
        after={"foo.py": helper + b"def convert(x):return helper(x)"},
    )
    with pytest.raises(ValueError):
        features.isolate((change,))


@pytest.mark.parametrize(
    "body",
    [
        "if False:\n        assert convert(-2)==2",
        "if 0: assert convert(-2)==2",
        "return\n    assert convert(-2)==2",
        "raise RuntimeError\n    assert convert(-2)==2",
        "assert True or convert(-2)==2",
        "assert False and convert(-2)==2",
        "assert True if True else convert(-2)==2",
        "assert True, convert(-2)",
        "assert 3 < 1 < convert(-2)",
        "for x in []: assert convert(x)==2",
        "assert [convert(x) for x in []] == []",
        "assert convert(-2)==UNBOUND",
        "unused=convert(-2)\n    assert True",
        "value=convert(-2)\n    value=2\n    assert value==2",
        "unused=unknown()\n    assert convert(-2)==2",
    ],
)
def test_unreachable_or_unused_test_dependency_is_not_a_link(body):
    from experiments.full_application_rl.v13 import features

    with pytest.raises(ValueError):
        features.isolate((regression("from foo import convert\n", body),))


def test_reaching_local_assignment_is_a_structural_link():
    from experiments.full_application_rl.v13 import features

    change = regression("from foo import convert\n", "out=convert(-2)\n    assert out==2")
    change = replace(change, after={"foo.py": b"def convert(x):\n    out=-x\n    return out"})
    assert features.isolate((change,)).order == ("foo.convert",)


def test_unique_unchanged_literal_dependency_and_reachable_assert():
    from experiments.full_application_rl.v13 import features

    change = regression("from foo import convert\n", "if True:\n        assert convert(-2)==2")
    prefix = b"FACTOR = -1\n"
    change = replace(
        change,
        before={"foo.py": prefix + b"def convert(x):return x"},
        after={"foo.py": prefix + b"def convert(x):return FACTOR*x"},
    )
    assert features.isolate((change,)).order == ("foo.convert",)


@pytest.mark.parametrize(
    "prefix",
    [
        b"FACTOR=1\nFACTOR=-1\n",
        b"FACTOR=UNBOUND\n",
        b"from external import FACTOR\n",
        b"FACTOR=-1\nif False: FACTOR=None\n",
    ],
)
def test_unverified_constant_is_not_a_closed_dependency(prefix):
    from experiments.full_application_rl.v13 import features

    change = regression("from foo import convert\n")
    change = replace(
        change,
        before={"foo.py": prefix + b"def convert(x):return x"},
        after={"foo.py": prefix + b"def convert(x):return FACTOR*x"},
    )
    with pytest.raises(ValueError):
        features.isolate((change,))


def test_shadowed_production_and_local_call():
    from experiments.full_application_rl.v13 import features

    original = regression("from foo import convert\n")
    invalid = replace(
        original,
        before={"foo.py": original.before["foo.py"] + b"\nconvert=abs\n"},
        after={"foo.py": original.after["foo.py"] + b"\nconvert=abs\n"},
    )
    with pytest.raises(ValueError):
        features.isolate((invalid,))
    local = regression(
        "from foo import convert\n", "match source:\n        case convert: assert convert(-2)==2"
    )
    with pytest.raises(ValueError):
        features.isolate((local,))
