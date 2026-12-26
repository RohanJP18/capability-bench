"""Check the only new native interaction from the uncapped multi-file sweep."""

import argparse
import ast
import json
from dataclasses import replace
from pathlib import Path

from experiments.full_application_rl.v13.local_generation import sources
from experiments.full_application_rl.v13.local_generation_v3 import (
    digest,
    encode,
    h5_study,
    h5_validation,
    key,
    require,
)
from tools import lg3_h_contracts as contracts
from tools.lg3_h_profile import project_history

TASK = "4d14e449e6f380b4b5d701497bc6e8ea6d1d501a693d8230accbd8f78810c5cc"
OP = "lib/sqlalchemy/sql/operators.py"
EVAL = "lib/sqlalchemy/orm/evaluator.py"
MANIFEST = Path(__file__).with_suffix(".json")

_CHECKS = """from sqlalchemy import literal
from sqlalchemy.orm.evaluator import EvaluatorCompiler


def test_produce():
    op = literal(4).op("##", python_impl=lambda a,b: a-b)(3).operator
    assert op(11, 4) == 7


def test_consume():
    expr = literal("archive").endswith("ive")
    assert EvaluatorCompiler().process(expr)(None) is True


def test_combined():
    expr = literal(3).op("##", python_impl=lambda a,b: a*10+b)(7)
    assert EvaluatorCompiler().process(expr)(None) == 37
"""


def class_panel(raw):
    """Adapt top-level tests to SQLAlchemy's class collector without altering their bodies."""
    tree = ast.parse(raw)
    tests = []
    support = []
    mappings = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            require(
                not node.decorator_list
                and not node.args.args
                and not node.args.posonlyargs
                and not node.args.kwonlyargs
                and not node.args.vararg
                and not node.args.kwarg,
                "unsupported test signature",
            )
            node.args.args = [ast.arg(arg="self")]
            tests.append(node)
        elif isinstance(node, (ast.Assign, ast.ClassDef)):
            mappings.append(node)
        else:
            support.append(node)
    require(tests and len({fn.name for fn in tests}) == len(tests), "missing or repeated test")
    setup = ast.parse("class TestContract:\n    pass")
    if mappings:
        # The upstream tests clear SQLAlchemy's registry after collection.
        # Construct the same model in each test's setup, after the reset.
        require(
            len(mappings) == 2
            and isinstance(mappings[0], ast.Assign)
            and len(mappings[0].targets) == 1
            and isinstance(mappings[0].targets[0], ast.Name)
            and mappings[0].targets[0].id == "Base"
            and isinstance(mappings[1], ast.ClassDef)
            and mappings[1].name == "Span",
            "unexpected mapping declaration",
        )
        init = ast.parse("def setup_method(self):\n    global Base, Span").body[0]
        init.body.extend(mappings)
        tests.insert(0, init)
    setup.body[-1].body = tests
    tree.body = support + setup.body
    output = ast.unparse(ast.fix_missing_locations(tree)).encode()
    require(ast.dump(ast.parse(output)) == ast.dump(tree), "contract AST changed")
    return output


def design(task):
    require(task["task_id"] == TASK and task["source"]["production_paths"] == [EVAL, OP])
    fixed = task["reference_files"]
    # Fault model: support ordinary operations but omit the predicate shorthand.
    target = b"is_comparison=True,\n            python_impl=python_impl,"
    require(fixed[OP].count(target) == 1, "different boolean adapter")
    return dict(
        units=[[OP], [EVAL]],
        checks=class_panel(_CHECKS).decode(),
        effect_witness="TestContract::test_combined",
        shortcut={EVAL: fixed[EVAL], OP: fixed[OP].replace(target, b"is_comparison=True,")},
        stages=[
            dict(
                path=OP,
                function="sqlalchemy.sql.operators.Operators.op",
                effect="operator preserves callable on the SQL expression",
                test="TestContract::test_produce",
            ),
            dict(
                path=EVAL,
                function="sqlalchemy.orm.evaluator.EvaluatorCompiler.visit_binary",
                effect="callable applied during expression evaluation",
                test="TestContract::test_consume",
            ),
        ],
    )


def prepare(private):
    spec = json.loads(MANIFEST.read_bytes())
    require(
        spec["candidate_index"] == 9988
        and spec["task_id"] == TASK
        and spec["origin"] == "sqlalchemy/sqlalchemy",
        "wrong history",
    )
    origin = next(s for s in sources.H_SOURCE_POOL if s["origin"] == spec["origin"])
    protocol = replace(contracts.PROTOCOL, design=design)
    with project_history(origin, True):
        inputs = h5_study.prepare(spec, private, protocol)
    checks = inputs[2]
    checks[h5_validation.BLIND] = class_panel(checks[h5_validation.BLIND])
    return spec, inputs, protocol


def inventory(spec, checks, runs):
    """Reject silently filtered calls even when pytest reports a zero exit."""
    expected = set()
    for name, raw in checks.items():
        classes = [
            node
            for node in ast.parse(raw).body
            if isinstance(node, ast.ClassDef) and node.name == "TestContract"
        ]
        require(len(classes) == 1, "missing contract class")
        for fn in classes[0].body:
            if isinstance(fn, ast.FunctionDef) and fn.name.startswith("test_"):
                expected.add(f"{name}::TestContract::{fn.name}")
    require(len(expected) == 17, "unexpected challenge count")
    for run in runs.values():
        calls = sorted(run["passed"] + run["failed"])
        require(
            calls == run["collected"]
            and len(calls) == len(set(calls))
            and run["failed"] == run["call_failures"]
            and expected <= set(calls)
            and key("sql-native", sorted(set(calls) - expected)) == spec["native_inventory"],
            "incomplete or different inventory",
        )


def assess(item, inputs, protocol, folder, seen):
    runs = contracts.read_controls(item, inputs, folder, seen)
    inventory(item, inputs[2], runs)
    report = dict(
        tests=len(runs["mask3"]["collected"]),
        independent=14,
        failures={name: len(r["failed"]) for name, r in runs.items()},
        observations=key(
            "sql-observations",
            {
                name: h5_validation.behavior_digest({k: v for k, v in r.items() if k != "output"})
                for name, r in runs.items()
            },
        ),
    )
    if runs["mask3"]["failed"]:
        return dict(report, state="reference_failed")
    if runs["alternative"]["failed"]:
        return dict(report, state="alternative_failed")
    proof = h5_study._replay(item, folder, inputs, protocol)
    return dict(
        report,
        state="verified_controls",
        tier=proof["decision"]["tier"],
        edition=proof["edition"]["edition_id"],
        mechanism=proof["decision"]["mechanism_id"],
    )


def run(private, output, replay=False):
    return verify(prepare(private), output, replay)


def verify(prepared, output, replay):
    item, inputs, protocol = prepared
    task, _, checks, _ = inputs
    policy = key(
        "sqlalchemy-discovery",
        [
            item,
            h5_validation.suite_id(task, checks),
            [
                digest(Path(p).read_bytes())
                for p in (__file__, h5_study.__file__, contracts.__file__, h5_validation.__file__)
            ],
        ],
    )
    if not replay:
        output.mkdir(mode=0o700, parents=True)
        h5_study.save(output / "plan.json", dict(policy=policy))
    require(json.loads((output / "plan.json").read_bytes()) == dict(policy=policy), "plan mismatch")
    seen = {}
    measurements = []
    for label in ("first", "second"):
        folder = output / label
        if not replay:
            contracts.execute(inputs, folder)
        measured = assess(item, inputs, protocol, folder, seen)
        measurements.append(measured)
    require(measurements[0] == measurements[1] and len(seen) == 12, "verification drift")
    report = dict(
        scope="discovery",
        admitted=0,
        agent_attempts=0,
        policy=policy,
        physical_runs=len(seen),
        receipts=key("sqlalchemy-receipts", seen),
        result=measurements[0],
    )
    if replay:
        require(
            encode(report) == encode(json.loads((output / "report.json").read_bytes())),
            "altered report",
        )
    else:
        h5_study.save(output / "report.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("private", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--replay", action="store_true")
    print(json.dumps(run(**vars(parser.parse_args())), sort_keys=True))
