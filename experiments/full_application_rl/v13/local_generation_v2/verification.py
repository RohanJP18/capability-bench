"""LG2 private grading and transfer reducers. No public or self-authorizing runner.

The independent lane supplies verify(role, purpose, canonical_bytes) -> actor and a
restricted run(request, workspace) -> raw receipt. Both adapters authenticate their
local ledger, scope, approvals and raw child bytes before returning. Replay replaces
run with the exact ordered ledger reader. No private record here is an export.
"""

import ast
import json
import multiprocessing
import re
import secrets
import sqlite3
from bisect import bisect_left
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from dataclasses import replace
from textwrap import dedent
from time import monotonic

from .. import attacks, benchmark, capabilities, partition
from .. import verification as c05
from ..local_generation import diversity, runtime
from ..local_generation.oracle import unframe
from ..local_generation.sources import Source, decode, encode, require, safe, sha
from . import intake, tracing


def key(domain, payload):
    return sha(encode(["lg2", domain, payload]))


def _id(value):
    require(type(value) is str and re.fullmatch("[a-f0-9]{64}", value), "invalid ID")
    return value


def _schema(row, fields):
    require(type(row) is dict and set(row) == set(fields.split()), "wrong fields")


def _actor(verify, role, purpose, payload):
    if verify is None:
        raise LookupError("missing independent custody")
    actor = verify(role, purpose, encode(payload))
    require(type(actor) is str and actor.strip() == actor and actor, "unverified evidence")
    return actor


def _tree(files):
    require(type(files) is dict and files)
    require(len({path.casefold() for path in files}) == len(files))
    return key("tree", [[safe(p), "100644", sha(t.encode())] for p, t in sorted(files.items())])


def _panels(lock):
    _schema(
        lock,
        "task source role origin ticket producer environment program production suite spec peer",
    )
    for field in ("task", "source", "ticket", "producer", "environment", "program"):
        _id(lock[field])
    require(lock["role"] in ("train", "dev", "sealed") and lock["origin"] in ("H", "B", "D"))
    for field in ("production", "suite"):
        values = lock[field]
        require(
            values and len(set(values)) == len(values) and all(type(v) is str and v for v in values)
        )
    spec = lock["spec"]
    _schema(
        spec,
        "requirements invariant domain pool boundaries public seed "
        "challenge_seed preserve expected declared",
    )
    require(encode(spec) == encode(lock["peer"]), "independent derivations disagree")
    for field in ("requirements", "invariant", "domain"):
        _id(spec[field])
    for field in ("seed", "challenge_seed"):
        require(type(spec[field]) is int)
    names = spec["declared"]
    require(names == sorted(set(names)))
    for name in names:
        unframe(["exception", name], declared=names)
    inputs = {}
    for x in spec["pool"]:
        unframe(x)
        inputs[key("input", x)] = x
    require(len(inputs) == len(spec["pool"]) and set(inputs) == set(spec["expected"]))
    for value in spec["expected"].values():
        unframe(value, declared=names)
    q, c = c05.partition_cases(
        list(inputs),
        spec["public"],
        spec["boundaries"],
        seed=spec["seed"],
        challenge_seed=spec["challenge_seed"],
    )
    kept = set(spec["preserve"])
    require(len(kept) == len(spec["preserve"]) >= 2 and kept <= set(q + c))
    return [
        [name, [[i, inputs[i]] for i in cases]]
        for name, cases in (("public", spec["public"]), ("qualification", q), ("challenge", c))
    ]


def _variant(row, lock, base):
    _schema(row, "label files witness proof")
    _id(row["proof"])
    files = row["files"]
    require(files.keys() == base.keys() and set(lock["production"]) <= files.keys())
    changed = [p for p in files if files[p] != base[p]]
    require(set(changed) <= set(lock["production"]))
    for path in lock["production"]:
        ast.parse(files[path])
    return _tree(files)


def _prepare(lock, variants, sealed):
    panels = _panels(lock)
    base = variants[2]["files"]
    reference = variants[0]["files"]
    units = sorted(p for p in base if base[p] != reference[p])
    low, high = {"H": (1, 3), "B": (1, 1), "D": (2, 3)}[lock["origin"]]
    require(low <= len(units) <= high)
    masks = range(1, 2 ** len(units) - 1)
    labels = [
        "reference",
        "alternate",
        "starter",
        "nop",
        "public_only",
        "boundary",
        "error",
        "shape",
        *(f"mask{n}" for n in masks),
        "overfit",
    ]
    require([v["label"] for v in variants] == labels)
    _schema(sealed, "task profile salt items")
    require(sealed["task"] == lock["task"] and sealed["profile"] == lock["program"])
    salt = _id(sealed["salt"])
    require([item[0] for item in sealed["items"]] == ["unseen", "unseen_alternate"])
    tokens = [_id(t) for _, _, t in sealed["items"]]
    require(len({_id(b) for _, b, _ in sealed["items"]}) == 2)
    private = {case for _, rows in panels[1:] for case, _ in rows} - set(lock["spec"]["preserve"])
    for i, row in enumerate(variants):
        tree = _variant(row, lock, base)
        if i == 3:
            require(base == row["files"] and row["witness"] == variants[2]["witness"])
        else:
            tokens.append(key("equality", [salt, tree]))
        require(row["witness"] is None if i < 2 else row["witness"] in private)
    require(len(tokens) == len(set(tokens)), "duplicate repair")
    for n in masks:
        patch = {p: reference[p] for j, p in enumerate(units) if n & (1 << j)}
        require(variants[7 + n]["files"] == base | patch, "wrong subset")
    return panels


class _Hold(Exception):
    """The raw execution cannot establish a behavioral result."""


def _fresh(seen, nonce):
    require(type(nonce) is str and re.fullmatch("[a-f0-9]{32}", nonce))
    require(nonce not in seen, "physical replay")
    seen.add(nonce)


def _native(raw, request, lock, files, verify):
    """Resolve authenticated sidecars. Derive the ordinary and controller rows independently."""
    resolve = getattr(verify, "native", None)
    if not callable(resolve):
        raise LookupError("missing independent F3 evidence")
    receipts = resolve(deepcopy(raw))
    require(type(receipts) in (list, tuple) and len(receipts) == 2)
    hashes = {path: sha(text.encode()) for path, text in files.items()}
    suite = list(dict.fromkeys(node.partition("::")[0] for node in lock["suite"]))
    canonical = []
    for receipt, (nonce, labels) in zip(receipts, raw["native"], strict=True):
        _schema(receipt, "request request_id data wall")
        q, data = receipt["request"], receipt["data"]
        expected = dict(
            study=_id(q["study"]),
            domain="native",
            source=lock["source"],
            files=hashes,
            tree=request["tree"],
            variant=sha(encode(hashes)),
            mask=-1,
            repeat=request["repeat"],
            nonce=nonce,
            producer=lock["producer"],
            marker=request["repeat"] == 0,
            suite=suite,
            selectors=lock["suite"],
            production=sorted(lock["production"]),
            donors=None,
            base=runtime.sandbox.BASE,
            wheels=runtime.WHEELS,
            edge=None,
            inputs=[],
            trace=False,
        )
        require(encode(q) == encode(expected) and key("native", expected) == receipt["request_id"])
        legacy = "source nonce repeat trace marker files suite production variant base wheels"
        runtime._protocol(dict(receipt, request={k: q[k] for k in legacy.split()}))
        tracing.envelope(q, data)
        require(receipt["wall"] <= 155_000_000_000 and len(encode(data)) < 8 << 20)
        require(data["nodes"] == lock["suite"] and set(data["imports"]) <= set(lock["production"]))
        intake._phases(data, lock["suite"])
        calls = [r for r in data["rows"] if r[1] == "call"]
        require(all(r[2] in ("passed", "failed") for r in data["rows"]))
        for _, _, outcome, reason, _ in calls:
            if outcome == "failed":
                require(reason[3].strip(), "missing assertion diagnostic")
        require(
            [[n, "pass" if outcome == "passed" else "fail"] for n, _, outcome, _, _ in calls]
            == labels
        )
        canonical.append([q["study"], data["imports"], data["rows"]])
    require(encode(canonical[0]) == encode(canonical[1]), "contradictory native panels")
    return canonical[0]


def _observe(raw, request, lock, files, verify, seen):
    if raw is None:
        raise _Hold("missing physical receipt")
    _schema(raw, "request actor nonce startup panels native")
    require(encode(raw["request"]) == encode(request))
    require(_actor(verify, "runner", "physical", raw) == raw["actor"])
    _fresh(seen, raw["nonce"])
    startup, compile_status, import_status = raw["startup"]
    _fresh(seen, startup)
    if (compile_status, import_status) != ("compiled", "imported"):
        raise _Hold("unavailable startup")
    values = {}
    for (name, nonce, actual), (expected, cases) in zip(
        raw["panels"], request["panels"], strict=True
    ):
        require(name == expected)
        _fresh(seen, nonce)
        for (token, case, value), (wanted, _) in zip(actual, cases, strict=True):
            _fresh(seen, token)
            require(case == wanted)
            unframe(value, declared=lock["spec"]["declared"])
            values[case] = value
    require(len(raw["native"]) == 2)
    for nonce, rows in raw["native"]:
        _fresh(seen, nonce)
        require([node for node, _ in rows] == lock["suite"])
        if any(status not in ("pass", "fail") for _, status in rows):
            raise _Hold("native inventory incomplete")
    native = raw["native"][0][1]
    require(encode(native) == encode(raw["native"][1][1]), "native disagreement")
    return [values, native], _native(raw, request, lock, files, verify)


def _grade(state, row, purpose, verify, run, seen, inventory):
    """One variant, two independent five-domain grades. No answer bytes in requests."""
    lock = state["lock"]
    request = dict(
        control=state["control"],
        task=lock["task"],
        role=lock["role"],
        producer=lock["producer"],
        source=lock["source"],
        environment=lock["environment"],
        program=lock["program"],
        tree=_tree(row["files"]),
        label=row["label"],
        purpose=purpose,
        panels=state["panels"],
        suite=lock["suite"],
        parents=state["parents"],
    )
    vectors = []
    for repeat in range(2):
        nonce = run.nonce_for_replay() if isinstance(run, _Ledger) else secrets.token_hex(16)
        _fresh(seen, nonce)
        req = request | dict(repeat=repeat, nonce=nonce)
        try:
            raw = run(deepcopy(req), row["files"].copy())
        except OSError:
            raw = dict(request=req, missing="infrastructure")
        if raw is None:
            raw = dict(request=req, missing="receipt")
        state["grades"].append(deepcopy(raw))
        if type(raw) is dict and set(raw) == {"request", "missing"}:
            require(encode(raw["request"]) == encode(req))
            raise _Hold("missing execution receipt")
        require(raw["actor"] not in state["actors"], "runner conflict")
        vectors.append(_observe(raw, req, lock, row["files"], verify, seen))
    require(encode(list(vectors[0])) == encode(list(vectors[1])), "contradictory repeats")
    a, proof = vectors[0]
    wrong = {k for k, x in a[0].items() if encode(x) != encode(lock["spec"]["expected"][k])}
    regressions = {node for node, status in a[1] if status == "fail"}
    require(bool(wrong) == bool(regressions), "typed and native contradiction")
    label = row["label"]
    if label == "reference":
        require(purpose == "ordinary" and not inventory)
        inventory["identity"] = proof[:2]
    require(inventory["identity"] == proof[:2], "native study or import drift")
    sites = {
        n: reason[:3]
        for n, phase, status, reason, _ in proof[2]
        if phase == "call" and status == "failed"
    }
    if label == "starter":
        require(purpose == "ordinary" and "starter" not in inventory)
        inventory.update(starter=proof, sites=sites)
    elif label in ("nop", "noop"):
        require(proof == inventory["starter"], "native NOP drift")
    elif label not in ("reference", "alternate"):
        registered = inventory["sites"]
        require(all(registered.get(k) == v for k, v in sites.items()), "native assertion drift")
    return a, wrong, regressions


class _Reject(Exception):
    """The candidate failed an independently observable mandatory condition."""


def _negative(state, row, vector, wrong, regressions):
    name = row["label"]
    public, qual, challenge = ({i for i, _ in cases} for _, cases in state["panels"])
    if name == "starter":
        state.update(starter=vector, wrong=sorted(wrong), regressions=sorted(regressions))
        if not all(wrong & group for group in (public, qual, challenge)):
            raise _Reject("missing registered failures")
        spec = state["lock"]["spec"]
        actual = vector[0]
        args = {i: x for _, cases in state["panels"] for i, x in cases}
        kept = [[args[i], actual[i]] for i in spec["preserve"]]
        tickets = {
            key(
                "ticket",
                [
                    state["behavior"],
                    state["task"],
                    i,
                    key("failure", actual[i]),
                    key("preservation", kept),
                    key("clean", spec["expected"][i]),
                    key("expectation", spec["expected"][i]),
                ],
            )
            for i in wrong & public
        }
        require(state["lock"]["ticket"] in tickets, "starter disagrees with ticket")
    if name == "nop":
        require(encode(vector) == encode(state["starter"]), "no-op drift")
    if wrong.intersection(state["lock"]["spec"]["preserve"]):
        raise _Reject("preservation violation")
    if not (wrong <= set(state["wrong"]) and regressions <= set(state["regressions"])):
        raise _Reject("new regression")
    if row["witness"] not in wrong or (name in ("overfit", "public_only") and wrong & public):
        raise _Reject("wrong behavioral witness")
    if name.startswith("mask") and state["lock"]["origin"] == "D":
        require(state["variants"][2]["witness"] in wrong, "dependency witness")


_INVALID = (
    ValueError,
    KeyError,
    IndexError,
    TypeError,
    AttributeError,
    SyntaxError,
    RecursionError,
)


def controls(lock, variants, sealed, *, verify, run, seen):
    """Stage 4. Only sealed digests and equality tokens are available for the unseen pair."""
    return _controls(lock, variants, sealed, verify=verify, run=run, seen=seen, inventory={})


def _controls(lock, variants, sealed, *, verify, run, seen, inventory):
    task = _id(lock["task"])
    state = dict(
        task=task,
        lock=lock,
        variants=variants,
        sealed=sealed,
        grades=[],
        parents=[],
        qualified=False,
        status="quarantine",
    )
    try:
        state["panels"] = _prepare(lock, variants, sealed)
    except _INVALID:
        return state
    approvals = _registrations(lock, variants, sealed, state["panels"])
    state["behavior"] = key("behavior", approvals[0][2])
    actors = [_actor(verify, *item) for item in approvals]
    require(len(set(actors)) == len(actors), "shared actor")
    state.update(control=key("control", [lock, variants, sealed, actors]), actors=actors)
    return _execute_controls(state, verify, run, seen, inventory)


def registrations(lock, variants, sealed):
    """Reconstruct the exact ordered signed scopes without accessing a runner."""
    return _registrations(lock, variants, sealed, _prepare(lock, variants, sealed))


def _registrations(lock, variants, sealed, panels):
    task = _id(lock["task"])
    spec = lock["spec"]
    args = {key("input", x): x for x in spec["pool"]}
    behavior = [
        lock["source"],
        spec["requirements"],
        [args[i] for i in spec["public"]],
        [spec["expected"][i] for i in spec["public"]],
        spec["declared"],
        spec["domain"],
        spec["invariant"],
        [args[i] for i in spec["preserve"]],
    ]
    behavior_id = key("behavior", behavior)

    def derivation(data):
        return [
            behavior_id,
            key("specification", data),
            key("panels", panels),
            key("expectations", data["expected"]),
        ]

    def production(index):
        return {name: variants[index]["files"][name] for name in lock["production"]}

    return [
        ("curator", "behavior", behavior),
        ("oracle", "expectations", derivation(spec)),
        ("peer", "expectations", derivation(lock["peer"])),
        ("generator", "candidate", [task, lock["source"], lock["origin"], production(2)]),
        ("custodian", "ticket", lock),
        ("alternative", "repair", [task, production(1), variants[1]["proof"]]),
        ("test", "panel", [lock, variants]),
        ("challenger", "seal", sealed),
    ]


def _execute_controls(state, verify, run, seen, inventory):
    try:
        for i, row in enumerate(state["variants"]):
            vector, wrong, native = _grade(state, row, "ordinary", verify, run, seen, inventory)
            if i < 2:
                if wrong or native:
                    raise _Reject("invalid positive")
                if i == 1:
                    state["parents"] = [key("startup", r) for r in state["grades"]]
            else:
                _negative(state, row, vector, wrong, native)
        state["status"] = "ordinary"
    except _Reject as exc:
        state.update(status="reject", reason=str(exc))
    except (_Hold, OSError):
        state.update(status="hold", reason="infrastructure")
    except _INVALID:
        state.update(status="quarantine", reason="inconsistent control evidence")
    return state


def register(results, *, verify):
    """Stage 5 signs every disposition before any opening. Preserve the actual order."""
    rows = []
    tasks = set()
    assignments = []
    history = set()
    salts = set()
    for result in results:
        task = _id(result["task"])
        require(task not in tasks)
        tasks.add(task)
        status = result["status"]
        require(status in ("ordinary", "reject", "hold", "quarantine"))
        actor = (
            _ordinary(result, verify, history)
            if status == "ordinary"
            else _actor(verify, "grader", "ordinary", result)
        )
        require(actor not in result.get("actors", ()))
        ordinary = key("ordinary", result)
        rows.append([task, status, ordinary])
        if status == "ordinary":
            seal = result["sealed"]
            require(seal["salt"] not in salts, "reused equality salt")
            salts.add(seal["salt"])
            assignments.append(
                dict(
                    task=task,
                    ordinal=len(assignments) + 1,
                    ordinary=ordinary,
                    mutant=seal["items"][0][1],
                    alternate=seal["items"][1][1],
                )
            )
    require(rows)
    register = dict(dispositions=rows, assignments=assignments)
    _actor(verify, "grader", "assignment", register)
    return register


class _Ledger:
    def __init__(self, grades):
        self.grades = grades
        self.index = 0

    def nonce_for_replay(self):
        if self.index >= len(self.grades):
            raise LookupError("missing raw grade")
        receipt = self.grades[self.index]
        return receipt["request"]["nonce"]

    def __call__(self, request, files):
        self.index += 1
        return self.grades[self.index - 1]


def _ordinary(result, verify, seen):
    grader, _ = _replay_ordinary(result, verify, seen)
    return grader


def _replay_ordinary(result, verify, seen):
    """Derive the native inventory from authenticated stage 4 receipts on every replay."""
    if hasattr(verify, "for_task"):
        verify = verify.for_task(_id(result["task"]))
    inventory = {}
    actual = _controls(
        result["lock"],
        result["variants"],
        result["sealed"],
        verify=verify,
        run=_Ledger(result["grades"]),
        seen=seen,
        inventory=inventory,
    )
    require(actual["status"] == "ordinary" and encode(actual) == encode(result), "ordinary replay")
    actor = _actor(verify, "grader", "ordinary", result)
    require(actor not in result["actors"])
    return actor, inventory


def _registry(registry, verify):
    _schema(registry, "dispositions assignments")
    expected = {}
    occupied = set()
    for task, status, ordinary in registry["dispositions"]:
        require(_id(task) not in occupied)
        occupied.add(task)
        require(status in ("ordinary", "reject", "hold", "quarantine"))
        if status == "ordinary":
            expected[task] = _id(ordinary)
    rows = registry["assignments"]
    require([r["task"] for r in rows] == list(expected))
    for i, row in enumerate(rows, 1):
        _schema(row, "task ordinal ordinary mutant alternate")
        require(type(row["ordinal"]) is int and row["ordinal"] == i)
        require(row["ordinary"] == expected[row["task"]])
        require(_id(row["mutant"]) != _id(row["alternate"]))
    return _actor(verify, "grader", "assignment", registry)


def pair(ordinary, registry, open_pair, *, verify, run, seen):
    """Open only inside the exclusive, already-claimed stage 5 lane or its cold replay."""
    actor = _registry(registry, verify)
    history = set()
    grader, inventory = _replay_ordinary(ordinary, verify, history)
    require(grader == actor)
    seen.update(history)
    task = ordinary["task"]
    (assignment,) = [a for a in registry["assignments"] if a["task"] == task]
    sealed = ordinary["sealed"]
    require(key("ordinary", ordinary) == assignment["ordinary"])
    require([assignment["mutant"], assignment["alternate"]] == [r[1] for r in sealed["items"]])
    root = key("assignment", registry)
    claim = key("opening", [root, task])
    if assignment["ordinal"] > 1:
        previous = registry["assignments"][assignment["ordinal"] - 2]["task"]
        require(key("opening", [root, previous]) in seen, "out of order opening")
    require(claim not in seen, "already opened")
    seen.add(claim)
    result = dict(
        task=task,
        ordinary=ordinary,
        assignment=root,
        ordinal=len(registry["assignments"]) + assignment["ordinal"],
        status="unknown",
        opened=None,
        grades=[],
    )
    try:
        opened = open_pair(task)
        result["opened"] = opened
        for variant, (name, blob, token) in zip(opened, sealed["items"], strict=True):
            tree = _variant(variant, ordinary["lock"], ordinary["variants"][2]["files"])
            require(variant["label"] == name and sha(encode(variant)) == blob)
            require(key("equality", [sealed["salt"], tree]) == token)
        invalid, alternate = opened
        witness = invalid["witness"]
        require(witness in {i for i, _ in ordinary["panels"][2][1]})
        require(witness in ordinary["wrong"] and alternate["witness"] is None)
        state = ordinary | dict(grades=result["grades"])
        _, failed, native = _grade(state, invalid, claim, verify, run, seen, inventory)
        _, bad, regression = _grade(state, alternate, claim, verify, run, seen, inventory)
        if bad or regression:
            result["status"] = "false_rejection"
        elif failed <= set(ordinary["wrong"]) and native <= set(ordinary["regressions"]):
            if witness in failed:
                result["status"] = "rejected"
            elif not failed and not native:
                result["status"] = "survivor"
    except (_Hold, OSError, *_INVALID):
        # A committed pair cannot be replaced, even if the opening is corrupt.
        pass
    return result


def challenge_counts(rows):
    """Arithmetic only, never a qualification. Missing entries have explicit unknown rows."""
    require(len({_id(t) for t, _ in rows}) == len(rows))
    counts = Counter(s for _, s in rows)
    require(counts.keys() <= {"unknown", "rejected", "survivor", "false_rejection"})
    n = len(rows)
    killed = counts["rejected"]
    raw = (
        n >= 150 and 100 * killed >= 95 * n and not (counts["unknown"] or counts["false_rejection"])
    )
    return dict(
        assigned=n,
        rejected=killed,
        resolved=n - counts["unknown"],
        survivors=counts["survivor"],
        false_rejections=counts["false_rejection"],
        retired=[t for t, s in rows if s != "rejected"],
        raw_gate=raw,
        count_floor=raw and killed >= 150,
    )


def challenges(registry, observations, *, verify, exposed):
    """Replay stage 6 and count every assignment, including late collisions."""
    grader = _registry(registry, verify)
    rows = registry["assignments"]
    require(type(exposed) is list and len(observations) <= len(rows))
    owners = Counter(_id(item) for item in exposed)
    for r in rows:
        owners.update([r["mutant"], r["alternate"]])
    seen = set()
    verdicts = []
    opened = Counter()
    for i, entry in enumerate(rows):
        status = "unknown"
        if i < len(observations):
            result = observations[i]
            require(result["task"] == entry["task"] and result["ordinal"] == len(rows) + i + 1)
            require(_actor(verify, "grader", "adjudication", result) == grader)
            ordinary = result["ordinary"]
            _ordinary(ordinary, verify, seen)
            actual = pair(
                ordinary,
                registry,
                lambda _, r=result: r["opened"],
                verify=verify,
                run=_Ledger(result["grades"]),
                seen=seen,
            )
            require(encode(actual) == encode(result), "pair replay")
            opened.update(_tree(r["files"]) for r in ordinary["variants"])
            if actual["status"] != "unknown":
                opened.update(_tree(r["files"]) for r in actual["opened"])
                if owners[entry["mutant"]] == owners[entry["alternate"]] == 1:
                    status = actual["status"]
        verdicts.append((entry["task"], status))
    for i, row in enumerate(observations):
        if verdicts[i][1] != "unknown" and any(
            opened[_tree(r["files"])] != 1 or _tree(r["files"]) in owners for r in row["opened"]
        ):
            verdicts[i] = (row["task"], "unknown")
    return challenge_counts(verdicts)


def _scope(raw, start, end):
    """Smallest enclosing callable with decorators, else touched top-level statements."""
    if start == end:
        return (), ""
    offsets = [0, *(m.end() for m in re.finditer(rb"\r\n?|\n", raw))]
    offsets.append(len(raw))

    def span(node):
        first = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", ())])
        return offsets[first - 1], offsets[node.end_lineno]

    tree = ast.parse(raw.decode())
    scopes = []
    occurrences = Counter()

    def visit(node, parents):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            parents = (*parents, node.name)
            occurrences[parents] += 1
            a, b = span(node)
            if not isinstance(node, ast.ClassDef) and a <= start < end <= b:
                scopes.append((b - a, a, b, (*parents, occurrences[parents])))
        for child in ast.iter_child_nodes(node):
            visit(child, parents)

    visit(tree, ())
    if scopes:
        _, a, b, name = min(scopes)
    else:
        touched = [(a, b) for node in tree.body for a, b in [span(node)] if start < b and end > a]
        require(touched, "no statement at repair site")
        a, b, name = touched[0][0], touched[-1][1], ("module",)
        require(not raw[start:a].strip() and not raw[b:end].strip())
    return name, dedent(raw[a:b].decode())


def _hunk(left, right):
    prefix = suffix = 0
    n = min(len(left), len(right))
    while prefix < n and left[prefix] == right[prefix]:
        prefix += 1
    while suffix < n - prefix and left[-suffix - 1] == right[-suffix - 1]:
        suffix += 1
    return prefix, len(left) - suffix, len(right) - suffix


def _sites(row, path, raw, start, end):
    offsets = [0, *(m.end() for m in re.finditer(rb"\r\n?|\n", raw))]
    candidates = []
    for node in ast.walk(ast.parse(raw.decode())):
        if isinstance(node, ast.expr):
            a = offsets[node.lineno - 1] + node.col_offset
            b = offsets[node.end_lineno - 1] + node.end_col_offset
            if a <= start and end <= b:
                candidates.append((b - a, node))
    require(candidates, "no original site")
    candidates.sort(key=lambda item: item[0])
    require(len(candidates) == 1 or candidates[0][0] != candidates[1][0])
    nodes = [candidates[0][1]]
    if isinstance(nodes[0], ast.Constant):
        nodes.extend(node for _, node in candidates if isinstance(node, ast.Compare))
    return [
        key(
            "static-site",
            [
                row["family"],
                row["healthy_tree"],
                path,
                type(node).__name__,
                node.lineno,
                node.col_offset,
                node.end_lineno,
                node.end_col_offset,
            ],
        )
        for node in nodes
    ]


def _oid(value):
    require(type(value) is str and re.fullmatch("[a-f0-9]{40}", value), "invalid commit")
    return value


_TOKEN = "0" * 64
_MEMORY = 512
_WIRE = _MEMORY << 20


def _wire_size(value, *, frame=False):
    """Count canonical ASCII JSON without materializing a container or an unbounded string."""
    size = 0
    active = set()

    def charge(n):
        nonlocal size
        size += n
        if frame:
            require(size <= 65536, "oversize frame")
        if size > _WIRE:
            raise LookupError("graph transport capacity")

    def visit(x):
        if type(x) in (list, dict):
            require(id(x) not in active, "cyclic graph input")
            active.add(id(x))
            charge(2 + max(0, len(x) - 1))
            if type(x) is dict:
                charge(len(x))  # Colons
                for k, v in x.items():
                    require(type(k) is str)
                    visit(k)
                    visit(v)
            else:
                for item in x:
                    visit(item)
            active.remove(id(x))
        elif type(x) is str:
            charge(2 + len(x))
            for i in range(0, len(x), 16384):
                part = x[i : i + 16384]
                charge(len(json.encoder.encode_basestring_ascii(part)) - 2 - len(part))
        else:
            require(type(x) in (int, bool, type(None)))
            charge(len(json.dumps(x)))

    visit(value)
    return size


def _fields(row, lineage):
    """Check immutable public fields without parsing source or hashing whole workspaces."""
    require(type(row) is dict)
    _schema(
        row,
        "task family role origin prior disposition starter repair ticket ticket_id behavior"
        " issue healthy_tree parents fingerprints failures bundle revision"
        + (" declared" if "declared" in row else ""),
    )
    task = _id(row["task"])
    family = safe(row["family"])
    require(family.count("/") == 1)
    role = row["role"]
    require(type(row["prior"]) is bool and role in ("train", "dev", "sealed", "legacy"))
    require(row["prior"] or role != "legacy")
    require(row["disposition"] in ("eligible", "retired", "prohibited"))
    for field in ("ticket_id", "behavior", "bundle"):
        _id(row[field])
    _oid(row["healthy_tree"])
    _oid(row["revision"])
    ticket = row["ticket"]
    require(type(ticket) is str)
    diversity.charge("row", len(ticket))
    require(ticket.strip())
    diversity.charge("row", len(encode(ticket)))
    origin = row["origin"]
    require(origin in ("H", "B", "D"))
    for field in ("parents", "fingerprints", "failures"):
        require(type(row[field]) is list)
        diversity.charge("row", len(row[field]) * (134 if field == "failures" else 66))
    parents = {_id(t) for t in row["parents"]}
    require(task not in parents)
    if origin == "H":
        parents.add(_id(row["issue"]))
    else:
        require(row["issue"] is None)
    fingerprints = {_id(fp) for fp in row["fingerprints"]}
    failures = set()
    declared = row.get("declared", [])
    require(type(declared) is list and all(type(k) is str for k in declared))
    require(declared == sorted(set(declared)))
    for name in declared:
        _wire_size(["exception", name], frame=True)
        unframe(["exception", name], declared=declared)
    for item in row["failures"]:
        require(type(item) is list and len(item) == 2)
        argument, value = item
        _wire_size(argument, frame=True)
        _wire_size(value, frame=True)
        unframe(argument)
        unframe(value, declared=declared)
        failures.add((key("input", argument), key("failure", value)))
    require(failures and len(dict(failures)) == len(failures) == len(row["failures"]))
    return partition.Content(
        task,
        family,
        role,
        ticket,
        parents=tuple(sorted(parents)),
        revisions=(lineage,),
        fingerprints=tuple(sorted(fingerprints)),
        failures=tuple(sorted(failures)),
    )


def _charge_content(total, content):
    # Same canonical ASCII JSON as diversity.preflight. LG2 already includes literal
    # fingerprints, so the LG1 pre-augmentation estimate would charge them twice.
    for pair in content.repairs:
        for text in pair:
            diversity.charge("row", len(text))
    size = len(json.dumps(vars(content), sort_keys=True, separators=(",", ":")))
    return diversity.charge("total", total + diversity.charge("row", size))


def _hunks(row):
    left, right = row["starter"], row["repair"]
    require(type(left) is dict and type(right) is dict and left.keys() == right.keys())
    require(len({safe(p).casefold() for p in left}) == len(left))
    require(all(type(left[p]) is type(right[p]) is str for p in left))
    files = sorted(p for p in left if left[p] != right[p])
    origin = row["origin"]
    lower, upper = {"H": (1, 3), "B": (1, 1), "D": (2, 3)}[origin]
    require(lower <= len(files) <= upper)
    for path in files:
        raw, fixed = left[path].encode(), right[path].encode()
        yield path, raw, fixed, *_hunk(raw, fixed)


def _mandatory(raw, start, end):
    """Whole lines intersecting changed non-space bytes must survive scope extraction.

    Allow trimming outside the first/last touched statement. The common indentation
    of this subset can only be longer than that of the complete enclosing scope.
    """
    first = re.compile(rb"\S").search(raw, start, end)
    if not first:
        return ""
    last = start + len(raw[start:end].rstrip())
    a = max(raw.rfind(b"\n", 0, first.start()), raw.rfind(b"\r", 0, first.start())) + 1
    newline = re.compile(rb"\r\n?|\n").search(raw, last)
    b = newline.end() if newline else len(raw)
    return dedent(raw[a:b].decode())


def _admit(rows):
    """Reject provably oversize inputs before actor lookup, AST parsing or spawn."""
    require(type(rows) is list and rows)
    diversity.charge("rows", len(rows))
    total = 0
    bases = []
    for row in rows:
        base = _fields(row, _TOKEN)
        total = _charge_content(total, base)
        bases.append(base)
    # Count every occurrence, including untouched files shared across many rows,
    # before allocating UTF-8 workspaces for hunk comparison.
    _wire_size(rows)
    total = 0
    for row, base in zip(rows, bases, strict=True):
        sources = []
        repairs = []
        for _, raw, fixed, start, end, after in _hunks(row):
            x = _mandatory(raw, start, end)
            if start < end:
                sources.append(x)
            repairs.append((x, _mandatory(fixed, start, after)))
        # Derived digests can overlap supplied IDs. Charge only mandatory cardinalities.
        n = 0 if row["origin"] == "H" else len(repairs) + 2
        floor = replace(
            base,
            sources=tuple(sources),
            repairs=tuple(repairs),
            parents=(_TOKEN,) * max(len(base.parents), n),
            fingerprints=(_TOKEN,) * max(len(base.fingerprints), 2),
        )
        total = _charge_content(total, floor)


def _affected(row, lineage):
    base = _fields(row, lineage)
    parents = set(base.parents)
    fingerprints = set(base.fingerprints)
    fingerprints.add(key("starter", _tree(row["starter"])))
    repairs = []
    sites = []
    for path, raw, fixed, prefix, a, b in _hunks(row):
        i, x = _scope(raw, prefix, a)
        j, y = _scope(fixed, prefix, b)
        require((not i or not j or i == j) and x != y, "ambiguous repair")
        repairs.append((x, y))
        if row["origin"] != "H":
            sites.extend(_sites(row, path, fixed, prefix, b))
    if sites:
        parents.update([*sites, key("sites", sites), key("derivation", [row["behavior"], sites])])
    return replace(
        base,
        sources=tuple(x for x, _ in repairs if x),
        repairs=tuple(repairs),
        parents=tuple(sorted(parents)),
        fingerprints=tuple(sorted(fingerprints)),
    )


def _projected(rows, lineages):
    """First bound every affected snippet. Then resolve and charge distinct literal IDs."""
    total = 0
    content = []
    for row in rows:
        item = _affected(row, lineages[row["family"]])
        floor = replace(item, fingerprints=(_TOKEN,) * max(2, len(item.fingerprints)))
        total = _charge_content(total, floor)
        content.append(item)
    total = 0
    for i, item in enumerate(content):
        ids = set(item.fingerprints)
        ids.update(key("literal", diversity._literals(pair)) for pair in item.repairs)
        content[i] = replace(item, fingerprints=tuple(sorted(ids)))
        total = _charge_content(total, content[i])
    return content


def project(row):
    """Standalone projection uses the same restricted parser and public return shape."""
    _admit([row])
    fields = _bounded(".", _packet(["project", [row]]))
    for name in ("sources", "parents", "fingerprints"):
        fields[name] = tuple(fields[name])
    for name in ("repairs", "failures"):
        fields[name] = tuple(map(tuple, fields[name]))
    fields["revisions"] = ()
    return partition.Content(**fields)


def _ancestry(registry):
    """Union full revision sets once. The index is private to the memory-limited worker."""
    groups = partition._Groups(registry)
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE history(oid,family,PRIMARY KEY(oid,family)) WITHOUT ROWID")
        for family, revisions in registry.items():
            require(revisions and revisions == sorted(set(revisions)))
            db.executemany(
                "INSERT INTO history VALUES (?,?)", ((_oid(x), family) for x in revisions)
            )
        diversity.charge("ancestry", db.total_changes)
        shared = []
        previous = first = None
        for oid, family in db.execute("SELECT oid,family FROM history ORDER BY oid,family"):
            if oid == previous:
                groups.join(first, family)
                shared.append([oid, first, family])
            else:
                previous, first = oid, family
    sets = defaultdict(list)
    for family in sorted(registry):
        sets[groups.find(family)].append(family)
    return {fam: key("lineage", members) for members in sets.values() for fam in members}, shared


def _components(rows, registry, lineages, shared, content):
    counts = diversity.preflight(content)
    counts["ancestry"] = sum(map(len, registry.values()))
    clustered = partition.cluster(content)
    taint = defaultdict(set)
    conflicts = {lineages[family] for _, _, family in shared}
    for row in rows:
        task = row["task"]
        reasons = taint[clustered.components[task]]
        if task in clustered.quarantined:
            reasons.add("role")
        if row["prior"]:
            reasons.add("prior")
        if lineages[row["family"]] in conflicts:
            reasons.add("ancestry")
        if row["disposition"] != "eligible":
            reasons.add(row["disposition"])
    result = {}
    for row in rows:
        task = row["task"]
        component = clustered.components[task]
        result[task] = [lineages[row["family"]], component, sorted(taint[component])]
    return result, [list(edge) for edge in clustered.edges], dict(counts), shared


def _alignment(row):
    try:
        _, edits = attacks.align_functions(row["starter"], row["repair"])
    except ValueError:
        return None
    return [list(item) for item in edits]


def _compute(rows, registry, roots):
    # Admit the whole union before running any local graph. Local lineage keys differ
    # from global keys but have exactly the same canonical width.
    lineages, shared = _ancestry(registry)
    content = _projected(rows, lineages)
    joined, edges, counts, shared = _components(rows, registry, lineages, shared, content)
    indexed = {item.task: item for item in content}
    local = {}
    for sealed in (False, True):
        lane = [r for r in rows if (r["role"] == "sealed") == sealed]
        if lane:
            families = {r["family"] for r in lane}
            subset = {f: registry[f] for f in sorted(families)}
            ids, witnesses = _ancestry(subset)
            items = [replace(indexed[r["task"]], revisions=(ids[r["family"]],)) for r in lane]
            view = _components(lane, subset, ids, witnesses, items)[0]
            local.update(view)
    mapping = []
    projections = []
    for row in rows:
        task = row["task"]
        lineage, component, reasons = joined[task]
        transfer = [
            task,
            row["family"],
            *local[task][:2],
            row["starter"],
            row["ticket"].encode().hex(),
            row["ticket_id"],
            _alignment(row) if row["role"] == "train" else None,
            row["role"],
            row["disposition"],
            row["bundle"],
            key("row", row),
        ]
        projected = key("projection", transfer)
        if row["role"] == "train" and not row["prior"]:
            projections.append(transfer)
        mapping.append(
            [
                task,
                projected,
                lineage,
                component,
                reasons,
                row["role"],
                row["role"] == "train" and not reasons,
            ]
        )
    evidence = dict(shared=shared, registry=key("ancestry", registry))
    body = dict(
        version="lg2-r12-r4",
        roots=roots,
        mapping=mapping,
        edges=edges,
        counts=counts,
        evidence=evidence,
    )
    return body | dict(graph=key("graph", body)), projections


def _packet(value):
    # Raw files may exceed the affected Content budget. A transport larger than the
    # entire worker memory allocation cannot be decoded and is an infrastructure hold.
    size = _wire_size(value)
    data = encode(value)
    require(size == len(data), "graph transport changed")
    return data


def _graph_child(pipe):
    try:
        benchmark._limit(_MEMORY)
        operation, *args = decode(pipe.recv_bytes(maxlength=_WIRE))
        if operation == "graph":
            result = list(_compute(*args))
        elif operation == "detector":
            result = _detect(*args)
        elif operation == "project":
            (rows,) = args
            result = json.loads(json.dumps(vars(_projected(rows, {rows[0]["family"]: _TOKEN})[0])))
        else:
            raise ValueError("unknown graph operation")
        pipe.send_bytes(_packet(["ok", result]))
    except (*_INVALID, OverflowError) as error:
        pipe.send_bytes(encode(["refuse", str(error)[:120]]))
    except (MemoryError, OSError, EOFError, LookupError):
        pipe.send_bytes(encode(["hold", None]))
    finally:
        pipe.close()


def _exchange(pipe, payload, deadline):
    pipe.send_bytes(payload)
    remaining = deadline - monotonic()
    if remaining <= 0 or not pipe.poll(remaining):
        raise TimeoutError("graph worker")
    return pipe.recv_bytes(maxlength=_WIRE)


def _bounded(workdir, payload):
    if benchmark.capacity(**benchmark.detect(workdir), workers=1, memory=_MEMORY) != 1:
        raise LookupError("graph capacity")
    context = multiprocessing.get_context("spawn")
    pipe, child = context.Pipe(duplex=True)
    # The only spawn argument is the anonymous pipe handle. Guard both directions
    # with the same deadline, including sends blocked on a stalled child.
    with closing(pipe), ThreadPoolExecutor(max_workers=1) as io:
        deadline = monotonic() + 180
        with closing(child):
            proc = context.Process(target=_graph_child, args=(child,))
            proc.start()
        try:
            future = io.submit(_exchange, pipe, payload, deadline)
            response = future.result(timeout=max(0, deadline - monotonic()))
            proc.join(min(5, max(0, deadline - monotonic())))
            if proc.exitcode != 0:
                raise LookupError("graph worker exited unexpectedly")
            status, data = decode(response)
            if status == "hold":
                raise LookupError("graph worker unavailable")
            require(status == "ok", data)
            return data
        except TimeoutError:
            raise
        except (EOFError, OSError) as error:
            raise LookupError("graph worker lost") from error
        finally:
            if proc.is_alive():
                proc.kill()
            proc.join()


def _verified_revisions(registry, verify):
    """Reconstruct the registry from the custodian's signed intake DAGs, including forks."""
    resolve = getattr(verify, "ancestry", None)
    if not callable(resolve):
        raise LookupError("missing intake DAG authority")
    rebuilt = {}
    parents = {}
    count = 0
    for family in sorted(registry):
        snapshots = resolve(family)
        require(type(snapshots) is list and snapshots, "missing signed source")
        tips = set()
        commits = set()
        for source in snapshots:
            require(isinstance(source, Source), "expected intake Source")
            require(type(source.ancestry) is dict)
            count = diversity.charge("ancestry", count + len(source.ancestry))
            validated = intake.revisions([source])
            require(set(validated) == {family}, "ancestry origin mismatch")
            tip = source.record["oid"]
            require(tip not in tips, "duplicate signed snapshot")
            tips.add(tip)
            for oid, links in source.ancestry.items():
                require(parents.setdefault(oid, links) == links, "inconsistent parent ledger")
            commits.update(validated[family])
        rebuilt[family] = sorted(commits)
    require(encode(rebuilt) == encode(registry), "incomplete or substituted revision registry")
    return rebuilt


def graph(rows, revisions, roots, workdir, *, verify):
    """Authenticate immutable lane inputs, recompute local and global graph before lookup."""
    _admit(rows)
    require(type(roots) is list and len(roots) in (1, 2))
    require(len({_id(root) for root in roots}) == len(roots))
    require([r["task"] for r in rows] == sorted({r["task"] for r in rows}))
    require(type(revisions) is dict and set(revisions) == {r["family"] for r in rows})
    require(all(type(v) is list and v for v in revisions.values()))
    diversity.charge("ancestry", sum(map(len, revisions.values())))
    for values in revisions.values():
        require(values == sorted({_oid(oid) for oid in values}))
    roles = {}
    for row in rows:
        family = row["family"]
        values = revisions[family]
        i = bisect_left(values, row["revision"])
        require(i < len(values) and values[i] == row["revision"])
        if row["role"] != "legacy":
            require(
                roles.setdefault(family.casefold(), (family, row["role"])) == (family, row["role"])
            )
    payload = _packet(["graph", rows, revisions, roots])
    evaluator = _actor(
        verify,
        "evaluation",
        "inventory",
        [roots, key("ancestry", revisions), [key("row", r) for r in rows]],
    )
    _verified_revisions(revisions, verify)
    body, projections = _bounded(workdir, payload)
    for transfer in projections:
        require(_actor(verify, "training", "projection", transfer) != evaluator)
    require(_actor(verify, "evaluation", "graph", body) == evaluator)
    return body


def _detect(rows):
    controls = []
    samples = [r for _, a, b in rows for r in (a, b)]
    families = {r["family"] for r in samples}
    content = iter(_projected(samples, {f: key("lineage", [f]) for f in families}))
    for kind, a, b in rows:
        pair = [next(content), next(content)]
        diversity.preflight(pair)
        g = partition.cluster(pair)
        alert = g.components[a["task"]] == g.components[b["task"]]
        controls.append([kind, a["task"], b["task"], alert, [list(e) for e in g.edges]])
    return controls


def detector(rows, workdir, *, verify):
    require(type(rows) is list and len(rows) == 200)
    require(all(type(p) is list and len(p) == 3 and type(p[0]) is str for p in rows))
    samples = [r for _, a, b in rows for r in (a, b)]
    _admit(samples)
    require(len({r["task"] for r in samples}) == 400)
    payload = _packet(["detector", rows])
    pairs = {
        tuple(sorted(key("control-source", [r["starter"], r["repair"]]) for r in (a, b)))
        for _, a, b in rows
    }
    require(len(pairs) == len(rows), "repeated detector control")
    require(
        Counter(k for k, _, _ in rows)
        == dict(exact=20, renamed=20, reordered=20, paraphrased=20, nested=20, distinct=100)
    )
    _actor(verify, "evaluation", "detector", rows)
    controls = _bounded(workdir, payload)
    detected = sum(hit for kind, _, _, hit, _ in controls if kind != "distinct")
    alerts = sum(hit for kind, _, _, hit, _ in controls if kind == "distinct")
    return dict(
        controls=controls, detected=detected, alerts=alerts, gate=detected == 100 and alerts <= 10
    )


def baselines(row, review, *, verify):
    """Rank the entire public view, compare targets only in the private evaluator."""
    tree = row["starter"]
    require(review in ("clear", "hint", "unresolved"))
    _actor(verify, "evaluation", "prompt", [row["task"], row["ticket_id"], row["ticket"], review])
    targets = tuple(p for p in tree if row["repair"][p] != tree[p])
    definitions = defaultdict(set)
    for path, source in tree.items():
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                definitions[node.name].add(path)
    names = attacks.name_attack(
        row["ticket"], {k: tuple(sorted(s)) for k, s in definitions.items()}, targets, starter=tree
    )
    literals = attacks.literal_attack(row["ticket"], tree, targets)

    def record(hints):
        return dict(hints._asdict(), ranked=list(hints.ranked))

    return dict(
        names=record(names),
        literals=record(literals),
        review=review,
        guards={k: list(v) for k, v in attacks.guard_markers(tree).items()},
        slices={k: [list(span) for span in v] for k, v in attacks.slice_locations(tree).items()},
        blind=names.blind and literals.blind and review == "clear",
    )


def mechanisms(ratings, prior, pair, *, verify):
    """Require signed common-codebook triples, executed distinguishing cases and agreement."""
    require(type(prior) is list and len(set(pair)) == len(pair) == 2)
    known = {_id(m) for m in prior}
    _actor(verify, "curator", "codebook", [prior, pair])
    tags = {}
    for entry in ratings:
        _schema(entry, "task family first second")
        task = _id(entry["task"])
        family = entry["family"]
        require(task not in tags and family)
        a, b = entry["first"], entry["second"]
        scoped = verify.for_task(task) if hasattr(verify, "for_task") else verify
        raters = [
            _actor(scoped, "rater" + str(i), "codebook", [task, family, rating])
            for i, rating in enumerate((a, b), 1)
        ]
        require(raters[0] != raters[1] and encode(a) == encode(b), "codebook disagreement")
        _schema(a, "canonical distinguish trace capabilities stateful feature")
        require(len(a["canonical"]) == 3)
        mechanism = key("mechanism", [_id(value) for value in a["canonical"]])
        if family not in pair:
            known.add(mechanism)
        _id(a["trace"])
        _id(a["distinguish"])
        for tag in ("feature", "stateful"):
            if a[tag] is not None:
                _id(a[tag])
        names = []
        cases = set()
        traces = set()
        for name, case, trace, before, after in a["capabilities"]:
            require(
                name in capabilities._RULES and _id(case) not in cases and _id(trace) not in traces
            )
            cases.add(case)
            traces.add(trace)
            names.append(name)
            unframe(before)
            unframe(after)
            require(encode(before) != encode(after))
        require(len(names) == len(set(names)))
        require(_actor(scoped, "runner", "witnesses", [task, mechanism, a]) not in raters)
        tags[task] = dict(
            mechanism=mechanism,
            capabilities=names,
            stateful=a["stateful"] is not None,
            feature=a["feature"] is not None,
            new=family in pair,
        )
    for item in tags.values():
        item["new"] &= item["mechanism"] not in known
    return tags


def concentration(labels):
    return diversity.concentration(labels)


def balance(candidates, slots, pair):
    require(
        len(slots) == 10 and len(set(slots)) == 10 and list(pair) == list(slots[8:]),
        "protected newcomer slots",
    )
    return partition.assign(
        candidates, partition.cells(slots), partition.Floors(30, 5, tuple(pair), 20, 30, 15, 10)
    )


def queries(rows, joined, selected=None):
    """Quarantine filters donors. Its training queries stay in the original denominator."""
    tasks = {r["task"]: r for r in rows if not r["prior"] and r["disposition"] != "retired"}
    inventory = {t for t, _, _, _, reasons, _, _ in joined["mapping"] if not reasons}
    if selected is not None:
        require(
            len(selected) == len(set(selected)) == 150 and set(selected) <= inventory & tasks.keys()
        )
        tasks = {t: tasks[t] for t in selected}
    train = sorted(t for t, r in tasks.items() if r["role"] == "train")
    require(selected is None or len(train) == 90)
    return dict(primary=sorted(tasks), comparison=train)


def _public_edit(tree, edits):
    """Apply exact predictor anchors to the original public files without executing code."""
    functions, skeleton = attacks._function_index(tree)
    for name, old, new in edits:
        if not attacks._unique(functions[name], old):
            return None
        functions[name] = functions[name].replace(old, new, 1)
    out = {}
    for path, (parts, tail) in skeleton.items():
        # The aligner retains full anchors in skeletons, but shortens unique index keys.
        code = (
            b"".join(
                prefix
                + functions[name if name in functions else attacks._short_name(name)].encode()
                for prefix, name in parts
            )
            + tail
        )
        out[path] = code.decode()
    return out


def _jobs(records, joined, populations, purpose, selection, verify):
    mapping = {row[0]: row for row in joined["mapping"]}
    index = []
    unsupported = []
    for task in populations["primary"]:
        r = records[task]
        edits = _alignment(r)
        if edits is None:
            _actor(verify, "evaluation", "unsupported", [task, mapping[task][1], purpose])
            unsupported.append(task)
        if mapping[task][-1]:
            index.append(
                attacks.Reference(
                    task,
                    "train",
                    r["family"],
                    mapping[task][2],
                    r["ticket"],
                    tuple(tuple(e) for e in (edits or [])),
                )
            )
    index_ids = [ref.task for ref in index]
    root = key("index", [purpose, selection, joined["graph"], [mapping[t][1] for t in index_ids]])
    jobs = []
    for mode in ("primary", "comparison"):
        for task in populations[mode]:
            _, projection, lineage, component, *_ = mapping[task]
            row = records[task]
            functions, _ = attacks._function_index(row["starter"])
            query = attacks.Query(task, row["family"], lineage, row["ticket"], functions)
            refs = [
                r
                for r in index
                if r.task != task
                and (
                    mode == "comparison"
                    or (r.lineage != lineage and mapping[r.task][3] != component)
                )
            ]
            donors = [r.task for r in refs]
            allowed = key("allowed", [root, mode, projection, donors])
            predictions = attacks._predict(query, refs, lineage_out=mode == "primary")
            for rule in attacks.RULES:
                edits = [list(e) for e in predictions[rule]]
                applicable = bool(edits) or rule == "noop"
                changed = _public_edit(row["starter"], edits) if applicable else None
                reason = None
                if not applicable:
                    reason = "unsupported_alignment" if task in unsupported else "no_match"
                elif changed is None:
                    reason = "apply_failed"
                job = dict(
                    task=task,
                    mode=mode,
                    rule=rule,
                    purpose=purpose,
                    graph=joined["graph"],
                    allowed=allowed,
                    edits=edits,
                    bundle=row["bundle"],
                    abstain=reason,
                    patch=None if changed is None else _tree(changed),
                )
                jobs.append(job | dict(id=key("attack", job), donors=donors))
    return dict(
        queries=populations,
        index=index_ids,
        index_root=root,
        unsupported=unsupported,
        jobs=jobs,
        graph=joined["graph"],
        purpose=purpose,
        selection=selection,
    )


def register_sweep(
    rows, revisions, roots, workdir, *, verify, selection=None, bundles=None, _history=None
):
    """Reconstruct signed 7a or 7b subjects. Selection requires full original replay."""
    require(len(roots) == 2)
    joined = graph(rows, revisions, roots, workdir, verify=verify)
    purpose = "original"
    decision = None
    if selection is None:
        populations = queries(rows, joined)
    else:
        purpose = "selected"
        original, cohort = selection
        decision = assignment(
            rows,
            revisions,
            roots,
            workdir,
            original,
            cohort,
            verify=verify,
            bundles=bundles,
            _history=_history,
        )
        require(decision["graph"] == joined["graph"])
        populations = (
            queries(rows, joined, decision["selected"])
            if decision["status"] == "ACCEPT"
            else dict(primary=[], comparison=[])
        )
    plan = _jobs({r["task"]: r for r in rows}, joined, populations, purpose, decision, verify)
    _actor(verify, "evaluation", purpose, plan)
    return plan


def _bundle(row, bundles, verify, history):
    ordinary = bundles(row["task"])
    require(key("bundle", ordinary) == row["bundle"])
    _, inventory = _replay_ordinary(ordinary, verify, history)
    lock = ordinary["lock"]
    require(all(lock[k] == row[k] for k in ("task", "origin", "role")))
    require(lock["ticket"] == row["ticket_id"] and ordinary["behavior"] == row["behavior"])
    require(lock["spec"]["declared"] == row.get("declared", []))
    arguments = {i: x for _, cases in ordinary["panels"] for i, x in cases}
    failed = [[arguments[i], ordinary["starter"][0][i]] for i in ordinary["wrong"]]
    require(encode(failed) == encode(row["failures"]), "unverified behavior signature")
    for i, field in ((2, "starter"), (0, "repair")):
        files = ordinary["variants"][i]["files"]
        require(row[field] == {p: files[p] for p in lock["production"]})
    return ordinary, inventory


def sweep_counts(tasks, results, *, selected=False, comparison=False):
    expected = [(task, rule) for task in tasks for rule in attacks.RULES]
    require(len(set(tasks)) == len(tasks) and [(t, r) for t, r, _ in results] == expected)
    require(
        all(
            s
            in (
                "pass",
                "exact",
                "fail",
                "no_match",
                "apply_failed",
                "unsupported_alignment",
                "unknown",
            )
            for _, _, s in results
        )
    )
    solved = sorted({t for t, _, s in results if s in ("pass", "exact")})
    unresolved = sorted({t for t, _, s in results if s == "unknown"})
    rate_ok = not solved if selected else comparison or len(solved) * 20 <= len(tasks)
    return dict(
        solved=solved,
        queries=len(tasks),
        unresolved=unresolved,
        gate=bool(tasks) and not unresolved and rate_ok,
    )


def replay(result):
    return _Ledger(result["grades"])


def sweep(plan, rows, revisions, roots, workdir, *, verify, bundles, run, seen, selection=None):
    """Consume a registered purpose once per private ledger, including physical no-ops."""
    previous = set()
    expected = register_sweep(
        rows,
        revisions,
        roots,
        workdir,
        verify=verify,
        selection=selection,
        bundles=bundles,
        _history=previous,
    )
    require(encode(expected) == encode(plan), "unregistered sweep or stale graph")
    seen.update(previous)
    claim = key("sweep", [plan["purpose"], plan["graph"]])
    require(claim not in seen, "purpose already consumed")
    state = {}
    records = {r["task"]: r for r in rows}
    history = set()
    for task in plan["queries"]["primary"]:
        state[task] = _bundle(records[task], bundles, verify, history)
    seen.update(history)
    seen.add(claim)
    grades = []
    outcomes = []
    by_mode = defaultdict(list)
    for job in plan["jobs"]:
        task = job["task"]
        row = records[task]
        result = job["abstain"]
        if result is None:
            changed = _public_edit(row["starter"], job["edits"])
            require(_tree(changed) == job["patch"])
            original, inventory = state[task]
            files = original["variants"][2]["files"] | changed
            target = dict(label=job["rule"], files=files)
            exact = changed == row["repair"]
            try:
                vector, wrong, native = _grade(
                    original | dict(grades=grades), target, job["id"], verify, run, seen, inventory
                )
                if job["rule"] == "noop":
                    require(encode(vector) == encode(original["starter"]), "noop drift in sweep")
                if wrong or native:
                    result = "unknown" if exact else "fail"
                else:
                    result = "exact" if exact else "pass"
            except (_Hold, OSError, *_INVALID):
                result = "unknown"
        else:
            _actor(verify, "evaluation", "abstention", [job["id"], result])
        by_mode[job["mode"]].append([task, job["rule"], result])
        outcomes.append([job["id"], result])
    summaries = {
        mode: sweep_counts(
            tasks, by_mode[mode], selected=selection is not None, comparison=mode == "comparison"
        )
        for mode, tasks in plan["queries"].items()
    }
    solved = sorted({t for arm in summaries.values() for t in arm["solved"]})
    return dict(
        plan=plan,
        grades=grades,
        outcomes=outcomes,
        **summaries,
        solved=solved,
        gate=all(arm["gate"] for arm in summaries.values()),
    )


def assignment(
    rows, revisions, roots, workdir, original, cohort, *, verify, bundles, _history=None
):
    """Recompute the original union and eligibility before the single bounded solve."""
    _schema(cohort, "slots ranks prior ratings prompts detector")
    slots = cohort["slots"]
    ranks = cohort["ranks"]
    require(type(slots) is list and len(slots) == len(set(slots)) == 10)
    require(type(ranks) is dict and all(type(r) is int for r in ranks.values()))
    require(set(ranks) <= set(slots) and sorted(ranks.values()) == list(range(1, len(ranks) + 1)))
    pair = diversity.protected(slots, ranks)
    require(pair == slots[8:] and ranks.get(slots[5]) == 3, "placement drift")
    replayed = sweep(
        original["plan"],
        rows,
        revisions,
        roots,
        workdir,
        verify=verify,
        bundles=bundles,
        run=replay(original),
        seen=set() if _history is None else _history,
    )
    require(encode(replayed) == encode(original), "unverified original outcome")
    _actor(verify, "evaluation", "cohort", [slots, ranks, original["plan"]["graph"]])
    tags = mechanisms(cohort["ratings"], cohort["prior"], pair, verify=verify)
    require([r["task"] for r in rows if not r["prior"]] == list(tags))
    families = {r["task"]: r["family"] for r in rows}
    require(all(families[r["task"]] == r["family"] for r in cohort["ratings"]))
    joined = graph(rows, revisions, roots, workdir, verify=verify)
    require(joined["graph"] == original["plan"]["graph"])
    mapping = {m[0]: m for m in joined["mapping"]}
    tests = detector(cohort["detector"], workdir, verify=verify)
    prompts = cohort["prompts"]
    require(set(prompts) == set(original["plan"]["queries"]["primary"]))
    blocked = set(original["solved"])
    candidates = []
    reports = {}
    for row in rows:
        task = row["task"]
        if task not in prompts:
            continue
        family = row["family"]
        require(family in slots)
        role = "train" if family in slots[:5] else "dev" if family in slots[5:8] else "sealed"
        require(row["role"] == role, "role mismatch")
        report = baselines(row, prompts[task], verify=verify)
        reports[task] = report
        if task in blocked or mapping[task][4] or not report["blind"]:
            continue
        label = tags[task]
        candidates.append(
            partition.Candidate(
                task,
                family,
                row["origin"],
                mapping[task][3],
                label["mechanism"],
                label["stateful"],
                label["feature"],
                label["new"],
                tuple(label["capabilities"]),
            )
        )
    result = (
        balance(candidates, slots, pair)
        if original["gate"] and tests["gate"]
        else partition.Assignment((), "HOLD", 0)
    )
    selected = list(result.selected)
    require(blocked.isdisjoint(selected))
    indexed = {c.task: c for c in candidates}
    chosen = [indexed[t] for t in selected]
    origins = Counter((c.family, c.origin) for c in chosen)
    mechanisms_selected = [c.mechanism for c in chosen]
    numerator, denominator, effective = concentration(mechanisms_selected)
    counts = dict(
        **{kind: sum(c.origin == kind for c in chosen) for kind in "HBD"},
        stateful=sum(c.stateful for c in chosen),
        feature=sum(c.feature for c in chosen),
        mechanisms=len(set(mechanisms_selected)),
        effective_numerator=numerator,
        effective_denominator=denominator,
        novel=len({c.mechanism for c in chosen if c.new and c.family in pair}),
        capabilities=len({name for c in chosen for name in c.capabilities}),
    )
    if result.status == "ACCEPT":
        require(len({c.component for c in chosen}) == len(chosen) == 150)
        require(all(origins[f, o] == n for f, o, n in partition.cells(slots)))
        require(effective and counts["stateful"] >= 30 and counts["feature"] >= 15)
        require(
            counts["mechanisms"] >= 30 and counts["novel"] >= 5 and counts["capabilities"] >= 10
        )
    return dict(
        graph=joined["graph"],
        original=key("sweep-result", original),
        cohort=key("cohort", cohort),
        status=result.status,
        selected=selected,
        visited=result.visited,
        counts=counts,
        eligible=[c.task for c in candidates],
        detector=tests,
        baselines=reports,
    )
