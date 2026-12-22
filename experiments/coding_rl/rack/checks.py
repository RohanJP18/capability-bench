"""Independent tiny truth, whole-worker checks and isolated verifier mutations."""

import inspect
from itertools import combinations, product

from .grader import Plan, _accept, oracle, verify
from .instances import TINY_COUNT, generate
from .starter import repair_mask, trusted


def _enumerate(case: dict) -> set[Plan]:
    """Try every start and slot, then test interval pairs without occupancy masks."""
    jobs = case["jobs"]
    horizon = 1 + max((job[1] for job in jobs), default=0)
    width = case["slots"]
    possible = product(range(horizon), range(width))
    valid = set()
    for plan in product(possible, repeat=len(jobs)):
        for (time, slot), (release, last, length, home) in zip(plan, jobs, strict=True):
            if not release <= time <= last + 1 - length:
                break
            if abs(2 * slot + 1 - width) != abs(2 * home + 1 - width):
                break
        else:
            for i, j in combinations(range(len(jobs)), 2):
                a, x = plan[i]
                b, y = plan[j]
                if x == y and a < b + jobs[j][2] and b < a + jobs[i][2]:
                    break
            else:
                valid.add(plan)
    return valid


def _json_plan(plan: Plan | None) -> list | None:
    return None if plan is None else [list(pair) for pair in plan]


def audit(task: dict) -> dict:
    seed, level = task["seed"], task["level"]
    mask = repair_mask(seed, level)
    reasons = []
    result = {"ok": False, "compared": 0, "alternative": 0, "mask": mask, "reasons": reasons}
    if task != generate(seed, level):
        reasons.append("generated_task_mismatch")
        return result
    example = task["public"]["example"]
    if not _accept(example["request"], example["answer"]):
        reasons.append("example_rejected")
    answers = [_json_plan(oracle(case)) for case in task["cases"]]
    if not verify(task, answers):
        reasons.append("oracle_rejected")
    for i, case in enumerate(task["cases"][:TINY_COUNT]):
        truth = _enumerate(case)
        chosen = oracle(case)
        if chosen not in (truth or {None}):
            reasons.append(f"oracle_mismatch_{i}")
        result["compared"] += 1
        for plan in truth:
            if plan != chosen:
                if _accept(case, _json_plan(plan)):
                    result["alternative"] += 1
                else:
                    reasons.append(f"alternative_rejected_{i}")
    if not result["alternative"]:
        reasons.append("no_alternatives")
    if verify(task, trusted(task, 0)):
        reasons.append("noop_accepted")
    if mask.bit_count() != level or not verify(task, trusted(task, mask)):
        reasons.append("repair_failed")
    if verify(task, [None, *answers[1:]]) or verify(task, answers[:-1]):
        reasons.append("invalid_accepted")
    result["ok"] = not reasons
    return result


def mutation_report() -> dict[str, bool]:
    """Run actual one-site changes to _accept. Never load code from task payloads."""
    case = {"slots": 3, "jobs": [[1, 2, 2, 0], [2, 3, 1, 0]]}
    impossible = {"slots": 1, "jobs": [[0, 0, 2, 0]]}
    checks = [
        (case, [[1, 0], [3, 0]], True),
        (case, [[1, 2], [2, 0]], True),
        (case, [[0, 0], [3, 0]], False),
        (case, [[2, 0], [2, 2]], False),
        (case, [[1, 1], [2, 0]], False),
        (case, [[1, 0], [2, 0]], False),
        (case, [[True, 0], [3, 0]], False),
        (case, [[1, 0]], False),
        (case, None, False),
        (impossible, None, True),
    ]
    defects = {
        "release": ("start < release", "False"),
        "deadline": ("start + duration - 1 > last", "False"),
        "mirror": ('slot not in (home, case["slots"] - 1 - home)', "False"),
        "overlap": ("(slot, tick) in occupied", "False"),
        "boolean_time": ("type(start) is not int", "not isinstance(start, int)"),
        "missing_job": ("len(answer) != len(jobs)", "False"),
        "false_null": ("return oracle(case) is None", "return True"),
        "reject_impossible": ("return oracle(case) is None", "return False"),
        "oracle_only": ("return True", "return tuple(map(tuple, answer)) == oracle(case)"),
    }
    if not all(_accept(request, answer) is want for request, answer, want in checks):
        raise AssertionError("unmodified grader failed the mutation controls")
    source = inspect.getsource(_accept)
    report = {}
    for name, (old, new) in defects.items():
        if source.count(old) != 1:
            raise AssertionError(f"ambiguous mutation site {name}")
        namespace = {"oracle": oracle}
        exec(compile(source.replace(old, new), f"<rack-mutant-{name}>", "exec"), namespace)
        mutant = namespace["_accept"]
        report[name] = any(mutant(request, answer) is not want for request, answer, want in checks)
    return report
