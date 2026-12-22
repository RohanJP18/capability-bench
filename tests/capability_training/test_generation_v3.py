"""Run only trusted in-tree fixtures here. Learner edits must run in isolation."""

import ast
import hashlib
import io
import json
import keyword
import sys
import tokenize
from collections import Counter, defaultdict
from dataclasses import replace
from types import ModuleType
from unittest.mock import patch

import pytest

from experiments.capability_training.generation import GROUPS, manifest, tasks


def encode(obj):
    return json.dumps(obj, allow_nan=False, sort_keys=True)


def test_stable_distinct_and_isolated():
    rows = tasks()
    assert rows == json.loads(encode(rows)) == tasks()
    assert len({r["id"] for r in rows}) == len(rows)
    assert len({encode(r["files"]) for r in rows}) == len(rows)
    for key in ["repo", "family", "defect", "old", "new", "alternate"]:
        groups = defaultdict(set)
        for row in rows:
            groups[row[key]].add(row["split"])
        assert all(len(v) == 1 for v in groups.values()), key
    for split, n in {"train": 5, "dev": 2, "test": 8}.items():
        counts = Counter(r["repo"] for r in rows if r["split"] == split)
        assert len(counts) >= n
        assert min(counts.values()) >= (8 if split == "train" else 5)
    rows[0]["cases"][0].append("local mutation")
    assert rows[0]["cases"] != tasks()[0]["cases"]
    assert rows[1]["cases"] == tasks()[1]["cases"]


def test_seed_changes_private_inputs_only_and_manifest_detects_drift():
    baseline = tasks()
    for row, other in zip(baseline, tasks(seed=4123, draws=30), strict=True):
        assert row["cases"] != other["cases"]
        assert len(other["cases"]) > len(row["cases"])
        for field in row.keys() - {"cases", "expected"}:
            assert row[field] == other[field]
    frozen = manifest()
    assert [r["id"] for r in frozen["tasks"]] == [r["id"] for r in baseline]
    assert manifest() == frozen != manifest(seed=4123)
    with pytest.raises(ValueError):
        tasks(draws=-1)
    with pytest.raises(ValueError):
        tasks(draws=10001)


def solve_trusted(row, replacement):
    files = dict(row["files"])
    target = row["target"]
    source = files[target].splitlines()
    (index,) = [i for i, line in enumerate(source) if line.strip() == row["old"]]
    source[index] = source[index].replace(row["old"], replacement)
    files[target] = "\n".join(source) + "\n"
    modules = {name[:-3]: ModuleType(name[:-3]) for name in files}
    with patch.dict(sys.modules, modules):
        for name in sorted(files, key=lambda n: n == "worker.py"):
            exec(compile(files[name], name, "exec"), vars(modules[name[:-3]]))
        return modules["worker"].solve


def test_noop_witness_and_alternative_on_each_repo():
    for row in tasks():
        files = row["files"]
        assert len(files) >= 2 and "worker.py" in files
        assert all(n.endswith(".py") and n[:-3].isidentifier() for n in files)
        assert len(row["ticket"]) + sum(map(len, files.values())) <= 1700
        assert len({row[k] for k in ("old", "new", "alternate")}) == 3
        for k in ("old", "new", "alternate"):
            line = row[k]
            assert line == line.strip() and "\n" not in line and len(line) <= 115
        lines = {s.strip() for f in files.values() for s in f.splitlines()}
        assert lines.isdisjoint((row["new"], row["alternate"]))
        cases = row["cases"]
        assert len(cases) == len(row["expected"]) >= 10
        before = encode(cases)
        actual = [solve_trusted(row, row["old"])(case) for case in cases]
        assert any(encode(a) != encode(b) for a, b in zip(actual, row["expected"], strict=True)), (
            row["id"]
        )
        for key in ["new", "alternate"]:
            run = solve_trusted(row, row[key])
            for sequence in [range(len(cases)), reversed(range(len(cases)))]:
                for i in sequence:
                    assert encode(run(cases[i])) == encode(row["expected"][i]), (row["id"], key, i)
        assert encode(cases) == before


def test_generated_regression_cases_against_both_repairs():
    for row in tasks(seed=4123, draws=64):
        for key in ("new", "alternate"):
            solve = solve_trusted(row, row[key])
            assert encode([solve(req) for req in row["cases"]]) == encode(row["expected"]), row[
                "id"
            ]


def shape(line):
    # Erase identifiers, method names, and literal values. Retain operators and keywords.
    return tuple(
        t.type
        if t.type in (tokenize.NUMBER, tokenize.STRING)
        or (t.type == tokenize.NAME and not keyword.iskeyword(t.string))
        else t.string
        for t in tokenize.generate_tokens(io.StringIO(line).readline)
    )


def test_no_reused_edit_shapes_or_public_solution_lines():
    shapes = defaultdict(list)
    for row in tasks(draws=0):
        shapes[shape(row["old"]), shape(row["new"])].append(row["id"])
        public = row["ticket"] + "\n".join(row["files"].values())
        for key in ("new", "alternate"):
            assert row[key] not in public, row["id"]
        source = row["files"][row["target"]]
        assert source.count(row["old"]) == 1
        original = ast.dump(ast.parse(source))
        for key in ("new", "alternate"):
            changed = source.replace(row["old"], row[key])
            assert original != ast.dump(ast.parse(changed)), row["id"]
    assert not [v for v in shapes.values() if len(v) > 1]


def test_each_bug_has_a_nonrandom_singleton_witness():
    for row in tasks(draws=0):
        assert any(
            encode(solve_trusted(row, row["old"])(case)) != encode(want)
            for case, want in zip(row["cases"], row["expected"], strict=True)
        ), row["id"]


def test_manifest_strata_and_private_identity():
    rows = tasks()
    records = manifest()["tasks"]
    assert Counter(r["cohort"] for r in records) == {
        "train": 40,
        "dev": 10,
        "confirmation": 20,
        "ood": 20,
    }
    assert len({r["public_sha256"] for r in records}) == len(rows)
    assert len({r["task_sha256"] for r in records}) == len(rows)
    # Prompt stays fixed across private redraws.
    for r, s in zip(records, manifest(seed=896)["tasks"], strict=True):
        assert r["public_sha256"] == s["public_sha256"]
        assert r["task_sha256"] != s["task_sha256"]
        assert r["repair_size"] in {"single-token", "multi-token"}


def test_v3_frozen_manifest():
    body = (json.dumps(manifest(), sort_keys=True, indent=2) + "\n").encode()
    assert hashlib.sha256(body).hexdigest() == (
        "389e87d852373f95158bcbb464a6ef546893f2fd849d50571b7187d91ec4fa6b"
    )


def test_oracles_do_not_depend_on_executable_repair_source(monkeypatch):
    rows = tasks()
    for split, repos in GROUPS.items():
        # Poison the trusted executable source without changing any request or repair line.
        poisoned = [
            replace(repo, worker=repo.worker + "\nraise AssertionError()\n") for repo in repos
        ]
        monkeypatch.setitem(GROUPS, split, poisoned)
    for original, altered in zip(rows, tasks(), strict=True):
        assert altered["files"] != original["files"]
        assert encode(altered["expected"]) == encode(original["expected"])


@pytest.mark.parametrize(
    "repo,request_data,want",
    [
        ("stockroom", [[" A", 3], ["a", -4], ["B", 2]], [[3, 3], [3, 3], [2, 5]]),
        ("leaderboard", [["r", 6], ["k", 6], ["c", -2]], [["k", 6, 1], ["r", 6, 1], ["c", -2, 3]]),
        ("inbox", [[5, "a"], [7, "A"], [8, "A"]], [True, False, True]),
        ("checkout", [[1000, 4], [1100, 1]], [5100, 400, 5200]),
        ("dispatch", [["a", 1], ["b", 3], ["b", 3], ["", 2]], [["b"], ["a", "b"]]),
        ("rover", list("LFFFRF"), [-2, 1, 4]),
        ("lodging", [["r", 2, 4], ["r", 3, 7], ["r", 4, 5]], [True, False, True]),
        ("notepad", list("ab<c>"), ["a", "ab", "a", "ac", "ac"]),
        ("telemetry", [[1, -4], [1, 5], [2, 7], [1, 4], [1, 6]], [0, 9, 0, 9, 2]),
        ("rides", [[10, "i", 500], [1439, "i", 130], [1440, "i", 120]], [500, 100, 120]),
        ("pagecache", list("abcad"), [[False, False, False, True, False], list("dac")]),
        ("moduleset", ["b", [["b", "c"], ["c", "a"], ["a", "b"], ["d", "c"]]], list("abc")),
        ("downtime", [[4, 8], [5, 6], [1, 3], [10, 10]], [[1, 8], [10, 10]]),
        ("payroll", [[9, 9, 9, 9, 9, 0, 0], [1, 0, 0, 0, 0, 0, 0]], [950, 20]),
        ("ballotbox", [list("ABC"), list("BAC"), list("CBA")], "B"),
    ],
)
def test_independent_examples_for_each_domain(repo, request_data, want):
    (spec,) = [r for group in GROUPS.values() for r in group if r.name == repo]
    assert encode(spec.oracle(request_data)) == encode(want)
    for row in tasks(draws=0):
        if row["repo"] == repo:
            for key in ("new", "alternate"):
                assert encode(solve_trusted(row, row[key])(request_data)) == encode(want)
