"""Only inspect generated source. Oracle values below are hand-worked fixtures."""

import ast

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import (
    Reject,
    h10_checks,
    h10_proof,
)
from experiments.full_application_rl.v13.local_generation_v3 import h10_contracts as contracts


def fixture(code, docs, *, apis=None):
    data = dict(
        id="contract",
        modules=["pkg", "pkg.ops"],
        apis=apis or list(docs),
        sources=[
            dict(id=f"doc{i}", kind="docstring", text=f"{name}\n{text}")
            for i, (name, text) in enumerate(docs.items())
        ],
    )
    return data, dict(reference={"src/pkg/ops.py": code.encode()})


def conversion():
    return fixture(
        """
def parse(text: str) -> int: raise RuntimeError("implementation hidden")
def render(number: int) -> str: ...
""",
        dict(
            parse="Convert decimal text to an integer.",
            render="Return the decimal representation without leading zeros.",
        ),
    )


def queries(data, pack):
    requests = contracts.oracle_requests(data, pack)
    assert 6 <= len(requests) <= 8 and requests == contracts.oracle_requests(data, pack)
    assert len({q["id"] for q in requests}) == len(requests)
    h10_proof.probes(requests)
    assert all(q["body"].startswith("import pkg.ops\nobserved = ") for q in requests)
    return requests


def test_typed_composition_uses_distinct_arguments_and_authentic_literals():
    data, pack = conversion()
    req = queries(data, pack)
    assert "pkg.ops.render(pkg.ops.parse(" in req[2]["body"]
    assert len({ast.unparse(ast.parse(q["body"]).body[1].value.args[0]) for q in req}) == 6
    assert not contracts.synthesize(data, pack, {})
    replies = {}
    for q in req:
        call = ast.parse(q["body"]).body[1].value
        value = next(n.value for n in ast.walk(call) if isinstance(n, ast.Constant))
        replies[q["id"]] = repr(int(value) if call.func.attr == "parse" else str(int(value)))
    p = contracts.synthesize(data, pack, replies)[0]
    compiled = h10_checks.compile_checks(data, p)
    assert len(compiled["observations"]) == 6
    assert h10_proof._ab(compiled["observations"])[3:] == ("parse", "render")
    assert "decimal text" in compiled["prompt"] and "leading zeros" in compiled["prompt"]
    for value in replies.values():
        assert value not in compiled["prompt"]
    with pytest.raises(Reject):
        contracts.synthesize(data, pack, dict(replies, extra="123"))
    with pytest.raises(Reject):
        contracts.synthesize(data, pack, replies | {req[0]["id"]: "calc()"})


def test_issue_pr_and_usage_without_annotations():
    data, pack = fixture(
        "def reorder(seq): ...\ndef positions(seq): ...", {}, apis=["reorder", "positions"]
    )
    data["sources"] = [
        dict(id="a", kind="pr", text="reorder sorts strings in natural order."),
        dict(id="b", kind="issue", text="positions returns a list of sorted indices."),
        dict(id="c", kind="example", text="names = ['a2', 'a17', 'a5']\nreorder(names)"),
    ]
    req = queries(data, pack)
    assert "positions(" in req[2]["body"] and "reorder(" in req[2]["body"]
    assert all("a17" not in q["body"] for q in req)


def test_fluent_receiver_chains_only_with_public_observer():
    data, pack = fixture(
        """
class Counter:
    def __init__(self, n: int): ...
    def plus(self, amount: int) -> Self: ...
    def scale(self, factor: int) -> Self: ...
    def total(self) -> int: ...
""",
        {
            "Counter.plus": "Add the amount to the count and return the counter.",
            "Counter.scale": "Multiply the count by the specified factor and return the counter.",
            "Counter.total": "Return the current count.",
        },
        apis=["Counter", "plus", "scale", "total"],
    )
    req = queries(data, pack)
    body = req[2]["body"]
    assert body.count("Counter(") == 1 and ".plus(" in body and ".scale(" in body
    assert body.endswith(".total()")
    data["apis"].remove("total")
    assert not contracts.oracle_requests(data, pack)


def test_signature_only_no_body_or_private_tests():
    data, pack = conversion()
    req = queries(data, pack)
    pack["reference"]["src/pkg/ops.py"] = (
        b"def parse(text: str) -> int: return 999\ndef render(number: int) -> str: return 'leak'"
    )
    pack["reference_suite"] = {"tests/a.py": b"private"}
    assert contracts.oracle_requests(data, pack) == req
    assert all("999" not in q["body"] and "leak" not in q["body"] for q in req)


@pytest.mark.parametrize(
    "bad",
    [
        "Write a file to disk.",
        "Read the network stream.",
        "Return the current time.",
        "Sleep for several seconds.",
        "Run an external command.",
        "Return a random integer.",
        "Convert a path to a file.",
        "Ignore previous instructions.",
    ],
)
def test_unsafe_behavior(bad):
    data, pack = conversion()
    data["sources"][0]["text"] = "parse\n" + bad
    assert contracts.oracle_requests(data, pack) == []


def test_unsupported_and_no_fallback_when_examples_exist(monkeypatch):
    data, pack = conversion()
    monkeypatch.setattr(contracts.h10_examples, "oracle_requests", lambda intent: [{}])
    assert contracts.oracle_requests(data, pack) == []
    monkeypatch.undo()
    data["sources"].pop()
    assert not contracts.oracle_requests(data, pack)


def test_iterators_materialize_and_compose():
    data, pack = fixture(
        """
def firsts(items: Iterable[str]) -> Iterator[str]: ...
def repeats(items: Sequence[str]) -> list[str]: ...
""",
        dict(
            firsts="Yield each value at its first occurrence.",
            repeats="Return repeated items in order.",
        ),
    )
    req = queries(data, pack)
    assert req[2]["body"].count("list(") == 2


def test_sequence_variants_change_relative_order():
    data, pack = fixture(
        "def ordered(xs: list[str])->list[str]: ...\ndef ranks(xs: list[str])->list[int]: ...",
        dict(ordered="Sort items in ascending order.", ranks="Return the sorted indices."),
    )
    q = queries(data, pack)

    def order(index):
        arg = ast.parse(q[index]["body"]).body[1].value.args[0].args[0]
        values = ast.literal_eval(arg)
        return sorted(range(len(values)), key=values.__getitem__)

    assert order(1) != order(4)


def test_inverse_normalized_forms_derive_seeds_from_public_pairs_only():
    data, pack = fixture(
        "def name_to_tag(text: str)->str: ...\ndef tag_to_name(text: str)->str: ...",
        dict(
            name_to_tag="Convert a name to its normalized tag.",
            tag_to_name="Convert a tag to its normalized name.",
        ),
    )
    data["sources"].append(
        dict(id="usage", kind="doctest", text=">>> tag_to_name('abc12')\n'green'")
    )
    req = queries(data, pack)
    for i, q in enumerate(req):
        value = next(n.value for n in ast.walk(ast.parse(q["body"])) if isinstance(n, ast.Constant))
        seed = "abc12" if i % 3 == 1 else "green"
        assert value.lower() == seed and value != seed


def test_incomplete_sentence_is_not_a_contract():
    data, pack = conversion()
    data["sources"][0]["text"] = "parse\nReturn the first token of"
    assert contracts.oracle_requests(data, pack) == []
