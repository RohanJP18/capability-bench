"""Assertion diagnostics. All guest test modules remain inert on the host."""

import os

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    h7_series,
    h7_trials,
)
from experiments.full_application_rl.v13.local_generation_v3 import h7_extension as ext
from tools import lg3_h7_extension as cli


def test_one_pinned_lead_outside_reset_case():
    assert ext.IDS == (141, 90, 39)
    assert not set(ext.IDS).intersection(h7_series._MOCK)
    assert len(ext.REQUESTS) == len(ext.CHECKS) == 3
    assert len(set(ext.REQUESTS)) == 3
    with pytest.raises(Reject):
        ext.nominate(b"[]")


def test_native_suite_preserves_earlier_test_bodies_and_parameters():
    text = b"""import pytest
class TestOriginal:
    @pytest.mark.parametrize("x", [1, 2])
    def test_original(self,x):
        assert x
"""
    names = ["TestOriginal::test_original"]
    retained = ext.retain({}, text, names)
    assert ext.retain(retained, text + b"\n# later unrelated edit\n", names) == retained
    for updated in [text.replace(b"1, 2", b"1"), text.replace(b"assert x", b"assert True"), b""]:
        with pytest.raises(Reject):
            ext.retain(retained, updated, names)
    with pytest.raises(Reject):
        ext.retain(retained, text, [])


def test_arguments_select_only_cumulative_historical_nodes():
    previous = set()
    for stage in range(1, 4):
        nodes = {arg for arg in ext.argv(stage) if arg.startswith(ext.SUITE + "::")}
        assert previous < nodes
        assert not any("TestResetAll" in n for n in nodes)
        assert not any(n.startswith("test_series") for n in ext.argv(stage))
        previous = nodes


def test_missing_proof_cannot_expose_a_case(tmp_path):
    with pytest.raises(Hold):
        cli.cases(tmp_path / "missing.sqlite")


@pytest.mark.skipif(os.getenv("H7_EXTENSION_REPLAY") != "1", reason="requires local control ledger")
def test_control_replay(monkeypatch):
    (case,) = cli.cases()
    assert isinstance(case, h7_trials.Case)
    assert case.origin == ext.ORIGIN and case.native_binding.domain == "h7-feature-run"
    assert case.stages == list(ext.REQUESTS)
    for arm in ("B", "C"):
        assert h7_trials.manifest(case, arm, 1, "smoke")["task"] == case.task_id
    plan, proofs = cli.build(True)
    for proof in proofs:
        for n, roles in enumerate(proof, 1):
            for role, run in roles.items():
                files = plan["stages"][n - 1]["controls"][role]
                monkeypatch.setattr(cli.h7_feature, "execute", lambda *args, r=run: r)
                grade = case.grade(n, files, "C")
                case.native_binding.verify(n, files, grade)
                assert all(grade["checks"].values()) == (role in ("reference", "alternative"))
                if n == 3:
                    assert case.grade(n, files, "B") == grade
                changed = dict(files)
                changed[ext.MODULE] += b"\n"
                with pytest.raises(Reject):
                    case.native_binding.verify(n, changed, grade)


def test_can_only_credit_a_failure_in_the_changed_native_behavior():
    step1 = ext.SUITE + "::TestAssertWrappers::test_no_chained_tracebacks[stub]"
    old = ext.SUITE + "::TestAssertWrappers::test_called_with"
    step2 = ext.SUITE + "::TestIntrospection::test_autospec_binds_arguments"
    ext.direct(1, [step1])
    ext.direct(2, [step2])
    for failures in [[step1], [old], [step1, step2], ["test_series_2.py::test_feature"]]:
        with pytest.raises(Hold):
            ext.direct(2, failures)
