"""Generate public staged development tickets by measured dependency depth."""

import argparse
import json

from experiments.full_application_rl.v13.local_generation_v3 import h7_horizon, h7_trials, key, need
from tools import lg3_h7_construction, lg3_h7_panel, lg3_h7_protocol, lg3_h7_ranges


def catalog():
    cases, missing = lg3_h7_panel.collect()
    need(not missing, "unavailable original controls")
    return [
        *cases,
        *lg3_h7_construction.cases(),
        *lg3_h7_protocol.cases(),
        *lg3_h7_ranges.cases(clarified=True),
    ]


def generate(cases, *, preview=False, **options):
    selected, stats = h7_horizon.select(cases, **options)
    output = []
    for case in selected:
        plan = h7_trials.manifest(case, "C", 1, "smoke")
        entry = dict(
            id=plan["task"],
            origin=plan["origin"],
            starter=plan["starter"],
            stages=len(plan["steps"]),
            depth=h7_horizon.depth(len(case.stages), case.dependencies),
            seconds=plan["seconds"],
        )
        if preview:
            entry["requests"] = plan["steps"]
            entry["cost"] = plan["cost"]
        output.append(entry)
    return dict(
        selection=key("h7-horizon", [options, [x["id"] for x in output]]),
        parameters=options,
        coverage=stats,
        tasks=output,
    )


def experiment(*, replay):
    from experiments.full_application_rl.v13.local_generation_v3 import h7_panel, require
    from tools.lg3_h7_trials import solve

    (base,) = lg3_h7_construction.cases()
    require(
        base.task_id == "55c160f16613d3fcff0c1401369ca03754f9890c6e66f1d365f158e3062f7144",
        "different source edition",
    )
    cases = [h7_horizon.compile_case(base, stages=4, dependency_depth=k) for k in (3, 4)]
    need(all(c and c.native_binding for c in cases), "no eligible source grouping")
    root = lg3_h7_panel.ROOT / "horizon"
    need(not replay or root.is_dir(), "no recorded depth study")
    plans = [h7_trials.manifest(c, "C", 1, "smoke") for c in cases]
    require(
        h7_trials.ticket(plans[0], 4) == h7_trials.ticket(plans[1], 4), "different final contract"
    )
    with h7_panel.exclusive(root):
        lg3_h7_panel.freeze_pilot(root, plans, replay=replay)
        rows = []
        summary = []
        for case, plan in zip(cases, plans, strict=True):
            if not replay:
                lg3_h7_panel.capacity(root, sum(map(len, case.files.values())))
            row = h7_trials.perform(root, case, "C", 1, None if replay else solve)
            require(row["plan"] == plan, "changed grouping")
            rows.append(row)
            summary.append(
                dict(
                    task=case.task_id,
                    depth=h7_horizon.depth(4, case.dependencies),
                    endpoints=list(case.native_binding.endpoints),
                    diagnostics=h7_horizon.diagnostics([row]),
                    result=h7_trials._stats([row]),
                )
            )
            if not replay:
                need(
                    row["outcome"] not in ("unscored", "infrastructure"), "inspect experimental run"
                )
        h7_trials.report(rows)
        return dict(
            study=key("h7-depth-study", plans), lineages=1, qualified=False, variants=summary
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", choices=("run", "replay"))
    parser.add_argument("--stages", type=int, choices=(3, 4, 5))
    parser.add_argument("--min-depth", type=int)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--coalesce", action="store_true")
    options = vars(parser.parse_args())
    mode = options.pop("experiment")
    if mode:
        if options != {
            "stages": None,
            "min_depth": None,
            "count": 20,
            "seed": 7,
            "preview": False,
            "coalesce": False,
        }:
            parser.error("fixed depth comparison takes no selection options")
        result = experiment(replay=mode == "replay")
    else:
        if options["stages"] is None or options["min_depth"] is None:
            parser.error("provide --stages and --min-depth")
        result = generate(catalog(), **options)
    print(json.dumps(result, indent=2, sort_keys=True))
