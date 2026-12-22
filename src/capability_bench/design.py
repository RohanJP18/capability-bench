"""Versioned, bounded design compiler. Historical v2 identities remain intact."""

import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .evaluation.validation import quality
from .families.state_tracking import explicit, generate
from .families.transforms import directional, mft, paired, rename
from .generation import candidates, describe, load
from .oracles.cache import solve
from .oracles.state_interpreter import execute
from .probes import Ordered, Probe, State, Tracking
from .randomness import derive_seed, digest
from .schemas import Record, Seed

ROOT = Path(__file__).resolve().parents[2]
IDS = ("gpt-6.1-sol", "gpt-6.2-sol")


CALIBRATION = "planning_calibration_d3_v1"
INTERFERENCE = "state_interference_d4_v1"
D4_DESIGN = "state_interference_v1"
D4_PUBLIC = ROOT / "results/m7d4-v1/proposed_discovery/public"
# Public byte identity and normalized dependency graph. No evaluator data at runtime.
D4 = (
    (
        "S1",
        44022,
        "7048244334bd80cd0e054eeddef7910a84fb035fddae3c36fb3fb29aea7efb2b",
        "85b7a3782f1b4ab8963ceefadf6082ddbe03721dce1e22991562e3b084e8030f",
    ),
    (
        "S2",
        44031,
        "bf9fa8834284d0cda1348fe4ba0c792dd7c98ce9ed16c9ebc71b00ad646b38e4",
        "6023fef9965c8f25c6f1e7e6530fd07e190d6be9005b20553185e716104a5dcf",
    ),
    (
        "S3",
        44033,
        "b1c1d86038a491e5ecc6e59bfc279e505a826fd8f1dd943eb886f723bb5866f5",
        "ef421109a4eedfc88711eb41a36a2fb6aebeb8b7a3ba7bfecf0beb7998b4887d",
    ),
    (
        "S4",
        44036,
        "30557c693969fbfb3f7456ba4f4464c933e1a3234b685bf4a62e181ecfc797fa",
        "71a0b3dec55666b565f7e7d003d9a6e4de3f41e46366cf441ffb907f0bd19564",
    ),
)
D3_DESIGN = "planning_calibration_v1"
D3_EVIDENCE = "4835c54098ef7bd95b84de91c266ce43d1b4ce352bdc6c8fc9ed92a0b16e5786"
# Accepted order, namespace, seed index, exact prompt, structure, optimal horizon.
D3 = {
    "Q1a": (
        "d3d",
        67,
        "97a2a19acf17dbff9231a9da14d54ee64ef654c251224f868aa40edb69f55d57",
        "8bc8501525d8cc98248b6064ace854c76ed446af5d90e927fb04c685214dea23",
        12,
    ),
    "Q2b": (
        "d3e",
        103,
        "29e6cf4bf6bb9a34c53f0379e651a242ec489b7d399279d6bb31f65e97204b99",
        "0707e883edf287e6be27fe2e8e61723f0a71a02d997976c9e7a4eb4ec3a87723",
        14,
    ),
    "Q3a": (
        "d3d",
        5,
        "589752809216b0ef6b5a76e541c4d3a0c4d284335875fa325210c97ac4e41d1e",
        "e5e1c928cc183151b4e2d55292cca7e5dd507d91b52fba1fa7b38616d0823832",
        17,
    ),
    "Q1b": (
        "d3d",
        149,
        "3898c1ba8c883edcd2e6e7011c365a393c7f85ed86b9340c4aa5969c1bd7e85c",
        "542b99e29008fbe37bfafc15157303fef4f12c5e985b65131976de68bcd77df8",
        12,
    ),
    "Q2a": (
        "d3d",
        14,
        "b7d087bda14e60971067a7b861a63697bb1dc639f5cf10e03f9af854a8b0aaba",
        "9e087c0b12cf724f0d36fa9017c844e5719542400d49563f9b49217020ecb517",
        14,
    ),
    "Q3b": (
        "d3e",
        274,
        "edc7c6cf94fde7aadc41d104c350b74f4677132a22928deab09d29d8022654e6",
        "e7648a2dd4efdef38bc9d6562c7ab3d65c9e65a7bd35f065b8598c7c7cc0f00b",
        20,
    ),
}


class Recipe(Record):
    stage: Literal[
        "development",
        "smoke",
        "screening",
        "confirmation",
        "followup",
        "planning_pilot",
        "planning_calibration_d3_v1",
        "state_interference_d4_v1",
    ]
    design: Literal[
        "planning_v1",
        "planning_calibration_v1",
        "state_interference_v1",
        "h3",
        "screen",
        "smoke",
        "held-state",
        "INV",
        "MFT",
        "DIR",
        "connectivity",
        "horizon",
        "reversibility",
        "explicit",
    ]
    master: Seed


def pattern(d):
    """Structural treatment key, ignoring concrete numeric values and presentation."""
    if d.kind == "planning":
        from .generation import structure

        return structure(d)
    if isinstance(d, State):
        groups = {}
        members = defaultdict(list)
        for k, _ in d.initial:
            e, _, a = k.partition(".")
            members[e].append(a)

        def ref(k):
            e, _, a = k.partition(".")
            return groups.setdefault(e, len(groups)), a

        ops = [
            (o.op, ref(o.target), ref(o.operand) if isinstance(o.operand, str) else None)
            for o in d.operations
        ]
        return digest(
            [
                d.kind,
                ops,
                [sorted(members[e]) for e in groups],
                sorted(sorted(v) for e, v in members.items() if e not in groups),
            ]
        )
    g = d.graph
    owners = {v: [] for v in g.resources}
    rows = dict(g.eligibility)
    anchored = dict(g.fixed)
    for i, k in enumerate(g.projects):
        for v in rows[k]:
            owners[v].append((i, anchored.get(k) == v))
    if isinstance(d, Ordered):
        # Resource columns are unordered. Their decision positions are not.
        return digest([d.kind, len(g.projects), d.reversible, sorted(owners.values())])
    unseen = set(g.projects)
    components = []
    while unseen:
        root = next(iter(unseen))
        if len(rows[root]) == 1 and len(owners[rows[root][0]]) == 1:
            components.append((1, str(int(root in anchored))))
            unseen.remove(root)
            continue
        p = root
        entry = rows[root][0]
        codes = []
        while p in unseen:
            if len(rows[p]) != 2:
                raise ValueError("Not a cycle")
            unseen.remove(p)
            exit_r = next(v for v in rows[p] if v != entry)
            codes.append("0" if p not in anchored else "1" if anchored[p] == entry else "2")
            if len(owners[exit_r]) != 2:
                raise ValueError("Not a cycle")
            p = next(g.projects[i] for i, _ in owners[exit_r] if g.projects[i] != p)
            entry = exit_r
        if p != root:
            raise ValueError("Open component")
        word = "".join(codes)
        flipped = word[::-1].translate(str.maketrans("12", "21"))
        components.append(
            (len(word), min(w[i:] + w[:i] for w in (word, flipped) for i in range(len(w))))
        )
    return digest([d.kind, sorted(components)])


def lineage(d):
    if d.kind == "planning":
        return pattern(d)
    if isinstance(d, State):
        # Concretized siblings inherit the dependent parent's lineage.
        return pattern(d)
    return digest([d.kind, len(d.graph.projects)])


def backward_slice(state: State):
    """One-based writes reaching any final register, plus longest path in writes."""
    needed = dict.fromkeys(dict(state.initial), 0)
    writes, refs = [], []
    longest = 0
    for i in range(len(state.operations), 0, -1):
        op = state.operations[i - 1]
        if op.target not in needed:
            continue
        writes.append(i)
        depth = needed.pop(op.target) + 1
        longest = max(longest, depth)
        if op.op.startswith("ADD"):
            needed[op.target] = depth
        if op.op.endswith("REF"):
            refs.append(i)
            needed[op.operand] = max(depth, needed.get(op.operand, 0))
    return tuple(reversed(writes)), tuple(reversed(refs)), longest


def consequential_writes(state: State):
    """Delete exactly one write per replay. Only the original trace is range bounded."""
    final = execute(state)
    changed = []
    for skip in range(1, len(state.operations) + 1):
        values = dict(state.initial)
        for i, op in enumerate(state.operations, 1):
            if i == skip:
                continue
            rhs = values[op.operand] if op.op.endswith("REF") else op.operand
            values[op.target] = rhs + (values[op.target] if op.op.startswith("ADD") else 0)
        if values != final:
            changed.append(skip)
    return tuple(changed)


def relevance(state: State):
    writes, refs, depth = backward_slice(state)
    changed = consequential_writes(state)
    n = len(state.operations)
    sets = sum(op.op.startswith("SET") for op in state.operations)
    return dict(
        operations=n,
        relevant=len(writes),
        relevant_refs=len(refs),
        depth=depth,
        overwrites=sets,
        overwrite_fraction=sets / n,
        dead_fraction=1 - len(writes) / n,
        consequential=len(changed),
        live_indices=writes,
        changed_indices=changed,
    )


def check_control(parent: State, control: State):
    """Check executed operands as well as snapshots, including overwritten values."""
    if parent.initial != control.initial:
        raise ValueError("Initial registers differ")
    left, right = [], []
    execute(parent, left)
    execute(control, right)
    for i, (op, literal) in enumerate(zip(parent.operations, control.operations, strict=True)):
        rhs = left[i][op.operand] if op.op.endswith("REF") else op.operand
        if (literal.target, literal.op, literal.operand) != (
            op.target,
            op.op.replace("_REF", "_CONST"),
            rhs,
        ):
            raise ValueError("Control operation mismatch")
    if left != right:
        raise ValueError("Numeric trajectories differ")


def h3_parents(master: int):
    """Predeclared stream. Counts are mutually exclusive, in first-failure order."""
    if master != 70401:
        raise ValueError("Unexpected H3 master")
    config = Tracking(id="S4", entities=16, steps=72, fraction=0.8)
    parents, indices = [], []
    seen = set()
    rejected = Counter()
    for index in range(2000):
        seed = derive_seed(master, "m7d-state", index)
        try:
            state = generate(config, seed)
        except OverflowError:
            rejected["range"] += 1
            continue
        except ValueError as exc:
            if str(exc) != "unchanged":
                raise
            rejected["unchanged"] += 1
            continue
        writes, refs, depth = backward_slice(state)
        if len(writes) < 40:
            rejected["writes"] += 1
        elif len(refs) < 30:
            rejected["references"] += 1
        elif depth < 10:
            rejected["depth"] += 1
        elif len(consequential_writes(state)) < 35:
            rejected["deletions"] += 1
        elif (structure := pattern(state)) in seen:
            rejected["duplicate"] += 1
        else:
            seen.add(structure)
            indices.append(index)
            cell = config.model_copy(update={"id": "S4" + "abcd"[len(parents)]})
            parents.append(Probe(config=cell, seed=seed, lineage_id=structure, data=state))
            if len(parents) == 4:
                break
    return parents, dict(attempts=index + 1, accepted=indices, rejected=dict(rejected))


def base_tasks(master):
    plan = load(ROOT / "configs/screen.yaml").model_copy(update={"master": master, "replicates": 1})
    tasks = {t.config.id: t for _, _, t in candidates(plan) if t}
    if set(tasks) != {f"{letter}{i}" for letter in "CDS" for i in range(1, 4)}:
        raise ValueError("Incomplete cells")
    return tasks


def variants(recipe):
    tasks = base_tasks(recipe.master)
    design = recipe.design
    for cell, t in tasks.items():
        d = t.data
        if design == "screen":
            yield t, d, "base"
        elif design == "smoke" and cell == "C1":
            yield t, mft()[0], "smoke"
        elif design == "INV":
            yield t, d, "base"
            for trial in range(64):
                other = rename(d, derive_seed(t.seed, "inv", trial))[0]
                if other != d and pattern(other) == pattern(d):
                    yield t, other, "renamed"
                    break
            else:
                raise ValueError("No distinct INV presentation")
        elif design in ("MFT", "DIR") and cell[1] == "1":
            index = "CDS".index(cell[0])
            if design == "MFT":
                yield t, mft()[index], "minimum"
            else:
                for v, tag in zip(directional()[index], ("before", "after"), strict=True):
                    yield t, v, tag
        elif design == "connectivity" and cell == "C2":
            for a in paired(t):
                yield t, a.data, "largest-" + str(describe(a.data)["largest"])
        elif design in ("horizon", "reversibility") and cell == "D2":
            for a in paired(t):
                dist = describe(a.data)["distance"]
                if design == "horizon" and not a.data.reversible:
                    yield t, a.data, f"distance-{dist}"
                if design == "reversibility":
                    yield t, a.data, f"{dist}-" + ("undo" if a.data.reversible else "locked")
        elif (design == "explicit" and isinstance(d, State)) or (
            design == "held-state" and cell in ("S2", "S3")
        ):
            controls = list(paired(t))
            traces = []
            for a, tag in zip(controls, ("constant", "dependent"), strict=True):
                trace = []
                execute(a.data, trace)
                traces.append(trace)
                yield t, a.data, tag
            if traces[0] != traces[1]:
                raise ValueError("Numeric trajectories differ")


@dataclass(frozen=True)
class Batch:
    recipe: Recipe
    tasks: tuple[Probe, ...]
    manifest: dict

    @property
    def fingerprint(self):
        return digest(self.manifest)

    def schedule(self):
        if self.recipe.design == "h3":
            # Adjacent constant/dependent rows. Reverse arm order across pairs and repeats.
            for pair in range(len(self.tasks) // 2):
                for attempt in range(2):
                    first = (pair + attempt) % 2
                    for arm in (first, 1 - first):
                        yield 2 * pair + arm, attempt
            return
        for position in range(len(self.tasks)):
            for attempt in range(self.manifest["repeats"]):
                yield position, attempt

    def jobs(self, models, protocol):
        if tuple(m.name for m in models) != IDS:
            raise ValueError("Unexpected models")
        if len(self.tasks) != len(self.manifest["rows"]):
            raise ValueError("Row count mismatch")
        fingerprint = digest(protocol)
        for position, attempt in self.schedule():
            row = self.manifest["rows"][position]
            for model in models[:: 1 if (attempt + row["position"]) % 2 == 0 else -1]:
                desc = dict(protocol=fingerprint, model=model, attempt=attempt, **row)
                yield self.tasks[position], model, desc


def h3_variants(parents):
    for parent in parents:
        control = explicit(parent.data)
        check_control(parent.data, control)
        yield parent, control, "constant"
        yield parent, parent.data, "dependent"


# Accepted candidate indices and exact public SHA-256 values. Never resample on drift.
PILOT = {
    "P1a": (7, "3d54351c6752fb445f1da6337e46b80938c28d66b3b52b421c73cdc499d34de3"),
    "P1b": (21, "c7954f90dd21efed204da9c0c45f7189ff59487b6e0f70636aca997bb2600aa1"),
    "P2a": (449, "2374cd06d418326a5fa595f5fe83f4f9ee09c03c9b29f7baabba0c083a09be09"),
    "P2b": (493, "004a4aaa384e79837d7ffb92c100fbe129326e6f21d1d4226cf85f37c8294a30"),
    "P3a": (5588, "7f4e2730363f74c20bbe8d94dac936600bf29512bc4de74f78e0fa4a55c4f04e"),
    "P3b": (6395, "13051d9bd1c066eb4520b37082a174908fd48be4642816c3de4935bf315062ca"),
}


def planning_variants():
    import hashlib

    from .generation import REGISTRY
    from .probes import PlanningCell

    for label, (index, sha) in PILOT.items():
        config = PlanningCell(id=label, level=label[:2])
        d = REGISTRY["planning"](config, index)
        task = Probe(config=config, seed=index, data=d, lineage_id=pattern(d))
        if hashlib.sha256(task.prompt_bytes()).hexdigest() != sha:
            raise ValueError("Changed planning prompt")
        yield task, d, "base"


def calibration_variants(frozen):
    import hashlib

    from .families.planning import RULES
    from .probes import Planning, PlanningCell

    if frozen is not None and len(frozen) != len(D3):
        raise ValueError("Partial calibration")
    for i, (label, (_, index, sha, signature, _)) in enumerate(D3.items()):
        if frozen is None:
            raw = (ROOT / "results" / "m7d3-v1" / "proposal" / (label + ".txt")).read_bytes()
            data = Planning.model_validate_json(raw.decode().removeprefix(RULES))
        else:
            data = frozen[i].data
            raw = frozen[i].prompt_bytes()
        task = Probe(
            config=PlanningCell(id=label, level=label[:2]),
            seed=index,
            data=data,
            lineage_id=signature,
        )
        if (
            task.prompt_bytes() != raw
            or hashlib.sha256(raw).hexdigest() != sha
            or pattern(data) != signature
        ):
            raise ValueError("Calibration inventory drift")
        yield task, data, "comparison" if label.endswith("a") else "challenge"


def interference_variants(frozen=None):
    """Import the reviewed public bytes once. Revalidate the complete stored Probe on restore."""
    if frozen is not None and len(frozen) != len(D4):
        raise ValueError("Incomplete interference inventory")
    for i, (cell, seed, sha, root) in enumerate(D4):
        if frozen is None:
            path = D4_PUBLIC / (cell + ".txt")
            if path.resolve() != path or path.stat().st_nlink != 1:
                raise ValueError("Redirected public input")
            raw = path.read_bytes()
        else:
            raw = frozen[i].prompt_bytes()
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError("Interference public prompt drift")
        obj = json.loads(raw)
        data = State.model_validate_json(json.dumps({k: obj[k] for k in ("initial", "operations")}))
        t = Probe(
            config=Tracking(id=cell, entities=16, steps=72, fraction=58 / 72),
            seed=seed,
            lineage_id=root,
            variant="dependent",
            data=data,
        )
        if (
            pattern(data) != root
            or t.prompt_bytes() != raw
            or (frozen is not None and frozen[i] != t)
        ):
            raise ValueError("Interference lineage or task drift")
        yield t, data, t.variant


def compile_batch(recipe, frozen=None):
    design = recipe.design
    required = {
        "smoke": "smoke",
        "screening": "screen",
        "confirmation": "held-state",
        "followup": "h3",
        "planning_pilot": "planning_v1",
        CALIBRATION: D3_DESIGN,
        INTERFERENCE: D4_DESIGN,
    }
    if (recipe.stage in required and design != required[recipe.stage]) or (
        design == "h3" and recipe.stage != "followup"
    ):
        raise ValueError("Design/stage mismatch")
    mode = "interactive" if design in ("horizon", "reversibility") else "static"
    tasks = []
    rows = []
    if design == D4_DESIGN:
        if recipe.stage != INTERFERENCE or recipe.master != 0:
            raise ValueError("Fixed interference inventory only")
        examples = interference_variants(frozen)
    elif design == D3_DESIGN:
        if recipe.stage != CALIBRATION or recipe.master != 0:
            raise ValueError("Fixed calibration only")
        examples = calibration_variants(frozen)
    elif design == "planning_v1":
        if recipe.stage != "planning_pilot" or recipe.master != 0:
            raise ValueError("Fixed planning inventory requires master 0")
        examples = planning_variants()
    elif design == "h3":
        parents, selection = h3_parents(recipe.master)
        if len(parents) != 4:
            raise ValueError(f"Insufficient H3 parents: {selection}")
        examples = h3_variants(parents)
    else:
        examples = variants(recipe)
    for parent, d, tag in examples:
        group = lineage(d if design in ("MFT", "smoke") else parent.data)
        if design == "DIR":
            group = digest(["DIR", d.kind])
        paired_design = design in (
            "h3",
            "INV",
            "DIR",
            "connectivity",
            "horizon",
            "reversibility",
            "explicit",
            "held-state",
        )
        pair = (
            digest([design, group, tag.split("-")[0] if design == "reversibility" else ""])
            if (paired_design)
            else None
        )
        t = parent.model_copy(update=dict(data=d, variant=tag, lineage_id=group, pair_id=pair))
        witness = solve(d)
        report = quality(t, witness)
        if report.status != "accepted":
            raise ValueError("Failed quality gates: " + report.reason)
        if isinstance(d, State):
            features = describe(d) | dict(registers=len(d.initial), operations=len(d.operations))
            if design in ("h3", D4_DESIGN):
                features.update(relevance(d))
                if (
                    features["registers"],
                    features["operations"],
                    features["overwrites"],
                    features["refs"],
                ) != (16, 72, 36, 58 if tag == "dependent" else 0):
                    raise ValueError("H3 grammar changed")
        elif isinstance(d, Ordered):
            features = dict(
                n=len(d.graph.projects),
                distance=describe(d)["distance"],
                reversible=d.reversible,
                action_cap=3 * len(d.graph.projects) + 2,
            )
        else:
            features = describe(d) if design not in ("smoke", "MFT") else {"solutions": 1}

        if design == D3_DESIGN:
            namespace, _, _, _, optimum = D3[parent.config.id]
            if len(witness["plan"]) != optimum:
                raise ValueError("Optimal horizon drift")
            features.update(optimal_length=optimum, namespace=namespace)
        prompt = t.prompt_bytes()
        if design in ("h3", D4_DESIGN) and len(prompt) > 4880:
            raise ValueError("H3 prompt exceeds reservation policy")
        if mode == "interactive":
            from .evaluation.scheduler import interactive_prompt
            from .families.commitments import Episode

            prompt = interactive_prompt(d, Episode()).encode()
        import hashlib

        rows.append(
            dict(
                position=len(rows),
                family=d.kind,
                cell=parent.config.id,
                task=t.task_hash,
                named=t.task_id,
                content=digest(d),
                prompt=hashlib.sha256(prompt).hexdigest(),
                structure=pattern(d),
                lineage=group,
                pair=pair,
                variant=tag,
                features=features,
                gates=digest(report),
                seed=str(t.seed),
                prompt_bytes=len(prompt),
            )
        )
        tasks.append(t)
    expected = {
        "planning_v1": 6,
        D3_DESIGN: 6,
        D4_DESIGN: 4,
        "h3": 8,
        "screen": 9,
        "held-state": 4,
        "smoke": 1,
        "INV": 18,
        "DIR": 6,
        "MFT": 3,
        "horizon": 3,
        "reversibility": 6,
        "connectivity": 3,
        "explicit": 6,
    }
    if len(tasks) != expected[design]:
        raise ValueError("Incomplete design")
    repeats = 2 if design in ("screen", "h3") else 1
    plan = dict(
        version="m7a-v1",
        recipe=recipe,
        models=IDS,
        mode=mode,
        repeats=repeats,
        jobs=len(rows) * len(IDS) * repeats,
        rows=rows,
        effort="medium",
        max_output=4096,
        timeout=120,
        tools="none",
        scoring="strict-v2",
        retries=0,
    )
    if design == "h3":
        plan.update(version="h3-v1", selection=selection, order="alternate-pair-repeat-v1")
    if design == "planning_v1":
        if len({r["structure"] for r in rows}) != 6:
            raise ValueError("Duplicate planning task")
        plan.update(version="planning-v1", scoring="recipe-replay-v1", order="alternate-model-v1")
    if design == D3_DESIGN:
        if len({r["structure"] for r in rows}) != 6:
            raise ValueError("Duplicate calibration")
        plan.update(
            version="planning-calibration-v1",
            scoring="recipe-replay-v1",
            order="alternate-model-v1",
            selection_evidence=D3_EVIDENCE,
        )
    if design == D4_DESIGN:
        if len({r["structure"] for r in rows}) != 4:
            raise ValueError("Duplicate interference structure")
        plan.update(
            version="state-interference-v1",
            order="alternate-model-v1",
            selection_evidence=digest(D4),
        )
    return Batch(recipe, tuple(tasks), plan)


def require_disjoint(batch, others):
    for old in others:
        for key in ("structure", "lineage", "task", "prompt"):
            if {r[key] for r in batch.manifest["rows"]} & {r[key] for r in old.manifest["rows"]}:
                raise ValueError("Split overlap: " + key)
