import pytest

from capability_bench.analysis.metrics import summarize


def test_summary():
    rows = [("completed", 1, "ok"), ("completed", 0, "ok"), ("failed_infra", None, "error")]
    s = summarize(iter(rows))
    assert (s.attempted, s.scored, s.successful, s.excluded, s.fraction) == (3, 2, 1, 1, 0.5)
    assert s.reasons == (("error", 1),)
    assert summarize([]).fraction is None
    assert summarize(rows[2:]).fraction is None
    with pytest.raises(ValueError):
        summarize([("completed", None, "bad")])
