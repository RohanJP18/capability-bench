"""Discovery only. Verify a converter-to-setter dependency on the pinned attrs history."""

import argparse
import json
from dataclasses import replace
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    digest,
    encode,
    h5_discovery,
    h5_study,
    h5_validation,
    key,
    require,
)
from tools import lg3_h_contracts as contracts
from tools import lg3_h_environment as environment

TASK = "302a568c272513f6a2268c2949ce638ce1111d58726fef58621364e96b492dca"
MAKE, SETTERS = "src/attr/_make.py", "src/attr/setters.py"
MANIFEST = Path(__file__).with_suffix(".json")


_CHECKS = """from types import SimpleNamespace
import attr


def test_produce():
    owner, field = object(), object()
    convert = attr.Converter(lambda x, inst, name: (x, inst, name),
                             takes_self=True, takes_field=True)
    assert convert("box", owner, field) == ("box", owner, field)


def test_consume():
    # An independently callable adapter isolates setter behavior.
    class Adapter(attr.Converter):
        def __call__(self, value, instance, field):
            return (value, instance, field)

    owner = object()
    field = SimpleNamespace(converter=Adapter(str))
    got = attr.setters.convert(owner, field, "17")
    assert got == ("17", owner, field)


def test_combined():
    @attr.define
    class Bin:
        code = attr.field(converter=[
            str.strip, attr.Converter(lambda text, field: field.name + ":" + text,
                                     takes_field=True), str.upper
        ])

    item = Bin("aa")
    item.code = " bb "
    assert item.code == "CODE:BB"
"""


def spec():
    item = json.loads(MANIFEST.read_bytes())
    require(
        item["task_id"] == TASK
        and item["candidate_index"] == 1860
        and item["origin"] == "python-attrs/attrs"
        and item["production_paths"] == [MAKE, SETTERS],
        "different attrs repair",
    )
    return item


def design(task):
    require(task["task_id"] == TASK and task["source"]["production_paths"] == [MAKE, SETTERS])
    files = task["reference_files"]
    correct = b"return c(new_value, instance, attrib)"
    require(files[SETTERS].count(correct) == 1, "unexpected conversion hook")
    return dict(
        units=[[MAKE], [SETTERS]],
        stages=[
            dict(
                function="attr._make.Converter.__init__",
                path=MAKE,
                effect="callable that forwards requested converter context",
                test="test_produce",
            ),
            dict(
                function="attr.setters.convert",
                path=SETTERS,
                effect="context passed to the adapter during assignment",
                test="test_consume",
            ),
        ],
        checks=_CHECKS,
        shortcut={
            MAKE: files[MAKE],
            SETTERS: files[SETTERS].replace(correct, b"return c(new_value, instance, None)"),
        },
        effect_witness="test_combined",
    )


def preview(output):
    item = spec()
    task = h5_discovery.hydrate(item)
    public = h5_validation.public_task(task, item["request"], "advanced")
    output.mkdir(parents=True, mode=0o700)
    for p, raw in public["starter_files"].items():
        target = output / p
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as handle:
            handle.write(raw)
    (output / "TASK.md").write_text(public["prompt"] + "\n", encoding="utf-8")


def run(private, cache, output, replay=False):
    item = spec()
    protocol = replace(contracts.PROTOCOL, design=design)
    task, plan, checks, trees = h5_study.prepare(item, private, protocol)
    task = environment.support(task, cache)
    prepared = task, plan, checks, trees
    policy = key(
        "attrs-contract",
        [
            item,
            h5_validation.suite_id(task, checks),
            [digest(Path(x.__file__).read_bytes()) for x in (h5_study, contracts, environment)],
            digest(Path(__file__).read_bytes()),
        ],
    )
    if not replay:
        output.mkdir(mode=0o700, parents=True)
        h5_study.save(output / "plan.json", dict(policy=policy))
    require(json.loads((output / "plan.json").read_bytes()) == dict(policy=policy), "plan mismatch")
    seen = {}
    summaries = []
    for label in ("first", "second"):
        folder = output / label
        if not replay:
            contracts.execute(prepared, folder)
        measurement = contracts.assess(item, prepared, folder, seen)
        if measurement["state"] == "verified_controls":
            result = h5_study._replay(item, folder, prepared, protocol)
            measurement.update(
                edition=result["edition"]["edition_id"],
                mechanism=result["decision"]["mechanism_id"],
            )
        summaries.append(measurement)
    require(summaries[0] == summaries[1] and len(seen) == 12, "verification drift")
    report = dict(
        scope="discovery",
        admitted=0,
        agent_attempts=0,
        policy=policy,
        physical_runs=len(seen),
        receipts=key("attrs-receipts", seen),
        result=summaries[0],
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
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("preview").add_argument("output", type=Path)
    check = actions.add_parser("validate")
    for name in ("private", "cache", "output"):
        check.add_argument(name, type=Path)
    check.add_argument("--replay", action="store_true")
    args = vars(parser.parse_args())
    if args.pop("action") == "preview":
        preview(**args)
    else:
        print(json.dumps(run(**args), sort_keys=True))
