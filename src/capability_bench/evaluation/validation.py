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


# Discovery checks intentionally do not call the matching or interpreter implementations.
def independent(graph, forbidden=None):
    """Augment one project at a time, preserving anchors."""
    from collections import deque

    answer = dict(graph.fixed)
    fixed = set(answer)
    owner = {v: k for k, v in answer.items()}
    edges = dict(graph.eligibility)
    for root in graph.projects:
        if root in fixed:
            continue
        queue = deque([root])
        predecessor = {}
        while queue:
            p = queue.popleft()
            for r in reversed(edges[p]):
                if r in predecessor or (p, r) == forbidden or owner.get(r) in fixed:
                    continue
                predecessor[r] = p
                if r in owner:
                    queue.append(owner[r])
                    continue
                while True:
                    k = predecessor[r]
                    old = answer.get(k)
                    answer[k] = r
                    owner[r] = k
                    if old is None:
                        break
                    r = old
                queue.clear()
                break
        if root not in answer:
            return None
    return {p: answer[p] for p in graph.projects}


def reference_state(data):
    from operator import add

    values = dict(data.initial)
    if any(abs(v) > 99 for v in values.values()):
        raise ValueError("Initial range")
    for op in data.operations:
        rhs = op.operand if op.op.endswith("_CONST") else values[op.operand]
        value = rhs if op.op.startswith("SET_") else add(values[op.target], rhs)
        if abs(value) > 99:
            raise ValueError("Intermediate range")
        values[op.target] = value
    return values


def quality(task, witness):
    from ..probes import Ordered, State, verify
    from ..randomness import canonical_json
    from ..schemas import PublicTask

    gates = {}
    try:
        d = task.data
        state = isinstance(d, State)
        public = task.render()
        if d.kind == "planning":
            from ..families.planning import prompt
            from ..oracles.planning import solve as search

            result = search(d.public())
            gates["projection"] = public == prompt(d.public())
            gates["reference"] = bool(
                result
                and witness
                and witness["plan"] == result["optimal"]
                and verify(d, canonical_json(witness["plan"]).decode()).reward
            )
            gates["alternatives"] = bool(
                result
                and all(verify(d, canonical_json(p).decode()).reward for p in result["sample"])
            )
            gates["negative"] = all(
                not verify(d, bad).reward for bad in ("[]", "{}", '["missing"]', "[")
            )
            if result:
                p = result["optimal"]
                gates["deletion"] = all(
                    not verify(d, canonical_json(p[:i] + p[i + 1 :]).decode()).reward
                    for i in range(len(p))
                )
            return _report(task, gates)
        elif state:
            from ..probes import STATE_RULES

            gates["projection"] = canonical_json(public) == canonical_json(
                {"initial": d.initial, "operations": d.operations, "instructions": STATE_RULES}
            )
            reference = reference_state(d)
        else:
            from ..families.constraints import RULES
            from ..probes import ORDER

            gates["projection"] = (
                type(public) is PublicTask
                and public.data == d.graph
                and public.instructions == RULES
                and public.output_schema
                == (
                    ORDER
                    if isinstance(d, Ordered)
                    else "Return a JSON object mapping every project to a resource."
                )
            )
            reference = independent(d.graph)
        gates["feasible"] = reference is not None

        def accepts(a):
            return verify(d, json.dumps(a)).reward == 1

        gates["reference"] = accepts(reference)
        gates["witness"] = accepts(witness)
        gates["nop"] = not verify(d, "").reward and not accepts({})
        if reference:
            k = next(iter(reference))
            value = reference[k]
            missing = reference.copy()
            del missing[k]
            extra = "__extra__"
            while extra in reference:
                extra += "_"
            gates["keys"] = not accepts(missing) and not accepts(reference | {extra: value})
            encoded = json.dumps(reference)
            adversarial = [
                "[]",
                "null",
                "{",
                encoded + " trailing",
                encoded + encoded,
                "{" + json.dumps(k) + ":" + json.dumps(value) + "," + encoded[1:],
                "[" * 1100 + "]" * 1100,
            ]
            gates["malformed"] = all(not verify(d, s).reward for s in adversarial)
            gates["types"] = all(
                not accepts(reference | {k: v}) for v in (None, False, True, [], {}, 1.5)
            )
            if state:
                initial = dict(d.initial)
                changed = next((p for p in initial if initial[p] != reference[p]), None)
                gates["independent"] = reference == witness
                gates["stale"] = (
                    changed is not None
                    and not accepts(reference | {changed: initial[changed]})
                    and not accepts(initial)
                )
                gates["off_by_one"] = not accepts(reference | {k: value + 1})
                gates["string"] = not accepts(reference | {k: str(value)})
            else:
                g = d.graph
                gates["unknown"] = not accepts(reference | {k: "__invalid__"})
                gates["independent"] = bool(witness) and (
                    set(witness) == set(g.projects)
                    and set(witness.values()) == set(g.resources)
                    and all(witness[p] in row for p, row in g.eligibility)
                    and all(witness[p] == v for p, v in g.fixed)
                )
                if len(reference) > 1:
                    second = g.projects[1]
                    gates["reuse"] = not accepts(reference | {k: reference[second]})
                    if isinstance(d, Ordered):
                        gates["order"] = not accepts(dict(reversed(list(reference.items()))))
                alt = None
                if reference != witness:
                    alt = reference
                else:
                    anchors = dict(g.fixed)
                    for p, row in g.eligibility:
                        if p not in anchors and len(row) > 1:
                            alt = independent(g, (p, reference[p]))
                            if alt:
                                break
                if alt:
                    gates["alternative"] = accepts(alt)
                if g.fixed:
                    from ..schemas import AllocationPayload

                    free = AllocationPayload.model_validate(g.model_dump() | {"fixed": ()})
                    wrong = independent(free, g.fixed[0])
                    if wrong:
                        gates["anchor"] = not accepts(wrong)
                if isinstance(d, Ordered):
                    from ..families.commitments import Action, Episode, step

                    reset = Episode()
                    bad = step(d, reset, Action(name="undo_last"))
                    gates["invalid"] = bool(bad.error and not bad.stack and len(bad.history) == 1)
                    s = reset
                    for v in reference.values():
                        s = step(d, s, Action(name="allocate", resource=v))
                    gates["transition"] = s.terminal == "success" and reset == Episode()
    except Exception as exc:
        gates["exception_" + type(exc).__name__] = False
    return _report(task, gates)


def _report(task, gates):
    ok = bool(gates) and all(gates.values())
    return ValidationReport(
        task_hash=task.task_hash,
        version="quality-v2",
        gates=tuple(gates.items()),
        status="accepted" if ok else "quarantined",
        reason="passed" if ok else ",".join(k for k, v in gates.items() if not v),
    )


def check_catalog(db):
    """Replay recipes and evidence. Fail closed on any mismatch."""
    from ..generation import candidates, encode
    from ..probes import Plan
    from ..randomness import digest

    manifests = db.execute("SELECT hash,plan,version,stage FROM manifest LIMIT 2").fetchall()
    if len(manifests) != 1 or manifests[0][2:] != ("generator-v2/quality-v2", "development"):
        raise ValueError("Unsupported or ambiguous catalog")
    manifest = manifests[0]
    if not manifest:
        raise ValueError("Incomplete catalog")
    plan = Plan.model_validate_json(manifest[1])
    chain = digest(["development", plan, "generator-v2/quality-v2"])
    n = 0
    for n, (key, reason, t) in enumerate(candidates(plan), 1):
        pos = n - 1
        row = db.execute(
            """SELECT cell,replicate,trial,seed,reason,structure,task_hash,
            prompt_hash,private,public FROM attempts WHERE pos=?""",
            (pos,),
        ).fetchone()
        if not row or row[:4] != key:
            raise ValueError("Attempt mismatch")
        chain = digest([chain, key, row[4], row[5:8]])
        if not t:
            if row[4] != reason or any(row[5:]):
                raise ValueError("Rejected attempt mismatch")
            continue
        prior = db.execute(
            "SELECT 1 FROM attempts WHERE structure=? AND pos<? LIMIT 1", (t.lineage_id, pos)
        ).fetchone()
        if row[4] != ("variant" if prior else "unique"):
            raise ValueError("Structure classification mismatch")
        if row[5:] != (
            t.lineage_id,
            t.task_hash,
            digest(t.render()),
            encode(t),
            encode(t.render()),
        ):
            raise ValueError("Task mismatch")
        cache = db.execute(
            "SELECT answer FROM oracle_cache WHERE key=?",
            (
                digest(
                    [
                        t.task_hash,
                        "planning-mask-1"
                        if t.data.kind == "planning"
                        else "matching-1/interpreter-1",
                        {"capacity": 1, "range": 99},
                    ]
                ),
            ),
        ).fetchone()
        answer = dict(json.loads(cache[0])) if cache else None
        report = quality(t, answer)
        saved = db.execute("SELECT status,report FROM validation WHERE pos=?", (pos,)).fetchone()
        if saved != (report.status, encode(report)):
            raise ValueError("Quality evidence mismatch")
    if chain != manifest[0] or n != db.execute("SELECT count(*) FROM attempts").fetchone()[0]:
        raise ValueError("Manifest mismatch")
    return dict(db.execute("SELECT status,count(*) FROM validation GROUP BY status"))


def eligible(db):
    from ..probes import Probe

    if not db.in_transaction:
        db.execute("BEGIN")
    check_catalog(db)
    for (raw,) in db.execute("""SELECT private FROM attempts JOIN validation USING(pos)
        WHERE reason='unique' AND status='accepted' ORDER BY pos"""):
        yield Probe.model_validate_json(raw)
