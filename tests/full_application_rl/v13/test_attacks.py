import json
import re
import sqlite3
from pathlib import Path

import pytest

ROOT = Path("results/full-application-rl/v12/completion")
RELEASE = "3704940fd3df739e6104b92f576b9c0fcf8f66c6906c74e67c4f3d250c1424db"


@pytest.fixture
def api():
    from experiments.full_application_rl.v13 import attacks

    return attacks


def test_v12_shortcuts(api):
    if not ROOT.is_dir():
        pytest.skip("Frozen private V12 archive absent")
    lines = (ROOT / "releases" / RELEASE / "train.jsonl").read_text("utf8").splitlines()
    report = api.v12_audit(lines)
    assert [report[k] for k in ("attempted", "longest", "first", "last", "shortest")] == [
        52,
        21,
        24,
        21,
        25,
    ]
    assert (
        report["longest_hash"] == "6c826baa328bb7d4f044deadcad200bef57910541b2fc13ce009c0fb0c6f9cae"
    )
    con = sqlite3.connect(f"file:{ROOT}/evidence.sqlite3?mode=ro&immutable=1", uri=True)
    try:
        protocol = json.loads(
            con.execute("SELECT body FROM evidence WHERE stage='protocol'").fetchone()[0]
        )
        tasks = {
            row[0]: json.loads(row[1])
            for row in con.execute(
                "SELECT id,body FROM evidence WHERE stage=?", ("tasks/" + RELEASE,)
            )
        }
        responses = {
            row[0]: json.loads(row[1])
            for row in con.execute("SELECT id,body FROM evidence WHERE stage='response'")
        }
    finally:
        con.close()
    solved = {}
    for key, prompt in protocol["prompts"].items():
        reports = json.loads(prompt.split("\n", 1)[1])["reports"]
        names = {name.split(".")[-1] for name in tasks[key]["functions"]}
        definitions = {k: (k + ".py",) for k in protocol["causes"]}
        calls = re.findall(r"m\.(\w+)\(", json.dumps(reports))
        match = api.name_attack(" ".join(calls), definitions, tuple(k + ".py" for k in names))
        assert not match.blind and set(match.ranked) == {k + ".py" for k in names}
        solved[key] = {k[:-3]: protocol["causes"][k[:-3]] for k in match.ranked}
    assert len(solved) == 10 and len(responses) == 60
    for row in protocol["order"]:
        key = "/".join(map(str, [*row, 0]))
        assert json.loads(responses[key]["text"])["causes"] == solved[row[0]]


def test_hints_ignore_distractors(api):
    defs = {"pad": ("p.py",), "good": ("lib/a.py",), "target": ("lib/b.py",)}
    result = api.name_attack("pad() at lib/a.py and x.target()", defs, ("lib/a.py", "lib/b.py"))
    assert (result.blind, result.hit1, result.hit5, result.coverage) == (False, False, True, 2)
    assert api.name_attack("Expected empty list", defs, ("lib/b.py",)).blind
    assert not api.name_attack("m.unresolved()", defs, ("lib/b.py",)).blind
    assert not api.name_attack("target", {"target": ("b.py", "a.py")}, ("b.py",)).blind


def test_transfer(api):
    # Exercise the pure proposal algorithm on synthetic fixtures. Public V13
    # entry points additionally require host registration, tested separately.
    ref = api.Reference("task1", "train", "abc", "lin1", "foo", (("a", "foo", "bar"),))
    q = api.Query("task2", "abc", "lin2", "foo", {"a": "return foo"})
    assert api._predict(q, (ref,))["longest"] == (("a", "foo", "bar"),)
    assert not api._predict(q, (ref._replace(lineage="lin2"),))["last"]
    with pytest.raises(ValueError):
        api._predict(q, (ref._replace(role="test"),))
    assert not api._predict(q._replace(functions={"a": "foofoo"}), (ref,))["first"]
    assert api._predict(q._replace(repo="other", functions={"b": "foo"}), (ref,))["nearest"] == (
        ("b", "foo", "bar"),
    )


def test_lookup_threshold(api):
    ids = [f"task{i}" for i in range(20)]

    def run(n):
        return [
            api.Outcome(
                t,
                r,
                "fail"
                if r == "noop"
                else "exact"
                if i < n and r in ("first", "last")
                else "no_match",
            )
            for i, t in enumerate(ids)
            for r in api.RULES
        ]

    result = api.lookup_gate(ids, run(1))
    assert result.passed and result.solved == ("task0",) and result.attempted == 20
    assert not api.lookup_gate(ids, run(2)).passed
    assert not api.lookup_gate(ids, run(1), final=True).passed
    for missing in [
        run(0)[:-1],
        run(0) + run(0)[:1],
        [*run(0)[:-1], run(0)[-1]._replace(result="unknown")],
    ]:
        assert not api.lookup_gate(ids, missing).passed
    assert not api.lookup_gate((), ()).passed


def test_raw_lookup_does_not_hide_unknowns(api):
    outcomes = [api.Outcome("task", r, "no_match") for r in api.RULES]
    assert not api.lookup_gate(["task"], outcomes).passed  # No-op must actually fail.
    dup = api.Reference("a", "train", "f", "a", "foo", (("x", "xx", "y"),))
    query = api.Query("b", "f", "b", "bar", {"x": "xxx"})
    assert not api._predict(query, [dup])["longest"]  # Anchors can overlap.
    with pytest.raises(ValueError):
        api._predict(query, [dup, dup])


def test_lookup_application_requires_real_grade(api):
    ref = api.Reference("a", "train", "f", "A", "issue", (("x", "old", "wrong"),))
    query = api.Query("b", "f", "B", "debug", {"x": "old"})
    target = {"x": "right"}
    calls = []

    def judge(task, edits):
        calls.append((task, edits))
        return 0 if not edits else None

    outputs = api._evaluate(query, [ref], target, judge)
    assert not api.lookup_gate(["b"], outputs).passed
    assert ("b", (("x", "old", "wrong"),)) in calls
    hits = api._evaluate(query, [ref], {"x": "wrong"}, lambda key, edits: int(bool(edits)))
    assert api.lookup_gate(["b"], hits).solved == ("b",)
    assert {o.result for o in hits} == {"exact", "fail"}
    mismatch = api._evaluate(query, [ref], {"x": "wrong"}, lambda key, edits: 0)
    assert api.lookup_gate(["b"], mismatch).missing
    alt = api._evaluate(query, [ref], target, lambda key, edits: int(bool(edits)))
    assert api.lookup_gate(["b"], alt).solved == ("b",)
    unrelated = api._evaluate(
        query, [ref._replace(edits=(("x", "other", "new"),))], target, lambda key, edits: 0
    )
    assert api.lookup_gate(["b"], unrelated).passed


def test_ast_alignment_and_literal_overlap(api):
    source = {"src/a.py": "def f(v):\n    return v+1\n", "other.py": "def k(): return 'redflag'"}
    changed = {**source, "src/a.py": source["src/a.py"].replace("+1", "-1")}
    funcs, edits = api.align_functions(source, changed)
    assert edits == (("f", "+", "-"),)
    assert funcs == {"f": "def f(v):\n    return v+1", "k": "def k(): return 'redflag'"}
    assert not api.literal_attack("unexpected redflag", source, ("other.py",)).blind
    with pytest.raises(ValueError):
        api.align_functions(source, {**changed, "other.py": "import os\ndef k(): return 'redflag'"})
    with pytest.raises(ValueError):
        api.align_functions(
            source, {**source, "src/a.py": "def f(v): return v+1\ndef f(q): return q"}
        )


def test_null_grade_withholds_lookup(api):
    outputs = [api.Outcome("q", rule, None if rule == "first" else "fail") for rule in api.RULES]
    result = api.lookup_gate(["q"], outputs)
    assert not result.passed and result.missing
    assert not api.lookup_gate([""], [api.Outcome("", rule, "fail") for rule in api.RULES]).passed


def test_path_index_is_label_blind(api):
    definitions = {"run": ("src/utils.py",), "main": ("app.py",)}
    for targets in (("private/utils.py",), ("src/utils.py",), ("app.py",), ()):
        hints = api.name_attack("See utils.py", definitions, targets)
        assert hints.ranked == ("src/utils.py",)
        assert hints.hit1 == ("src/utils.py" in targets)
    missing = api.name_attack("See utils.py", {}, ("secret/utils.py",))
    assert not missing.ranked and not missing.blind


@pytest.mark.parametrize(
    "hint",
    [
        "inspect method \x60pkg.side.missing\x60",
        "inspect function pkg.side.missing",
        "method named missing",
        "function called ghost",
        "method: 'missing'",
        "the \x60missing\x60 method",
        "look at \x60pkg.target\x60",
        "the pkg.side.missing method",
        "function is 'missing'",
    ],
)
def test_explicit_unresolved_callable_hints_withhold_blindness(api, hint):
    defs = {"safe": ("pkg/side.py",)}
    result = api.name_attack(hint, defs, ("pkg/target.py",))
    assert not result.blind and "pkg/target.py" not in result.ranked


@pytest.mark.parametrize(
    "hint",
    ["look at \x60pkg.target\x60", "File pkg/target", "python -m pkg.target", "import pkg.target"],
)
def test_constant_only_modules_are_in_public_tree_index(api, hint):
    defs = {"safe": ("pkg/side.py",)}
    starter = {"pkg/side.py": "def safe(): pass", "pkg/target.py": "VERSION = 1"}
    result = api.name_attack(hint, defs, ("pkg/target.py",), starter=starter)
    assert result.hit1 and result.ranked == ("pkg/target.py",) and not result.blind
    assert api.name_attack(hint, defs, ("private.py",), starter=starter).ranked == result.ranked


def test_distractor_functions_and_neutral_method_prose(api):
    defs = {"safe": ("pkg/side.py",)}
    starter = {"pkg/side.py": "def safe(): pass", "pkg/target.py": "VERSION = 1"}
    for hint in (
        "inspect method \x60pkg.side.safe\x60",
        "The function returns an empty list",
        "This method was changed",
        "A function is too slow",
        "Use a different method",
        "inspect method named safe",
        "check the method called safe",
    ):
        assert api.name_attack(hint, defs, ("pkg/target.py",), starter=starter).blind


@pytest.mark.parametrize(
    "text",
    [
        "total = obj.price/b.py()",
        "total = obj.price / b.py()",
        "obj.price//b.py()",
        "total = obj.price/b.py",
        "total = price/b.py()",
        "obj.price/b.py(1)",
    ],
)
def test_py_attribute_call_does_not_hide_left_operand(api, text):
    defs = {"price": ("pkg/helper.py",), "py": ("b.py",), "other": ("noise.py",)}
    result = api.name_attack("other() then " + text, defs, ("pkg/helper.py",))
    assert result.ranked == ("noise.py", "pkg/helper.py", "b.py") and not result.blind
    assert api.name_attack(text, defs, ("b.py",)).ranked == ("pkg/helper.py", "b.py")


def test_true_py_file_and_ambiguous_py_attribute(api):
    defs = {"price": ("pkg/helper.py",), "py": ("runtime.py",), "found": ("b.py",)}
    result = api.name_attack("total = obj.price/b.py()", defs, ("foreign.py",))
    # As for any dotted call the matching module prefix precedes its member.
    assert not result.blind and result.ranked == ("pkg/helper.py", "b.py", "runtime.py")
    assert api.name_attack("total = obj.price / b.py()", defs, ("foreign.py",)) == result
    for text in ('File "obj.price/b.py", line 4', "File b.py", "see src/lib/b.py"):
        file = api.name_attack(text, defs, ("pkg/helper.py",))
        assert file.ranked == ("b.py",) and file.blind


@pytest.mark.parametrize(
    "ref",
    [
        "pkg.helper:43",
        "pkg.helper",
        "pkg.helper.work()",
        "helper:43",
        "pkg.helper:43:2",
        "src.pkg.helper:43",
    ],
)
def test_public_module_aliases(api, ref):
    index = {"work": ("src/pkg/helper.py",), "skip": ("other.py",)}
    result = api.name_attack("trace " + ref, index, ("src/pkg/helper.py",))
    assert result.ranked == ("src/pkg/helper.py",)
    assert not result.blind and result.hit1


def test_ambiguous_module_aliases_are_not_blind(api):
    index = {"f": ("src/pkg/helper.py",), "g": ("lib/pkg/helper.py",)}
    for path in ("src/pkg/helper.py", "unknown.py"):
        result = api.name_attack("See pkg.helper:43", index, (path,))
        assert result.ranked == ("lib/pkg/helper.py", "src/pkg/helper.py") and not result.blind
    assert not api.name_attack("See pkg.ghost:43", index, ("unknown.py",)).blind
    assert not api.name_attack(
        "pkg.core:19", {"f": ("pkg/core/__init__.py",)}, ("pkg/core/__init__.py",)
    ).blind


def test_package_alias_is_ambiguous_even_when_symbol_exists(api):
    paths = {"format": ("src/pkg/a.py",), "load": ("src/pkg/b.py",)}
    assert not api.name_attack("See pkg.format:71", paths, ("src/pkg/b.py",)).blind


def test_first_edit_on_eight_public_trees(api):
    from experiments.full_application_rl.v13 import benchmark, mutation, records

    if not (records.ROOT / "inputs").exists():
        pytest.skip("Local discovery mirrors missing")
    success = []
    errors = {}
    for origin, role in records.roster():
        if role == "sealed":
            continue
        _, files = benchmark._source(origin)
        production = {k: v for k, v in files.items() if mutation._production(k)}
        edit = mutation.proposals(production, limit=1)[0]
        damaged = mutation.apply(production, edit)
        try:
            public, edits = api.align_functions(damaged, production)
        except (SyntaxError, ValueError, KeyError) as exc:
            errors[origin] = str(exc)
            continue
        assert len(edits) == 1
        name, old, new = edits[0]
        assert public[name].count(old) == 1
        assert public[name].replace(old, new, 1) in production[edit["path"]]
        success.append((origin, len(public)))
    print("Aligned production trees", success)
    assert errors == {} and len(success) == 8


def test_colliding_method_names_do_not_veto_other_anchors(api):
    before = {
        "a.py": "class A:\n def read(self): return 1\nclass B:\n def read(self): return 2",
        "b.py": "def read(): return 3\ndef read(): return 4\ndef end(): return 0",
    }
    after = {"a.py": before["a.py"].replace("1", "9"), "b.py": before["b.py"].replace("4", "5")}
    funcs, edits = api.align_functions(before, after)
    assert len(funcs) == 5 and len(edits) == 2
    assert "end" in funcs
    assert {funcs[k] for k, _, _ in edits} == {"def read(self): return 1", "def read(): return 4"}
    q = api.Query("q", "repo", "L", "report", funcs)
    r = api.Reference("other", "train", "repo", "O", "report", edits)
    assert api._predict(q, [r])["longest"] == edits


def test_only_ambiguous_transfer_is_skipped(api):
    tree = {
        "a.py": "class A:\n def read(self): return foo\nclass B:\n def read(self): return bar",
        "b.py": "def calc(): return old",
    }
    funcs, _ = api.align_functions(tree, {**tree, "b.py": "def calc(): return new"})
    q = api.Query("q", "repo", "L", "report", funcs)
    ref = api.Reference(
        "r", "train", "repo", "R", "report", (("read", "return", "yield"), ("calc", "old", "new"))
    )
    assert api._predict(q, [ref])["longest"] == (("calc", "old", "new"),)
    anchored = ref._replace(edits=(("read", "foo", "edited"),))
    result = api._predict(q, [anchored])["first"]
    assert len(result) == 1 and funcs[result[0][0]] == "def read(self): return foo"
    assert result[0][1:] == ("foo", "edited")


def test_qualified_anchor_matches_surviving_unique_function(api):
    before = {"a.py": "def name(): return alpha", "b.py": "def name(): return beta"}
    _, edits = api.align_functions(before, {**before, "a.py": "def name(): return omega"})
    q = api.Query("q", "repo", "L", "report", {"name": before["a.py"]})
    ref = api.Reference("r", "train", "repo", "R", "report", edits)
    assert api._predict(q, [ref])["first"] == (("name", *edits[0][1:]),)


@pytest.mark.parametrize(
    "text",
    [
        "from app import secret",
        "from app import secret as s",
        "from app import (secret,)",
        "use \x60from app import secret\x60 now",
        "import app.secret as s",
        "import secret",
        "from .app import secret",
        "from . import secret",
        "from app import (other,\n secret as s,)",
        "from app import other, secret",
        "from app.secret import work",
    ],
)
def test_import_hints_resolve_to_public_modules(api, text):
    definitions = {"unique": ("src/app/secret.py",), "alt": ("src/app/other.py",)}
    ranked = api.name_attack(text, definitions, ("src/app/secret.py",))
    assert "src/app/secret.py" in ranked.ranked and not ranked.blind
    assert api.name_attack(text, definitions, ("other/secret.py",)).ranked == ranked.ranked


def test_ambiguous_or_unknown_import_is_not_blind(api):
    defs = {"f": ("src/app/secret.py",), "g": ("lib/app/secret.py",)}
    result = api.name_attack("from app import secret", defs, ("alt.py",))
    assert not result.blind and result.ranked == ("lib/app/secret.py", "src/app/secret.py")
    assert not api.name_attack("from app import mystery", defs, ("alt.py",)).blind
    assert not api.name_attack("from app import *", defs, ("alt.py",)).blind


@pytest.mark.parametrize(
    "hint",
    [
        "See module helper",
        "module 'helper'",
        'module "helper"',
        "MODULE: \x60helper\x60.",
        "the helper module",
        "the \x60helper\x60 module",
        "module named helper",
        "module = helper",
        "check \x60helper\x60",
        "module pkg.helper",
        "the ‘helper’ module",
    ],
)
def test_public_module_hint_without_symbol(api, hint):
    index = {"doit": ("src/pkg/helper.py",), "x": ("src/pkg/other.py",)}
    hints = api.name_attack(hint, index, ("src/pkg/helper.py",))
    assert hints.ranked == ("src/pkg/helper.py",) and hints.hit1 and not hints.blind
    assert api.name_attack(hint, index, ("src/pkg/other.py",)).ranked == hints.ranked


@pytest.mark.parametrize(
    "command",
    [
        "python -m quux --help",
        "python3 -m quux",
        "python3.12 -Im quux",
        "python -mquux",
        "python -m 'quux'",
        'python -m "quux"',
        "python -m pkg.quux -v",
        'py -3.12 -m "pkg.quux"',
        "uv run python -I -B -m quux",
        "run \x60python -X dev -W ignore -m quux\x60 now",
        "/usr/bin/python3 -m quux",
        r'"C:\Python 3\python.exe" -m quux',
        "python --check-hash-based-pycs always -m quux",
    ],
)
def test_python_module_launch(api, command):
    defs = {"work": ("src/pkg/quux.py",), "run_other": ("other.py",)}
    result = api.name_attack(command, defs, ("src/pkg/quux.py",))
    assert result.ranked == ("src/pkg/quux.py",) and result.hit1 and not result.blind
    sibling = api.name_attack(command, defs, ("other.py",))
    assert sibling.blind and result.ranked == sibling.ranked
    noisy = api.name_attack("run_other() then " + command, defs, ("src/pkg/quux.py",))
    assert noisy.ranked == ("other.py", "src/pkg/quux.py") and not noisy.hit1 and noisy.hit5


def test_python_module_launch_ambiguous_or_incomplete(api):
    defs = {"work": ("src/pkg/quux.py",), "run": ("lib/quux.py",)}
    hit = api.name_attack("python -I -m quux --help", defs, ("private.py",))
    assert hit.ranked == ("lib/quux.py", "src/pkg/quux.py") and not hit.blind
    for command in (
        "python -m missing",
        "python -m 'missing'",
        "python -m",
        "python -m --help",
        "py -3 -m missing.cli",
    ):
        assert not api.name_attack(command, defs, ("private.py",)).blind
    unknown = api.name_attack("python tool.py -m quux", defs, ("src/pkg/quux.py",))
    assert not unknown.ranked and not unknown.blind
    distractors = {**defs, "entry": ("tool.py",), "print": ("stdout.py",)}
    for command in (
        "pytest -m quux",
        "python tool.py -m quux",
        "python -- -m quux",
        "python -c 'print(3)' -m quux",
    ):
        assert api.name_attack(command, distractors, ("src/pkg/quux.py",)).blind
    package = {"entry": ("src/quux/__main__.py",)}
    assert api.name_attack("python -m quux", package, ("src/quux/__main__.py",)).hit1


@pytest.mark.parametrize(
    "expr",
    [
        "batch.score/size()",
        "batch.score//size()",
        "batch.score / size()",
        "batch.score/ size()",
        "batch.score /size()",
        "batch . score/size()",
        "batch.score/size",
        "score/size()",
        "batch.score/size(3)",
    ],
)
def test_expression_and_filename_are_both_public_hints(api, expr):
    defs = {"score": ("metrics.py",), "size": ("size.py",), "noise": ("other.py",)}
    left = api.name_attack(expr, defs, ("metrics.py",))
    right = api.name_attack(expr, defs, ("size.py",))
    assert left.ranked == right.ranked == ("metrics.py", "size.py")
    assert left.hit1 and not left.blind and right.hit5 and not right.blind
    noise = api.name_attack("noise() then " + expr, defs, ("metrics.py",))
    assert noise.ranked == ("other.py", "metrics.py", "size.py") and not noise.blind


def test_slash_ambiguity_and_qualified_names(api):
    defs = {"batch.score": ("metrics.py",), "size": ("ratio.py",), "measure": ("size.py",)}
    result = api.name_attack("batch.score/size()", defs, ("other.py",))
    assert result.ranked == ("metrics.py", "ratio.py", "size.py") and not result.blind
    reverse = api.name_attack("size()/batch.score", defs, ("metrics.py",))
    assert reverse.ranked == ("ratio.py", "metrics.py") and not reverse.blind


@pytest.mark.parametrize("separator", ["/", " /", "//", " / "])
def test_chained_division_does_not_become_absolute_file_hint(api, separator):
    defs = {"load": ("other.py",), "score": ("metrics.py",), "size": ("size.py",)}
    result = api.name_attack("load()" + separator + "batch.score/size()", defs, ("metrics.py",))
    assert not result.blind and result.ranked == ("other.py", "metrics.py", "size.py")
    assert not api.name_attack("/missing/path", defs, ("other.py",)).blind


def test_module_hint_ambiguity_and_distractors(api):
    index = {"doit": ("src/pkg/helper.py",), "x": ("src/pkg/other.py",)}
    assert api.name_attack("Use the other helper for now", index, ("src/pkg/helper.py",)).blind
    assert api.name_attack("Use module other", index, ("src/pkg/helper.py",)).blind
    assert not api.name_attack("Use module mystery", index, ("src/pkg/helper.py",)).blind
    hints = api.name_attack("x() then see module helper", index, ("src/pkg/helper.py",))
    assert (
        hints.ranked == ("src/pkg/other.py", "src/pkg/helper.py") and not hints.hit1 and hints.hit5
    )
    index["alt"] = ("lib/helper.py",)
    hints = api.name_attack("See module helper", index, ("src/pkg/other.py",))
    assert hints.ranked == ("lib/helper.py", "src/pkg/helper.py") and not hints.blind


@pytest.mark.parametrize(
    "ticket",
    [
        "pkg . helper . draw()",
        "pkg. helper .draw()",
        "pkg\t.\thelper\t.\tdraw()",
        "(pkg\n . helper\n . draw())",
        "pkg \\\n . helper \\\n . draw()",
        "(pkg # first\n . helper . draw())",
    ],
)
def test_dotted_call_spaces_keep_module_priority(api, ticket):
    defs = {"work": ("src/pkg/helper.py",), "draw": ("src/pkg/other.py",)}
    expected = api.name_attack("pkg.helper.draw()", defs, ("src/pkg/helper.py",))
    assert expected.hit1 and expected.ranked == ("src/pkg/helper.py", "src/pkg/other.py")
    assert api.name_attack(ticket, defs, ("src/pkg/helper.py",)) == expected
    assert api.name_attack(ticket, defs, ("foreign.py",)).ranked == expected.ranked


@pytest.mark.parametrize("name", ["a\u00b7b", "x\u0301y", "a\u0301b", "\u2118value", "x\u203fy"])
def test_python_identifier_boundaries(api, name):
    import unicodedata

    canonical = unicodedata.normalize("NFKC", name)
    assert name.isidentifier()
    for key in (canonical, name):
        defs = {key: ("model.py",), "a": ("wrong.py",), "b": ("other.py",)}
        for ticket in (
            "Failure in " + name,
            "pkg . " + name + "()",
            "pkg . " + canonical,
            "pkg." + name,
        ):
            hint = api.name_attack(ticket, defs, ("model.py",))
            assert hint.ranked == ("model.py",) and not hint.blind
        for longer in ("prefix" + name, name + "suffix", name + "\u0301"):
            assert api.name_attack(longer, defs, ("model.py",)).blind


@pytest.mark.parametrize(
    "text", ["if True: bad()", "if False: bad()", "if ok: good()\nelif True: bad()"]
)
def test_public_constant_guard_excludes_blind_localization(api, text):
    tree = {"pkg/run.py": text, "tests/test_run.py": "if False: ignored()"}
    assert not api.literal_attack("incorrect value", tree, ("pkg/run.py",)).blind
    assert not api.name_attack("incorrect value", {}, ("pkg/run.py",), starter=tree).blind
    assert api.guard_markers(tree) == {"pkg/run.py": (text.count("\n") + 1,)}
    clean = {
        "pkg/run.py": "if flag: return_value('if True:')",
        "tests/test_run.py": "if True: ignored()",
    }
    assert api.literal_attack("incorrect value", clean, ("pkg/run.py",)).blind
    assert api.name_attack("incorrect value", {}, ("pkg/run.py",), starter=clean).blind


@pytest.mark.parametrize(
    "slice_expr", ["xs[:(stop+1)]", "xs[(start-1):]", "xs[1 : (stop+1) : (step-1)]", "xs[(2+1):4]"]
)
def test_slice_markers_veto_full_source_blindness(api, slice_expr):
    target = ("pkg/other.py",)
    tree = {"pkg/other.py": "def work(): return 0", "pkg/view.py": "value = " + slice_expr}
    assert not api.literal_attack("incorrect behavior", tree, target).blind
    assert not api.name_attack("incorrect behavior", {}, target, starter=tree).blind
    clean = {
        "pkg/other.py": tree["pkg/other.py"],
        "tests/test_view.py": tree["pkg/view.py"],
        "pkg/view.py": "value = xs[:stop+1]\nother = xs[(idx+1)]",
    }
    assert api.literal_attack("incorrect behavior", clean, target).blind
    assert api.name_attack("incorrect behavior", {}, target, starter=clean).blind


@pytest.mark.parametrize(
    "tree", [None, {}, {"broken.py": "if :"}, {"tests/test_core.py": "if True: bad()"}]
)
def test_ambiguous_public_marker_input_never_earns_blindness(api, tree):
    assert not api.literal_attack("failure", tree, ("broken.py",)).blind
    assert not api.name_attack("failure", {}, ("broken.py",), starter=tree).blind


def test_unicode_module_uses_original_public_path(api):
    source = "pkg/a\u0301b.py"
    result = api.name_attack(
        "pkg . a\u0301b . draw()", {"fn": (source,), "draw": ("wrong.py",)}, (source,)
    )
    assert result.hit1 and result.ranked == (source, "wrong.py")


def test_forged_train_label_never_enters_lookup(api):
    from experiments.full_application_rl.v13 import records

    for repo in [origin for origin, role in records.roster() if role != "train"] + [
        "foreign/tree",
        "psf/requests",
    ]:
        q = api.Query("q", repo, "L", "ticket", {"f": "return old"})
        ref = api.Reference("r", "train", repo, "M", "ticket", (("f", "old", "new"),))
        with pytest.raises(ValueError):
            api.predict(q, [ref])
        with pytest.raises(ValueError):
            api.evaluate(
                q, [ref], {"f": "return new"}, lambda *_: pytest.fail("untrusted proposal")
            )


@pytest.mark.parametrize(
    "hint",
    [
        "File src/pkg/helpers, line 71",
        r"File src\pkg\helpers, line 71",
        "src/pkg/helpers:71",
        r"pkg\helpers:71:3",
        "pkg/helpers",
        'File "./src/pkg/helpers", line 71',
        "see \x60pkg/helpers\x60",
        "File helpers, line 71",
        "File '/root/src/pkg/helpers', line 71",
        r"File C:\repo\src\pkg\helpers, line 71",
    ],
)
def test_extensionless_public_file_hints(api, hint):
    defs = {"operation": ("src/pkg/helpers.py",), "other": ("src/pkg/elsewhere.py",)}
    result = api.name_attack(hint, defs, ("src/pkg/helpers.py",))
    assert result.ranked == ("src/pkg/helpers.py",) and result.hit1 and not result.blind
    assert api.name_attack(hint, defs, ("src/pkg/elsewhere.py",)).ranked == result.ranked


def test_ambiguous_file_hints_and_non_locations(api):
    defs = {"operation": ("src/pkg/helpers.py",), "also": ("lib/pkg/helpers.py",)}
    result = api.name_attack("see pkg/helpers:71", defs, ("other.py",))
    assert result.ranked == ("lib/pkg/helpers.py", "src/pkg/helpers.py") and not result.blind
    for hint in ("File pkg/ghost, line 7", "pkg/ghost:7", r"File pkg\ghost", "File ghost, line 71"):
        result = api.name_attack(hint, defs, ("private/ghost.py",))
        assert not result.ranked and not result.blind
    for text in (
        "use input/output in a ratio of 2/3",
        "The file could not be opened",
        "retry yes/no",
    ):
        assert api.name_attack(text, defs, ("src/pkg/helpers.py",)).blind


def test_slash_separated_public_symbols_still_localize(api):
    defs = {"read": ("pkg/io.py",), "write": ("pkg/out.py",)}
    result = api.name_attack("compare read/write behavior", defs, ("pkg/out.py",))
    assert result.ranked == ("pkg/io.py", "pkg/out.py") and not result.blind
    # An explicit, unknown path is unresolved even when a suffix matches a symbol.
    result = api.name_attack("File src/other/read, line 3", defs, ("pkg/out.py",))
    assert not result.ranked and not result.blind


@pytest.mark.parametrize(
    "hint",
    [
        "See file named quux",
        "file called quux",
        "the file is quux",
        "filename: quux",
        "check the quux file",
        "in quux path",
        "quux is the file",
        "see ../src/pkg/quux",
        "see ../../src/pkg/quux.py",
        r"see ..\src\pkg\quux",
        "see src/../src/pkg/quux",
        "see project/src/pkg/quux",
        "see ../pkg/quux",
    ],
)
def test_descriptive_file_and_relative_path_hints(api, hint):
    defs = {"operation": ("src/pkg/quux.py",), "read": ("src/pkg/other.py",)}
    result = api.name_attack(hint, defs, ("src/pkg/quux.py",))
    assert result.ranked == ("src/pkg/quux.py",) and not result.blind
    assert api.name_attack(hint, defs, ("foreign.py",)).ranked == result.ranked


@pytest.mark.parametrize(
    "hint",
    [
        'File "ghost"',
        "file named ghost",
        "file called ghost",
        "file is ghost",
        "See ../src/pkg/ghost",
        "the 'ghost' file",
    ],
)
def test_unknown_explicit_file_hint_withholds_blind(api, hint):
    assert not api.name_attack(hint, {"doit": ("src/pkg/quux.py",)}, ("private/ghost.py",)).blind


@pytest.mark.parametrize(
    "hint",
    [
        "from pkg . helper import draw",
        "from pkg. helper import draw as d",
        "from pkg .helper import (draw,)",
        "import pkg . helper as h",
        "from . pkg . helper import draw",
    ],
)
def test_spaced_import_uses_public_module_before_distractor(api, hint):
    defs = {"work": ("src/pkg/helper.py",), "draw": ("src/pkg/other.py",)}
    result = api.name_attack(hint, defs, ("src/pkg/helper.py",))
    assert result.hit1 and not result.blind and result.ranked[0] == "src/pkg/helper.py"
    assert api.name_attack(hint, defs, ("src/pkg/other.py",)).ranked == result.ranked


def test_resolved_filename_distractor_and_ambiguous_import(api):
    defs = {"work": ("src/pkg/helper.py",), "draw": ("src/pkg/other.py",)}
    for hint in ("the file name is helper", "the filename is helper", "file called helper"):
        result = api.name_attack(hint, defs, ("src/pkg/other.py",))
        assert result.ranked == ("src/pkg/helper.py",) and result.blind
    for hint in ("from pkg . helper import draw", "from unknown . module import draw"):
        assert not api.name_attack(hint, defs, ("src/pkg/elsewhere.py",)).blind


def test_projection_registration_binds_tree_lineage_and_reference(api):
    from dataclasses import replace

    from experiments.full_application_rl.v13 import benchmark, mutation, partition, records

    if not (records.ROOT / "inputs").exists():
        pytest.skip("Local discovery mirrors missing")
    repo = "psf/requests"
    _, files = benchmark._source(repo)
    unit = mutation.projections(files)[0]
    variant = unit["variants"][0]
    before, after = variant["code"], unit["code"]
    row = partition.Content(
        variant["id"],
        repo,
        "train",
        sources=(before,),
        repairs=((before, after),),
        parents=(unit["id"],),
    )
    clusters = partition.cluster([row])
    trusted = api.register_projections([row], clusters)
    funcs, edits = api.align_functions({"f.py": before}, {"f.py": after})
    q = api.Query(row.task, repo, clusters.components[row.task], "", funcs)
    ref = api.Reference(row.task, "train", repo, q.lineage, "", edits)
    assert not any(api.predict(q, [ref], trusted=trusted).values())
    target = {unit["fn"]: after}
    assert api.evaluate(q, [ref], target, lambda *_: None, trusted=trusted)
    with pytest.raises(ValueError):
        api.evaluate(q, [ref], {"foreign": "tree"}, lambda *_: None, trusted=trusted)
    for bad in [
        [],
        [ref, ref],
        [ref._replace(ticket="bad")],
        [ref._replace(lineage="fake")],
        [ref._replace(task="fake")],
        [ref._replace(edits=(("f", "old", "new"),))],
        [ref._replace(repo="python-attrs/attrs")],
        [ref._replace(repo="foreign/tree")],
    ]:
        with pytest.raises(ValueError):
            api.predict(q, bad, trusted=trusted)
    for bad in (
        q._replace(functions={"fake": "foreign"}),
        q._replace(lineage="fake"),
        q._replace(repo="foreign/tree"),
    ):
        with pytest.raises(ValueError):
            api.predict(bad, [ref], trusted=trusted)
    with pytest.raises(ValueError):
        api.predict(q, [ref], trusted=[ref])
    mutable = q._replace(functions=funcs.copy())

    def swapped():
        mutable.functions[unit["fn"]] = "foreign"
        yield ref

    with pytest.raises(ValueError):
        api.predict(mutable, swapped(), trusted=trusted)
    with pytest.raises(ValueError):
        api.predict(q, [ref], trusted=trusted, lineage_out=False)
    with pytest.raises(ValueError):
        api.evaluate(q, [ref], target, lambda *_: None, trusted=trusted, lineage_out=False)

    for bad in (
        replace(row, family="python-attrs/attrs"),
        replace(row, family="unknown/repo"),
        replace(row, repairs=((before, after + " #foreign"),)),
        replace(row, parents=("other",)),
    ):
        with pytest.raises(ValueError):
            api.register_projections([bad], partition.cluster([bad]))
    with pytest.raises(ValueError):
        api.register_projections([row], replace(clusters, components={row.task: "fake"}))
