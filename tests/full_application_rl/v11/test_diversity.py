from experiments.full_application_rl.generation import factory
from experiments.full_application_rl.v11 import diversity, tasks


def test_normalization_collapses_renaming_offsets_and_constant_substitution_but_keeps_algorithm():
    a = diversity.module("def total(x):\n    return x+8\n")
    b = diversity.module("# note\ndef add(price):\n    return price+19\n")
    c = diversity.module("def cost(q):\n    return q*19\n")
    assert a == b and a != c


def test_similar_contract_different_patch_same_operator_skeleton():
    a, b = [diversity.describe(tasks.build(i)) for i in range(2)]
    assert a["semantic"] == b["semantic"] and a["issue"] == b["issue"]
    assert a["patch"] != b["patch"] and a["shape"] == b["shape"]
    assert a["reference"] != b["reference"]
    assert a["site"] != b["site"]
    assert a["dependencies"] == 1 and a["files"] == 2


def test_splits_report_repeats_and_nearest_prior_overlaps():
    data = [tasks.build(i) for i in (0, 1, 24, 30)]
    summary = diversity.analyze([diversity.describe(t) for t in data])
    dev = summary["clusters"]["development"]
    assert dev["issue"]["largest"] == 2 and dev["issue"]["effective"] == 1
    assert dev["reference"]["largest"] == 1
    assert summary["nearest"]["unit-024"]["development"]["issue"]["similarity"] == 1
    assert summary["leakage"]["development->structure"]["semantic"] == 1
    assert summary["leakage"]["development->family"]["semantic"] == 0
    assert "unit-030" in summary["nearest"]


def test_legacy_multifile_programs_contribute_real_site_and_cost_statistics():
    item = diversity.describe(factory.get("scheduling", 0))
    assert item["split"] == "train" and item["files"] >= 10 and item["faults"] == 3
    assert item["scripted_actions"] == 10 and len(item["site_keys"]) == 3


def test_issues_include_rules_after_runtime_line_exclude_samples():
    a = factory.get("scheduling", 0)
    b = factory.get("scheduling", 1)
    x = diversity.describe(a)["issue"]
    assert x != diversity.describe(b)["issue"]
    assert x == diversity.describe(dict(a, ticket=a["ticket"] + "\nOutput changed"))["issue"]
