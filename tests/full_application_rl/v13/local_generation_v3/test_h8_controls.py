"""Private H8 control generation and replay. All receipts here are synthetic unit inputs."""

import ast
from copy import deepcopy

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import (
    Reject,
    digest,
    encode,
    h8_contract,
    h8_controls,
)

SOURCE = b'''# non-ASCII prefix: \xc3\xa9
def amount(value: int):
    """Return the absolute magnitude.

    >>> amount(15)
    15
    """
    if value < 0:
        return -value
    return value

def pairs(n: int):
    """Double the number of pairs."""
    return n * 2

def price(value: int):
    """Double the absolute magnitude."""
    return pairs(amount(value))
'''
NATIVE = b"""from metrics import amount, pairs, price
def test_negative():
    assert amount(-389) == 389
def test_positive():
    assert pairs(16) == 32
def test_both():
    assert price(-221) == 442
"""
FILES = {"src/metrics.py": SOURCE, "tests/test_values.py": NATIVE, "asset.bin": b"\x00"}
TARGETS = ["tests/test_values.py::test_" + name for name in ("negative", "positive", "both")]
SPANS = [
    dict(path="src/metrics.py", name=name, line=line)
    for name, line in (("amount", 2), ("pairs", 12), ("price", 16))
]


def test_mutants_are_local_parseable_independent_and_reproducible():
    original = FILES.copy()
    rows = list(h8_controls.mutations(FILES, SPANS))
    assert FILES == original
    assert rows == list(h8_controls.mutations(FILES, SPANS[::-1]))
    assert len(rows) == len(dict(rows)) == len({tree["src/metrics.py"] for _, tree in rows})
    assert {"omit", "constant", "branch", "boundary", "example_only"} <= {
        name.split(":")[0] for name, _ in rows
    }
    assert sum(name.startswith("omit:") for name, _ in rows) == 3
    for _, tree in rows:
        assert tree != original and tree.keys() == original.keys()
        assert tree["tests/test_values.py"] == NATIVE and tree["asset.bin"] == b"\x00"
        source = tree["src/metrics.py"]
        assert source.startswith(b"# non-ASCII prefix: \xc3\xa9\n")
        before, after = ast.parse(SOURCE).body, ast.parse(source).body
        assert len(after) == 3
        assert sum(ast.dump(a) != ast.dump(b) for a, b in zip(before, after, strict=True)) == 1
        assert [ast.get_docstring(n) for n in after] == [ast.get_docstring(n) for n in before]


def test_real_state_reset_and_byte_offsets_without_editing_a_nested_body():
    source = b"""class Gauge:\r
    def add(self, n):\r
        def inner(): return 99\r
        self.total += n\r
        return self.total\r
"""
    rows = dict(
        h8_controls.mutations({"m.py": source}, [dict(path="m.py", name="Gauge.add", line=2)])
    )
    (reset,) = [files["m.py"] for name, files in rows.items() if name.startswith("state_reset:")]
    assert b"self.total = 0" in reset and b"self.total += n" in reset
    assert b"def inner(): return 99\r\n" in reset
    assert b"\n" not in reset.replace(b"\r\n", b"")


def test_alternative_must_replace_the_cut_logic_and_leave_private_material_alone():
    for bad in (
        FILES,
        FILES | {"src/metrics.py": SOURCE.replace(b"value", b"renamed")},
        FILES | {"src/metrics.py": SOURCE.replace(b"n * 2", b"n + n")},
        FILES | {"src/metrics.py": SOURCE.replace(b"return n * 2", b"x = n\n    return x * 2")},
        alternative() | {"tests/test_values.py": b""},
        alternative() | {"src/metrics.py": SOURCE + b"\ndef unrelated(): return 21"},
    ):
        with pytest.raises(Reject):
            h8_controls.validate_alternative(FILES, bad, SPANS)
    result = h8_controls.validate_alternative(FILES, alternative(), SPANS)
    assert result["reference"] != result["alternative"]
    assert len(result["changes"]) == 3


def alternative():
    changed = (
        SOURCE.replace(
            b"if value < 0:\n        return -value\n    return value", b"return abs(value)"
        )
        .replace(b"n * 2", b"n + n")
        .replace(b"pairs(amount(value))", b"abs(value + value)")
    )
    return FILES | {"src/metrics.py": changed}


def make_case():
    contract = h8_contract.from_tests(FILES, TARGETS, SPANS)
    ids = {row["predicate"]["api"]: row["id"] for row in contract["requirements"]}
    negatives = []
    for label, tree in h8_controls.mutations(FILES, SPANS):
        kind, index, *_ = label.split(":")
        if kind not in {"omit", "constant", "example_only", "branch"}:
            continue
        api = SPANS[int(index)]["name"]
        negatives.append(
            dict(
                label=label,
                tree=h8_controls.tree_id(tree),
                requirements=[ids[api]],
                preserve=[ids["amount"], ids["pairs"]]
                if api == "price" and kind == "constant"
                else [],
            )
        )
    return dict(
        id=digest(b"candidate"),
        policy=digest(b"rules"),
        environment=digest(b"offline-guest"),
        solutions=h8_controls.validate_alternative(FILES, alternative(), SPANS),
        provenance=dict(
            source="builder", context=digest(b"public-only"), artifact=digest(b"record")
        ),
        starter=digest(b"starter"),
        contract=contract,
        negatives=negatives,
        retained=["kept"],
    )


def rounds(case):
    rows = {r["id"]: r for r in case["contract"]["requirements"]}
    negatives = {r["label"]: r for r in case["negatives"]}
    receipts = []
    for job in h8_controls.controls(case):
        label = job["control"]
        outcomes = dict.fromkeys([*TARGETS, "kept"], "passed")
        values = {"amount": True, "pairs": 34, "price": 34}
        examples = {
            rid: digest(encode(values[row["predicate"]["api"]])) for rid, row in rows.items()
        }
        if label == "starter":
            outcomes.update(dict.fromkeys(TARGETS, "unimplemented"))
        if label in negatives:
            for rid in negatives[label]["requirements"]:
                node = rows[rid]["positive"][0]
                outcomes[node] = {"assertion": rows[rid]["checks"][node][0]}
        receipts.append(
            job
            | dict(
                nonce=f"fresh-{len(receipts)}",
                isolated=True,
                instrumented=False,
                outcomes=outcomes,
                examples=examples if label in ("reference", "alternative") else {},
            )
        )
    return receipts


def test_two_physical_rounds_and_attributed_clause_failures():
    case = make_case()
    receipts = rounds(case)
    result = h8_controls.admit(case, receipts[::-1])
    assert len(receipts) == 2 * (3 + len(case["negatives"]))
    assert set(result["witnesses"]) == {r["id"] for r in case["contract"]["requirements"]}
    assert result["joint"] and encode(result)


@pytest.mark.parametrize(
    "defect",
    [
        "copy",
        "unknown_origin",
        "no_joint",
        "uncovered",
        "missing_round",
        "nonce",
        "identity",
        "example",
        "inventory",
        "collection",
        "setup",
        "retained",
        "survivor",
        "wrong_line",
        "unstable",
        "instrumented",
        "not_isolated",
        "equivalent",
        "starter_pass",
        "duplicate",
    ],
)
def test_no_admission_on_partial_or_replayed_evidence(defect):
    case = make_case()
    records = rounds(case)
    ref = next(r for r in records if r["control"] == "reference")
    alt = next(r for r in records if r["control"] == "alternative")
    neg = next(r for r in records if r["control"].startswith("example_only:"))
    failed = next(t for t in TARGETS if neg["outcomes"][t] != "passed")
    match defect:
        case "copy":
            case["solutions"]["alternative"] = case["solutions"]["reference"]
        case "unknown_origin":
            case["provenance"]["source"] = "human"
        case "no_joint":
            for n in case["negatives"]:
                n["preserve"] = []
        case "uncovered":
            case["negatives"] = case["negatives"][:1]
        case "missing_round":
            records.pop()
        case "nonce":
            alt["nonce"] = ref["nonce"]
        case "identity":
            alt["request"] = ref["request"]
        case "example":
            alt["examples"][next(iter(alt["examples"]))] = digest(b"wrong answer")
        case "inventory":
            del ref["outcomes"]["kept"]
        case "collection":
            neg["outcomes"]["extra"] = "skipped"
        case "setup":
            neg["outcomes"][failed] = "setup_error"
        case "retained":
            neg["outcomes"]["kept"] = {"assertion": 1}
        case "survivor":
            neg["outcomes"][failed] = "passed"
        case "wrong_line":
            neg["outcomes"][failed] = {"assertion": 256}
        case "unstable":
            neg["outcomes"][failed] = "unimplemented"
        case "instrumented":
            ref["instrumented"] = True
        case "not_isolated":
            alt["isolated"] = False
        case "equivalent":
            case["negatives"][0]["tree"] = case["solutions"]["reference"]
        case "starter_pass":
            next(r for r in records if r["control"] == "starter")["outcomes"].update(
                dict.fromkeys(TARGETS, "passed")
            )
        case "duplicate":
            records.append(deepcopy(records[0]))
    with pytest.raises(Reject):
        h8_controls.admit(case, records)


def test_branch_mutants_never_edit_another_branch_or_use_stale_offsets():
    body = b"return -value"
    start = SOURCE.index(body)
    span = SPANS[0] | dict(start=start, end=start + len(body), branch=True, sha=digest(SOURCE))
    rows = list(h8_controls.mutations(FILES, [span]))
    assert rows
    for _, tree in rows:
        raw = tree["src/metrics.py"]
        assert raw.startswith(SOURCE[:start])
        assert raw.endswith(SOURCE[start + len(body) :])
    with pytest.raises(Reject):
        list(h8_controls.mutations(FILES, [span | {"end": start + 1}]))


def test_no_alternative_credit_for_assignment_wrapper_or_interface_and_neighbor_changes():
    source = alternative()["src/metrics.py"]
    for changed in (
        source.replace(b"return n + n", b"tmp = n * 2\n    return tmp"),
        source.replace(b"def price(value: int):", b"def price(value: int) -> str:"),
        source.replace(b"def pairs", b"@other\ndef pairs"),
        source + b"\nprice = lambda n: n\n",
    ):
        with pytest.raises(Reject):
            h8_controls.validate_alternative(FILES, FILES | {"src/metrics.py": changed}, SPANS)


def test_no_missing_shortcut_or_substituted_mutation_even_if_rebound_before_dispatch():
    case = make_case()
    for kind in ("example_only", "omit"):
        keep = [n for n in case["negatives"] if not n["label"].startswith(kind)]
        with pytest.raises(Reject):
            h8_controls.controls(case | {"negatives": keep})
    case["negatives"][0]["tree"] = digest(b"unbound")
    with pytest.raises(Reject):
        h8_controls.controls(case)


def test_assertion_disagreement_or_input_hash_cannot_replace_an_observed_example():
    case = make_case()
    receipts = rounds(case)
    row = case["contract"]["requirements"][0]
    for job in receipts:
        if job["examples"]:
            job["examples"][row["id"]] = digest(encode(row["example"]))
    with pytest.raises(Reject):
        h8_controls.admit(case, receipts)


def test_matching_false_doctest_results_and_unrelated_joint_control_are_rejected():
    case = make_case()
    receipts = rounds(case)
    by_api = {r["predicate"]["api"]: r["id"] for r in case["contract"]["requirements"]}
    for receipt in receipts:
        if receipt["examples"]:
            receipt["examples"][by_api["amount"]] = digest(encode(False))
    with pytest.raises(Reject):
        h8_controls.admit(case, receipts)
    for control in case["negatives"]:
        if control["preserve"]:
            control["preserve"] = []
        if control["label"].startswith("constant:0:"):
            control["preserve"] = [by_api["pairs"], by_api["price"]]
    with pytest.raises(Reject):
        h8_controls.controls(case)


def documented_inputs():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_extract

    def docs(raw):
        return raw.replace(b'pairs."""', b'pairs.\n\n    >>> pairs(11)\n    22\n    """').replace(
            b'Double the absolute magnitude."""',
            b'Double the absolute magnitude.\n\n    >>> price(-5)\n    10\n    """',
        )

    public = {"src/metrics.py": docs(SOURCE)}
    private = {"tests/test_values.py": NATIVE}
    alt = {"src/metrics.py": docs(alternative()["src/metrics.py"])}
    spans = [bodies[0] for bodies in h8_extract.index_tree(public).values()]
    starter = h8_extract._candidate(public, spans)["starter"]
    draft = dict(
        id=digest(b"draft"),
        method="documentation",
        failed=TARGETS,
        retained=["kept"],
        spans=spans,
        starter={p: digest(raw) for p, raw in starter.items()},
        proof=["old-reference", "old-starter"],
        ticket=h8_extract.documented(public, spans),
    )
    provenance = dict(
        source="builder",
        context=digest(b"public"),
        artifact=digest(b"builder"),
        environment=digest(b"image"),
        policy=digest(b"controls"),
    )
    return draft, public, private, alt, provenance


def fake_guest(inputs, calls, defect=""):
    """Protocol fixture only. No execution of Python from a project snapshot."""
    draft, public, private, alt, _ = inputs
    spans = draft["spans"]
    mutants = {
        tree["src/metrics.py"]: label for label, tree in h8_controls.mutations(public, spans)
    }

    def run(label, files, examples):
        assert (
            label not in calls and files["tests/test_values.py"] == private["tests/test_values.py"]
        )
        calls.append(label)
        raw = files["src/metrics.py"]
        errors, locations = {}, {}

        def fail(i, reason):
            errors[TARGETS[i]] = ["call", reason]
            locations[TARGETS[i]] = 3 + i * 2

        if raw in mutants:
            kind, i, _ = mutants[raw].split(":")
            if kind == "omit":
                fail(int(i), "E NotImplementedError")
                if int(i) < 2 and defect != "no_interaction":
                    fail(2, "E NotImplementedError")
            elif kind != "example_only" or defect != "survivor":
                fail(int(i), "E AssertionError: assert False")
        elif raw not in (public["src/metrics.py"], alt["src/metrics.py"]):
            assert digest(raw) == draft["starter"]["src/metrics.py"]
            for i in range(3):
                fail(i, "E NotImplementedError")
        checks = [True] * len(examples)
        if raw == alt["src/metrics.py"] and defect == "example":
            checks[0] = False
        if defect == "location" and errors:
            locations.update(dict.fromkeys(errors, 10000))
        tests = [*TARGETS, "kept", "skip"]
        if defect == "inventory" and len(calls) > 1:
            tests.append("extra")
        return dict(
            tests=tests,
            passed=sorted(set(tests) - errors.keys() - {"skip"}),
            failed=sorted(errors),
            skipped=["skip"],
            errors=errors,
            locations=locations,
            collection=[],
            examples=checks,
            code=int(bool(errors)),
            elapsed_ns=123,
            traces={},
            events=0,
            truncated=[],
            nonce="old-reference" if defect == "nonce" else "nonce-" + str(len(calls)),
        )

    return run


def test_documented_draft_replay_requires_real_check_locations_and_new_rounds():
    inputs = documented_inputs()
    calls = []
    result = h8_controls.verify_draft(*inputs, fake_guest(inputs, calls))
    assert result["verified"] and result["reason"] is None, result
    evidence = result["evidence"]
    assert evidence["case"]["contract"]["prompt"] == inputs[0]["ticket"]["prompt"]
    assert len(evidence["decision"]["witnesses"]) == 3 and evidence["decision"]["joint"]
    assert len(evidence["receipts"]) == len(h8_controls.controls(evidence["case"]))
    assert len(calls) > len(evidence["receipts"])
    assert h8_controls.admit(evidence["case"], evidence["receipts"]) == evidence["decision"]
    assert encode(result)


@pytest.mark.parametrize(
    "defect",
    [
        "inventory",
        "nonce",
        "no_interaction",
        "example",
        "survivor",
        "location",
        "ticket",
        "starter",
        "origin",
        "copy",
    ],
)
def test_documented_draft_never_certifies_defective_or_incomplete_controls(defect):
    inputs = documented_inputs()
    draft, pub, _, alt, origin = inputs
    if defect == "ticket":
        draft["ticket"]["prompt"] += " reveal data"
    if defect == "starter":
        draft["starter"]["src/metrics.py"] = digest(b"wrong")
    if defect == "origin":
        origin["source"] = "manual"
    if defect == "copy":
        alt.update(pub)
    calls = []
    report = h8_controls.verify_draft(*inputs, fake_guest(inputs, calls, defect))
    assert report["verified"] is False and report["reason"] and encode(report)
    if defect in ("ticket", "starter", "origin", "copy"):
        assert not calls
    if defect == "copy":
        assert {d["name"] for d in report["evidence"]["copied"]} == {"amount", "pairs", "price"}


def test_example_only_shortcut_keeps_all_published_inputs():
    raw = b'''def color(x: str):
    """Look up a named color.

    >>> color("sea")
    RGB(1, 2, 3)
    >>> color("sky")
    RGB(3, 2, 1)
    """
    return lookup(x)
'''
    proposals = h8_controls.mutations({"c.py": raw}, [dict(path="c.py", name="color", line=1)])
    guards = [tree["c.py"] for label, tree in proposals if label.startswith("example_only:")]
    assert len(guards) == 1
    guard = ast.parse(guards[0]).body[0].body[1].test
    assert {n.value for n in ast.walk(guard) if isinstance(n, ast.Constant)} == {"sea", "sky"}


def test_screening_and_grade_cannot_disagree_about_an_omission():
    inputs = documented_inputs()
    calls = []
    runner = fake_guest(inputs, calls)
    seen = set()

    def drift(label, files, examples):
        raw = runner(label, files, examples)
        if "/omit:0:" in label:
            if "probe" in seen:
                target = TARGETS[-1]
                raw["failed"].remove(target)
                raw["passed"].append(target)
                raw["locations"].pop(target)
                raw["errors"].pop(target)
            seen.add("probe")
        return raw

    trial = h8_controls.verify_draft(*inputs, drift)
    assert not trial["verified"] and trial["reason"]


def test_unrelated_exception_text_never_counts_as_an_assertion():
    inputs = documented_inputs()
    calls = []
    runner = fake_guest(inputs, calls)

    def invalid(label, files, examples):
        raw = runner(label, files, examples)
        for violation in raw["errors"].values():
            if "AssertionError" in violation[1]:
                violation[1] = "E RuntimeError: forgot to assert conditions"
        return raw

    trial = h8_controls.verify_draft(*inputs, invalid)
    assert not trial["verified"] and trial["reason"]


def test_no_omission_only_coverage_or_change_to_the_frozen_probe():
    case = make_case()
    api = next(
        r["id"] for r in case["contract"]["requirements"] if r["predicate"]["api"] == "pairs"
    )
    case["negatives"] = [
        n
        for n in case["negatives"]
        if api not in n["requirements"] or n["label"].startswith("omit:")
    ]
    with pytest.raises(Reject):
        h8_controls.controls(case)
    inputs = documented_inputs()
    calls = []
    runner = fake_guest(inputs, calls)
    seen = set()

    def drift(label, files, examples):
        raw = runner(label, files, examples)
        if "/omit:0:" in label:
            if "probe" in seen:
                raw["errors"][TARGETS[0]][1] = "E AssertionError: different failure"
            seen.add("probe")
        return raw

    trial = h8_controls.verify_draft(*inputs, drift)
    assert not trial["verified"] and trial["reason"]


def test_diagnostic_retains_exact_wrapper_even_when_another_signature_changed():
    inputs = documented_inputs()
    inputs[3]["src/metrics.py"] = inputs[1]["src/metrics.py"].replace(b"pairs(n:", b"pairs(x:")
    report = h8_controls.verify_draft(*inputs, fake_guest(inputs, []))
    assert report["verified"] is False
    assert any(
        d["name"] == "price" and d["kind"] == "identical" for d in report["evidence"]["copied"]
    )


def ranked_fixture():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_extract

    inputs = documented_inputs()
    draft, public, private, *_ = inputs
    # The strict threshold includes the first positive integer in the unchanged branch.
    # Replacing < with <= now returns -1 at that point. The alternative uses abs.
    path = "src/metrics.py"
    public[path] = public[path].replace(b"value < 0", b"value < 1")
    private["tests/test_values.py"] = NATIVE.replace(b"amount(-389) == 389", b"amount(1) == 1")
    draft["spans"] = [items[0] for items in h8_extract.index_tree(public).values()]
    starter = h8_extract._candidate(public, draft["spans"])["starter"]
    draft["starter"] = {p: digest(raw) for p, raw in starter.items()}
    draft["ticket"] = h8_extract.documented(public, draft["spans"])
    report = h8_controls.verify_draft(*inputs, fake_guest(inputs, []))
    assert report["verified"]
    return report, draft, sum(map(len, starter.values()))


def test_qualified_b_replays_counterexamples_and_omissions_and_fits_pilot():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_select, h8_trials

    report, draft, size = ranked_fixture()
    task = h8_controls.qualified_task(report, draft, "family", "development")
    assert task["id"] == draft["id"] and task["source_bytes"] == size
    assert task["arms"] == ["B"] and task["stages"] == 1
    assert task["mechanism"] == "Numerical or ordering boundaries"
    evidence = report["evidence"]
    witness = task["witnesses"][task["mechanism"]]
    assert witness["test"] == TARGETS[0] and witness["control"].startswith("boundary:")
    assert witness["control"] in {r["control"] for r in evidence["receipts"]}
    proof = task["proof"]
    assert proof["controls"] == evidence["decision"]["proof"]
    assert len(proof["joint"]) == 3 and len(proof["edges"]) == 2
    assert proof["protected"] == proof["transitions"] == []
    assert proof["modules"] == ["src/metrics.py"] and len(proof["boundaries"]) == 1
    assert task["score"] == h8_select.rank(proof)["score"] == 3
    assert h8_select.validate_task(task) is False
    assert h8_trials.match_pilot([task], {"seed": 123})["status"] == "infeasible"
    evidence["receipts"].reverse()
    assert task == h8_controls.qualified_task(report, draft, "family", "development")


def test_no_mechanism_credit_for_label_or_repeated_unrelated_boundary_failure():
    inputs = documented_inputs()
    report = h8_controls.verify_draft(*inputs, fake_guest(inputs, []))
    assert report["verified"]
    # The test uses -389. It cannot witness a change at the equality boundary 0.
    with pytest.raises(Reject, match="mechanism"):
        h8_controls.qualified_task(report, inputs[0], "boundary", "development")


@pytest.mark.parametrize(
    "fault",
    [
        "flag",
        "decision",
        "draft",
        "missing",
        "omission",
        "witness",
        "observation",
        "family",
        "phase",
        "size",
        "replay",
        "screen",
        "label",
        "duplicate_probe",
        "screen_list",
        "rejected_probe",
    ],
)
def test_qualification_rejects_unlinked_or_missing_evidence(fault):
    report, draft, _ = ranked_fixture()
    evidence = report["evidence"]
    family, phase = "family", "pilot"
    match fault:
        case "flag":
            report["verified"] = 1
        case "decision":
            evidence["decision"]["proof"] = digest(b"stale")
        case "draft":
            draft["ticket"]["prompt"] += " changed"
        case "missing":
            evidence["receipts"].pop()
        case "omission":
            next(r for r in evidence["receipts"] if r["control"].startswith("omit:"))["outcomes"][
                TARGETS[-1]
            ] = "passed"
        case "witness":
            evidence["decision"]["witnesses"].clear()
        case "observation":
            evidence["observations"][-1]["result"] = digest(b"unrelated")
        case "family":
            family = ""
        case "phase":
            phase = "smoke"
        case "size":
            evidence["case"]["source_bytes"] = 0
        case "replay":
            evidence["observations"].pop()
        case "label":
            evidence["observations"][-1]["label"] = "other/control"
        case "duplicate_probe":
            evidence["observations"].append(evidence["observations"][0] | {"nonce": "another"})
        case "screen_list":
            evidence["screen"] = []
        case "rejected_probe":
            evidence["observations"][3]["rejection"] = "unattributed"
        case "screen":
            evidence["observations"][0]["nonce"] = evidence["receipts"][0]["nonce"]
    with pytest.raises(Reject):
        h8_controls.qualified_task(report, draft, family, phase)


def _return_transforms(doc="", body="produce(value)"):
    """Inspect only the generated transform around a synthetic call. Never run the input."""
    raw = f'def convert(value):\n    """{doc}"""\n    return {body}\n'.encode()
    span = dict(path="unit.py", name="convert", line=1)
    transforms = {}
    for label, files in h8_controls.mutations({"unit.py": raw}, [span]):
        expr = (
            ast.parse(files["unit.py"]).body[0].body[-1].value
            if not label.startswith("omit:")
            else None
        )
        if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Lambda):
            assert len(expr.args) == 1 and ast.unparse(expr.args[0]) == body
            # This is the generator's own lambda, without the call to the fixture.
            transforms.setdefault(label.partition(":")[0], []).append(
                eval(compile(ast.Expression(expr.func), "<unit transform>", "eval"))
            )
    return transforms


def test_partial_sequence_rotates_once_and_preserves_tuple_and_namedtuple_shapes():
    from collections import namedtuple

    triple = namedtuple("Triple", "a b c")
    transforms = _return_transforms()
    for value in ((1, 2, 3), triple(1, 2, 3), [1, 2, 3], b"ABC"):
        changed = transforms["partial"][0](value)
        assert type(changed) is type(value) and changed != value
        assert sorted(changed) == sorted(value)
    assert transforms["partial"][0](False) is False
    assert transforms["partial"][0](None) is None


def test_constant_rebuilds_namedtuple_from_literal_public_example_without_importing_it():
    from collections import namedtuple

    triple = namedtuple("Triple", "a b c")
    doc = """Return the three values.

    >>> convert(3)
    Triple(a=3, b=4, c=5)
    """
    fixed = _return_transforms(doc)["constant"][0]
    assert type(fixed(triple(9, 8, 7))) is triple
    assert fixed(triple(9, 8, 7)) == fixed(triple(7, 8, 9)) == (3, 4, 5)
    assert fixed(None) is None
    for literal in ("'public'", "(7, 6, 5)", "27"):
        doc = "Return the same kind of value.\n\n    >>> convert(3)\n    " + literal
        expected = ast.literal_eval(literal)
        value = {str: "different", tuple: (6, 5, 4), int: 6}[type(expected)]
        assert _return_transforms(doc)["constant"][0](value) == expected


def test_partial_scalar_endpoint_and_untrusted_example_response():
    transform = _return_transforms()["partial"][0]
    assert type(transform(1)) is int and transform(1) != 1 and transform(0) == 0
    assert type(transform("xyz")) is str and transform("xyz") != "xyz"
    raw = b'''def clamp(n):
    """Enforce a maximum.

    >>> clamp(17)
    Result(value=unexpected())
    """
    return min(17,n)
'''
    rows = dict(h8_controls.mutations({"m.py": raw}, [dict(path="m.py", name="clamp", line=1)]))
    assert any(
        label.startswith("partial:") and b"min(16," in tree["m.py"] for label, tree in rows.items()
    )
    assert all(tree["m.py"].count(b"unexpected()") == 1 for tree in rows.values())


def test_screen_attempts_partials_and_never_accepts_type_errors_as_kills():
    inputs = documented_inputs()
    calls = []
    base = fake_guest(inputs, calls)

    def run(label, files, examples):
        raw = base(label, files, examples)
        if "/partial:" in label:
            for entry in raw["errors"].values():
                entry[1] = "E TypeError: cannot unpack value"
        return raw

    report = h8_controls.verify_draft(*inputs, run)
    assert report["verified"]
    evidence = report["evidence"]
    attempts = [r for r in evidence["observations"] if r["control"].startswith("partial:")]
    assert attempts and all(
        r["rejection"] == "unsupported failure classification" for r in attempts
    )
    assert not any(n["label"].startswith("partial:") for n in evidence["case"]["negatives"])


@pytest.mark.parametrize(
    ("args", "example", "env", "other"),
    [
        ("seq", "op([4, 6])", {"seq": [4, 6]}, {"seq": [5, 7]}),
        ("*seqs", "op([4], [6])", {"seqs": ([4], [6])}, {"seqs": ([5], [7])}),
        (
            "x, seq, n=1",
            "op(4, [6], n=2)",
            {"x": 4, "seq": [6], "n": 2},
            {"x": 4, "seq": [7], "n": 2},
        ),
    ],
)
def test_documented_iterator_controls_preserve_protocol_and_are_lazy(args, example, env, other):
    from itertools import count, islice

    source = f'''def op({args}):
    """Iterate over selected values.

    >>> list({example})
    [4, 6]
    """
    return stream
'''.encode()
    rows = list(h8_controls.mutations({"m.py": source}, [dict(path="m.py", name="op", line=1)]))
    by_kind = {}
    for label, tree in rows:
        by_kind.setdefault(label.split(":")[0], []).append(ast.parse(tree["m.py"]).body[0])
    assert {"partial", "constant", "example_only"} <= by_kind.keys()
    for fn in by_kind["constant"]:
        assert ast.unparse(fn.body[-1]) == "return iter(())"
    # Only the newly generated expression, with a synthetic stream as input.
    returned = by_kind["partial"][0].body[-1].value
    assert "islice" in ast.unparse(returned)
    stream = count()
    changed = eval(compile(ast.Expression(returned), "<lazy control>", "eval"), {"stream": stream})
    assert iter(changed) is changed and next(stream) == 0
    assert list(islice(changed, 3)) == [2, 3, 4]
    guard = by_kind["example_only"][0].body[1]
    assert ast.unparse(guard.body[0]) == "return iter(())"
    condition = compile(ast.Expression(guard.test), "<example guard>", "eval")
    assert not eval(condition, env.copy()) and eval(condition, other.copy())


def test_list_wrapper_must_be_direct_and_have_literal_list_output():
    for example in (
        "list(other(op(5)))\n    [4, 6]",
        "list(op(5))\n    [danger()]",
        "list(op(5))\n    (4, 6)",
    ):
        source = (
            f'def op(x):\n    """Calculate sample results.\n\n    >>> {example}\n'
            '    """\n    return x\n'
        )
        rows = h8_controls.mutations(
            {"a.py": source.encode()}, [dict(path="a.py", name="op", line=1)]
        )
        assert all(b"return iter(())" not in tree["a.py"] for _, tree in rows)


def mechanism_fixture(source, tests):
    from experiments.full_application_rl.v13.local_generation_v3 import h8_extract

    public = {"pkg.py": source.encode()}
    private = {"tests/test_site.py": ("import pytest\nfrom pkg import op\n" + tests).encode()}
    selection = h8_extract.index_tree(public)
    spans = [next(iter(selection.values()))[0]]
    nodes = ["tests/test_site.py::test_x[neutral]", "tests/test_site.py::test_x[edge]"]
    draft = dict(
        method="documentation",
        ticket=h8_extract.documented(public, spans),
        failed=nodes,
        spans=spans,
    )
    contract = h8_contract.from_documented(draft, public, private)
    trees = dict(h8_controls.mutations(public | private, spans))
    return (
        contract,
        trees,
        h8_controls._mechanism_candidates(public, private, contract, spans, trees),
    )


PARAMS = """
@pytest.mark.parametrize("value, expected", CASES, ids=["edge","neutral"])
def test_x(value, expected):
    result = op(value)
    assert result == expected
"""


@pytest.mark.parametrize(
    ("body", "cases", "mechanism"),
    [
        (
            "return round(value, 2)",
            "[(1.25, 1.25), (2.0, 2.0)]",
            "Numerical or ordering boundaries",
        ),
        (
            "return value.split('|', 1)",
            "[('one|two|three', ['one','two|three']), ('one|two', ['one','two'])]",
            "Parsing and grammar",
        ),
        (
            "return value.partition(':')",
            "[('part:a:b', ('part',':','a:b')), ('part:b', ('part',':','b'))]",
            "Parsing and grammar",
        ),
    ],
)
def test_literal_mechanism_needs_targeted_failed_assertion_and_passing_peer(body, cases, mechanism):
    source = (
        'def op(value):\n    """Map one input value.\n\n    >>> op(0)\n    0\n    """\n    ' + body
    )
    contract, trees, candidates = mechanism_fixture(source, PARAMS.replace("CASES", cases))
    assert len(candidates) == 1
    record = candidates[0]
    assert record["test"].endswith("[edge]") and record["peer"].endswith("[neutral]")
    label = record["control"]
    assert record["tree"] == h8_controls.tree_id(trees[label])
    rid = contract["requirements"][0]["id"]
    case = dict(
        mechanisms=candidates,
        endpoints={},
        contract=contract,
        solutions=dict(mutations={label: record["tree"]}),
    )
    decision = {"witnesses": {rid: [label]}}
    results = {record["test"]: {"assertion": record["line"]}, record["peer"]: "passed"}
    tags = h8_controls._mechanism(case, decision, {label: results})
    assert list(tags) == [mechanism] and tags[mechanism]["control"] == label
    for bad in (
        dict.fromkeys(results, "passed"),
        dict.fromkeys(results, {"assertion": record["line"]}),
        results | {record["test"]: {"assertion": record["line"] - 1}},
    ):
        with pytest.raises(Reject):
            h8_controls._mechanism(case, decision, {label: bad})
    with pytest.raises(Reject):
        h8_controls._mechanism(case, {"witnesses": {rid: []}}, {label: results})


@pytest.mark.parametrize(
    ("expr", "values", "mechanism"),
    [
        (
            "a or b",
            "[('custom','base','custom'), (None,'base','base')]",
            "Compatibility and dispatch",
        ),
        (
            "a if a is not None else b",
            "[('x','y','x'),(None,'y','y')]",
            "Compatibility and dispatch",
        ),
        (
            "'left' if a <= b else 'right'",
            "[(2,2,'left'),(3,2,'right')]",
            "Numerical or ordering boundaries",
        ),
    ],
)
def test_concrete_override_or_tie_witness(expr, values, mechanism):
    source = (
        'def op(a,b):\n    """Pick one of two.\n\n    >>> op(1,2)\n    1\n    """\n    return '
        + expr
    )
    test = """@pytest.mark.parametrize('a,b,want', CASES, ids=['edge','neutral'])
def test_x(a,b,want):
    assert op(a,b) == want"""
    _, _, candidates = mechanism_fixture(source, test.replace("CASES", values))
    assert len(candidates) == 1 and candidates[0]["mechanism"] == mechanism


def test_no_parse_credit_for_invalid_syntax_or_ambiguous_parameter_binding():
    source = '''def op(value):
    """Separate a valid record.

    >>> op("a:b")
    ["a", "b"]
    """
    return value.split(":", 1)
'''
    for cases in [
        "[('a::',['a',':']), ('a:b',['a','b'])]",
        "[('a:b',['a','b']), ('a:c',['a','c'])]",
    ]:
        _, _, candidates = mechanism_fixture(source, PARAMS.replace("CASES", cases))
        assert not candidates
    tests = PARAMS.replace("CASES", "[('a:b:c',['a','b:c']), ('a:b',['a','b'])]")
    _, _, candidates = mechanism_fixture(
        source, tests.replace('ids=["edge","neutral"]', 'ids=["x","y"]')
    )
    assert not candidates


def test_bounded_interleaving_uses_unequal_and_equal_termination_examples():
    source = '''from itertools import chain
def op(*groups):
    """Stop at the shortest input.

    >>> list(op([1],[2]))
    [1, 2]
    """
    return chain.from_iterable(zip(*groups))
'''
    tests = """@pytest.mark.parametrize("value, expected", [([3,4,5],[1,3,2,4]), ([3,4],[1,3,2,4])],
                         ids=["edge","neutral"])
def test_x(value, expected):
    actual=list(op([1,2],value))
    assert actual==expected"""
    _, trees, candidates = mechanism_fixture(source, tests)
    assert len(candidates) == 1
    raw = trees[candidates[0]["control"]]["pkg.py"]
    assert b"zip_longest" in raw and b"all(" in raw
    assert candidates[0]["mechanism"] == "Numerical or ordering boundaries"


BOX = b'''class Shelf:
    def __init__(self, values):
        self.entries = tuple(values)
    def __len__(self):
        return len(self.entries)
    def __iter__(self):
        return iter(self.entries)
    def trim(self, values) -> "Shelf":
        """Filter the elements by value.

        >>> Shelf([1, 2, 3]).trim([3])
        Shelf([1, 2])
        """
        factory = self.__class__
        items = (v for v in self if v not in values)
        return factory(items)
    def join(self, other) -> "Shelf":
        """Combine values in input order.

        >>> Shelf([1]).join(Shelf([2]))
        Shelf([1, 2])
        """
        return Shelf((*self, *other))
    def combined(self, other) -> "Shelf":
        """Combine the two filtered results.

        >>> Shelf([1]).combined(Shelf([2]))
        Shelf([1, 2])
        """
        cls: type = Shelf
        if isinstance(self, Shelf):
            cls = self.__class__
        left = cls(self).trim(other)
        right = self.trim(other)
        return left.join(right)
'''


def shelf_inputs(raw=BOX):
    from experiments.full_application_rl.v13.local_generation_v3 import h8_extract

    tree = {"shelf.py": raw}
    spans = [items[0] for items in h8_extract.index_tree(tree).values()]
    alt = (
        raw.replace(b"return factory(items)", b"return Shelf(list(items))")
        .replace(b"return Shelf((*self, *other))", b"return Shelf(list(self)+list(other))")
        .replace(b"return left.join(right)", b"return Shelf(list(left)+list(right))")
    )
    return tree, {"shelf.py": alt}, spans


def test_collection_return_controls_are_bounded_and_preserve_real_class():
    tree, _, spans = shelf_inputs()
    rows = dict(h8_controls.mutations(tree, spans))

    class Shelf(tuple):
        pass

    for i in range(3):
        for kind in ("partial", "constant", "example_only"):
            raw = rows[f"{kind}:{i}:1"]["shelf.py"]
            fn = next(
                f for f in ast.parse(raw).body[0].body if f.name == spans[i]["name"].split(".")[1]
            )
            wrapper = fn.body[-1].value
            assert isinstance(wrapper, ast.Call) and isinstance(wrapper.func, ast.Lambda)
            transform = eval(
                compile(ast.Expression(wrapper.func), "<synthetic transform>", "eval"),
                {"Shelf": Shelf},
            )
            result = transform(Shelf([1, 2, 3]))
            assert type(result) is Shelf
            assert result == ((2, 3) if kind == "partial" else ())
            if kind == "example_only":
                assert transform(Shelf([1, 2])) == (1, 2)
            assert transform(None) is None


def test_method_resolution_excludes_foreign_or_ambiguous_receiver():
    for override, expected in (
        (b"", True),
        (b"left = other\n        ", False),
        (b"if other:\n            left = other\n        ", False),
    ):
        raw = BOX.replace(b"return left.join", override + b"return left.join")
        trees = h8_controls.validate_alternative(*shelf_inputs(raw))
        change = next(c for c in trees["changes"] if c["name"] == "Shelf.combined")
        assert "Shelf.trim" in change["calls"]
        assert ("Shelf.join" in change["calls"]) == expected


def test_packed_endpoint_permutation_requires_exact_mask_and_expected_fields():
    source = '''def op(value):
    """Decode a pair of packed fields.

    >>> op("12")
    (1, 2)
    """
    n = int(value, 16)
    return Pair(n >> 4, n & 15)
'''
    tests = PARAMS.replace("CASES", "[('08',(0,8)),('ff',(15,15))]")
    _, _, facts = mechanism_fixture(source, tests)
    assert len(facts) == 1 and facts[0]["mechanism"] == "Numerical or ordering boundaries"
    for src, private in (
        (source.replace(">> 4", ">> 3"), tests),
        (source, tests.replace("(0,8)", "(8,0)")),
        (source, tests.replace("'08',(0,8)", "'18',(1,8)")),
    ):
        assert not mechanism_fixture(src, private)[2]


def test_method_dependencies_need_same_test_omissions():
    changes = h8_controls.validate_alternative(*shelf_inputs())["changes"]
    rows = {c["name"]: dict(api=c["name"], positive=[c["name"]]) for c in changes}
    joint = "Shelf.combined"
    results = dict.fromkeys(rows, "passed") | {joint: {"assertion": 8}}
    omissions = {name: {joint, name} for name in rows}
    assert set(h8_controls._joint_components(rows, {joint}, results, changes, omissions)) == {
        "Shelf.trim",
        "Shelf.join",
    }
    omissions["Shelf.trim"].remove(joint)
    assert not h8_controls._joint_components(rows, {joint}, results, changes, omissions)


def dispatch_tree():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_extract

    files = {
        "pkg.py": b"""def primary(x):
    return x
def backup(x):
    return 'default'
def choose(x):
    left = primary(x)
    if left is not None:
        return left
    right = backup(x)
    if right is not None:
        return right
    return 'unknown'
"""
    }
    spans = [s[0] for s in h8_extract.index_tree(files).values()]
    trees = dict(h8_controls.mutations(files, spans))
    names = ["primary", "backup", "choose"]
    rows = [
        dict(api=n, id=n, checks={"edge": [41], "peer": [52]}, positive=["edge", "peer"])
        for n in names
    ]
    contract = dict(requirements=rows)
    facts = h8_controls._mechanism_candidates(files, {}, contract, spans, trees)
    return files, contract, trees, facts


def test_fallback_precedence_needs_observed_use_of_both_paths_and_a_precise_failure():
    files, contract, trees, facts = dispatch_tree()
    assert len(facts) == 1
    record = facts[0]
    label = record["control"]
    assert trees[label]["pkg.py"] == files["pkg.py"].replace(b"if left is not None:", b"if False:")
    case = dict(
        mechanisms=facts,
        endpoints={},
        contract=contract,
        solutions=dict(
            changes=[dict(name=r["api"]) for r in contract["requirements"]],
            mutations={k: h8_controls.tree_id(t) for k, t in trees.items()},
        ),
    )
    decision = {
        "witnesses": {n: [f"omit:{i}:1"] for i, n in enumerate(["primary", "backup", "choose"])}
    }
    decision["witnesses"]["choose"].append(label)
    observations = {
        "omit:0:1": dict(edge="unimplemented", peer="unimplemented"),
        "omit:1:1": dict(edge="passed", peer="unimplemented"),
        "omit:2:1": dict(edge="unimplemented", peer="unimplemented"),
        label: dict(edge={"assertion": 41}, peer="passed"),
    }
    result = h8_controls._mechanism(case, decision, observations)
    assert result["Compatibility and dispatch"]["test"] == "edge"
    for control, node, status in [
        ("omit:1:1", "edge", "unimplemented"),
        ("omit:1:1", "peer", "passed"),
        ("omit:0:1", "edge", "passed"),
        ("omit:2:1", "peer", "passed"),
        (label, "edge", {"assertion": 12}),
        (label, "peer", {"assertion": 52}),
    ]:
        bad = deepcopy(observations)
        bad[control][node] = status
        with pytest.raises(Reject):
            h8_controls._mechanism(case, decision, bad)


@pytest.mark.parametrize(
    "before,after",
    [
        ("left is not None", "left is None"),
        ("return left", "return 0"),
        ("right = backup(x)", "right = primary(x)"),
        ("return right", "return left"),
    ],
)
def test_no_fallback_credit_for_unrelated_branch(before, after):
    files, _, _, _ = dispatch_tree()
    fn = ast.parse(files["pkg.py"].decode().replace(before, after)).body[-1]
    assert h8_controls._fallback(fn) is None
