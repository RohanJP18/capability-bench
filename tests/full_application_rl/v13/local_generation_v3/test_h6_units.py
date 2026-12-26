"""Function-level discovery must preserve source bytes and real test evidence."""

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject, h6_units
from tools import lg3_h_functions as functions


def test_masks_preserve_decorators_and_move_line_numbers_without_treating_them_as_edits():
    before = (
        b"class Store:\r\n    @old\r\n    def get(self): return 1\r\n"
        b"    async def read(self): return self.get()\r\n"
    )
    first = before.replace(b"@old", b"@new(42)").replace(b": return 1", b":\r\n        return 2")
    second = before.replace(b"self.get()", b"self.get() + 1")
    after = first.replace(b"self.get()", b"self.get() + 1")
    names, variants = h6_units.split(before, after)
    assert names == ["Store.get", "Store.read"]
    assert variants == [before, first, second, after]


def test_three_units_have_eight_distinct_combinations_and_do_not_execute_code():
    before = b"raise RuntimeError('do not import')\n" + b"".join(
        f"def {name}(): return 1\n".encode() for name in ("f", "g", "h")
    )
    after = before.replace(b"return 1", b"return 2")
    _, variants = h6_units.split(before, after)
    assert len(set(variants)) == 8
    assert [v.count(b"return 2") for v in variants] == [0, 1, 1, 2, 1, 2, 2, 3]


@pytest.mark.parametrize(
    "extra,reason",
    [
        (b"NEW = 3\n", "unrelated_edits"),
        (b"def c(): pass\n", "added_removed_or_renamed"),
        (b"def a(): pass\n", "added_removed_or_renamed"),
    ],
)
def test_no_partial_credit_for_unassigned_edits(extra, reason):
    before = b"def a(): return 1\ndef b(): return 1\n"
    with pytest.raises(Hold, match=reason):
        h6_units.split(before, before.replace(b"1", b"2") + extra)


def test_refuse_ambiguous_repeated_names():
    before = b"def f(): return 1\ndef f(): return 2\n"
    with pytest.raises(Hold, match="ambiguous_definition"):
        h6_units.split(before, before.replace(b"return", b"return -"))


def test_reject_disagreement_between_git_lookup_and_rebuilt_tree(monkeypatch):
    monkeypatch.setattr(
        functions.h5_discovery,
        "hydrate",
        lambda _: dict(
            source=dict(production_paths=["a"]),
            starter_files={"a": b"different"},
            reference_files={"a": b"final"},
        ),
    )
    with pytest.raises(Reject, match="changed endpoints"):
        functions.run_masks({}, ["f", "g"], [b"start", b"A", b"B", b"final"])


def test_nominations_require_multiple_changes_and_possible_dependency():
    row = dict(
        production_file_count=1,
        analysis=dict(function_count=2, possible_calls=[["g", "f"]]),
        changed_test_case_count=2,
    )
    assert functions.candidates(
        [
            row,
            dict(row, production_file_count=2),
            dict(row, analysis=dict(function_count=2, possible_calls=[])),
            dict(row, changed_test_case_count=1),
        ]
    ) == [row]


def test_missing_mirrors_recovery_does_not_replace_a_failed_attempt(monkeypatch):
    from contextlib import nullcontext

    from tools import lg3_h_recover as recovery

    monkeypatch.setattr(recovery, "project_history", lambda spec, fetch: nullcontext())

    def observe(row, occupied):
        return dict(split="exact", **({} if row["origin"] in occupied else dict(state="held")))

    monkeypatch.setattr(recovery.functions, "inspect", observe)
    assert recovery.recover({}, [dict(origin="project")] * 2) == [
        dict(split="exact", state="held"),
        dict(split="exact"),
    ]
