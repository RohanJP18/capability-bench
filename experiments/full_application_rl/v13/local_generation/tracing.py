"""Standard-library acquisition plugin copied into the restricted child interpreter."""

import dis
import os
import sys

if __name__ != "__main__":
    from .oracle import frame


def _value(x):
    if type(x) in (int, bool, str, type(None)) and (type(x) is not str or len(x) < 256):
        try:
            return frame(x)
        except ValueError:
            pass
    return None


# Only pinned built-in identities cross the boundary. Never read exception messages.
_EXIT_TYPES = (
    ArithmeticError,
    AssertionError,
    AttributeError,
    IndexError,
    KeyError,
    LookupError,
    NotImplementedError,
    OverflowError,
    RuntimeError,
    StopIteration,
    TypeError,
    ValueError,
    ZeroDivisionError,
)
EXCEPTIONS = tuple("builtins." + typ.__name__ for typ in _EXIT_TYPES)


class Trace:
    def __init__(self, config):
        self.production = {os.path.abspath(k): k for k in config["production"]}
        self.lines = set()
        self.calls = []
        self.live = {}
        self.spans = {}
        self.exceptions = {}
        self.over = False
        self.node = None

    def pytest_runtest_logreport(self, report):
        if report.when == "call":
            sys.settrace(None)
            self.node = None
            self.live.clear()
            self.exceptions.clear()

    def pytest_runtest_call(self, item):
        self.node = item.nodeid
        sys.settrace(self.track)

    def track(self, f, event, arg):
        path = self.production.get(f.f_code.co_filename)
        if not path or self.node is None or self.over:
            return None
        if len(self.lines) >= 100000 or len(self.calls) >= 20000:
            self.over = True
            return None
        if event == "line":
            self.lines.add((self.node, path, f.f_lineno))
        elif event == "call":
            back = f.f_back
            kw = f.f_code
            caller = back.f_code
            if caller not in self.spans:
                self.spans[caller] = {
                    inst.offset: list(inst.positions)
                    for inst in dis.get_instructions(caller, show_caches=True)
                }
            pos = self.spans[caller].get(back.f_lasti)
            names = kw.co_varnames[: kw.co_argcount + kw.co_kwonlyargcount]
            args = {k: _value(f.f_locals[k]) for k in names if k in f.f_locals}
            index = len(self.calls) + 1
            self.calls.append(
                [
                    index,
                    self.live.get(id(back)),
                    self.node,
                    path,
                    kw.co_qualname,
                    kw.co_firstlineno,
                    pos,
                    args,
                    None,
                    back.f_lasti,
                ]
            )
            self.live[id(f)] = index
        elif event == "exception":
            typ = arg[0]
            self.exceptions[id(f)] = next(
                (name for cls, name in zip(_EXIT_TYPES, EXCEPTIONS, strict=True) if typ is cls),
                None,
            )
        elif event == "return":
            i = self.live.pop(id(f), None)
            escaped = self.exceptions.pop(id(f), None)
            if i:
                opcode = dis.opname[f.f_code.co_code[f.f_lasti]]
                if opcode in ("RETURN_VALUE", "RETURN_CONST"):
                    self.calls[i - 1][8] = _value(arg)
                elif escaped is not None and opcode != "YIELD_VALUE":
                    self.calls[i - 1][8] = ["exception", escaped]
                # Unknown exceptional exits and yields stay opaque.
        return self.track

    def finish(self):
        return dict(lines=sorted(self.lines), calls=self.calls, overflow=self.over)


# Host analysis
def joins(calls):
    """Nominations only. Overlapping argument spans cannot by themselves confer D credit."""
    by_parent = {}
    result = []
    for c in calls:
        if c[1] is None or not c[6] or None in c[6]:
            continue
        siblings = by_parent.setdefault((c[1], c[2]), [])
        a, b, x, y = c[6]
        for arg, value in c[7].items():
            if value is None or value[0] not in ("bool", "str", "int"):
                continue
            hits = []
            for p in siblings:
                left, h, i, j = p[6]
                if p[3] != c[3] and p[8] == value and (a, x) < (left, i) and (h, j) < (b, y):
                    hits.append(p[0])
            if len(hits) == 1:
                result.append((hits[0], c[0], arg))
        siblings.append(c)
    return result


def causal(producer, consumer, endpoint, rows):
    """Check the pure scalar subset, on observations already joined to invocation ordinals.

    Rows are mask, input, producer return, argument, consumer return, endpoint.
    Only two files and an exact direct return are supported by this local proof.
    """
    import ast
    import operator

    from .sources import require

    def plain(src):
        (node,) = ast.parse(src).body
        require(type(node) is ast.FunctionDef and not node.decorator_list)
        require(
            not (
                node.args.defaults
                or node.args.kwonlyargs
                or node.args.vararg
                or node.args.kwarg
                or node.args.posonlyargs
            )
        )
        (arg,) = node.args.args
        require(
            arg.annotation is None and node.returns is None and not getattr(node, "type_params", ())
        )
        (ret,) = node.body
        require(type(ret) is ast.Return)
        return node.name, arg.arg, ret.value

    def compare(expr, name, value, clean):
        require(type(expr) is ast.Compare and type(expr.left) is ast.Name and expr.left.id == name)
        (op,) = expr.ops
        (bound,) = expr.comparators
        require(
            type(bound) is ast.Constant
            and type(value) in (str, int, bool)
            and type(value) is type(bound.value)
        )
        ops = {
            ast.Lt: (operator.lt, operator.le),
            ast.LtE: (operator.le, operator.lt),
            ast.Gt: (operator.gt, operator.ge),
            ast.GtE: (operator.ge, operator.gt),
            ast.Eq: (operator.eq, operator.ne),
            ast.NotEq: (operator.ne, operator.eq),
        }
        return ops[type(op)][0 if clean else 1](value, bound.value)

    def arm(node, name, x):
        if type(node) is ast.Name and node.id == name:
            return x
        require(type(node) is ast.Constant and type(node.value) is type(x))
        return node.value

    try:
        f, x, p = plain(producer)
        g, y, q = plain(consumer)
        name, z, last = plain(endpoint)
        require(len({name, f, g}) == 3 and z not in (f, g))
        direct = ast.parse(f"{g}({f}({z}))", mode="eval").body
        require(ast.dump(direct) == ast.dump(last))
        table = {}
        for mask, v, out, arg, res, end in rows:
            require(type(mask) is int and mask in range(4) and type(v) in (int, bool, str))
            if type(p) is ast.IfExp:
                condition = compare(p.test, x, v, mask & 1)
                expected = arm(p.body if condition else p.orelse, x, v)
            else:
                expected = compare(p, x, v, mask & 1)
            require(frame(expected) == frame(out) == frame(arg))
            require(compare(q, y, arg, mask & 2) is res and res is end)
            bucket = table.setdefault((type(v), v), {})
            require(mask not in bucket)
            bucket[mask] = res
        require(all(len(b) == 4 for b in table.values()))
        patterns = {tuple(b[m] for m in range(4)) for b in table.values()}
        return (False, False, False, True) in patterns and (True,) * 4 in patterns
    except (AttributeError, KeyError, ValueError, TypeError, SyntaxError):
        return False
