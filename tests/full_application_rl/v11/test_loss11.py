import pytest

from experiments.full_application_rl.v11 import loss as m


def test_length():
    rows = [
        dict(n=2, s=1.0, cluster="a"),
        dict(n=4, s=8.0, cluster="a"),
        dict(n=2, s=0.0, cluster="b"),
    ]
    o = m.summary(rows)
    assert o["token_nll"] == 9 / 8 and o["ticket_nll"] == pytest.approx(2.5 / 3)
    assert o["cluster_nll"] == 0.625
    with pytest.raises(ValueError):
        m.summary([dict(n=1, s=float("nan"), cluster="a")])
