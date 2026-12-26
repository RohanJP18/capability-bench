"""Derive invertible repair tasks from code, without running project code on the host."""

import ast
import re
from collections import Counter, defaultdict

from .sources import encode, key, production, require, sha

OPS = {
    ast.Lt: ("<", "<="),
    ast.LtE: ("<=", "<"),
    ast.Gt: (">", ">="),
    ast.GtE: (">=", ">"),
    ast.Eq: ("==", "!="),
    ast.NotEq: ("!=", "=="),
}


def _parse(raw):
    """Pin syntax warnings on archived source. Genuine syntax errors still propagate."""
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return ast.parse(raw)


def sites(path, source, coverage=None):
    tree = _parse(source)
    lines = source.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))

    def start(n):
        return offsets[n.lineno - 1] + n.col_offset

    def end(n):
        return offsets[n.end_lineno - 1] + n.end_col_offset

    edits = []
    for node in ast.walk(tree):
        if coverage is not None and not coverage.get(getattr(node, "lineno", 0)):
            continue
        choices = []
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            left, right = node.left, node.comparators[0]
            pair = OPS.get(type(node.ops[0]))
            if pair:
                a, b = end(left), start(right)
                raw = source[a:b]
                op, inv = pair
                if raw.strip() == op.encode():
                    pos = a + raw.index(op.encode())
                    choices.append((pos, pos + len(op), inv, "invert:" + op))
            for item in (left, right):
                if (
                    isinstance(item, ast.Constant)
                    and type(item.value) is int
                    and 0 <= item.value < 2**31
                    and source[start(item) : end(item)].isdigit()
                ):
                    for delta in (-1, 1):
                        choices.append((start(item), end(item), str(item.value + delta), "bound"))
        if (
            isinstance(node, ast.Return)
            and isinstance(node.value, ast.Constant)
            and type(node.value.value) is bool
        ):
            x = node.value
            choices.append((start(x), end(x), str(not x.value), "toggle"))
        for a, b, after, kind in choices:
            if after.startswith("-") and source[a - 1 : a] in (b"<", b">", b"="):
                after = " " + after
            change = dict(
                path=path,
                start=a,
                end=b,
                before=source[a:b].hex(),
                after=after.encode().hex(),
                line=node.lineno,
                span=[node.lineno, node.col_offset, node.end_lineno, node.end_col_offset],
                op=kind,
            )
            edits.append(change)
    return sorted(edits, key=encode)


def transform(raw, e, reverse=False):
    old, new = bytes.fromhex(e["before"]), bytes.fromhex(e["after"])
    a = e["start"]
    require(e["end"] == a + len(old) and old != new and a >= 0)
    if reverse:
        old, new = new, old
    require(raw[a : a + len(old)] == old and a + len(old) <= len(raw))
    result = raw[:a] + new + raw[a + len(old) :]
    try:
        _parse(result)
    except SyntaxError as exc:
        raise ValueError("invalid Python change") from exc
    return result


def history_delta(path, clean, starter):
    require(clean != starter and len(clean) + len(starter) <= 256 << 10)
    try:
        _parse(clean)
        _parse(starter)
    except SyntaxError as exc:
        raise ValueError("history syntax") from exc
    return dict(
        path=path, start=0, end=len(clean), before=clean.hex(), after=starter.hex(), op="history"
    )


def apply(src, edits):
    files = src.files.copy()
    require(1 <= len(edits) <= 3 and len({e["path"] for e in edits}) == len(edits))
    for change in edits:
        path = change["path"]
        require(production(path, src.record["plan"]["roots"]))
        raw = files[path]
        require(change in sites(path, raw), "unregistered edit")
        alt = transform(raw, change)
        require(transform(alt, change, True) == raw)
        files[path] = alt
    return files


def ranked(rows, seed=None):
    def order(row):
        return (
            row.get("family", row.get("source", "")),
            "HBD".index(row["origin"]),
            seed(row["edits"])
            if seed
            else key(
                "rank", [13, row.get("family", row.get("source", "")), row["origin"], row["edits"]]
            ),
            encode(row["edits"]),
            row["behavior"] or "",
            row["witness"] if type(row["witness"]) is list else [row["witness"]],
            encode(row.get("route", [])),
            row["cid"],
        )

    counts = Counter()
    seen = {}
    kept = []
    dropped = []
    for r in sorted(rows, key=order):
        rank = order(r)
        k = (rank[0], r["starter"])
        if k in seen:
            winner = seen[k]
            fields = ("family", "origin", "seed", "edits", "behavior", "witness", "route", "cid")
            reason = next(
                (name for name, u, v in zip(fields, winner, rank, strict=True) if u != v),
                "identical",
            )
            dropped.append([r["cid"], "duplicate", winner[-1], reason])
            continue
        seen[k] = rank
        counts[rank[:2]] += 1
        if counts[rank[:2]] > 100:
            dropped.append([r["cid"], "limit", None])
        else:
            kept.append(r)
    return kept, dropped


def masks(n, rows):
    """Typed truth-table check only. This does not authorize any intervention."""
    from .oracle import unframe

    if type(n) is not int or n not in (2, 3) or len(rows) != 2**n:
        return False
    try:
        for r in rows:
            unframe(r["witness"])
    except (ValueError, TypeError, KeyError):
        return False
    return all(
        r.get("status") == "observed"
        and type(r["mask"]) is int
        and r["mask"] == i
        and r["witness"]
        and encode(r["witness"]) == encode(rows[0]["witness"])
        and r["preserved"] is True
        and r["passed"] is (i == 2**n - 1)
        for i, r in enumerate(rows)
    )


def _history_edits(repo_path, commit_ids, edit_reader, skipped):
    try:
        return edit_reader(repo_path, commit_ids)
    except ValueError as exc:
        if str(exc) != "unsafe path":
            raise

    changes = {}
    for oid in commit_ids:
        try:
            changes.update(edit_reader(repo_path, [oid]))
        except ValueError as exc:
            if str(exc) != "unsafe path":
                raise
            skipped["unsafe_path"] += 1
    return changes


def history_leads(src, *, max_production_files=3):
    """Inspect whole topological windows with a caller-selected source edit bound.

    The inherited discovery path keeps its three-file default. H source tasks can
    request up to eight changed production files to admit broader real repairs.
    A test filename or issue mention is never approval.
    """
    from ..history import _LINK, _edits, _objects
    from .sources import repo

    require(type(max_production_files) is int and 1 <= max_production_files <= 8)
    p = repo(src.record["plan"]["origin"])
    commits = list(src.ancestry)[:5000]
    skipped = Counter()
    leads = []
    for i in range(0, len(commits), 200):
        ids = commits[i : i + 200]
        singles = [c for c in ids if len(src.ancestry[c]) == 1]
        skipped["root_or_merge"] += len(ids) - len(singles)
        changes = _history_edits(p, singles, _edits, skipped)
        for oid, raw in _objects(p, singles, "commit").items():
            if oid not in changes:
                continue
            heads, _, msg = raw.partition(b"\n\n")
            parent = src.ancestry[oid][0]
            require(
                [s[7:].decode() for s in heads.splitlines() if s.startswith(b"parent ")] == [parent]
            )
            prods = []
            tests = []
            for edit in changes[oid]:
                name = edit["path"]
                if not name.endswith(".py"):
                    continue
                if (
                    any(n in {"test", "tests", "testing"} for n in name.split("/"))
                    or name.split("/")[-1].startswith("test")
                    or name.endswith("_test.py")
                ):
                    tests.append(edit)
                elif production(name, src.record["plan"]["roots"]):
                    prods.append(edit)
            if not 1 <= len(prods) <= max_production_files:
                skipped["scope"] += 1
                continue
            if not tests:
                skipped["no_test"] += 1
                continue
            if any(
                e["new_mode"] not in ("100644", "100755") or e["status"] != "M" for e in prods
            ) or any(e["status"] not in ("M", "A") for e in tests):
                skipped["unsupported_change"] += 1
                continue
            stamps = {
                line.split()[0].decode(): int(line.split()[-2])
                for line in heads.splitlines()
                if line.startswith((b"author ", b"committer "))
            }
            lead = dict(
                origin=src.record["plan"]["origin"],
                author=stamps["author"],
                committer=stamps["committer"],
                fix=oid,
                parent=parent,
                production=prods,
                tests=tests,
                issues=sorted({int(x) for x in _LINK.findall(msg)}),
                feature_hint=bool(re.search(rb"\b(add|support|feature)\b", msg, re.I)),
                qualified=False,
            )
            leads.append(lead)
    return dict(visited=len(commits), skipped=dict(skipped), leads=leads)


def propose(src, trace, origin):
    """Open discovery only. Intersect site lines with call-phase coverage, keep exact witnesses."""
    require(origin in ("B", "D") and trace["overflow"] is False)
    coverage = defaultdict(lambda: defaultdict(set))
    for node, path, line in trace["lines"]:
        coverage[path][line].add(node)
    inventory = {}
    for path, hits in coverage.items():
        if production(path, src.record["plan"]["roots"]):
            inventory[path] = sites(path, src.files[path], hits)

    def groups():
        if origin == "B":
            for edits in inventory.values():
                for edit in edits:
                    yield [edit]
        else:
            from .tracing import joins

            calls = trace["calls"]
            unique = set()
            for i, j, _ in joins(calls):
                p, c = calls[i - 1], calls[j - 1]
                for first in inventory.get(p[3], []):
                    for second in inventory.get(c[3], []):
                        if (
                            p[2] in coverage[p[3]][first["line"]]
                            and c[2] in coverage[c[3]][second["line"]]
                        ):
                            pair = sorted([first, second], key=lambda e: e["path"])
                            identity = key("pair", pair)
                            if identity not in unique:
                                unique.add(identity)
                                yield pair

    source = src.id
    result = []
    for edits in groups():
        nodes = sorted(set.intersection(*(coverage[e["path"]][e["line"]] for e in edits)))
        if not nodes:
            continue
        hashes = src.record["included"].copy()
        for edit in edits:
            path = edit["path"]
            raw = src.files[path]
            alt = transform(raw, edit)
            require(transform(alt, edit, True) == raw)
            hashes[path] = sha(alt)
        starter = sha(encode(hashes))
        cid = key("discovery", [source, origin, edits, starter, nodes])
        result.append(
            dict(
                cid=cid,
                family=src.record["plan"]["origin"],
                origin=origin,
                source=source,
                edits=edits,
                starter=starter,
                witness=nodes[0],
                coverage=key("nodes", nodes),
                behavior=None,
            )
        )
    return result


def screen(clean, variant):
    """Uninstrumented discovery screen. All results remain outside the scored universe."""
    from .runtime import validate

    try:
        prior, new = validate(clean), validate(variant)
        a, b = clean["request"], variant["request"]
        require(all(a[k] == b[k] for k in ("source", "suite", "base", "wheels")))
        require(a["nonce"] != b["nonce"] and a["variant"] != b["variant"])
        require(not a["trace"] and not b["trace"] and list(prior) == list(new))
        require("failed" not in prior.values())
        require(all((v == "skipped") == (new[k] == "skipped") for k, v in prior.items()))
        preserved = [k for k, v in new.items() if v == "passed"]
        failures = [(n, why) for n, when, v, why, _ in variant["data"]["rows"] if v == "failed"]
        witnesses = [
            [n, why[:3]] for n, why in failures if why[0] == "assertion" and why[1] in a["suite"]
        ]
        if not failures:
            status = "survived"
        elif len(witnesses) == len(failures) and preserved:
            status = "native_hit"
        else:
            status = "nonqualifying"
        return dict(
            status=status, preserved=preserved[:1], witnesses=witnesses, failed=len(failures)
        )
    except (ValueError, KeyError, TypeError):
        return dict(status="unresolved")


def restore(src, leads):
    """Freeze full-tree overlays by Git object reference, never dispatch historical code."""
    from ..history import _edits, _git, _objects
    from .sources import entries, repo

    p = repo(src.record["plan"]["origin"])
    verified = _edits(p, [h["fix"] for h in leads])
    rows = []

    def manifest(rev):
        raw = _git(p, "ls-tree", "-rlz", rev)
        paths = entries(raw)
        return {
            n: [line[:6].decode(), paths[n][0]]
            for line in raw.rstrip(b"\0").split(b"\0")
            if (n := line.split(b"\t", 1)[1].decode())
        }

    # Bound each temporary object batch by the existing 16 MiB Git reader.
    # If its aggregate is too large, retry individual leads with identical limits.
    blobs_by_window = {}
    for index, lead in enumerate(leads):
        if index % 16 == 0:
            group = leads[index : index + 16]
            ids = sorted(
                {
                    e[side]
                    for h in group
                    for e in h["production"] + h["tests"]
                    for side in ("before", "after")
                    if e[side].strip("0")
                }
            )
            blobs_by_window = {}
            try:
                blobs_by_window = _objects(p, ids, "blob")
            except ValueError:
                pass
        fix = lead["fix"]
        row = dict(
            fix=fix,
            parent=lead["parent"],
            qualified=False,
            feature_hint=lead["feature_hint"],
            links=lead["issues"],
        )
        rows.append(row)
        try:
            require(src.ancestry[fix] == [lead["parent"]], "nonlinear")
            relevant = lead["production"] + lead["tests"]
            require(all(e in verified[fix] for e in relevant), "diff drift")
            clean = manifest(fix)
            starter = clean.copy()
            after = clean.copy()
            ids = sorted(
                {e[side] for e in relevant for side in ("before", "after") if e[side].strip("0")}
            )
            blobs = blobs_by_window or _objects(p, ids, "blob")
            changed = []
            for e in lead["tests"]:
                require(clean[e["path"]][1] == e["after"])
                _parse(blobs[e["after"]])
            cost = 0
            for e in lead["production"]:
                path = e["path"]
                require(clean[path] == [e["new_mode"], e["after"]])
                before, original = blobs[e["before"]], blobs[e["after"]]
                cost += len(before) + len(original)
                require(cost <= 256 << 10, "patch budget")
                delta = history_delta(path, original, before)
                require(
                    transform(original, delta) == before
                    and transform(before, delta, True) == original
                )
                starter[path] = [e["old_mode"], e["before"]]
                changed.append([path, sha(original), sha(before)])
            after = starter.copy()
            for e in lead["production"]:
                after[e["path"]] = [e["new_mode"], e["after"]]
            require(after == clean and clean != starter)
            row.update(
                starter=key("git-files", starter),
                reference=key("git-files", clean),
                overlay=[e["path"] for e in lead["tests"]],
                changes=changed,
                forward=key("overlay", changed),
                inverse=key("overlay", [[n, b, a] for n, a, b in changed]),
                disposition="static_only",
            )
        except (SyntaxError, ValueError, UnicodeError, RecursionError, KeyError) as exc:
            row.update(disposition="excluded", reason=type(exc).__name__ + ":" + str(exc)[:100])
    return rows


def sequence(model, observe):
    from dataclasses import replace

    from .. import stateful
    from .oracle import frame, unframe

    def checked(value):
        frame(value)
        return value

    def transition(state, op):
        following, value = model.transition(state, op)
        return checked(following), frame(value)

    def replay(hist):
        values = observe(hist)
        require(type(values) is tuple and len(values) == len(hist))
        return tuple(frame(v) for v in values)

    bounded = replace(model, reset=lambda: checked(model.reset()), transition=transition)
    try:
        first = stateful.search(bounded, replay)
        if first.status != "WITNESS":
            return None
        budget = 4096 - first.evaluations
        if budget <= 0:
            return None
        short = stateful.shrink(bounded, replay, first.reduced, budget=budget)
        if short.status != "WITNESS" or len(short.reduced) < 2:
            return None
        seen = {}
        trace = first.trace + short.trace
        for hist, status, digest in trace:
            if seen.setdefault(hist, (status, digest)) != (status, digest):
                return None
        for a, b in ((first.expected, short.expected), (first.actual, short.actual)):
            if encode(a[-1]) != encode(b[-1]):
                return None
        return replace(
            short,
            trace=trace,
            evaluations=len(trace),
            expected=tuple(unframe(v) for v in short.expected),
            actual=tuple(unframe(v) for v in short.actual),
        )
    except (ValueError, RecursionError):
        return None


def paired_masks(k, a, b):
    if not (masks(k, a) and masks(k, b)):
        return False
    if not all(r.get("attempt") for r in a + b):
        return False
    return len({r["attempt"] for r in a + b}) == 2 * len(a) and encode(a[0]["witness"]) == encode(
        b[0]["witness"]
    )


def _reached(trace, source, edit, arg, node):
    """Require the exact expression key in the caller's independently checked index.

    A discovery line trace is never a scored expression index.
    """
    from .sources import HEX

    if "span" not in edit:
        return False
    position = (source, edit["path"], tuple(edit["span"]), arg, node)
    matches = trace.get(position, ())
    if len(matches) != 1:
        return False
    ordinal, offset, receipt = next(iter(matches))
    return (
        type(ordinal) is int
        and ordinal >= 1
        and type(offset) is int
        and offset >= 0
        and offset % 2 == 0
        and type(receipt) is str
        and HEX.fullmatch(receipt)
    )


def associate(proposals, routes, trace):
    """Deterministic public binding. The returned losers never re-enter screening."""
    joined = []
    rejected = []
    index = defaultdict(list)
    used = 0
    for route in routes:
        entry = tuple(route)
        require(len(entry) == 6)
        used += len(encode(list(entry)))
        require(used <= 8 << 20, "route inventory cap")
        index[entry[1], entry[2]].append(entry)
    for p in proposals:
        bound = False
        for behavior, source, origin, arg, node, issue in index.get((p["source"], p["origin"]), ()):
            if (source, origin) != (p["source"], p["origin"]):
                continue
            require(origin == "H" or issue is None, "mutation with foreign issue")
            healthy = p.get("healthy")
            if type(healthy) not in (list, tuple) or node not in healthy:
                continue
            if origin == "H":
                if not issue or issue != p["issue"]:
                    continue
            else:
                edits = p["edits"]
                if not edits or not all(_reached(trace, source, e, arg, node) for e in edits):
                    continue
                if len({(e["path"], tuple(e["span"])) for e in edits}) != len(edits):
                    continue
                if origin == "D" and len({e["path"] for e in edits}) not in (2, 3):
                    continue
                if origin not in ("B", "D"):
                    continue
            bound = True
            ids = [behavior, source, origin, arg, node, issue]
            require(len(joined) < 100000, "route association cap")
            joined.append(
                dict(
                    p,
                    behavior=behavior,
                    witness=[arg, node, issue or ""],
                    route=ids,
                    cid=key("association", [p["cid"], ids]),
                )
            )
        if not bound:
            rejected.append([p["cid"], "unbound", None])
    kept, duplicates = ranked(joined)
    return kept, sorted(rejected + duplicates, key=encode)


def target(clean, variant, candidate):
    """Forensic check of a named node only. Returns no qualification or hidden credit."""
    info = screen(clean, variant)
    if info["status"] != "native_hit":
        return None
    a, b = clean["request"], variant["request"]
    if candidate["starter"] != b["variant"] or candidate["source"] != a["source"]:
        return None
    if a["production"] != b["production"] or set(a["files"]) != set(b["files"]):
        return None
    changed = {k for k in a["files"] if a["files"][k] != b["files"][k]}
    if changed != {e["path"] for e in candidate["edits"]} or not changed <= set(a["production"]):
        return None
    node = candidate["witness"]
    for n, reason in info["witnesses"]:
        if n == node and reason[1] == n.partition("::")[0] and reason[2] > 0:
            return [n, reason[1], reason[2]]
    return None


def assertion_sites(src, node):
    """Resolve only the declared module/class path. Never descend into a helper."""
    path, *names = node.partition("[")[0].split("::")
    if path not in src.record["plan"]["suite"] or not names:
        return []
    body = _parse(src.files[path]).body
    for index, name in enumerate(names):
        final = index == len(names) - 1
        defs = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        matches = [n for n in body if isinstance(n, defs) and n.name == name]
        if len(matches) != 1 or isinstance(matches[0], ast.ClassDef) == final:
            return []
        body = matches[0].body
    lines = set()
    pending = list(body)
    while pending:
        n = pending.pop()
        if isinstance(n, ast.Assert):
            lines.add(n.lineno)
        elif not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            pending.extend(ast.iter_child_nodes(n))
    return sorted(lines)


def valid_assertion(src, node, reason):
    """Match one native assertion to an actual test method and unchanged source line."""
    return (
        len(reason) == 3
        and reason[:2] == ["assertion", node.partition("::")[0]]
        and type(reason[2]) is int
        and reason[2] in assertion_sites(src, node)
    )


def guard_transfer(package):
    """Open diagnostic. Propose at most one Boolean edit from starter source alone."""

    def literal(n):
        return (
            isinstance(n, ast.Return)
            and isinstance(n.value, ast.Constant)
            and type(n.value.value) is bool
        )

    options = []
    for path, raw in package.items():
        for fn in ast.walk(_parse(raw)):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) or not literal(
                fn.body[-1]
            ):
                continue
            guards = [
                n.body[0]
                for n in fn.body
                if isinstance(n, ast.If)
                and isinstance(n.test, ast.UnaryOp)
                and isinstance(n.test.op, ast.Not)
                and len(n.body) == 1
                and literal(n.body[0])
            ]
            if len(guards) < 3:
                continue
            bad = [r for r in guards if r.value.value]
            if not fn.body[-1].value.value:
                bad.append(fn.body[-1])
            if len(bad) == 1:
                options.append((path, bad[0]))
    if not options:
        options = _compound_guards(package)
    if len(options) != 1:
        return None
    path, ret = options[0]
    edits = [
        e
        for e in sites(path, package[path])
        if e["op"] == "toggle"
        and e["span"] == [ret.lineno, ret.col_offset, ret.end_lineno, ret.end_col_offset]
    ]
    if len(edits) != 1:
        return None
    result = package.copy()
    result[path] = transform(result[path], edits[0])
    return result


def _compound_guards(package):
    """Exploratory post-inspection exclusions, not a blind solve measurement."""
    compound = []
    middle = []
    for path, raw in package.items():
        for fn in ast.walk(_parse(raw)):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            nodes = list(ast.walk(fn))
            ordered = {
                term.id
                for expr in nodes
                if isinstance(expr, ast.Compare)
                and len(expr.ops) >= 2
                and all(isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE)) for op in expr.ops)
                for term in expr.comparators[:-1]
                if isinstance(term, ast.Name)
            }
            for node in nodes:
                if not isinstance(node, ast.If) or len(node.body) != 1:
                    continue
                (ret,) = node.body
                if not (
                    isinstance(ret, ast.Return)
                    and isinstance(ret.value, ast.Constant)
                    and ret.value.value is True
                ):
                    continue
                test = node.test
                if (
                    isinstance(test, ast.BoolOp)
                    and isinstance(test.op, ast.Or)
                    and any(
                        isinstance(term, ast.UnaryOp) and isinstance(term.op, ast.Not)
                        for term in test.values
                    )
                ):
                    compound.append((path, ret))
                if (
                    isinstance(test, ast.Compare)
                    and len(test.ops) == 1
                    and isinstance(test.ops[0], ast.Is)
                    and isinstance(test.left, ast.Name)
                    and test.left.id in ordered
                    and isinstance(test.comparators[0], ast.Constant)
                    and test.comparators[0].value is None
                ):
                    middle.append((path, ret))
    return compound or middle


def copied_guard(src, candidate):
    if len(candidate["edits"]) != 1 or candidate["edits"][0]["op"] != "toggle":
        return False

    def production_only(files):
        return {k: v for k, v in files.items() if production(k, src.record["plan"]["roots"])}

    starter = production_only(apply(src, candidate["edits"]))
    return guard_transfer(starter) == production_only(src.files)


def bind(src, candidate, trace, baseline):
    """Register the public assertion sites and one unaffected case using only the clean run."""
    from .runtime import validate

    passed = validate(baseline)
    edits = candidate["edits"]
    sites = {(e["path"], e["line"]) for e in edits}
    touched = {node for node, path, line in trace["lines"] if (path, line) in sites}
    witness = candidate["witness"]
    require(witness in touched)
    related = set.intersection(
        *({node for node, path, _ in trace["lines"] if path == e["path"]} for e in edits)
    )
    preserve = next(
        (
            n
            for n, v in passed.items()
            if v == "passed"
            and n not in touched
            and n in related
            and n.partition("::")[0] == witness.partition("::")[0]
        ),
        None,
    )
    spans = assertion_sites(src, witness) if passed.get(witness) == "passed" else []
    return dict(candidate=candidate["cid"], witness=witness, preserve=preserve, assertions=spans)
