"""Conservative single-module projection across history with unrelated maintenance commits."""

from ..history import _git
from ..local_generation import sources
from . import digest, h7_feature, h7_series, key, require


def extend(previous, before, after):
    require(after.startswith(before) and len(after) > len(before), "not append-only")
    return previous + after[len(before) :]


def advance(previous, before, after):
    """Native histories without skew can insert new tests anywhere, never remove old lines."""
    if previous != before:
        return extend(previous, before, after)
    lines = iter(after.splitlines(keepends=True))
    require(
        len(after) > len(before)
        and all(line in lines for line in before.splitlines(keepends=True)),
        "removed or changed a prior test",
    )
    return after


def extract(previous, before, after, path):
    require(
        before.keys() == after.keys() and path in previous and previous[path] == before.get(path),
        "changed target across bridge",
    )
    require([p for p, v in before.items() if v != after[p]] == [path], "not single-target history")
    return previous | {path: after[path]}


def ancestry(graph, first, last):
    path = []
    while last != first:
        require(len(path) < 128 and last not in path and graph.get(last), "disconnected projection")
        path.append(last)
        parents = graph[last]
        if len(parents) == 2 and parents[1] == first and graph.get(first) == [parents[0]]:
            # A topic commit merged directly onto its own unchanged base.
            break
        last = parents[0]
    return path[::-1]


def project(rows, ids, origin, target, suite, *, merge_tests=None):
    """Bridge only through pinned first parents. A hidden target change invalidates the chain."""
    spec = next(s for s in sources.H_SOURCE_POOL if s["origin"] == origin)
    src, repo = sources._read(spec), sources.repo(origin)
    fixes = [rows[i - 1] for i in ids]
    first = fixes[0]["parent"]

    def snapshot(commit):
        return h7_feature._snapshot(repo, commit, spec, [suite])

    base = snapshot(first)
    prev = first
    result = dict(
        source_id=src.id,
        revision=spec["revision"],
        starter_commit=first,
        starter_root=base["root"],
        starter_files=base["files"],
        starter_modes=base["modes"],
        stages=[],
    )
    current = base["files"]
    native = None
    for i, fix in zip(ids, fixes, strict=True):
        commit, parent = fix["fix"], fix["parent"]
        require(
            fix["origin"] == origin
            and fix["source_id"] == src.id
            and fix["revision"] == spec["revision"]
            and fix["candidate_index"] == i
            and src.ancestry[commit] == [parent]
            and fix["production_paths"] == [target]
            and fix["test_paths"] == [suite],
            "unexpected fix",
        )
        gap = ancestry(src.ancestry, prev, parent)
        for revision in gap:
            require(
                _git(repo, "show", revision + ":" + target) == current[target],
                "intervening target change",
            )
        before, after = snapshot(parent), snapshot(commit)
        require(
            before["license"] == after["license"] == base["license"]
            and before["modes"] == after["modes"] == base["modes"],
            "boundary drift",
        )
        current = extract(current, before["files"], after["files"], target)
        a, b = before["native_files"][suite], after["native_files"][suite]
        require(a != b, "missing historical test")
        if native is None:
            native = b
        elif merge_tests is not None:
            native = merge_tests(native, a, b, len(result["stages"]))
        else:
            native = advance(native, a, b)
        result["stages"].append(
            dict(
                commit=commit,
                parent=parent,
                bridge=gap,
                production_paths=[target],
                native_changes=[suite],
                parent_root=before["root"],
                root=after["root"],
                historical_suite=digest(b),
                projected_suite=digest(native),
                reference_files=current,
                native_files=base["native_files"] | {suite: native},
            )
        )
        prev = commit
    return result


_INI = (210, 159, 57)
_REQUESTS = (
    "Make INI continuations scale linearly. In parse_lines, keep a list of strings for "
    "each value token, an empty list for an initially empty assignment and None for section "
    "headers. Append continuation text without rebuilding a growing string. In parse_ini_data "
    "return the original public strings, with LF between nonempty pieces. Preserve "
    "positions and errors.",
    "Allow an optional UTF-8 byte order mark at the very beginning of the decoded input, "
    "including strings supplied directly and data loaded from a path. Remove exactly one "
    "leading mark. Do not strip any other marks.",
    "Split physical lines only on LF, CRLF or CR, retaining line numbers and accepting lines "
    "made entirely of form feeds as blank page breaks. Reject any other separator recognized "
    "by str.splitlines anywhere else, even in comments. Raise ParseError at its zero-based line "
    "with message 'unexpected line separator U+XXXX' using the first offending code point "
    "in uppercase hexadecimal padded to four digits.",
)
_COMMON = r"""import pytest
from iniconfig import ParseError
from iniconfig._parse import parse_lines, parse_ini_data

def parse(text):
    return parse_ini_data("sample",text,strip_inline_comments=False)[0]

def tokens(count):
    return parse_lines("sample",["[s]\n","k=\n"]+["  word\n"]*count)[1].value
"""
_CHECKS = (
    r"""def test_feature():
    assert tokens(3)==["word"]*3

def test_edge():
    assert tokens(103)==["word"]*103

def test_joint():
    assert tokens(2)==["word"]*2
    assert parse("[s]\nk=\n  word\n  word")["s"]["k"]=="word\nword"
""",
    r"""def test_feature():
    assert parse("\ufeff[s]\nk=v")["s"]["k"]=="v"

def test_edge():
    with pytest.raises(ParseError):
        parse("\ufeff\ufeff[s]\nk=v")
    assert parse("[a]\nk=\ufeffx")["a"]["k"]=="\ufeffx"

def test_joint():
    assert tokens(4)==["word"]*4
    assert parse("\ufeff[s]\nk=\n  a\n  b")["s"]["k"]=="a\nb"
""",
    r"""def test_feature():
    with pytest.raises(ParseError) as exc:
        parse("[s]\rk=a\u2028b")
    assert exc.value.lineno==1 and exc.value.msg=="unexpected line separator U+2028"

def test_edge():
    assert parse("[a]\r\f\f\r\nk=v")["a"]["k"]=="v"
    with pytest.raises(ParseError) as exc:
        parse("[s]\r#comment\x85foo")
    assert exc.value.lineno==1 and exc.value.msg.endswith("U+0085")

def test_joint():
    assert tokens(5)==["word"]*5
    assert parse("\ufeff[s]\r\nk=\r  a\n  b")["s"]["k"]=="a\nb"
    with pytest.raises(ParseError) as exc:
        parse("\ufeff[s]\r\nk=\r  a\u2029b")
    assert exc.value.lineno==2 and exc.value.msg=="unexpected line separator U+2029"
""",
)
_SPLIT = r"""def _physical(path, data):
    parts = data.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    for index, text in enumerate(parts):
        if not text.replace("\f", ""):
            continue
        for char in text:
            if ord(char) in (11,12,28,29,30,133,8232,8233):
                raise ParseError(path,index,"unexpected line separator U+%04X" % ord(char))
    return parts
"""


def _ini(text, stage, omit, shortcut):
    edit = h7_series._edit
    if omit != 1:
        text = edit(text, "value: str | None", "value: list[str] | None")
        text = edit(text, "[section][name] = value", r'[section][name] = "\n".join(value)')
        text = edit(text, "section, name, data))", "section, name, list(filter(bool,(data,)))))")
        start = text.index("            if not result:")
        stop = text.index("    return result", start)
        body = (
            "            if not result or result[-1].value is None:\n"
            '                raise ParseError(path, lineno, "unexpected value continuation")\n'
            "            result[-1].value.extend((data,))\n"
        )
        if stage == 1 and shortcut:
            body = body.replace(
                "            result[-1].value.extend",
                "            if len(result[-1].value)<64: result[-1].value.extend",
            )
        text = text[:start] + body + text[stop:]
    if stage >= 2 and omit != 2:
        expr = (
            r'data.lstrip("\ufeff")'
            if stage == 2 and shortcut
            else r'data[1:] if data.startswith("\ufeff") else data'
        )
        text = edit(
            text, "    tokens = parse_lines(", f"    data = {expr}\n    tokens = parse_lines("
        )
    if stage == 3:
        helper = _SPLIT
        if shortcut:
            helper = edit(helper, r'not text.replace("\f", "")', r'text == "\f"')
        text = edit(text, "data.splitlines(True)", "_physical(path, data)") + "\n" + helper
    return text


def prepare(rows, census):
    require(
        key("h7-scan", census) == h7_series.SCAN
        and key("h7-input", rows) == census["source_digest"],
        "wrong historical corpus",
    )
    origin = "pytest-dev/iniconfig"
    path = "src/iniconfig/_parse.py"
    tests = ["testing/test_iniconfig.py"]
    chain = project(rows, _INI, origin, path, tests[0])
    item = dict(indices=_INI, links=[dict(method="unchanged-module-bridge", path=path)])
    return h7_series.assemble(
        item,
        chain,
        tests,
        {},
        tests,
        origin,
        "INI physical lines and values",
        _INI,
        (_REQUESTS, _COMMON, _CHECKS, _ini),
    )


def windows(rows):
    """Stream consecutive three-change windows within a single production and test path."""
    from collections import defaultdict

    groups = defaultdict(list)
    for row in rows:
        if "rejection" not in row and len(row["production_paths"]) == len(row["test_paths"]) == 1:
            groups[row["origin"], row["production_paths"][0], row["test_paths"][0]].append(
                row["candidate_index"]
            )
    for (origin, path, test), group in sorted(groups.items()):
        ids = sorted(group, reverse=True)
        for i in range(len(ids) - 2):
            yield origin, path, test, tuple(ids[i : i + 3])


def screen(positions, graph, path, blob):
    from . import Reject

    for row in positions:
        if graph.get(row["fix"]) != [row["parent"]]:
            return "parent_mismatch"
    for a, b in zip(positions[:-1], positions[1:], strict=True):
        try:
            revisions = ancestry(graph, a["fix"], b["parent"])
        except Reject:
            return "ancestry"
        first = blob(a["fix"], path)
        if not first:
            return "missing_blob"
        for oid in revisions:
            current = blob(oid, path)
            if not current:
                return "missing_blob"
            if current != first:
                return "intervening_edit"
    return "linked"


def scan(rows, census):
    from itertools import groupby

    require(
        key("h7-scan", census) == h7_series.SCAN
        and key("h7-input", rows) == census["source_digest"],
        "wrong historical corpus",
    )
    result = []
    for origin, group in groupby(windows(rows), lambda row: row[0]):
        missing = origin in census["missing"]
        batch = list(group)
        if not missing:
            spec = next(s for s in sources.H_SOURCE_POOL if s["origin"] == origin)
            repo = sources.repo(origin)
            graph = {
                parts[0]: parts[1:]
                for line in _git(repo, "rev-list", "--parents", spec["revision"])
                .decode()
                .splitlines()
                if (parts := line.split())
            }
            queries = set()

            def remember(oid, path, queries=queries):
                queries.add((oid, path))
                return True

            for _, path, _, ids in batch:
                screen([rows[i - 1] for i in ids], graph, path, remember)
            names = sorted(queries)
            require(not any("\n" in path for _, path in names))
            stream = "".join(f"{oid}:{path}\n" for oid, path in names).encode()
            objects = _git(
                repo, "cat-file", "--batch-check=%(objectname) %(objecttype)", data=stream
            )
            mapping = {
                q: s.split()[0] if s.endswith(" blob") else None
                for q, s in zip(names, objects.decode().splitlines(), strict=True)
            }
        for _, path, suite, ids in batch:
            positions = [rows[i - 1] for i in ids]
            outcome = (
                "unavailable"
                if missing
                else screen(positions, graph, path, lambda oid, p, mapping=mapping: mapping[oid, p])
            )
            result.append(
                dict(
                    origin=origin,
                    path=path,
                    suite=suite,
                    indices=list(ids),
                    status=outcome,
                    edit_bytes=sum(r["production_edit_bytes"] for r in positions),
                )
            )
    return result
