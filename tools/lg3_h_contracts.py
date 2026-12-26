"""Re-evaluate shared-only H repairs with independent contract tests, outside the pilot."""

import argparse
import json
from dataclasses import replace
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    digest,
    encode,
    h5_study,
    h5_validation,
    h6_study,
    h6_units,
    key,
    require,
)

TRACE = "boltons/tbutils.py"
TYPES, CORE = "src/click/types.py", "src/click/core.py"
MANIFEST = Path(__file__).with_suffix(".json")
CASES = {
    276: "75a9a705eab4251f88e2923750d4c04d849172b44c57fb975cd5b2a2d5a5d186",
    5348: "36ee5787e4f53b047f558200ae6ec463bb757d02453d5cc49d13b3c12a1f2362",
}

_TRACE_CHECKS = r"""from boltons.tbutils import ParsedException

HEADER = 'Traceback (most recent call last):\n  File "queue.py", line 9, in load\n'
LINES = ['    n = pending[', '        ~~~~~~~~', '        pos]', '        ^^^^']
TEXT = HEADER + '\n'.join(LINES) + '\nIndexError: queue'

def test_produce():
    tb = ParsedException.from_string(TEXT)
    assert tb.frames[0]['source_line_continuations'] == ['    pos]', '    ^^^^']

def test_consume():
    frame = dict(filepath='queue.py', funcname='load', lineno='9',
                 source_line='n = pending[', source_line_anchor='    ~~~~~~~~',
                 source_line_continuations=['    pos]', '    ^^^^'])
    assert ParsedException('IndexError', 'queue', [frame]).to_string() == TEXT

def test_combined():
    data = TEXT.replace('queue.py', 'scheduler.py')
    assert ParsedException.from_string(data.encode()).to_string() == data
"""

_CLICK_CHECKS = """import click
from click.testing import CliRunner

def test_produce():
    opt = click.Option(['--bin'], multiple=True, default=[(5, 'L')])
    assert opt.nargs == 2
    assert opt.type.types == [click.INT, click.STRING]

def test_consume():
    opt = click.Option(['--bin'], multiple=True, type=(int, str))
    ctx = click.Context(click.Command('sort'))
    assert opt.full_process_value(ctx, [('7', 'R')]) == ((7, 'R'),)

def test_combined():
    @click.command()
    @click.option('--bin', multiple=True, default=[(9, 'Q')])
    def sort(bin):
        click.echo(repr(bin))

    result = CliRunner().invoke(sort, ['--bin', '8', 'N'])
    assert result.exit_code == 0
    assert result.output.strip() == "((8, 'N'),)"
"""


def design(task):
    """Order the bits by data flow, independent of file order or definition order."""
    fixed = task["reference_files"]
    if task["task_id"] == CASES[276]:
        names, variants = h6_units.split(task["starter_files"][TRACE], fixed[TRACE])
        functions = ["ParsedException.from_string", "ParsedException.to_string"]
        require(sorted(names) == functions, "traceback functions changed")
        partials = [{TRACE: variants[1 << names.index(fn)]} for fn in functions]
        paths = [TRACE, TRACE]
        effects = ["continuation rows in parsed frame", "continuation rows in display"]
        checks = _TRACE_CHECKS
        # A formatter that prints only one continuation loses longer expressions.
        shortcut = {
            TRACE: fixed[TRACE].replace(
                b"for continuation in frame.get('source_line_continuations', ()):",
                b"for continuation in frame.get('source_line_continuations', ())[:1]:",
            )
        }
    else:
        require(task["task_id"] == CASES[5348], "unexpected repair")
        functions = ["click.types.convert_type", "click.core.Parameter.full_process_value"]
        paths = [TYPES, CORE]
        partials = [{p: fixed[p]} for p in paths]
        effects = ["inferred tuple arity", "typed repeated values at callback"]
        checks = _CLICK_CHECKS
        # A fix confined to outer lists still misses tuple defaults.
        shortcut = {
            CORE: fixed[CORE],
            TYPES: fixed[TYPES].replace(
                b"if isinstance(default, (tuple, list)):",
                b"if isinstance(default, list):",
            ),
        }
    require(any(fixed[p] != data for p, data in shortcut.items()), "shortcut did not change")
    return dict(
        units=[[p] for p in paths],
        partials=partials,
        stages=[
            dict(function=fn, path=p, effect=e, test=test)
            for fn, p, e, test in zip(
                functions, paths, effects, ["test_produce", "test_consume"], strict=True
            )
        ],
        effect_witness="test_combined",
        checks=checks,
        shortcut=shortcut,
    )


def catalog():
    specs = json.loads(MANIFEST.read_bytes())
    require(
        [(s["candidate_index"], s["task_id"]) for s in specs] == list(CASES.items()),
        "changed contract queue",
    )
    return specs


PROTOCOL = replace(h6_study.V6, catalog=catalog, design=design)


def execute(inputs, folder):
    task, _, checks, variants = inputs
    folder.mkdir(mode=0o700)
    for name, files in variants.items():
        result = h5_validation.execute(task, files, checks)
        h5_study.save(folder / (name + ".json"), result)


def read_controls(spec, inputs, folder, seen):
    task, _, checks, variants = inputs
    suite = h5_validation.suite_id(task, checks)
    runs = {}
    for name, files in variants.items():
        r = json.loads((folder / (name + ".json")).read_bytes())
        require(
            r["task_id"] == spec["task_id"]
            and r["tests_root"] == suite
            and r["tree_root"] == h5_validation._tree_root(files, task["starter_modes"]),
            "different control inputs",
        )
        require(r["run_id"] not in seen, "reused execution")
        require(
            type(r["elapsed_ns"]) is int and r["elapsed_ns"] > 0,
            "missing elapsed time",
        )
        seen[r["run_id"]] = key("contract-run", r)
        runs[name] = r
    require(
        len({r["tree_root"] for r in runs.values()}) == len(variants), "duplicate control source"
    )
    return runs


def summarize(runs):
    """Keep the failing reference visible even if all new stage checks succeed."""
    require(set(runs) == {"mask0", "mask1", "mask2", "mask3", "alternative", "shortcut"})
    collection = runs["mask3"]["collected"]
    require(collection and len(set(collection)) == len(collection), "invalid inventory")
    active = sorted(runs["mask3"]["passed"] + runs["mask3"]["failed"])
    require(
        len(active) == len(set(active)) and set(active) <= set(collection), "invalid call results"
    )
    blind = {n for n in collection if n.startswith(h5_validation.BLIND + "::")}
    stage = [h5_validation.STAGE + "::test_" + s for s in ("produce", "consume", "combined")]
    require(blind and blind.union(stage) <= set(active), "missing or skipped contract check")
    failed = {}
    for name, r in runs.items():
        require(
            r["collected"] == collection
            and sorted(r["passed"] + r["failed"]) == active
            and r["failed"] == r["call_failures"]
            and r["exit_code"] == int(bool(r["failed"]))
            and r["state"] == ("failed" if r["failed"] else "passed"),
            "invalid or incomplete call evidence",
        )
        failed[name] = set(r["failed"])
    masks = [failed[f"mask{i}"] for i in range(4)]
    isolated = all(
        (stage[bit] in failures) == (not (mask & (1 << bit)))
        for mask, failures in enumerate(masks)
        for bit in range(2)
    )
    joint = all((stage[2] in failures) == (mask != 3) for mask, failures in enumerate(masks))
    return dict(
        tests=len(active),
        skipped=len(collection) - len(active),
        independent=len(blind),
        isolated=isolated,
        joint=joint,
        failures={name: len(f) for name, f in failed.items()},
        reference_challenge_failures=len(masks[3] & blind),
        reference_regressions=len(masks[3] - masks[0]),
        shortcut_challenge_failures=len(failed["shortcut"] & blind),
        outcomes=key(
            "h-contract-results",
            {
                name: h5_validation.behavior_digest({k: v for k, v in r.items() if k != "output"})
                for name, r in runs.items()
            },
        ),
    )


def assess(spec, inputs, folder, seen):
    runs = read_controls(spec, inputs, folder, seen)
    report = summarize(runs)
    if runs["mask3"]["failed"]:
        return dict(report, state="reference_failed")
    if runs["alternative"]["failed"]:
        return dict(report, state="alternative_failed")
    task, plan, checks, _ = inputs
    result = h5_study.compile_proof(task, spec, plan, runs, h5_study._authors(spec), checks)
    require(report["joint"] and report["isolated"], "incomplete dependency")
    return dict(report, state="verified_controls", tier=result["decision"]["tier"])


def run(private, output, replay=False):
    """Persist the full queue before execution, with no pilot or dispatch authority."""
    specs = catalog()
    inputs = [h5_study.prepare(spec, private, PROTOCOL) for spec in specs]
    plan = dict(
        manifest=digest(MANIFEST.read_bytes()),
        driver=digest(Path(__file__).read_bytes()),
        suites=[h5_validation.suite_id(t, c) for t, _, c, _ in inputs],
    )
    if replay:
        require(json.loads((output / "plan.json").read_bytes()) == plan, "plan mismatch")
    else:
        output.mkdir(mode=0o700, parents=True)
        h5_study.save(output / "plan.json", plan)
    seen = {}
    records = []
    for spec, prepared in zip(specs, inputs, strict=True):
        index = spec["candidate_index"]
        passes = []
        for label in ("first", "second"):
            folder = output / f"{index}-{label}"
            if not replay:
                execute(prepared, folder)
            passes.append(assess(spec, prepared, folder, seen))
        require(passes[0] == passes[1], "controls did not reproduce")
        records.append(dict(index=index, origin=spec["origin"], **passes[0]))
    report = dict(
        scope="discovery",
        admitted=0,
        agent_attempts=0,
        physical_runs=len(seen),
        receipts=key("contract-receipts", seen),
        plan=key("contract-plan", plan),
        records=records,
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
    parser.add_argument("private", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--replay", action="store_true")
    print(json.dumps(run(**vars(parser.parse_args())), sort_keys=True))
