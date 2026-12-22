import ast

import pytest

from experiments.full_application_rl import core
from experiments.full_application_rl.v11 import tasks


@pytest.mark.parametrize("index", range(24))
def test_single_fault_repairable_by_edit_without_leakage(index):
    t = tasks.build(index)
    v = tasks.public(t)
    assert t["split"] == "development" and isinstance(v, core.Public)
    assert t["id"] not in str(v) and "fault" not in v.ticket.lower()
    assert v.inputs == t["cases"][:1] and v.outputs == t["expected"][:1]
    assert v == tasks.public(tasks.build(index, 92027))
    assert t == tasks.build(index)
    (edit,) = t["edits"]
    name, good, bad, alternate = edit
    assert good != alternate and good not in v.files[name].splitlines()
    choices = tasks.choices(t)
    assert choices[:2] == [good, bad] and len(set(choices)) == len(choices) == 4
    line = v.files[name].splitlines().index(bad) + 1
    for code in choices + [alternate]:
        ep = core.reset(v, 11)
        if code != bad:
            assert ep.step(f"edit {name} {line} {code.strip()}")["status"] == "edited"
        assert ep.files[name].splitlines()[line - 1] == code
        ast.parse(ep.files[name])
        assert (ep.files == t["files"]) == (code == good)
    v.inputs[0].clear()
    assert t["cases"][0]


@pytest.mark.parametrize("idx", [True, -1, 36, 1.5])
def test_no_wraparound_or_accidental_split_access(idx):
    with pytest.raises(ValueError):
        tasks.build(idx)


@pytest.mark.parametrize("index", range(24, 36))
def test_reserve_excludes_single_fault_variants_and_uses_distinct_modules(index):
    t = tasks.build(index)
    assert t["split"] == ("structure" if index < 30 else "family")
    assert 2 <= len(t["edits"]) <= 3
    assert len({e[0] for e in t["edits"]}) >= 2
    if index >= 30:
        assert t["family"] not in {tasks.build(i)["family"] for i in range(24)}
    view = tasks.public(t)
    assert view == tasks.public(tasks.build(index, 92027))
    e = core.reset(view, 19)
    for name, good, bad, _ in t["edits"]:
        line = e.files[name].splitlines().index(bad) + 1
        assert e.step(f"edit {name} {line} {good.strip()}")["status"] == "edited"
    assert e.files == t["files"]
    with pytest.raises(ValueError):
        tasks.choices(t)
