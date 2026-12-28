import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject
from experiments.full_application_rl.v13.local_generation_v3 import h10_validation as v


def test_obligations_do_not_inflate_with_input_values():
    obs = {
        str(i): dict(operations=ops, clause="g" + str(i), obligation=str(i), line=2, source="x")
        for i, ops in enumerate([["a"], ["b"], ["a", "b"]] * 2)
    }
    item = v.ticket(
        dict(
            observations=obs,
            prompt="Request\n\n" + "\n".join("- g" + str(i) for i in range(6)),
            id="x",
        )
    )
    assert item["prompt"] == "Request\n\n- g0\n- g1\n- g2"
    assert len({x["obligation"] for x in item["observations"].values()}) == 3
    assert len({x["observation"] for x in item["observations"].values()}) == 6


def test_missing_api_at_check_only_on_starter():
    obs = {"n": dict(source="import pkg\nassert pkg.foo('z') == 3", operations=["foo"], line=20)}
    row = dict(failures={"n": dict(type="AttributeError", line=20)}, missing_api={"n": "pkg.foo"})
    v.lines(obs, row, starter=True)
    with pytest.raises(Reject):
        v.lines(obs, row)
    for bad in ["other.foo", "pkg.bar"]:
        with pytest.raises(Reject):
            v.lines(obs, dict(row, missing_api={"n": bad}), starter=True)
    with pytest.raises(Reject):
        v.lines(
            obs, dict(row, failures={"n": dict(type="AssertionError", line=12)}, missing_api={})
        )


def test_regressions_cannot_be_dropped_or_reclassified():
    parent = dict(passed=["a"], skip_reasons={"s": "unavailable"})
    reference = dict(passed=["a", "n"], skip_reasons={"s": "unavailable"})
    v.preserve(parent, reference, {"n"})
    with pytest.raises(Reject):
        v.preserve(parent, dict(reference, passed=["n"]), {"n"})
    with pytest.raises(Reject):
        v.preserve(parent, dict(reference, skip_reasons={}), {"n"})
