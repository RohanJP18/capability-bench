import pytest

from experiments.capability_training import diagnostics as d


def test_budget_and_projection():
    data = dict(
        id="test",
        model=d.SOL,
        usage={"input_tokens": 11000, "output_tokens": 16000},
        status="completed",
        output=[
            dict(type="reasoning", summary=["private"]),
            dict(type="message", content=[dict(type="output_text", text="[]")]),
        ],
    )
    r = d.parse(data)
    assert r["completed"] and r["output"] == "[]" and "private" not in str(r)
    assert r["cost_upper_usd"] <= 0.5
    for bad in [dict(model="other"), dict(usage=dict(input_tokens=900000, output_tokens=16000))]:
        with pytest.raises(ValueError):
            d.parse({**data, **bad})
    with pytest.raises(ValueError):
        d.body("x" * 60000)
