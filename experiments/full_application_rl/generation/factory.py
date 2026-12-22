"""Select a fixed family, project the public ticket and audit every authored repair mask."""

import copy
import importlib
import json

from experiments.coding_rl_v2.harness import finite, strict

from .. import sandbox
from ..core import Public, digest, raw, validate

SPLITS = {
    "scheduling": "train",
    "reconciliation": "train",
    "pipeline": "train",
    "inventory": "dev",
    "workflow": "test",
    "cache": "test",
}
COUNT = 168


def get(family, index, *, seed=8191):
    if family not in SPLITS or type(index) is not int or not 0 <= index < COUNT:
        raise ValueError("unknown task")
    module = importlib.import_module(f"{__package__}.{family}")
    t = module.build(index, seed=seed)
    validate(t["files"])
    if not (
        10 <= len(t["files"]) <= 50
        and len({e[0] for e in t["edits"]}) == 3 == len(t["edits"])
        and len({digest(q) for q in t["cases"]}) == len(t["cases"]) == len(t["expected"])
        and 12 <= len(t["cases"]) <= 32
    ):
        raise ValueError("invalid panel")
    return {
        **t,
        "family": family,
        "index": index,
        "split": SPLITS[family],
        "id": f"{family}-{index:03d}",
    }


def apply(t, mask):
    if type(mask) is not int or not 0 <= mask <= 8:
        raise ValueError("invalid mask")
    files = t["files"].copy()
    for j, (name, good, bad, alt) in enumerate(t["edits"]):
        if name not in files or len({good, bad, alt}) != 3:
            raise ValueError("defect")
        lines = files[name].splitlines()
        if lines.count(good) != 1:
            raise ValueError("ambiguous line")
        if mask == 8 or mask & (1 << j):
            lines[lines.index(good)] = alt if mask == 8 else bad
            files[name] = "\n".join(lines) + "\n"
    return files


def expose(t):
    return Public(
        t["ticket"], apply(t, 7), copy.deepcopy(t["cases"][:1]), copy.deepcopy(t["expected"][:1])
    )


def evaluate(expected, outputs):
    if len(outputs) != 9 or not expected or any(len(o) != len(expected) for o in outputs):
        raise ValueError("control dimensions")
    ref = [raw(x) for x in expected]
    rows = [[raw(x) for x in o] for o in outputs]
    diffs = [{j for j, v in enumerate(o) if v != ref[j]} for o in rows]
    bits = [1, 2, 4]
    isolated = [sorted(diffs[k].difference(*(diffs[j] for j in bits if j != k))) for k in bits]
    interactions = [
        (m, j)
        for m in (3, 5, 6, 7)
        for j in sorted(diffs[m])
        if all(rows[m][j] != rows[k][j] for k in bits)
    ]
    good = (
        not diffs[0]
        and not diffs[8]
        and all(diffs[1:8])
        and all(isolated)
        and 0 in diffs[7]
        and bool(interactions)
    )
    return dict(
        ok=good,
        isolated=isolated,
        interactions=interactions,
        fails=[sorted(d) for d in diffs],
        outputs=[digest(o) for o in outputs],
    )


# Authored source only. Never accepts an agent artifact. One container groups a small
# number of variants, with a new source directory and import table per configuration.
CONTROLS = r"""import json,sys,io,pathlib,runpy,contextlib
panel=json.load(sys.stdin)
for i,t in enumerate(panel):
    for j,files in enumerate(t["programs"]):
        d=pathlib.Path('/tmp')/f'{i}-{j}'
        d.mkdir()
        for k,v in files.items():
            (d/k).write_text(v)
            sys.modules.pop(k[:-3],None)
        sys.path.insert(0,str(d))
        buf=io.StringIO()
        sys.stdin=io.StringIO(t["stdin"])
        with contextlib.redirect_stdout(buf):
            runpy.run_path(str(d/'worker.py'),run_name="__main__")
        sys.path.pop(0)
        for k in files: sys.modules.pop(k[:-3],None)
        print(json.dumps(buf.getvalue()))
"""


def inspect_group(specs, seed=8191):
    if not 1 <= len(specs) <= 8:
        raise ValueError("group bound")
    tasks = [get(f, i, seed=seed) for f, i in specs]
    panel = [
        dict(
            programs=[apply(t, m) for m in range(9)],
            stdin="".join(raw(q) + "\n" for q in t["cases"]),
        )
        for t in tasks
    ]
    r = sandbox.launch(CONTROLS, panel, timeout=110)
    if r.returncode:
        raise RuntimeError("trusted control error " + r.stderr[-512:].decode(errors="replace"))
    wire = r.stdout.splitlines()
    if len(wire) != 9 * len(tasks):
        raise ValueError("missing controls")
    result = []
    for j, t in enumerate(tasks):
        outputs = []
        for line in wire[9 * j : 9 * j + 9]:
            payload = json.loads(line)
            outputs.append(
                [
                    json.loads(
                        data, object_pairs_hook=strict, parse_float=finite, parse_constant=finite
                    )
                    for data in payload.removesuffix("\n").split("\n")
                ]
            )
        assessment = evaluate(t["expected"], outputs)
        view = expose(t)
        result.append(
            dict(
                id=t["id"],
                family=t["family"],
                index=t["index"],
                split=t["split"],
                public=digest(vars(view)),
                private=digest(t),
                rules=digest(t["semantic"]),
                edit_profile=digest(t["edits"]),
                starter=digest(view.files),
                cases=len(t["cases"]),
                files=len(view.files),
                bytes=sum(len(b.encode()) for b in view.files.values()),
                **assessment,
            )
        )
    return result
