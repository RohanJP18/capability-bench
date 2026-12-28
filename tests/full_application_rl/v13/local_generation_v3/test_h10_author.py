import pytest

from experiments.full_application_rl.v13.local_generation_v3 import h10_checks
from tools import lg3_h10_author as author


def example(base="dict", op="or", symbols="| and |="):
    return dict(
        modules=["lib"],
        apis=["Item", "__" + op + "__", "__i" + op + "__"],
        sources=[dict(kind="issue", id="src", text=f"Support {base} {symbols} semantics.")],
    ), dict(
        reference={
            "lib/__init__.py": f"class Item({base}):\n def __{op}__(self, other): pass\n"
            f" def __i{op}__(self, other): pass\n".encode()
        }
    )


@pytest.mark.parametrize(
    "base,op,symbols", [("dict", "or", "| and |="), ("list", "add", "+ and +=")]
)
def test_derive_expected_results_from_documented_standard_protocol(base, op, symbols):
    intent, pack = example(base, op, symbols)
    intent["id"] = "test"
    plans = author.proposals(intent, pack)
    assert plans == author.proposals(intent, pack) and len(plans) == 1
    checked = h10_checks.compile_checks(intent, plans[0])
    assert len(checked["observations"]) == 6
    assert all("Item" in o["operations"] for o in checked["observations"].values())
    assert "slot_" not in checked["prompt"]


def test_no_inference_from_code_alone():
    for args in [
        ("dict", "or", "operators"),
        ("dict", "add", "+ and +="),
        ("Mapping", "or", "| and |="),
    ]:
        assert not author.proposals(*example(*args))
