"""Compose typed production sites on one exercised path and test all repair masks.

Flow and Observation are private discovery projections of worker evidence.
This module checks consistency, never authenticates a worker or admits a task.
"""

import ast
import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from itertools import pairwise

from .graph import (
    Case,
    Execution,
    analyze,
    bind,
    decode_ordered,
    measured_call,
    native_inventory,
    ordered,
)
from .records import digest, path_role, test_files

_UNITS = ("1", "10", "100", "1000")
_FLIP = {"<": "<=", "<=": "<", ">": ">=", ">=": ">"}


def _id(value):
    return isinstance(value, str) and bool(re.fullmatch("[a-f0-9]{64}", value))


@dataclass(frozen=True)
class Site:
    path: str
    symbol: str
    start: int
    before: str
    after: str
    kind: str

    @property
    def key(self):
        return digest(asdict(self))


@dataclass(frozen=True)
class Flow:
    tree: str
    test: str
    input: str
    caller: str
    callee: str
    line: int
    column: int
    producer: str
    consumer: str
    token: str
    source: str
    produced: object
    consumed: object
    observation: str


@dataclass(frozen=True)
class Variant:
    mask: int
    tree: str
    files: dict[str, str]
    path: tuple[str, ...]


@dataclass(frozen=True)
class Endpoint:
    witness: str
    expected: object
    preserve: str
    unchanged: object


@dataclass(frozen=True)
class Observation:
    mask: int
    tree: str
    witness: str
    actual: object
    preserve: str
    kept: object
    visited: tuple[str, ...]
    flow: str


def _body(stmt):
    stack = [stmt]
    while stack:
        node = stack.pop()
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            continue
        yield node
        stack.extend(ast.iter_child_nodes(node))


def _candidates(path, source, definitions):
    """Generate one-file units from actual function bodies, ignoring comments and strings."""
    raw = source.encode()
    lines = raw.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    for fn in ast.parse(source).body:
        if not isinstance(fn, ast.FunctionDef):
            continue
        names = [
            d["name"]
            for d in definitions
            if not d["test"]
            and d["path"] == path
            and d["first"] == fn.lineno
            and d["name"].endswith("." + fn.name)
        ]
        if len(names) != 1:
            continue
        for stmt in fn.body:
            for node in _body(stmt):
                if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult | ast.FloorDiv):
                    factor = node.right
                    if not isinstance(factor, ast.Constant) or type(factor.value) is not int:
                        continue
                    start = offsets[factor.lineno - 1] + factor.col_offset
                    old = raw[
                        start : offsets[factor.end_lineno - 1] + factor.end_col_offset
                    ].decode()
                    if old in _UNITS:
                        for new in _UNITS:
                            if old != new:
                                yield Site(path, names[0], start, old, new, "int")
                if isinstance(node, ast.Return) and isinstance(node.value, ast.Tuple):
                    for item in node.value.elts:
                        if (
                            not isinstance(item, ast.Subscript)
                            or not isinstance(item.value, ast.Name)
                            or not isinstance(item.slice, ast.Slice)
                        ):
                            continue
                        if not any(
                            arg.arg == item.value.id
                            and isinstance(arg.annotation, ast.Name)
                            and arg.annotation.id == "str"
                            for arg in fn.args.args
                        ):
                            continue
                        for part in (item.slice.lower, item.slice.upper):
                            if isinstance(part, ast.Constant) and type(part.value) is int:
                                i = offsets[part.lineno - 1] + part.col_offset
                                old = raw[
                                    i : offsets[part.end_lineno - 1] + part.end_col_offset
                                ].decode()
                                for op in ("+1", "-1"):
                                    yield Site(path, names[0], i, old, f"({old}{op})", "str")
                if isinstance(node, ast.If) and isinstance(node.test, ast.Compare):
                    guard = node.test
                    if (
                        isinstance(guard.left, ast.Name)
                        and len(guard.ops) == 1
                        and isinstance(guard.ops[0], ast.Eq)
                        and isinstance(guard.comparators[0], ast.Constant)
                        and type(guard.comparators[0].value) is str
                    ):
                        start = offsets[guard.lineno - 1] + guard.col_offset
                        old = raw[
                            start : offsets[guard.end_lineno - 1] + guard.end_col_offset
                        ].decode()
                        yield Site(path, names[0], start, old, "True", "bool")
                if isinstance(node, ast.Compare) and len(node.ops) == 1:
                    start = offsets[node.left.end_lineno - 1] + node.left.end_col_offset
                    right = node.comparators[0]
                    gap = raw[start : offsets[right.lineno - 1] + right.col_offset]
                    old = gap.strip().decode()
                    if old in _FLIP:
                        yield Site(
                            path, names[0], start + gap.index(old.encode()), old, _FLIP[old], "bool"
                        )


def sites(files, seed=13, *, native=()):
    """Cap selected locations per file before forming any paths."""
    native = test_files(native)
    definitions = analyze(files, native=native)["definitions"]
    out = []
    for path, source in sorted(files.items()):
        if path_role(path, native=native) != "production":
            continue
        groups = defaultdict(list)
        for site in _candidates(path, source, definitions):
            groups[site.start].append(site)
        for start in sorted(groups, key=lambda s: digest([seed, path, s]))[:64]:
            out.extend(groups[start][:4])
    return tuple(out)


def _verify_path(graph, units, flows, cases, executions, files):
    if not 2 <= len(flows) <= 4096:
        raise ValueError("trace bound")
    executions = tuple(executions)
    bound = bind(graph, [asdict(f) for f in flows], cases=cases, executions=executions)
    # Index by independently registered invocation, not by the proposal's values.
    measured = {}
    for execution in executions:
        for call in execution.calls:
            key = execution.case, call.get("token")
            if key in measured or not _id(key[1]):
                raise ValueError("missing or repeated invocation token")
            measured[key] = call
    links = {(a.key, b.key): (a, b) for a, b in pairwise(units)}
    locations = {}
    tokens = set()
    visits = defaultdict(set)
    for f in flows:
        edge = f.producer, f.consumer
        if edge not in links:
            raise ValueError("unrelated sites")
        a, b = links[edge]
        case_key = digest([f.tree, f.test, f.input])
        record = measured.get((case_key, f.token))
        fields = (
            "caller",
            "callee",
            "line",
            "column",
            "producer",
            "consumer",
            "token",
            "source",
            "produced",
            "consumed",
        )
        if (
            not record
            or record.get("same") is not True
            or not all(k in record for k in fields)
            or digest([ordered(record[k]) for k in fields])
            != digest([ordered(getattr(f, k)) for k in fields])
            or _visited(files, (a, b), [record]) != edge
        ):
            raise ValueError("flow does not match measured invocation")
        loc = f.caller, f.callee, f.line, f.column
        if (
            locations.setdefault(edge, loc) != loc
            or {f.caller, f.callee} != {a.symbol, b.symbol}
            or not all(map(_id, (f.observation, f.input, f.token)))
            or f.source != f.token
            or type(f.produced).__name__ != a.kind
            or digest(ordered(f.produced)) != digest(ordered(f.consumed))
        ):
            raise ValueError("unverified typed value flow")
        key = f.test, f.input, f.observation
        if edge in visits[key] or f.token in tokens:
            raise ValueError("ambiguous path")
        tokens.add(f.token)
        visits[key].add(edge)
    if (
        len(bound["confirmed"]) != len(links)
        or len({k[1] for k, v in visits.items() if v == links.keys()}) < 2
    ):
        raise ValueError("require two distinct exercised path inputs")
    return bound["confirmed"]


def interventions(
    files: dict[str, str],
    units: tuple[Site, ...],
    flows: tuple[Flow, ...],
    *,
    cases=(),
    executions=(),
    native=(),
):
    """Mask bit i set means restore production file i to the green version."""
    if len(units) not in (2, 3) or len({u.path.casefold() for u in units}) != len(units):
        raise ValueError("require two or three distinct production files")
    native = native_inventory(native)
    if not set(units) <= set(sites(files, native=native)):
        raise ValueError("unregistered site")
    _verify_path(analyze(files, native=native), units, flows, cases, executions, files)
    path = tuple(u.key for u in units)
    variants = []
    for mask in range(1 << len(units)):
        overlay = files.copy()
        for i, u in enumerate(units):
            if mask & (1 << i):
                continue
            data = files[u.path].encode()
            out = data[: u.start] + u.after.encode() + data[u.start + len(u.before.encode()) :]
            overlay[u.path] = out.decode()
            ast.parse(overlay[u.path])
        variants.append(Variant(mask, digest(overlay), overlay, path))
    return tuple(variants)


@dataclass(frozen=True)
class PathRegistration:
    """The controller's pre-intervention path, green tree and executed linkage."""

    files: dict[str, str]
    units: tuple[Site, ...]
    flows: tuple[Flow, ...]
    endpoint: Endpoint
    cases: tuple[Case, ...]
    executions: tuple[Execution, ...]
    native: tuple[str, ...] = ()


@dataclass(frozen=True)
class MaskRun:
    """One worker transcript. First two cases are the endpoint and the control."""

    mask: int
    tree: str
    inputs: tuple
    raw: list
    receipts: tuple[str, ...] = ()

    def record(self):
        return dict(
            mask=self.mask,
            tree=self.tree,
            receipts=list(self.receipts),
            inputs=[ordered(x) for x in self.inputs],
            raw=[[ordered(value), [measured_call(c) for c in calls]] for value, calls in self.raw],
        )

    @classmethod
    def from_record(cls, record):
        run = cls(
            record["mask"],
            record["tree"],
            tuple(decode_ordered(x) for x in record["inputs"]),
            [
                [decode_ordered(value), [measured_call(c, decode=True) for c in calls]]
                for value, calls in record["raw"]
            ],
            tuple(record["receipts"]),
        )
        if digest(run.record()) != digest(record):
            raise ValueError("malformed mask record")
        return run


def panel_id(raw):
    return digest([[ordered(value), [measured_call(c) for c in calls]] for value, calls in raw])


def _same(left, right):
    # Ordered records are observations. Do not sort their field names.
    return json.dumps(left, allow_nan=False) == json.dumps(right, allow_nan=False)


def _verify_mask_calls(run, variant, units, locations):
    """Require ordered, invocation-bound transfers on this particular intervention."""
    if len(run.receipts) != len(run.inputs):
        return False
    links = [(a.key, b.key) for a, b in pairwise(units)]
    for i, (value, calls) in enumerate(run.raw):
        case = digest(ordered(run.inputs[i]))
        if run.receipts[i] != digest(
            [run.tree, i, case, [ordered(value), [measured_call(c) for c in calls]]]
        ):
            return False
        if not calls and i != 0:
            continue
        if len(calls) != len(links):
            return False
        for j, (edge, call) in enumerate(zip(links, calls, strict=True)):
            token = digest([run.tree, i, case, j, *edge, ordered(call["produced"])])
            if (
                call["tree"] != run.tree
                or type(call["case"]) is not int
                or call["case"] != i
                or call["input"] != case
                or type(call["line"]) is not int
                or type(call["column"]) is not int
                or (call["caller"], call["callee"], call["line"], call["column"]) != locations[edge]
                or (call["producer"], call["consumer"]) != edge
                or call["same"] is not True
                or call["token"] != token
                or call["source"] != token
                or type(call["produced"]).__name__ != units[j].kind
                or not _same(call["produced"], call["consumed"])
                or _visited(variant.files, units[j : j + 2], [call]) != edge
            ):
                return False
    return True


def _matrix(variants, observations, endpoint, registration, runs):
    n = len(variants)
    if (
        not isinstance(registration, PathRegistration)
        or n not in (4, 8)
        or len(observations) != n
        or len(runs) != n
        or not _same(asdict(registration.endpoint), asdict(endpoint))
        or not _id(endpoint.witness)
        or not _id(endpoint.preserve)
        or endpoint.witness == endpoint.preserve
        or len({v.tree for v in variants}) != n
        or len({o.flow for o in observations}) != n
    ):
        return False
    # Recompute all overlays from the separately registered green source. Site
    # keys or the caller's claimed full-repair workspace are insufficient.
    units = registration.units
    rebuilt = interventions(
        registration.files,
        units,
        registration.flows,
        cases=registration.cases,
        executions=registration.executions,
        native=registration.native,
    )
    if len(rebuilt) != n or any(type(x.mask) is not int for x in (*variants, *runs, *observations)):
        return False
    rows = {o.mask: o for o in observations}
    executions = {r.mask: r for r in runs}
    if set(rows) != set(range(n)) or set(executions) != set(rows):
        return False
    locations = {
        (f.producer, f.consumer): (f.caller, f.callee, f.line, f.column) for f in registration.flows
    }
    for v, expected in zip(variants, rebuilt, strict=True):
        if v != expected or digest(v.files) != expected.tree:
            return False
        row = rows[v.mask]
        run = executions[v.mask]
        if (
            row.tree != v.tree
            or run.tree != v.tree
            or len(run.raw) != len(run.inputs)
            or len(run.raw) < 2
            or panel_id(run.raw) != row.flow
            or row.witness != endpoint.witness
            or row.preserve != endpoint.preserve
            or digest(ordered(run.inputs[0])) != endpoint.witness
            or digest(ordered(run.inputs[1])) != endpoint.preserve
            or row.visited != v.path
        ):
            return False
        if not _verify_mask_calls(run, v, units, locations):
            return False
        (actual, _), (kept, _) = run.raw[:2]
        if (
            not _same(actual, row.actual)
            or not _same(kept, row.kept)
            or not _same(kept, endpoint.unchanged)
            or _same(actual, endpoint.expected) != (v.mask == n - 1)
        ):
            return False
    return True


def validate(variants, observations, endpoint: Endpoint, *, registration=None, runs=()) -> bool:
    """Verify one discovery matrix. Missing independent evidence always fails closed."""
    try:
        return _matrix(variants, observations, endpoint, registration, runs)
    except (
        AttributeError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        SyntaxError,
        RecursionError,
    ):
        return False


# A reviewed local feasibility experiment. Neither a production adapter nor an
# oracle. Only these two declarations from pinned training files are projected.
_CLICK = {
    "src/click/_base_utils.py": (
        "click._base_utils._split_opt",
        "026069923b41c02539b1e73f911b7c0e8bcf2c38751621c6eec830cbf998a9a4",
    ),
    "src/click/formatting.py": (
        "click.formatting.join_options",
        "bfc20d698ff516d3895b407fc694981645c9b289b46e1ce672abd5c0fa6fb53f",
    ),
}
_INPUTS = [["--verbose", "-q"], ["/s"], ["--verbose"], ["-q"], ["--debug"]]
_LINK_INPUTS = (2, 4)


def _click_units(files):
    for path, (_, lock) in _CLICK.items():
        if path not in files or digest(files[path]) != lock:
            raise ValueError("unreviewed source")
    # Only the tuple's first element reaches the consumer. Discard the suffix.
    units = sites(files)
    paths = []
    for path, (symbol, _) in _CLICK.items():
        relevant = [s for s in units if s.path == path and s.symbol == symbol]
        if not relevant:
            raise ValueError("missing registered sites")
        paths.append([s for s in relevant if s.start == min(x.start for x in relevant)])
    return sorted(
        [(a, b) for a in paths[0] for b in paths[1]], key=lambda p: digest([13, p[0].key, p[1].key])
    )


def _click_trace(args, events):
    for arg, row in zip(args, events, strict=True):
        if (
            row["opt"] != arg
            or type(row["prefix"]) is not str
            or row["consumed"] != row["prefix"]
            or row["same"] is not True
        ):
            raise ValueError("unobserved prefix at consumer")
    return True


_TRACE = r"""
import json,resource,signal,sys,itertools,dis
resource.setrlimit(resource.RLIMIT_AS,(512*1024**2,)*2)
resource.setrlimit(resource.RLIMIT_CPU,(30,31))
signal.alarm(45)
def trace(f,event,arg):
    if f.f_code not in (producer,consumer):
        return None
    if event=="call":
        f.f_trace_opcodes=True
        if f.f_code is producer:
            producer_lines.clear()
            producer_ops.clear()
    if event=="opcode":
        instruction=instructions[f.f_code].get(f.f_lasti)
        if instruction is None:
            return trace
        p=instruction.positions
        op=[instruction.opname,p.lineno,p.col_offset,p.end_lineno,p.end_col_offset]
        if f.f_code is producer and instruction.opname=="BINARY_SLICE":
            producer_ops.append(op)
        if f.f_code is consumer and events and p.lineno==323:
            if instruction.opname=="LOAD_FAST" and instruction.argval=="prefix":
                obj=f.f_locals["prefix"]
                events[-1]["operand"]=dict(op=op,value=obj,same=obj is events[-1]["prefix"])
                events[-1]["consumer_ops"].append(op)
            if instruction.opname=="COMPARE_OP":
                events[-1]["consumer_ops"].append(op)
    if event=="line" and f.f_code is producer:
        producer_lines.append(f.f_lineno)
    if event=="line" and f.f_code is consumer and events and f.f_lineno in (323,324,326):
        events[-1]["consumer_lines"].append(f.f_lineno)
    if event=="return" and f.f_code is producer:
        parent=f.f_back
        assert parent.f_code is consumer
        line,_,col,_=next(itertools.islice(parent.f_code.co_positions(),parent.f_lasti//2,None))
        events.append(dict(caller=consumer.co_filename,callee=producer.co_filename,
          line=line,column=col,opt=f.f_locals["opt"],prefix=arg[0],
          producer_lines=producer_lines.copy(),consumer_lines=[],tree=tree,case=case,
          producer_ops=producer_ops.copy(),consumer_ops=[],operand=None))
    if (event=="line" and f.f_code is consumer and events
        and "same" not in events[-1]):
        obj=f.f_locals["prefix"]
        events[-1].update(consumed=obj,same=obj is events[-1]["prefix"])
    return trace
data=json.load(open("tasks.json"))
observations=[]
for tree,job in data["programs"]:
    scope={}
    for name,src in job:
        exec(compile("from __future__ import annotations\n"+src,name,"exec"),scope)
    producer=scope["_split_opt"].__code__
    consumer=scope["join_options"].__code__
    instructions={code:{i.offset:i for i in dis.get_instructions(code)}
                  for code in (producer,consumer)}
    run=[]
    for case,options in enumerate(data["cases"]):
        producer_lines=[]
        producer_ops=[]
        events=[]
        sys._getframe().f_trace_opcodes=True
        sys.settrace(trace)
        try: answer=scope["join_options"](options)
        finally: sys.settrace(None)
        run.append([answer,events])
    observations.append(run)
print(json.dumps(observations))
"""


def _declarations(files):
    result = []
    for path, (name, _) in _CLICK.items():
        (fn,) = [
            f
            for f in ast.parse(files[path]).body
            if isinstance(f, ast.FunctionDef) and f.name == name.split(".")[-1]
        ]
        if fn.decorator_list or fn.lineno < 2:
            raise ValueError("unsupported projection")
        result.append([name, "\n" * (fn.lineno - 2) + ast.get_source_segment(files[path], fn)])
    return result


_TEST = "projection:" + digest(_TRACE)


def _opcode(name, node):
    return [name, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset]


def _operation(text, site):
    """Identify the unique expression owning this byte anchor in the current mask."""
    raw = text.encode()
    line = raw[: site.start].count(b"\n") + 1
    column = site.start - (raw.rfind(b"\n", 0, site.start) + 1)
    location = (line, column)
    matches = []
    for fn in ast.parse(text).body:
        if not isinstance(fn, ast.FunctionDef) or not site.symbol.endswith("." + fn.name):
            continue
        for statement in fn.body:
            for n in _body(statement):
                if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mult | ast.FloorDiv):
                    if (n.right.lineno, n.right.col_offset) == location:
                        matches.append((_opcode("BINARY_OP", n), n.left))
                if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Slice):
                    if (n.lineno, n.col_offset) <= location < (n.end_lineno, n.end_col_offset):
                        matches.append((_opcode("BINARY_SLICE", n), n.value))
                if isinstance(n, ast.Compare) and len(n.ops) == 1:
                    rhs = n.comparators[0]
                    if (n.lineno, n.col_offset) == location or (
                        n.left.end_lineno,
                        n.left.end_col_offset,
                    ) <= location < (rhs.lineno, rhs.col_offset):
                        matches.append((_opcode("COMPARE_OP", n), n.left))
    return matches[0] if len(matches) == 1 else (None, None)


def _reached(files, units, call):
    """Join exact operation and operand spans to one callee return and caller."""
    a, b = units
    if call["callee"] != a.symbol or call["caller"] != b.symbol or call.get("same") is not True:
        return ()
    reached = []
    for role, site in (("producer", a), ("consumer", b)):
        lines = call.get(role + "_lines")
        ops = call.get(role + "_ops")
        if (
            not isinstance(lines, list)
            or not all(type(n) is int for n in lines)
            or not isinstance(ops, list)
            or any(
                not isinstance(op, list) or len(op) != 5 or any(type(p) is not int for p in op[1:])
                for op in ops
            )
        ):
            raise ValueError("missing invocation instruction positions")
        expected, operand = _operation(files[site.path], site)
        if expected is None or expected[1] not in lines or ops.count(expected) != 1:
            continue
        if role == "consumer":
            if isinstance(operand, ast.Call):
                read = _opcode("CALL", operand)
                if (operand.lineno, operand.col_offset) != (call["line"], call["column"]):
                    continue
            elif isinstance(operand, ast.Name):
                read = _opcode("LOAD_FAST", operand)
                sample = call.get("operand")
                if (
                    not isinstance(sample, dict)
                    or sample.get("same") is not True
                    or sample.get("op") != read
                    or "consumed" not in call
                    or not _same(sample.get("value"), call["consumed"])
                ):
                    continue
            else:
                continue
            if ops.count(read) != 1 or ops.index(read) >= ops.index(expected):
                continue
        reached.append(site.key)
    return tuple(reached)


def _visited(files, units, calls):
    """A line or a sibling instruction alone never proves the selected transfer."""
    for call in calls:
        found = _reached(files, units, call)
        if len(found) == 2:
            return found
    raise ValueError("missing executed expression or operand")


def _run(programs):
    from ..v12 import sandbox

    payload = {"programs": programs, "cases": _INPUTS}
    return json.loads(sandbox.batch({"tasks.json": json.dumps(payload)}, _TRACE, timeout=60))


def _panel_execution(case, value, calls):
    sites = tuple({k: call[k] for k in ("caller", "callee", "line", "column")} for call in calls)
    return Execution(case.key, panel_id([[value, calls]]), sites, attempt=case.attempt)


def _registration(run, graph):
    cases = [Case(graph["tree"], _TEST, options) for options in _INPUTS]
    executions = []
    events = []
    location = ("caller", "callee", "line", "column")
    worker_fields = {
        *location,
        "tree",
        "case",
        "opt",
        "prefix",
        "consumed",
        "same",
        "operand",
        "consumer_lines",
        "producer_lines",
        "consumer_ops",
        "producer_ops",
    }
    for i, (case, (value, calls)) in enumerate(zip(cases, run, strict=True)):
        _click_trace(case.value, calls)
        for call in calls:
            if (
                call.keys() != worker_fields
                or call["tree"] != case.tree
                or type(call["case"]) is not int
                or call["case"] != i
                or call["producer_lines"] != [9, 10, 12, 13 if call["opt"].startswith("--") else 14]
                or call["consumer_lines"] not in ([323, 326], [323, 324, 326])
            ):
                raise ValueError("worker invocation drift")
        # The raw worker panel proves site visits. Only _links can add
        # complete transfer claims for a particular registered pair.
        execution = _panel_execution(case, value, calls)
        executions.append(execution)
        for site in execution.calls:
            events.append(
                dict(
                    **site,
                    tree=case.tree,
                    test=_TEST,
                    input=case.input_id,
                    observation=execution.receipt,
                )
            )
        # Check the returned pair against the observed prefixes and branch visits.
        by_prefix = sorted(calls, key=lambda c: len(c["prefix"]))
        expected = [
            ", ".join(c["opt"] for c in by_prefix),
            any(324 in c["consumer_lines"] for c in calls),
        ]
        if not _same(value, expected):
            raise ValueError("endpoint disagrees with observed calls")
    evidence = dict(cases=cases, executions=executions)
    if len(bind(graph, events, **evidence)["confirmed"]) != 1:
        raise ValueError("unbound execution")
    return evidence


def _links(files, units, reference, evidence):
    """Index only singleton observations that reached both sites on one call."""
    cases = []
    executions = []
    flows = []
    for i in _LINK_INPUTS:
        case = evidence["cases"][i]
        value, calls = reference[i]
        (event,) = calls
        producer, consumer = _visited(files, units, calls)
        panel = _panel_execution(case, value, calls)
        registered = evidence.get("executions", ())
        if i >= len(registered) or digest(panel.record()) != digest(registered[i].record()):
            raise ValueError("unregistered or changed worker observation")
        token = digest([case.key, panel.receipt, 0, measured_call(event)])
        # The consumer source token is available only for an identity-preserving
        # transfer recorded on this invocation by the worker.
        call = dict(
            **event,
            producer=producer,
            consumer=consumer,
            token=token,
            source=token if event["same"] is True else None,
            produced=event["prefix"],
        )
        execution = Execution(case.key, value, (call,), attempt=panel.attempt)
        cases.append(case)
        executions.append(execution)
        flows.append(
            Flow(
                case.tree,
                case.test,
                case.input_id,
                call["caller"],
                call["callee"],
                call["line"],
                call["column"],
                producer,
                consumer,
                token,
                call["source"],
                call["produced"],
                call["consumed"],
                execution.receipt,
            )
        )
    return tuple(flows), dict(cases=cases, executions=executions)


def _click_mask(v, units, run):
    """Project only full site transfers from the validated worker inventory.

    Single-prefix calls exit via another return statement, so they are retained
    in the original raw inventory but never credited as exercising this path.
    """
    raw = []
    receipts = []
    for i, (value, calls) in enumerate(run):
        observed = []
        case = digest(ordered(_INPUTS[i]))
        for event in calls:
            if 13 not in event["producer_lines"]:
                continue
            edge = _reached(v.files, units, event)
            if len(edge) != 2:
                continue
            token = digest([v.tree, i, case, len(observed), *edge, ordered(event["prefix"])])
            observed.append(
                dict(
                    **event,
                    input=case,
                    producer=edge[0],
                    consumer=edge[1],
                    produced=event["prefix"],
                    token=token,
                    source=token if event["same"] is True else None,
                )
            )
        raw.append([value, observed])
        receipts.append(
            digest([v.tree, i, case, [ordered(value), [measured_call(c) for c in observed]]])
        )
    return MaskRun(v.mask, v.tree, tuple(_INPUTS), raw, tuple(receipts))


def _evaluate(fetch):

    from .records import LOCK, ROOT, roster, snapshot

    origin = "pallets/click"
    if dict(roster()).get(origin) != "train":
        raise ValueError("ineligible family")
    identity, files = snapshot(ROOT / "inputs" / "pallets--click.git", LOCK[origin])
    paths = _click_units(files)
    graph = analyze(files)
    (reference,) = fetch([(graph["tree"], _declarations(files))])
    evidence = _registration(reference, graph)
    if [r[0] for r in reference] != [
        ["-q, --verbose", False],
        ["/s", True],
        ["--verbose", False],
        ["-q", False],
        ["--debug", False],
    ]:
        raise ValueError("independent baseline mismatch")
    endpoint = Endpoint(
        digest(ordered(_INPUTS[0])),
        ["-q, --verbose", False],
        digest(ordered(_INPUTS[1])),
        ["/s", True],
    )
    attempts = []
    for units in paths:
        flows, linked = _links(files, units, reference, evidence)
        variants = interventions(files, units, flows, **linked)
        confirmed = bind(graph, [asdict(f) for f in flows], **linked)["confirmed"]
        runs = fetch([(v.tree, _declarations(v.files)) for v in variants])
        for variant, run in zip(variants, runs, strict=True):
            _registration(run, analyze(variant.files))
        missing = [
            variant.mask
            for variant, run in zip(variants, runs, strict=True)
            if any(
                _reached(variant.files, units, run[i][1][0]) != variant.path
                for i in (0, *_LINK_INPUTS)
            )
        ]
        if panel_id(runs[-1]) != panel_id(reference):
            raise ValueError("restored task drift")
        masks = tuple(_click_mask(v, units, r) for v, r in zip(variants, runs, strict=True))
        rows = [
            Observation(
                v.mask,
                v.tree,
                endpoint.witness,
                r[0][0],
                endpoint.preserve,
                r[1][0],
                _reached(v.files, units, r[0][1][0]),
                panel_id(masks[v.mask].raw),
            )
            for v, r in zip(variants, runs, strict=True)
        ]
        attempts.append(
            dict(
                sites=[asdict(s) for s in units],
                flows=[asdict(f) for f in flows],
                observations=[asdict(o) for o in rows],
                runs=runs,
                mask_runs=[m.record() for m in masks],
                missing_site_masks=missing,
                matrix=not missing
                and validate(
                    variants,
                    rows,
                    endpoint,
                    registration=PathRegistration(files, units, flows, endpoint, **linked),
                    runs=masks,
                ),
            )
        )
    return dict(
        source=identity["tree"],
        confirmed=confirmed,
        linking_inputs=list(_LINK_INPUTS),
        inputs=_INPUTS,
        reference=reference,
        profile="reviewed-projection",
        qualified=False,
        endpoint=asdict(endpoint),
        attempts=attempts,
        script=digest(_TRACE),
    )


def discovery():
    return _evaluate(_run)


def recheck(result):
    """Re-derive every local claim from locked source and stored calls, without execution.

    This verifies consistency. Only signed external receipts could attest origin.
    """
    try:
        if result.get("qualified") is not False or result.get("script") != digest(_TRACE):
            return False
        batches = iter([[result["reference"]], *[a["runs"] for a in result["attempts"]]])
        rebuilt = _evaluate(lambda _: next(batches))
        return digest(rebuilt) == digest(result)
    except (KeyError, IndexError, TypeError, AttributeError, ValueError, StopIteration):
        return False
