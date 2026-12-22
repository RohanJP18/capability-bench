"""Trusted generation checks. Submitted programs are never loaded in this process."""

import builtins
from functools import lru_cache
from types import ModuleType

from .oracle import accepted_answers


@lru_cache(maxsize=96)
def _compile(source, name):
    return compile(source, name, "exec", optimize=0)


def _solver(files):
    modules = {}

    def load(name, *args):
        path = name + ".py"
        if path not in files:
            return builtins.__import__(name, *args)
        if name not in modules:
            module = modules[name] = ModuleType(name)
            module.__dict__["__builtins__"] = {**vars(builtins), "__import__": load}
            exec(_compile(files[path], path), module.__dict__)
        return modules[name]

    return load("worker").solve


def _judge(source):
    namespace = {}
    exec(_compile(source, "judge.py"), namespace)
    return namespace


def _matches(answer, options):
    if type(answer) is not list or len(answer) != len(options):
        return False
    for proof, allowed in zip(answer, options, strict=True):
        if proof is None:
            if None not in allowed:
                return False
        elif (
            type(proof) is not list
            or len(proof) != 2
            or any(type(x) is not int for x in proof)
            or tuple(proof) not in allowed
        ):
            return False
    return True


def _accepts(check, request, answer):
    try:
        check(request, answer)
    except AssertionError:
        return False
    return True


def inspect_repairs(task, inject):
    judge = _judge(task["judge"])
    batch = judge["cases"]()
    exhaustive = [accepted_answers(req, task["rules"]) for req in batch]
    defects = task["defects"]
    full = (1 << len(defects)) - 1
    masks = {}
    reasons = []
    alternate = _solver(task["alternative"])
    for i, (req, answers) in enumerate(zip(batch, exhaustive, strict=True)):
        proposal = alternate(req)
        if not (_matches(proposal, answers) and _accepts(judge["check"], req, proposal)):
            reasons.append(f"alternate disagrees at {i}")

    for mask in range(full + 1):
        residual = [d for j, d in enumerate(defects) if mask & (1 << j)]
        files = inject(task["reference"], residual)
        if mask == full and files != task["starter"]:
            raise ValueError("fault composition drift")
        solve = _solver(files)
        failures = []
        for i, (req, answers) in enumerate(zip(batch, exhaustive, strict=True)):
            reply = solve(req)
            exact = _matches(reply, answers)
            if exact != _accepts(judge["check"], req, reply):
                reasons.append(f"judge disagrees at mask {mask}, case {i}")
            if not exact:
                failures.append(i)
        masks[str(mask)] = failures
        if bool(mask) != bool(failures):
            reasons.append(f"unexpected failure set for mask {mask}")

    isolated = {}
    for j, name in enumerate(defects):
        failed = masks[str(1 << j)]
        if failed:
            other = {i for k in range(len(defects)) if k != j for i in masks[str(1 << k)]}
            isolated_case = next((i for i in failed if i not in other), None)
            if isolated_case is None:
                reasons.append(f"no unique singleton witness for {name}")
            else:
                isolated[name] = isolated_case

    synergy = set(masks[str(full)]).difference(*(masks[str(i)] for i in range(full)))
    return {
        "ok": not reasons,
        "reasons": reasons,
        "compared": len(batch),
        "witnesses": isolated,
        "masks": masks,
        "interaction": bool(synergy) and full > 1,
        "coupled": sorted(synergy) if full > 1 else [],
    }


def inspect_validator(task):
    """Recompile each altered grader and require a concrete misclassification."""
    source = task["judge"]
    judge = _judge(source)
    fixtures = []
    for req in judge["cases"]():
        options = accepted_answers(req, task["rules"])
        valid = [None if None in s else list(min(s)) for s in options]
        fixtures.append((req, valid, True))
        fixtures.append((req, [*valid, None], False))
        for i, witnesses in enumerate(options):
            candidates = [None, [0, -1], [1, -1], [0, req["zone"][0]], [0, 999]]
            if None not in witnesses:
                candidates.extend(list(w) for w in sorted(witnesses))
                node, domain = min(witnesses)
                candidates.append([node, float(domain)])
            for candidate in candidates:
                trial = valid.copy()
                trial[i] = candidate
                fixtures.append((req, trial, _matches(trial, options)))
    if not all(_accepts(judge["check"], r, a) == valid for r, a, valid in fixtures):
        raise ValueError("fixture and judge disagree")
    mutations = {
        "strict_limit": ("<= cap[1]", "< cap[1]"),
        "ignore_memory": ("and pair[1] + reserve[1] <= cap[1]", ""),
        "ignore_reserve": ("pair[1] + reserve[1]", "pair[1]"),
        "allow_floats": ("type(x) is int", "isinstance(x, (float, int))"),
        "unchecked_rejection": ("assert not _fits(limit[host], base, extra)", "pass"),
        "drop_final_spans": ("for key, start in opened.items():", "for key, start in ():"),
        "reject_other_zones": ("source in domain", "False"),
        "floor_surge": ("1 + (cpu * SURGE - 1) // 100", "cpu * SURGE // 100"),
        "late_expiration": ("expirations[0][0] <= now", "expirations[0][0] < now"),
        "same_gateway_drain": ("DRAIN_ON_REFRESH or", "True or"),
    }
    caught = {}
    for name, (old, new) in mutations.items():
        if old not in source:
            raise ValueError(f"missing mutation site {name}")
        altered = _judge(source.replace(old, new))["check"]
        caught[name] = any(_accepts(altered, r, a) != valid for r, a, valid in fixtures)
    return caught
