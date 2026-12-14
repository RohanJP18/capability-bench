import json

from ..families.base import Family
from ..schemas import OracleResult, TaskSpec, ValidationReport


def validate(task: TaskSpec, oracle: OracleResult, family: Family) -> ValidationReport:
    try:
        return _check_fixture(task, oracle, family)
    except Exception as exc:
        return ValidationReport(
            task_hash=task.task_hash,
            gates=(("fixture_checks", False),),
            status="quarantined",
            reason="validation_error_" + type(exc).__name__,
        )


def _check_fixture(task: TaskSpec, oracle: OracleResult, family: Family) -> ValidationReport:
    gates = {
        "identity": task.task_hash == oracle.task_hash,
        "feasible": oracle.status == "feasible",
    }
    if all(gates.values()) and oracle.solution is not None:
        witness = dict(oracle.solution)

        def accepted(answer):
            return bool(family.verify(task, json.dumps(answer)).reward)

        # Independent fixtures for the two orientations of the unanchored cycle.
        gates["reference"] = accepted(witness)
        gates["nop"] = not family.verify(task, "").reward
        for tail in ("DEF", "EFD"):
            answer = {f"P{i}": r for i, r in enumerate("BCA" + tail, 1)}
            gates[tail] = accepted(answer)
            gates["reuse_" + tail] = not accepted(answer | {"P6": answer["P4"]})
    ok = all(gates.values()) and "reference" in gates
    return ValidationReport(
        task_hash=task.task_hash,
        gates=tuple(gates.items()),
        status="accepted" if ok else "rejected" if oracle.status == "infeasible" else "quarantined",
        reason="passed" if ok else "fixture validation failed",
    )
