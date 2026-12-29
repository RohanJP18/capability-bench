"""Build staged features against a pinned real package tree."""

from experiments.full_application_rl.v13.local_generation_v3 import key, need, require
from tools import lg3_h11 as h11
from tools import lg3_h12 as h12


def assemble(origin, root, modules, stubs, solutions, requests, test_path, suite, *, label):
    spec, path = h12.project(origin)
    _, files = h11.src.sources.read_tree(path, spec["revision"])
    need(spec["license"] in files, "missing source license")
    code = {p: b for p, b in files.items() if h11.src.production(p, spec["roots"])}
    need(f"{root}/__init__.py" in code, "unexpected source root")
    names = [f"{root}/{part}.py" for part in modules]
    require(len(names) == len(stubs) == len(solutions) == len(requests) == 5, "incomplete workflow")
    require(len(set(names)) == 5 and not set(names) & code.keys(), "workflow path collision")
    code.update({p: body.encode() for p, body in zip(names, stubs, strict=True)})
    stages = []
    for i, name in enumerate(names):
        reference = dict(code)
        reference[name] = solutions[i].encode()
        task = h11.src.build(
            arm="preview",
            origin=origin,
            revision=spec["revision"],
            roots=spec["roots"],
            message=f"{label} {i + 1}",
            starter=code,
            reference=reference,
            suite=suite(i),
            changed=[test_path],
        )
        task["prompt"] = requests[i]
        task["id"] = key(
            "h11/task/v1",
            {k: v for k, v in task.items() if k not in {"id", "starter", "reference", "suite"}},
        )
        need(h11.report.visible_prompt(task["prompt"]), "unsafe public request")
        omission = dict(reference) | {names[i - 1]: stubs[i - 1].encode()} if i else None
        stages.append(
            dict(
                task=task,
                novel=[f"{test_path}::test_stage_{i + 1}"],
                protected=sorted(f"{test_path}::test_stage_{j + 1}" for j in range(i)),
                omission=omission,
            )
        )
        code = reference
    return stages


def prepare(root, candidate, source, stages):
    from tools import lg3_h14 as history

    proof = [dict(oracle=[], noop=[], omission=[]) for _ in stages]
    with h11.store.open_db(root) as vault:
        require(not h11.store.exists(vault, candidate, "stages"), "candidate already prepared")
        h11.store.put(vault, candidate, "source", source)
        h11.store.put(vault, candidate, "stages", stages)
        try:
            checks = history.qualify(stages, proof, set(), replay=False)
        except Exception:
            h11.store.put(vault, candidate, "partial_controls", proof)
            raise
        h11.store.put(vault, candidate, "controls", proof)
    return checks


def replay(root, candidate, source, stages):
    from tools import lg3_h13 as fairness
    from tools import lg3_h14 as history

    with fairness._readonly(root) as vault:
        require(
            h11.store.get(vault, candidate, "source") == source
            and h11.store.get(vault, candidate, "stages") == stages,
            "workflow source drift",
        )
        proof = h11.store.get(vault, candidate, "controls")
    return history.qualify(stages, proof, set(), replay=True)
