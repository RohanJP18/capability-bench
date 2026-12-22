import math

import pytest

from experiments.full_application_rl.v11.draw import Draw, streams, summarize

torch = pytest.importorskip("torch")


def test_draw_legal():
    raw = torch.tensor([[60.0, 2.0, 1.0, 50.0]])
    draw = Draw([101], allowed=[1, 2])
    scores = draw(None, raw)
    a = int(scores.argmax())
    assert a in (1, 2) and int(raw.argmax()) == 0
    got = draw.stats()[0][0]
    assert int(got[0]) == a
    assert got[1] == pytest.approx((raw[0, [1, 2]] / 0.8).log_softmax(0)[a - 1].item(), abs=1e-6)
    assert 0 < got[2] < math.log(2)


def test_streams():
    def play(indices):
        draw = Draw(indices)
        for _ in range(20):
            draw(None, torch.tensor([[0.0, 1.0, 1.0]] * len(indices)))
        return draw.stats()

    keys = streams(2, 1, 4)
    assert len(set(keys + streams(2, 2, 4))) == 8
    trace = play(keys)
    assert trace == list(reversed(play(keys[::-1])))
    assert trace[1] == play([keys[1]])[0] and trace[1] != trace[0]


def test_summarize():
    stats = [(1, -0.3, 0.9), (2, -0.25, 0.4), (0, -0.2, 0.4)]
    x = summarize([1, 2, 0], stats, 2, False)
    assert x["tokens"] == [1, 2] and x["complete"] and len(x["lp"]) == 2
    assert not summarize([1], stats[:1], 2, False)["complete"]
    assert summarize([1], stats[:1], 2, True)["complete"]
    with pytest.raises(ValueError):
        summarize([1, 0], stats[:2], 2, False)


def test_keys():
    with pytest.raises(ValueError):
        Draw([1, 1])
    with pytest.raises(ValueError):
        Draw([1], allowed=[0, 0])
    with pytest.raises(ValueError):
        Draw([1])(None, torch.tensor([[float("nan"), 2.0]]))
