"""Propose byte-anchored single edits. Only effect witnesses can survive discovery."""

import ast
import hashlib
import inspect
import itertools
import json
import re
from bisect import bisect_right
from collections import defaultdict

from .records import digest, path_role, test_files

_FLIP = {b"<": b"<=", b"<=": b"<", b">": b">=", b">=": b">"}
_OPS = {ast.Lt: b"<", ast.LtE: b"<=", ast.Gt: b">", ast.GtE: b">="}


def _production(path, *, native=()):
    return path_role(path, native=native) == "production"


def _offsets(source):
    return list(itertools.accumulate([0] + [len(x) for x in source.splitlines(keepends=True)]))


def slice_markers(text: str) -> tuple[tuple[int, int, str], ...]:
    """Public lexical attack, returning character offsets and a proposed replacement."""
    return tuple(
        (m.start(2), m.end(2), m[3])
        for m in re.finditer(r"([\[:])\s*(\((\w+)[+-]1\))(?=\s*([:\]]))", text)
        if ":" in (m[1], m[4])
    )


def shift_slice(raw: bytes, direction: str) -> bytes:
    if (
        type(raw) is not bytes
        or not re.fullmatch(rb"(?:0|[1-9][0-9]*)", raw)
        or direction not in ("+1", "-1")
    ):
        raise ValueError("invalid slice substitution")
    return str(int(raw) + int(direction)).encode("ascii")


def _operators(node, data, offsets):
    if isinstance(node, ast.Compare):
        left = node.left
        for op, right in zip(node.ops, node.comparators, strict=True):
            symbol = _OPS.get(type(op))
            if symbol is not None:
                i = offsets[left.end_lineno - 1] + left.end_col_offset
                j = offsets[right.lineno - 1] + right.col_offset
                gap = data[i:j]
                if gap.strip() == symbol:
                    k = i + gap.index(symbol)
                    yield k, k + len(symbol), _FLIP[symbol], "boundary"
            left = right
    if isinstance(node, ast.Slice):
        for part in (node.lower, node.upper):
            if isinstance(part, ast.Constant) and type(part.value) is int:
                i = offsets[part.lineno - 1] + part.col_offset
                j = offsets[part.end_lineno - 1] + part.end_col_offset
                if not re.fullmatch(rb"(?:0|[1-9][0-9]*)", data[i:j]):
                    continue
                for delta in ("+1", "-1"):
                    yield i, j, shift_slice(data[i:j], delta), "slice"
    if isinstance(node, ast.If) and isinstance(node.test, ast.BoolOp):
        # Remove one predicate while retaining a real conditional branch. Copy
        # the exact suffix, and reject an unbalanced or differently parsed tail.
        part = node.test
        rest = part.values[1:]
        expected = rest[0] if len(rest) == 1 else ast.BoolOp(op=part.op, values=rest)
        if isinstance(expected, ast.Constant) or any(
            isinstance(n, ast.NamedExpr) for n in ast.walk(part)
        ):
            return
        i = offsets[part.lineno - 1] + part.col_offset
        j = offsets[part.end_lineno - 1] + part.end_col_offset
        k = offsets[rest[0].lineno - 1] + rest[0].col_offset
        end = offsets[rest[-1].end_lineno - 1] + rest[-1].end_col_offset
        after = data[k:end]
        if b"\n" in after or b"\r" in after:
            after = b"(" + after + b")"
        try:
            parsed = ast.parse(after, mode="eval").body
        except (ValueError, SyntaxError, RecursionError):
            return
        if ast.dump(parsed) == ast.dump(expected):
            yield i, j, after, "guard"
    if (
        isinstance(node, ast.Call)
        and len(node.args) >= 2
        and not (
            isinstance(node.func, ast.Name)
            and node.func.id in {"isinstance", "issubclass", "getattr", "setattr"}
        )
    ):
        # A structural proposal is never proof of compatible runtime types.
        # In source order, retain at most four distinct positional swaps per call.
        names = [arg for arg in node.args if isinstance(arg, ast.Name)]
        if len({arg.id for arg in names}) <= 1:
            return
        emitted = 0
        for a, b in itertools.combinations(names, 2):
            if a.id == b.id:
                continue
            i = offsets[a.lineno - 1] + a.col_offset
            left_end = offsets[a.end_lineno - 1] + a.end_col_offset
            right_start = offsets[b.lineno - 1] + b.col_offset
            j = offsets[b.end_lineno - 1] + b.end_col_offset
            # Preserve exact spelling, comments, whitespace and intermediate operands.
            yield (
                i,
                j,
                data[right_start:j] + data[left_end:right_start] + data[i:left_end],
                "argument",
            )
            emitted += 1
            if emitted == 4:
                break


def constant_guard_lines(text: str) -> tuple[int, ...]:
    """Public marker probe on Python source alone. No edit or answer inputs."""
    return _guard_locations(ast.parse(text))


def _guard_locations(tree):
    return tuple(
        sorted(
            node.test.lineno
            for node in ast.walk(tree)
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.Constant)
            and type(node.test.value) is bool
        )
    )


def proposals(files, limit=100, *, native=()):
    """Static proposal inventory. Same-typed argument use is unproven until observed."""
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("proposal cap")
    native = test_files(native)
    candidates = []
    for path, src in sorted(files.items()):
        if not _production(path, native=native):
            continue
        try:
            tree = ast.parse(src)
        except (SyntaxError, ValueError, RecursionError):
            continue
        raw = src.encode()
        offsets = _offsets(raw)
        file_id = hashlib.sha256(raw).hexdigest()
        sites = defaultdict(list)
        for fn in ast.walk(tree):
            if not isinstance(fn, ast.FunctionDef):
                continue
            for node in ast.walk(fn):
                for start, end, after, op in _operators(node, raw, offsets):
                    d = dict(
                        path=path,
                        fn=fn.name,
                        first=fn.lineno,
                        file_id=file_id,
                        start=start,
                        end=end,
                        before=raw[start:end].decode(),
                        after=after.decode(),
                        line=node.lineno,
                        op=op,
                    )
                    key = digest([file_id, start, end])
                    # Preserve the locked sampling order based on enclosing syntax.
                    # Bind the returned identity to the physical byte anchor instead.
                    sort_key = digest(d)
                    d["line"] = bisect_right(offsets, start)
                    sites[key].append((sort_key, {**d, "id": digest(d)}))
        for site in sorted(sites)[:64]:
            # Prefer the innermost function for nested syntax.
            distinct = {}
            for order, item in sorted(sites[site], key=lambda x: x[1]["first"]):
                distinct[item["after"]] = (order, item)
            candidates.extend(list(distinct.values())[:4])
    return [x for key, x in sorted(candidates, key=lambda pair: pair[0])[:limit]]


def apply(files, edit, *, native=()):
    return apply_tree(files, edit, native=native)[0]


def apply_tree(files, edit, *, native=()):
    """Return the edited snapshot and its syntax for public source-only probes."""
    if not _production(edit["path"], native=native):
        raise ValueError("protected edit")
    raw = files[edit["path"]].encode()
    i, j = edit["start"], edit["end"]
    if (
        hashlib.sha256(raw).hexdigest() != edit["file_id"]
        or not 0 <= i < j <= len(raw)
        or raw[i:j] != edit["before"].encode()
        or edit["line"] != bisect_right(_offsets(raw), i)
        or digest({k: v for k, v in edit.items() if k != "id"}) != edit["id"]
    ):
        raise ValueError("site drift")
    out = (raw[:i] + edit["after"].encode() + raw[j:]).decode()
    return {**files, edit["path"]: out}, ast.parse(out)


_BUILTINS = set(
    "len int float bool str bytes max min round abs isinstance tuple list dict sum any all "
    "sorted reversed enumerate zip ValueError TypeError IndexError KeyError".split()
)
_METHODS = set(
    "upper lower startswith endswith strip lstrip rstrip replace split rsplit join "
    "count index get items values keys find partition isdigit isalpha casefold append".split()
)
_FORBIDDEN = (
    ast.Global,
    ast.Nonlocal,
    ast.With,
    ast.Import,
    ast.ImportFrom,
    ast.Lambda,
    ast.While,
    ast.Yield,
    ast.YieldFrom,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.Delete,
    ast.Pow,
    ast.LShift,
)


def _restricted(fn):
    if fn.decorator_list or fn.type_params or fn.args.kwarg or fn.args.vararg or fn.args.kwonlyargs:
        return False
    args = fn.args.posonlyargs + fn.args.args
    if not 1 <= len(args) <= 3 or args[0].arg in {"self", "cls"} or fn.end_lineno - fn.lineno > 55:
        return False
    fn.returns = None
    for arg in args:
        arg.annotation = None
    if any(not isinstance(d, ast.Constant) for d in fn.args.defaults):
        return False
    names = {a.arg for a in args} | {
        n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
    }
    for n in ast.walk(fn):
        if isinstance(n, _FORBIDDEN) or isinstance(n, ast.FunctionDef) and n is not fn:
            return False
        if isinstance(n, ast.Name) and n.id not in names | _BUILTINS:
            return False
        if isinstance(n, ast.Attribute) and n.attr not in _METHODS:
            return False
        if isinstance(n, ast.Call):
            if isinstance(n.func, ast.Name):
                if n.func.id not in _BUILTINS or n.func.id in names:
                    return False
            elif not isinstance(n.func, ast.Attribute):
                return False
    return True


def _inputs(fn):
    values = [
        -2,
        -1,
        0,
        1,
        2,
        3,
        7,
        10,
        12,
        50,
        99,
        100,
        101,
        365,
        "",
        "a",
        "ABC",
        "a/b",
        " b ",
        "1.2.3",
        "http://a",
        [],
        [1],
        [1, 2],
        {},
        None,
        True,
    ]
    literals = [
        n.value
        for n in ast.walk(fn)
        if isinstance(n, ast.Constant) and type(n.value) is int and abs(n.value) <= 1000
    ]
    values.extend(x + d for x in literals[:5] for d in (0, -1, 1))
    values.extend(
        [
            '"sample"',
            "'abc'",
            "a; b=c",
            "text/plain; charset=utf-8",
            [3, 2],
            [3, 1],
            [4, 1],
            ['"foo"'],
            False,
        ]
    )
    size = len(fn.args.args) + len(fn.args.posonlyargs)
    for count in range(max(1, size - len(fn.args.defaults)), size + 1):
        if count == 2:
            yield from ([i, [[1, 3]]] for i in (0, 1, 2, 3, 4))
            for item in ast.walk(fn):
                if (
                    isinstance(item, ast.Tuple)
                    and len(item.elts) == 2
                    and all(isinstance(n, ast.Constant) and type(n.value) is int for n in item.elts)
                ):
                    yield [[n.value for n in item.elts], False]
                    yield [[n.value for n in item.elts], True]
        for v in values:
            yield [v] * count
            if count > 1:
                yield [v] + [1] * (count - 1)
                yield [1] * (count - 1) + [v]


def projections(files, *, native=()):
    """Restricted stand-alone projections. No credit for native execution or independent truth."""
    native = test_files(native)
    result = []
    for path, src in sorted(files.items()):
        if not _production(path, native=native):
            continue
        try:
            tree = ast.parse(src)
        except (SyntaxError, ValueError, RecursionError):
            continue
        groups = defaultdict(list)
        for e in proposals({path: src}):
            groups[(e["first"], e["fn"])].append(e)
        for f in tree.body:
            if not isinstance(f, ast.FunctionDef) or not _restricted(f):
                continue
            variants = []
            for edit in groups.get((f.lineno, f.name), []):
                try:
                    new = ast.parse(apply(files, edit)[path])
                    changed = next(
                        n
                        for n in new.body
                        if isinstance(n, ast.FunctionDef)
                        and n.name == f.name
                        and n.lineno == f.lineno
                    )
                except (SyntaxError, StopIteration):
                    continue
                if _restricted(changed):
                    variants.append({"id": edit["id"], "code": ast.unparse(changed), "edit": edit})
            if variants:
                original = ast.unparse(f)
                cases = {digest(x): x for x in _inputs(f)}
                result.append(
                    dict(
                        id=digest([path, f.lineno, original]),
                        path=path,
                        fn=f.name,
                        code=original,
                        variants=variants,
                        cases=list(cases.values()),
                    )
                )
    return result


def _encode_value(value):
    def pack(v):
        if type(v) in (list, tuple):
            return [type(v).__name__, [pack(child) for child in v]]
        if type(v) is dict:
            if any(type(k) is not str for k in v):
                raise ValueError("unsupported record key")
            return ["record", [[k, pack(child)] for k, child in v.items()]]
        if type(v) not in (str, int, bool, type(None)):
            raise ValueError("unsupported observation")
        return [type(v).__name__, v]

    payload = json.dumps(pack(value), separators=(",", ":"), allow_nan=False)
    if len(payload) > 1024:
        raise ValueError("oversized observation")
    return payload


def _validate_value(payload):
    def unpack(node):
        if type(node) is not list or len(node) != 2 or type(node[0]) is not str:
            raise ValueError("invalid observation")
        kind, v = node
        if kind == "record" and type(v) is list:
            fields = {}
            for pair in v:
                if (
                    type(pair) is not list
                    or len(pair) != 2
                    or type(pair[0]) is not str
                    or pair[0] in fields
                ):
                    raise ValueError("invalid field")
                fields[pair[0]] = unpack(pair[1])
            return fields
        if kind in ("tuple", "list") and type(v) is list:
            children = [unpack(child) for child in v]
            return tuple(children) if kind == "tuple" else children
        if type(v) in (str, int, bool, type(None)) and type(v).__name__ == kind:
            return v
        raise ValueError("invalid value type")

    if len(payload) > 1024 or _encode_value(unpack(json.loads(payload))) != payload:
        raise ValueError("noncanonical observation")


def screen(batch, observations):
    """Compare only pairs returning valid values. Error-only deltas earn no witness."""
    hits = []
    for unit, row in zip(batch, observations, strict=True):
        if (
            unit["id"] != row["id"]
            or set(row["variants"]) != {v["id"] for v in unit["variants"]}
            or ("cases" in unit and len(unit["cases"]) != len(row["baseline"]))
        ):
            raise ValueError("projection mismatch")
        for site, out in sorted(row["variants"].items()):
            changed = []
            preserved = []
            for i, (a, b) in enumerate(zip(row["baseline"], out, strict=True)):
                if any(
                    type(v) is not list
                    or len(v) != 2
                    or type(v[0]) is not int
                    or v[0] not in (0, 1)
                    or type(v[1]) is not str
                    for v in (a, b)
                ):
                    raise ValueError("invalid observation")
                for status, payload in (a, b):
                    if status == 0:
                        _validate_value(payload)
                    elif not re.fullmatch(r"[a-zA-Z_]\w{0,95}", payload):
                        raise ValueError("invalid worker error class")
                if a[0] == b[0] == 0:
                    (changed if a[1] != b[1] else preserved).append(i)
            if changed and preserved:
                hits.append(dict(site=site, unit=unit["id"], changed=changed, preserved=preserved))
    return hits


# This literal is only sent to the reviewed network-disabled Docker BuildKit boundary.
_WORKER = r"""
import builtins,json,resource,signal,sys
resource.setrlimit(resource.RLIMIT_AS,(512*1024**2,)*2)
resource.setrlimit(resource.RLIMIT_CPU,(30,31))
signal.alarm(45)
def observe(code,fn,cases):
    scope={"__builtins__":{k:getattr(builtins,k) for k in NAMES}}
    exec(compile(code,'projection','exec'),scope)
    out=[]
    for args in cases:
        try:
            result=scope[fn](*json.loads(json.dumps(args)))
            out.append([0,_encode_value(result)])
        except Exception as e:out.append([1,type(e).__name__])
    return out
data=[]
for row in json.load(open("inputs.json",encoding="utf8")):
    run=lambda code:observe(code,row["fn"],row["cases"])
    data.append(dict(id=row["id"],baseline=run(row["code"]),
        variants={v["id"]:run(v["code"]) for v in row["variants"]}))
print(json.dumps(data,sort_keys=True,separators=(',',':')))
"""


def run_projection(files):
    from ..v12.sandbox import batch

    units = projections(files)
    if not units:
        return [], []
    script = "NAMES=" + repr(sorted(_BUILTINS)) + "\n" + inspect.getsource(_encode_value) + _WORKER
    # The local guard-ablation projection is limited to reviewed snippets.
    # No change in the scripted cases or access to repository imports.
    reviewed = {
        "02beb09556391da7f924dd0360c0879a3f0465e0e132f5b2e731d6c5c0e89611",
        "132b7fb50c8cf5a6e1ab1bdbc555a705f990ce85d77e231761e5d18509669a73",
        "bad4003aacb1bef0333174b220fbd72dc40957d3a0e18ec32ce2ca9027a45f2e",
        "35a78e5a6314f3b776d504192bff9f3a3e145775b5c89d630abb621bbd05d1c1",
    }
    if digest(units) not in reviewed:
        raise ValueError("unreviewed projection")
    raw = batch({"inputs.json": json.dumps(units)}, script, timeout=60)
    return units, json.loads(raw)


def inventory(files, *, native=()):
    """Allocate before execution. Projectable edits reserve seats in the same 100-site cap."""
    native = test_files(native)
    units = projections(files, native=native)
    reserved = {v["id"]: v["edit"] for u in units for v in u["variants"]}
    if len(reserved) > 100:
        raise ValueError("projection cap")
    for edit in proposals(files, native=native):
        if len(reserved) == 100:
            break
        reserved.setdefault(edit["id"], edit)
    return [reserved[k] for k in sorted(reserved)], units
