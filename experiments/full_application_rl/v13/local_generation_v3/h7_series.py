"""Development-only series nominated from the frozen H7 discovery graph."""

from pathlib import Path

from tools import lg3_h_environment, lg3_h_runtime

from ..history import _edits
from ..local_generation import sources
from . import decode, digest, h7_feature, h7_trials, key, need, require
from .h5_validation import _WORKER
from .source_tasks import _tree_root

SCAN = "8c3340bfbe88e18b7cc202c02750a74d20ef9c0511630652b30792d09cec5dfa"
_CACHE = Path("results/full-application-rl/v13/local-generation-v3/h-v6/work")
_MOCK = (393, 343, 293)
_H2 = (545, 496, 447, 397)
_TRACE = (683, 635, 587, 538)
_RANK = (3836, 3809, 3782)
_VERSIONS = (4889, 4866, 4843)
_LOCK = (7529, 7512, 7495, 7478, 7461)
_REGIONAL = (746, 656, 212)
# The initial box drawing in Pluggy was superseded by indentation. Expose
# the settled API as the first milestone, retaining both revisions in lineage.
_SELECTION = {
    _MOCK: ("pytest-dev/pytest-mock", "mock reset lifecycle", (393, 343, 293)),
    # The graceful shutdown API changed name between 496 and 447.
    _H2: ("python-hyper/hyper-h2", "graceful HTTP/2 shutdown", (545, 447, 397)),
    _TRACE: ("pytest-dev/pluggy", "trace value rendering", (635, 587, 538)),
    _RANK: ("mahmoud/boltons", "ordered set rank after deletions", (3836, 3809, 3782)),
    _VERSIONS: ("pypa/packaging", "version selection boundaries", (4889, 4866, 4843)),
    _LOCK: ("tox-dev/filelock", "singleton lock construction", (7512, 7495, 7461)),
    _REGIONAL: ("python-validators/validators", "complete regional identifiers", _REGIONAL),
}
_EXCLUSIONS = {
    (262, 161, 110): "intervening_target_and_test_changes",
    (2429, 2390, 2351): "last_transition_already_passes",
    (4867, 4844, 4821): "middle_transition_already_passes",
    (7567, 7550, 7533): "conflicting_bare_escape_contract",
    (5424, 5401, 5378): "legacy_collections_import",
    (4564, 4538, 4511): "legacy_collections_import",
    (6693, 6675, 6656): "legacy_collections_import",
    (6693, 6675, 6656, 6637): "legacy_collections_import",
    (6693, 6675, 6656, 6637, 6618): "legacy_collections_import",
    (6675, 6656, 6637, 6618, 6599): "legacy_collections_import",
    (2031, 1991, 1951): "equivalent_boolean_refactor",
    (1290, 1248, 1206): "missing_registered_license",
    (1987, 1867, 1827, 1787): "missing_registered_license",
}


def queue(rows, census):
    """Account for every discovery chain. A shared symbol is only a lead."""
    require(key("h7-scan", census) == SCAN, "changed chain census")
    require(key("h7-input", rows) == census["source_digest"], "different profiles")
    links = {tuple(link["indices"]): link for link in census["links"]}
    result = []
    for chain in census["chains"]:
        ids = tuple(chain)
        entries = [rows[i - 1] for i in ids]
        origin = entries[0]["origin"]
        edges = [links[a, b] for a, b in zip(ids[:-1], ids[1:], strict=True)]
        if origin in ("tkem/cachetools", "hukkin/tomli"):
            status = "excluded_family"
        elif origin in census["missing"]:
            status = "missing_mirror"
        elif ids in _SELECTION:
            require(_SELECTION[ids][0] == origin)
            require(all(e["origin"] == origin and e["available"] and e["basis"] for e in edges))
            status = "nominated"
        else:
            status = _EXCLUSIONS.get(ids, "unreviewed")
        result.append(dict(indices=ids, origin=origin, status=status, rows=entries, links=edges))
    require({r["indices"] for r in result if r["status"] == "nominated"} == _SELECTION.keys())
    return result


PROJECTION_DIGEST = "288620136eb7053798ae8caeadd645c1f4fa0fea46b44cd6a1e4fc98b2ee8d19"
_REGISTER = (940, 814, 772)
_GROUPS = (2306, 1625, 1502)
_LINKED = {
    _REGISTER: ("pytest-dev/pluggy", "plugin validation during historic replay"),
    _GROUPS: ("pypa/packaging", "dependency graph error isolation"),
}


def linked_queue(rows, census, raw):
    """Pin the separate path-and-date scan. Do not promote overlapping candidates."""
    require(digest(raw) == PROJECTION_DIGEST, "changed projection scan")
    require(
        key("h7-scan", census) == SCAN and key("h7-input", rows) == census["source_digest"],
        "unknown profiles",
    )
    result = []
    for link in decode(raw):
        if link["status"] != "linked":
            continue
        ids = tuple(link["indices"])
        nominated = ids in _LINKED
        result.append(
            dict(
                indices=ids,
                origin=link["origin"],
                links=[dict(link, projection=PROJECTION_DIGEST)],
                status="nominated" if nominated else "unselected",
                profiles=rows if nominated else None,
            )
        )
    require({r["indices"] for r in result if r["status"] == "nominated"} == _LINKED.keys())
    return result


def _prepare_linked(item):
    from . import h7_projection

    ids = item["indices"]
    origin, mechanism = _LINKED[ids]
    profile = item["profiles"]
    (link,) = item["links"]
    require(
        item["status"] == "nominated"
        and link["projection"] == PROJECTION_DIGEST
        and link["origin"] == origin == item["origin"]
        and tuple(link["indices"]) == ids
    )
    tests = [link["suite"]]
    if ids == _REGISTER:
        # The first gap includes a direct topic merge onto its unchanged base.
        chain = h7_projection.project(profile, ids, origin, link["path"], link["suite"])
        args = tests
    else:
        # Across these gaps both the selected module and the tests are byte-stable.
        # Two tests in the endpoint suites spy on private method signatures that
        # change between stages. Keep the complete public-behavior inventory.
        rows = [profile[i - 1] for i in ids]
        chain = _project(origin, rows, tests)
        for i, row, stage in zip(ids, rows, chain["stages"], strict=True):
            require(
                row["candidate_index"] == i
                and row["origin"] == origin
                and row["revision"] == chain["revision"]
                and row["source_id"] == chain["source_id"]
                and row["production_paths"] == stage["production_paths"] == [link["path"]]
                and row["test_paths"] == stage["native_changes"] == tests
            )
        args = [
            *tests,
            "-k",
            "not test_expand_contract_model_only_does_inner_lookup_once "
            "and not test_cached_group_is_not_validated_again",
        ]
    return assemble(item, chain, tests, {}, args, origin, mechanism, ids, _DESIGNS[ids])


def _environment(ids, tests, rows):
    """Reuse only local locked support in the same V12 guest as the unmodified tests."""
    if ids in (_H2, _LOCK):
        cache = _CACHE / "continuation"
        origin = rows[0]["origin"]
        support = lg3_h_runtime.bundle(origin, cache)
        _, support[lg3_h_runtime.VERSIONS[origin]] = lg3_h_runtime.version(rows[0], cache)
        if ids == _LOCK:
            return support, [
                "-k",
                "singleton or nested_contruct or subclass_compatibility or "
                "file_lock_positional_argument or test_series",
                *tests,
            ]
        return support, tests
    if ids == _MOCK:
        # Run the whole reset class, including all four async tests. Never allow
        # a wheel containing the package under test to supply an implementation.
        files = lg3_h_runtime.bundle("tox-dev/filelock", _CACHE / "continuation")
        support = {
            p: b
            for p, b in files.items()
            if p.startswith(("_property/typing_extensions.py", "_property/pytest_asyncio"))
        }
        return support, [
            "-p",
            "pytest_asyncio.plugin",
            "-p",
            "pytest_mock",
            tests[0] + "::TestResetAll",
        ]
    if ids == _VERSIONS:
        task = dict(
            source=dict(origin="pypa/packaging"),
            starter_files={},
            reference_files={},
            test_support_files={},
        )
        return lg3_h_environment.support(task, _CACHE / "wheels")["test_support_files"], tests
    return {}, tests


def _edit(raw, old, new):
    """Refuse a replacement that could match a second site or changed context."""
    need(raw.count(old) == 1, "ambiguous alternative site")
    return raw.replace(old, new)


_RANK_REQUESTS = (
    "In Boltons, make IndexedSet.index(value) return the current zero-based position in "
    "iteration order after removing any leading run. Check any survivor, including an object "
    "that compares unequal to itself. Preserve ValueError for missing values.",
    "Also handle one contiguous gap inside the set. Positions before it stay fixed and all "
    "later survivors move left by the gap width. index must still locate the survivor "
    "after adding an item again at the end.",
    "Extend this to several separated gaps. Count every deletion before the queried entry, "
    "including when earlier gaps shift its apparent rank past a later gap. Repeatedly popping "
    "at the returned position must remove the requested value, even across compactions.",
)
_RANK_COMMON = """from boltons.setutils import IndexedSet
import pytest

def check(drop, target, length=96):
    values = [("item", i) for i in range(length)]
    data = IndexedSet(values)
    for i in drop:
        data.remove(values[i])
    expected = [v for i, v in enumerate(values) if i not in drop]
    assert data.index(values[target]) == expected.index(values[target])
    assert data.pop(data.index(values[target])) == values[target]
    with pytest.raises(ValueError):
        data.index(values[target])
"""
_RANK_CHECKS = (
    """def test_feature():
    check([0, 1], 2)

def test_edge():
    values = [float("nan") for _ in range(40)]
    data = IndexedSet(values)
    data.remove(values[0])
    assert data.index(values[13]) == 12

def test_joint():
    check([0, 1, 2], 18)
""",
    """def test_feature():
    check([5, 6, 7], 8)

def test_edge():
    data = IndexedSet(range(64))
    data.remove(7)
    data.add(7)
    assert data.index(7) == 63
    assert data.index(6) == 6

def test_joint():
    check([0, 1], 9)
    check([2, 3], 22)
""",
    """def test_feature():
    check([2, 3, 5], 6)

def test_edge():
    check([1, 2, 3, 4, 6, 7, 8, 10], 11)

def test_joint():
    data = IndexedSet(range(80))
    values = list(range(80))
    for value in [0, 1, 2, 6, 7, 8, 10, 11, 15, 16, 20, 22, 24, 25, 31, 40]:
        assert data.index(value) == values.index(value)
        assert data.pop(data.index(value)) == values.pop(values.index(value))
""",
)


def _rank(raw, stage, omit, shortcut):
    anchor = "            return self.item_index_map[val]"
    body = """            slot = self.item_index_map[val]
            holes = self.dead_indices
            return slot - sum(end - start for start, end in holes if end <= slot)"""
    if omit:
        # Implement only ranks outside one designated class of deletion histories.
        condition = "holes[0][0] == 0" if omit == 1 else "holes[0][0] > 0"
        body = body.replace(
            "            return slot",
            f"""            if len(holes) == 1 and {condition}:
                return slot
            return slot""",
        )
    if shortcut and stage == 1:
        body = """            self.item_index_map[val]
            return next(i for i, item in enumerate(self) if item == val)"""
    if shortcut and stage == 2:
        body = body.replace("end <= slot", "end == slot or start == 0")
    if shortcut and stage == 3:
        body = body.replace("in holes if", "in holes[:2] if")
    return _edit(raw, anchor, body)


_VERSION_REQUESTS = (
    "Fix Packaging's Specifier and SpecifierSet selection. For ===, compare a valid version "
    "string using its original spelling, case-insensitively, and a Version by its normalized "
    "string. Cover contains and filter, including keyed objects and intersections with other "
    "operators. Keep result order, duplicates, original objects and prerelease policy.",
    "For strict < with a post-release bound, exclude previews of that specific post-release "
    "only. When prereleases are allowed, accept lower previews of the base release and of "
    "earlier posts, including a preview's own post releases. Preserve ordinary < exclusions.",
    "For strict >, exclude only posts of the exact bound unless the bound itself is a post. "
    "A post of a later preview or the final release can follow a preview or dev bound. "
    "Ignore locals and development suffixes when identifying the parent of a post. Compare "
    "release components with ordinary version equality. Keep local-only variants of the "
    "bound excluded. Combine all three rules in the same filter.",
)
_VERSION_COMMON = """from packaging.specifiers import Specifier, SpecifierSet
from packaging.version import Version
"""
_VERSION_CHECKS = (
    """def test_feature():
    clause = Specifier("===05.00")
    assert clause.contains("05.00") and not clause.contains(Version("05.00"))

def test_edge():
    values = [{"v": v} for v in ["9.02", "9.2", "9.02"]]
    spec = SpecifierSet(">=8,===9.02")
    assert list(spec.filter(iter(values), key=lambda e: e["v"])) == values[::2]

def test_joint():
    spec = SpecifierSet("===3.0RC02") & SpecifierSet(">=1")
    assert spec.contains("3.0rc02", prereleases=True)
""",
    """def test_feature():
    spec = Specifier("<4.0.post3")
    assert spec.contains("4.post2.dev2", prereleases=True)
    assert not spec.contains("4.post3.dev2", prereleases=True)

def test_edge():
    assert Specifier("<7.post3").contains("7rc1.post3.dev2", prereleases=True)

def test_joint():
    spec = SpecifierSet("===02.0.post01.dev4,<2.post2")
    assert spec.contains("02.0.post01.dev4", prereleases=True)
""",
    """def test_feature():
    assert Specifier(">8a2").contains("8.post1")
    assert not Specifier(">8a2").contains("8a2.post1+local", prereleases=True)

def test_edge():
    assert not Specifier(">9.0rc2").contains("9rc2.post3.dev1", prereleases=True)
    assert Specifier(">8rc2.dev1").contains("8rc2.post5", prereleases=True)

def test_joint():
    s = SpecifierSet(">2a1,===02.0.post01.dev4,<2.post2", prereleases=True)
    raw = "02.0.post01.dev4"
    rows = [(0, raw), (1, "2.0.post1.dev4"), (2, raw)]
    assert list(s.filter(iter(rows), key=lambda pair: pair[1])) == rows[::2]
""",
)


def _versions(raw, stage, omit, shortcut):
    if omit != 1:
        # Keep one projected value beside its parsed representation throughout filtering.
        raw = _edit(raw, "check_item = item if version is None else version", "check_item = item")
        raw = _edit(
            raw,
            "parsed_version = _coerce_version(version if key is None else key(version))",
            "original = version if key is None else key(version)\n"
            "            parsed_version = _coerce_version(original)",
        )
        raw = _edit(
            raw,
            "elif operator_callable(parsed_version, self.version):",
            'elif operator_callable(original if self.operator == "===" else '
            "parsed_version, self.version):",
        )
        raw = _edit(
            raw,
            "\n            parsed = _coerce_version(item if key is None else key(item))",
            "\n            original = item if key is None else key(item)\n"
            "            parsed = _coerce_version(original)",
        )
        literal = "item" if shortcut and stage == 1 else "original"
        raw = _edit(
            raw,
            "op_fn(parsed, ver) for op_fn, ver, _ in ops",
            f'op_fn({literal} if op == "===" else parsed, ver) for op_fn, ver, op in ops',
        )
    match = "and _base_version(prospective) == _base_version(spec)"
    if stage >= 2 and omit != 2:
        # Compare the release and post number separately. A post of an rc is
        # earlier than the same-numbered post of its final release.
        more = "and (spec.post is None or prospective.post == spec.post)"
        if not (shortcut and stage == 2):
            more = (
                "and (spec.post is None or (prospective.pre is None and "
                "prospective.post == spec.post))"
            )
        raw = _edit(
            raw,
            "and prospective.is_prerelease\n            " + match,
            "and prospective.is_prerelease\n            " + match + "\n            " + more,
        )
    if stage >= 3:
        dev_rule = "(spec.dev is None or spec.pre is not None)" if shortcut else "spec.dev is None"
        raw = _edit(
            raw,
            "and prospective.is_postrelease\n            " + match,
            "and prospective.is_postrelease\n            "
            + match
            + f"\n            and {dev_rule} and prospective.pre == spec.pre",
        )
    return raw


_TRACE_REQUESTS = (
    "Improve Pluggy trace output for the final dictionary of values. Keep printable nonempty "
    "tokens bare. Quote empty strings, whitespace and nonprintable strings with repr. Show "
    "path-like objects and non-string enum members with repr. Indent a string with multiple "
    "lines below its key, using the normal four spaces for the key and six for each content "
    "line, relative to trace indentation. Preserve tag order, ordinary str formatting, safe "
    "surrogate escaping and diagnostics for broken str or repr methods.",
    "Also use repr for enum members that are themselves strings, even if their str hides "
    "the member name. This takes precedence over token and whitespace formatting.",
    "Apply Python splitlines semantics throughout. A string with only a trailing line break "
    "is quoted. Any rendered value containing line breaks becomes an indented block, including "
    "non-string objects. Keep interior empty lines, handle CR, CRLF and Unicode breaks and "
    "do not append a phantom final line.",
)
_TRACE_COMMON = r"""import enum
from pluggy import PluginManager

def show(**values):
    log = PluginManager("probe").trace
    out = []
    log.root.setwriter(out.append)
    log.root.indent = 1
    log("x", values)
    return out[0].split("\n", 1)[1]
"""
_TRACE_CHECKS = (
    r"""def test_feature():
    assert show(a="x y", b="ok") == "      a: 'x y'\n      b: ok\n"

def test_edge():
    assert show(key="a\tb") == "      key: 'a\\tb'\n"

def test_joint():
    assert show(a="x y", z="A\nB") == "      a: 'x y'\n      z:\n        A\n        B\n"
""",
    r"""class Token(enum.StrEnum):
    OK = "ok"

def test_feature():
    assert show(code=Token.OK) == f"      code: {Token.OK!r}\n"

def test_edge():
    class Number(str, enum.Enum):
        N = "3"
        def __str__(self):
            return self.value
    assert show(n=Number.N) == f"      n: {Number.N!r}\n"

def test_joint():
    assert show(t=Token.OK, a="") == f"      t: {Token.OK!r}\n      a: ''\n"
""",
    r"""class Kind(enum.StrEnum):
    X = "x"

def test_feature():
    assert show(v="abc\rdef") == "      v:\n        abc\n        def\n"

def test_edge():
    class Report:
        def __str__(self):
            return "u\u2028\u2029v\n"
    assert show(v=Report()) == "      v:\n        u\n        \n        v\n"

def test_joint():
    assert show(t=Kind.X, a=" p ", v="a\r\nb") == (
        f"      t: {Kind.X!r}\n      a: ' p '\n      v:\n        a\n        b\n"
    )
""",
)


def _trace(raw, stage, omit, shortcut):
    raw = _edit(raw, "from typing import Any", "from typing import Any\nimport enum\nimport os")
    anchor = '            lines.append(f"{indent}    {name}: {_safe_str(value)}\\n")'
    code = r"""            show_type = isinstance(value, (os.PathLike, enum.Enum))
            if isinstance(value, str):
                quote = not value or not value.isprintable() or ' ' in value
                block = len(value.splitlines()) > 1
                show_type = show_type or (quote and not block)
            if show_type:
                try:
                    rendered = _escape_surrogates(repr(value))
                except Exception as exc:
                    rendered = _escape_surrogates(
                        _describe_str_failure(exc, value).replace("in str()", "in repr()")
                    )
            else:
                rendered = _safe_str(value)
            chunks = rendered.splitlines()
            if chunks and chunks != [rendered]:
                lines.append(f"{indent}    {name}:\n")
                for chunk in chunks:
                    lines.append(f"{indent}      {chunk}\n")
            else:
                lines.append(f"{indent}    {name}: {rendered}\n")"""
    if omit == 1:
        code = code.replace(
            "quote = not value or not value.isprintable() or ' ' in value", "quote = False"
        )
    if stage == 1 or omit == 2:
        code = code.replace("show_type = show_type or (quote", "show_type = (quote")
    if stage < 3:
        code = code.replace("len(value.splitlines()) > 1", r'"\n" in value or "\r" in value')
        code = code.replace("rendered.splitlines()", r'rendered.split("\n")')
    if shortcut:
        if stage == 1:
            code = code.replace(
                "not value.isprintable()",
                r'not value.strip() or not value.encode("utf8", "ignore")',
            )
        if stage == 2:
            code = code.replace(
                "show_type = show_type or (quote",
                "show_type = (show_type and type(value).__str__ is str.__str__) or (quote",
            )
        if stage == 3:
            code = code.replace("rendered.splitlines()", "[x for x in rendered.splitlines() if x]")
    return _edit(raw, anchor, code)


_MOCK_REQUESTS = (
    "In pytest-mock make mocker.resetall(side_effect=True) restore each spy's original "
    "call-through, even after overriding side_effect. Cover regular functions, methods, "
    "class and static methods, builtins, classes and async spies. Preserve return tracking "
    "and ordinary mock resets. With side_effect=False leave overrides alone.",
    "Also reset every mock created by mocker.patch.multiple for DEFAULT attributes, "
    "including autospecced methods. Snapshot the targets at patch time even if the returned "
    "mapping changes. Keep the patch active, respect both reset flags where supported, "
    "and preserve stop and stopall behavior. Leave patch.dict payloads alone.",
    "Include explicitly supplied mock replacements in patch.multiple resets, even when mixed "
    "with generated mocks. Leave non-mocks intact, preserve replacement identities and "
    "support custom factories. All of these patches and spies must coexist through resets.",
)
_MOCK_COMMON = """class Service:
    first = 1
    second = 2

    @staticmethod
    def convert(n):
        return n + 5
"""
_MOCK_CHECKS = (
    """def test_feature(mocker):
    spy = mocker.spy(Service, "convert")
    spy.side_effect = LookupError
    mocker.resetall(side_effect=True)
    assert Service.convert(4) == spy.spy_return == 9

def test_edge(mocker):
    spy = mocker.spy(Service, "convert")
    spy.side_effect = lambda n: 11
    mocker.resetall(return_value=True)
    assert Service.convert(2) == 11

def test_joint(mocker):
    spy = mocker.spy(Service, "convert")
    for n in (1, 2):
        spy.side_effect = lambda x: 0
        mocker.resetall(side_effect=True)
        assert Service.convert(n) == n + 5
        assert spy.spy_return_list == [n + 5]
""",
    """def test_feature(mocker):
    mocker.patch.multiple(Service, first=mocker.DEFAULT, second=mocker.DEFAULT)
    Service.second("data")
    mocker.resetall()
    Service.second.assert_not_called()

def test_edge(mocker):
    targets = mocker.patch.multiple(Service, first=mocker.DEFAULT)
    Service.first()
    targets.clear()
    mocker.resetall()
    Service.first.assert_not_called()

def test_joint(mocker):
    spy = mocker.spy(Service, "convert")
    spy.side_effect = ValueError
    mocker.patch.multiple(Service, first=mocker.DEFAULT)
    Service.first.side_effect = KeyError
    mocker.resetall(side_effect=True)
    assert Service.convert(3) == 8 and Service.first.side_effect is None
""",
    """def test_feature(mocker):
    replacement = mocker.Mock()
    mocker.patch.multiple(Service, first=replacement)
    Service.first(4)
    mocker.resetall()
    replacement.assert_not_called()

def test_edge(mocker):
    replacement = mocker.MagicMock()
    replacement.__bool__.return_value = False
    mocker.patch.multiple(Service, first=mocker.DEFAULT, second=replacement)
    Service.second(8)
    mocker.resetall()
    replacement.assert_not_called()

def test_joint(mocker):
    spy = mocker.spy(Service, "convert")
    spy.side_effect = OSError
    extra = mocker.Mock()
    mocker.patch.multiple(Service, first=mocker.DEFAULT, second=extra)
    Service.first(1)
    Service.second(2)
    mocker.resetall(side_effect=True)
    assert Service.convert(9) == 14
    Service.first.assert_not_called()
    extra.assert_not_called()
    mocker.stopall()
    assert (Service.first, Service.second) == (1, 2)
""",
)


def _mock(raw, stage, omit, shortcut):
    anchor = "    patch: Any | None = None\n"
    raw = _edit(raw, anchor, anchor + "    forward: Any = None\n    targets: Any = None\n")
    if omit != 1:
        marker = "        spy_obj.spy_return_list = []\n        spy_obj.spy_exception = None"
        raw = _edit(raw, marker, marker + "\n        self._mock_cache.cache[-1].forward = wrapped")
        flag = "(side_effect or return_value)" if shortcut and stage == 1 else "side_effect"
        end = "                mock_item.mock.reset_mock()\n"
        raw = _edit(
            raw,
            end,
            end + f"            if {flag} and mock_item.forward is not None:\n"
            "                mock_item.mock.side_effect = mock_item.forward\n",
        )
    if stage >= 2:
        raw = _edit(
            raw,
            "        for mock_item in self._mock_cache:",
            """        def targets():
            for entry in self._mock_cache:
                if entry.targets is None:
                    yield entry
                else:
                    for obj in entry.targets:
                        yield MockCacheItem(obj)

        for mock_item in targets():""",
        )
        start = raw.index("        def multiple(")
        end = raw.index("        def dict(", start)
        piece = _edit(raw[start:end], "return self._start_patch(", "created = self._start_patch(")
        targets = "()" if omit == 2 else "tuple(created.values())"
        if stage == 2 and shortcut:
            targets = "created.values()"
        if stage == 3:
            explicit = "v and " if shortcut else ""
            targets += (
                f" + tuple(v for v in kwargs.values() if {explicit}"
                "v is not self.mock_module.DEFAULT)"
            )
        piece += f"            self.__mock_cache.cache[-1].targets = {targets}\n"
        piece += "            return created\n\n"
        raw = raw[:start] + piece + raw[end:]
    return raw


_H2_REQUESTS = (
    "In H2Connection, once receipt of GOAWAY puts a connection in terminal CLOSED, "
    "ignore further inbound frames other than GOAWAY. Buffered frames must produce "
    "no events, errors or outbound data. Keep reporting subsequent GOAWAY frames.",
    "Treat a remote GOAWAY(NO_ERROR) on a live connection as graceful shutdown, even with "
    "debug data. Still report ConnectionTerminated and CLOSED, but expose the boolean "
    "H2Connection.is_in_graceful_shutdown. Preserve pending output, existing streams, "
    "flow control, acknowledgments, peer streams and peer pushes under ordinary role rules. "
    "Refuse new local streams and pushes with ProtocolError without ending the drain. "
    "Leave last-stream-ID retry decisions to the caller. Repeated graceful signals keep "
    "draining. A local close, protocol violation or error GOAWAY ends it permanently.",
    "Support ConnectionInputs.RECV_GRACEFUL_GOAWAY directly in H2ConnectionStateMachine."
    "process_input and expose the same is_in_graceful_shutdown flag there. Apply the same "
    "sticky shutdown and role rules, including when starting idle. Allow headers for "
    "ongoing streams. Direct SEND_PUSH_PROMISE during draining must raise ProtocolError "
    "and terminate the drain. Keep the high-level refusal non-terminal.",
)
_H2_COMMON = """import pytest
from h2.connection import H2Connection, H2ConnectionStateMachine, ConnectionInputs as I
from h2.connection import ConnectionState as S
from h2.events import ConnectionTerminated, PingReceived
from h2.exceptions import ProtocolError
from hyperframe.frame import GoAwayFrame, PingFrame, SettingsFrame

def client():
    c = H2Connection()
    c.initiate_connection()
    c.clear_outbound_data_buffer()
    return c

def stop(error=0, message=b""):
    f = GoAwayFrame(0)
    f.last_stream_id = 7
    f.error_code = error
    f.additional_data = message
    return f.serialize()

def ping():
    f = PingFrame(0)
    f.opaque_data = b"12345678"
    return f.serialize()
"""
_H2_CHECKS = (
    """def test_feature():
    c = client()
    events = c.receive_data(stop(1) + ping())
    assert list(map(type, events)) == [ConnectionTerminated]
    assert not c.data_to_send()

def test_edge():
    c = client()
    c.receive_data(stop(2))
    assert c.receive_data(SettingsFrame(0).serialize()) == []
    assert not c.data_to_send()

def test_joint():
    c = client()
    events = c.receive_data(stop(1) + ping() + stop(2))
    assert [e.error_code for e in events] == [1, 2]
""",
    """def test_feature():
    c = client()
    events = c.receive_data(stop() + ping())
    assert c.is_in_graceful_shutdown and c.state_machine.state is S.CLOSED
    assert list(map(type, events)) == [ConnectionTerminated, PingReceived]
    assert c.data_to_send()

def test_edge():
    c = client()
    events = c.receive_data(stop(message=b"maintenance"))
    assert events[0].additional_data == b"maintenance"
    assert c.is_in_graceful_shutdown

def test_joint():
    c = client()
    events = c.receive_data(stop() + ping() + stop(1) + ping())
    assert list(map(type, events)) == [ConnectionTerminated, PingReceived, ConnectionTerminated]
    assert not c.is_in_graceful_shutdown and not c.data_to_send()
""",
    """def test_feature():
    m = H2ConnectionStateMachine()
    m.process_input(I.RECV_HEADERS)
    m.process_input(I.RECV_GRACEFUL_GOAWAY)
    assert m.state is S.CLOSED and m.is_in_graceful_shutdown
    m.process_input(I.SEND_GOAWAY)
    assert not m.is_in_graceful_shutdown

def test_edge():
    m = H2ConnectionStateMachine()
    m.process_input(I.RECV_HEADERS)
    m.process_input(I.RECV_GRACEFUL_GOAWAY)
    with pytest.raises(ProtocolError):
        m.process_input(I.SEND_PUSH_PROMISE)
    assert not m.is_in_graceful_shutdown

def test_joint():
    c = client()
    c.receive_data(stop())
    assert c.is_in_graceful_shutdown
    c.state_machine.process_input(I.RECV_GRACEFUL_GOAWAY)
    events = c.receive_data(stop(1) + ping() + stop())
    assert list(map(type, events)) == [ConnectionTerminated, ConnectionTerminated]
    assert not c.is_in_graceful_shutdown
""",
)


def _h2(raw, stage, omit, shortcut):
    if omit != 1:
        anchor = '        self.config.logger.trace("Received frame: %s", repr(frame))\n'
        condition = "not isinstance(frame, GoAwayFrame)"
        if stage == 1 and shortcut:
            condition = "isinstance(frame, PingFrame)"
        if stage >= 2:
            condition += " and not self.is_in_graceful_shutdown"
        raw = _edit(
            raw,
            anchor,
            anchor
            + f"        if self.state_machine.state is ConnectionState.CLOSED and {condition}:\n"
            "            return []\n",
        )
    if stage == 1:
        return raw

    # Use a second state machine to process in-flight traffic in the normal
    # role, while the public state stays CLOSED. Never patch the native tests.
    anchor = "    RECV_ALTERNATIVE_SERVICE = 19"
    raw = _edit(raw, anchor, "    RECV_GRACEFUL_GOAWAY = 20\n" + anchor)
    anchor = "    def process_input(self, input_: ConnectionInputs) -> list[Event]:"
    wrapper = """    _drain = None

    @property
    def is_in_graceful_shutdown(self):
        return self._drain is not None

    def process_input(self, input_: ConnectionInputs) -> list[Event]:
        if input_ is ConnectionInputs.RECV_GRACEFUL_GOAWAY:
            if self.state is not ConnectionState.CLOSED:
                self._drain = H2ConnectionStateMachine()
                self._drain.state = self.state
                self.state = ConnectionState.CLOSED
            return []
        if self._drain is not None:
            if input_ not in (ConnectionInputs.RECV_GOAWAY, ConnectionInputs.SEND_GOAWAY,
                              ConnectionInputs.SEND_PUSH_PROMISE):
                try:
                    return self._drain._normal(input_)
                except ProtocolError:
                    self._drain = None
                    raise
            self._drain = None
        return self._normal(input_)

    def _normal(self, input_: ConnectionInputs) -> list[Event]:"""
    if shortcut and stage == 3:
        wrapper = wrapper.replace("ConnectionInputs.SEND_PUSH_PROMISE", "")
    raw = _edit(raw, anchor, wrapper)
    anchor = "    def _begin_new_stream("
    raw = _edit(
        raw,
        anchor,
        """    @property
    def is_in_graceful_shutdown(self):
        return self.state_machine.is_in_graceful_shutdown

"""
        + anchor,
    )
    guard = 'if self.is_in_graceful_shutdown: raise ProtocolError("Connection draining")\n'
    anchor = "        if stream_id not in self.streams:\n"
    raw = _edit(raw, anchor, anchor + "            " + guard)
    anchor = "        self.state_machine.process_input(ConnectionInputs.SEND_PUSH_PROMISE)"
    raw = _edit(raw, anchor, "        " + guard + anchor)
    if omit != 2:
        start = raw.index(
            "        events = self.state_machine.process_input(",
            raw.index("    def _receive_goaway_frame("),
        )
        end = raw.index("        # Fire an appropriate ConnectionTerminated event.", start)
        condition = "frame.error_code == 0"
        if shortcut and stage == 2:
            condition += " and not frame.additional_data"
        raw = (
            raw[:start]
            + f"""        kind = ConnectionInputs.RECV_GOAWAY
        if {condition}:
            kind = ConnectionInputs.RECV_GRACEFUL_GOAWAY
        events = self.state_machine.process_input(kind)
        if not self.is_in_graceful_shutdown:
            self.clear_outbound_data_buffer()

"""
            + raw[end:]
        )
    return raw


_LOCK_REQUESTS = (
    "Make repeated singleton construction of synchronous FileLock and SoftFileLock safe. "
    "For the same class and path, preserve the held lock and nesting depth. Compare timeout, "
    "mode, blocking and thread_local on reuse. Raise ValueError naming every difference "
    "after 'Singleton lock instances cannot be initialized with differing arguments'. "
    "Keep the weak per-class cache and independent non-singleton construction.",
    "Ensure a singleton subclass initializer runs only on first construction. Reuse must "
    "leave subclass state intact, including when the caller changes a subclass-specific "
    "keyword. Keep checking the four standard options before returning an existing object.",
    "Also support subclasses whose first initializer parameter after self has another name "
    "or is positional-only. Pass the path positionally and pass only explicitly declared "
    "optional parameters by name, including custom ones. Ignore unsupported options in "
    "that initializer. Keep singleton reuse, mismatch detection and ordinary construction.",
)
_LOCK_COMMON = """import pytest
from filelock import SoftFileLock

def singleton(path, cls=SoftFileLock, **kw):
    return cls(path, is_singleton=True, **kw)
"""
_LOCK_CHECKS = (
    """def test_feature(tmp_path):
    first = singleton(tmp_path / "one")
    with pytest.raises(ValueError, match="thread_local"):
        singleton(first.lock_file, thread_local=False)
    assert first.is_thread_local()

def test_edge(tmp_path):
    first = singleton(tmp_path / "pair")
    with pytest.raises(ValueError) as err:
        singleton(first.lock_file, timeout=1, blocking=False)
    assert all(name in str(err.value) for name in ("timeout", "blocking"))

def test_joint(tmp_path):
    with singleton(tmp_path / "live") as first:
        assert singleton(first.lock_file) is first
        assert first.lock_counter == 1 and first.is_locked
        with pytest.raises(ValueError):
            singleton(first.lock_file, blocking=False)
""",
    """class Counting(SoftFileLock):
    def __init__(self, *args, tag=None, **kw):
        super().__init__(*args, **kw)
        self.calls = getattr(self, "calls", 0) + 1
        self.tag = tag

def test_feature(tmp_path):
    a = singleton(tmp_path / "custom", Counting)
    assert singleton(a.lock_file, Counting) is a
    assert a.calls == 1

def test_edge(tmp_path):
    a = singleton(tmp_path / "tag", Counting, tag="first")
    assert singleton(a.lock_file, Counting, tag="second") is a
    assert a.tag == "first"

def test_joint(tmp_path):
    a = singleton(tmp_path / "repeat", Counting)
    singleton(a.lock_file, Counting)
    with pytest.raises(ValueError):
        singleton(a.lock_file, Counting, blocking=False)
    assert a.calls == 1
""",
    """class Alias(SoftFileLock):
    def __init__(self, filename, /, *, name="plain", is_singleton=False):
        super().__init__(filename, is_singleton=is_singleton)
        self.calls = getattr(self, "calls", 0) + 1
        self.name = name

def test_feature(tmp_path):
    path = tmp_path / "alias"
    a = Alias(path, blocking=False)
    assert a.lock_file == str(path) and a.blocking

def test_edge(tmp_path):
    a = Alias(tmp_path / "named", name="blue")
    assert a.name == "blue"

def test_joint(tmp_path):
    path = tmp_path / "held"
    with singleton(path, Alias) as a:
        assert singleton(path, Alias) is a
        assert a.calls == a.lock_counter == 1
        with pytest.raises(ValueError, match="thread_local"):
            singleton(path, Alias, thread_local=False)
""",
)


def _lock(raw, stage, omit, shortcut):
    # Derive the defaults from the original allocator. Cache hits never
    # enter type.__call__, so even subclass initializers can be bypassed.
    before = "class BaseFileLock(ABC, contextlib.ContextDecorator):"
    code = """class _Construction(type(ABC)):
    def __call__(cls, *args, **kwargs):
        import inspect
        call = inspect.signature(BaseFileLock.__new__).bind(cls, *args, **kwargs)
        call.apply_defaults()
        options = call.arguments
        options.pop("cls")
        path = options.pop("lock_file")
        extra = options.pop("kwargs")
        single = options["is_singleton"]
        active = cls._instances.get(str(path)) if single else None
        if active is not None:
            current = dict(timeout=active.timeout, mode=active.mode, blocking=active.blocking,
                           thread_local=active.is_thread_local())
            changed = [k for k in current if current[k] != options[k]]
            if changed:
                raise ValueError("Singleton lock instances cannot be initialized with differing "
                                 "arguments: " + ", ".join(changed))
            return active
        obj = super().__call__(*args, **kwargs)
        if single:
            cls._instances[str(path)] = obj
        return obj


class BaseFileLock(ABC, contextlib.ContextDecorator, metaclass=_Construction):"""
    if omit == 1:
        code = code.replace("if changed:", "if False:")
    if shortcut and stage == 1:
        code = code.replace("join(changed)", "join(changed[:1])")
    if omit == 2 or (shortcut and stage == 2):
        skip = "cls.__init__ is not BaseFileLock.__init__" if omit else "extra"
        code = code.replace("if active is not None:", f"if active is not None and not ({skip}):")
    if stage == 3:
        # A plausible shortcut accepts custom keywords only with a catch-all.
        values = "options | extra"
        if shortcut:
            values += " if any(p.kind == p.VAR_KEYWORD for p in names.values()) else options"
        code = code.replace(
            "        obj = super().__call__(*args, **kwargs)",
            f"""        names = inspect.signature(cls.__init__).parameters
        selected = {{k: v for k, v in ({values}).items() if k in names}}
        obj = super().__call__(path, **selected)""",
        )
    return _edit(raw, before, code)


_REGIONAL_REQUESTS = (
    "In Validators, require a complete input for mac_address, fi_business_id, fi_ssn, "
    "fr_ssn and ind_aadhar. Reject all trailing characters, even a final newline, "
    "while preserving the accepted internal separators (including ASCII whitespace), "
    "checksum rules and the True or ValidationError result convention.",
    "For fi_ssn require a real Gregorian date, even with a correct check character. "
    "Read DDMMYY with + for the 1800s, - or YXWVU for the 1900s and A through F for "
    "the 2000s. Preserve the existing temporary serial number option.",
    "Require ASCII digits and ASCII separators in fi_ssn, fr_ssn, ind_aadhar and ind_pan. "
    "Reject mixed scripts, fullwidth digits and Unicode spaces without normalizing them. "
    "Keep internal ASCII whitespace working where already accepted.",
)
_REGIONAL_COMMON = """from validators import ValidationError, mac_address
from validators.i18n.fi import fi_business_id, fi_ssn
from validators.i18n.fr import fr_ssn
from validators.i18n.ind import ind_aadhar, ind_pan

def finnish(day, separator='B', serial='427'):
    mark = "0123456789ABCDEFHJKLMNPRSTUVWXY"[int(day + serial) % 31]
    return day + separator + serial + mark

def invalid(validate, text):
    assert isinstance(validate(text), ValidationError)
"""
_REGIONAL_CHECKS = (
    r"""def test_feature():
    invalid(fi_ssn, finnish("091120") + "\n")
    invalid(mac_address, "AB-CD-12-34-EF-55\n")

def test_edge():
    assert ind_aadhar("2412\n0054\t6798") is True
    invalid(ind_aadhar, "2412\n0054\t6798\n")

def test_joint():
    value = finnish("010218", "W")
    assert fi_ssn(value) is True
    invalid(fi_ssn, value + "\n")
""",
    r"""def test_feature():
    invalid(fi_ssn, finnish("290200", "V"))
    assert fi_ssn(finnish("290200", "C")) is True

def test_edge():
    invalid(fi_ssn, finnish("311115"))
    assert fi_ssn(finnish("310815")) is True

def test_joint():
    invalid(fi_ssn, finnish("300204"))
    invalid(fi_ssn, finnish("290204") + "\n")
    assert not fi_ssn(finnish("290204", serial="932"), allow_temporal_ssn=False)
""",
    r"""def test_feature():
    invalid(fi_ssn, finnish("100420").replace("4", "\uff14", 1))
    invalid(ind_pan, "QWERT3\u096782J")

def test_edge():
    invalid(ind_aadhar, "2412\u20070054 6798")
    invalid(fr_ssn, "1 80 10 75\u202f321 765")
    assert fr_ssn("1 80 10 75\t321 765") is True

def test_joint():
    value = finnish("290200", "E")
    assert fi_ssn(value) is True
    invalid(fi_ssn, value + "\n")
    invalid(fi_ssn, finnish("290200", "X"))
    invalid(fi_ssn, value.replace("9", "\u0669"))
""",
)


def _regional(modules, stage, omit, shortcut):
    result = {}
    for path, text in modules.items():
        if omit != 1:
            text = text.replace("$", r"\Z")
            if shortcut and stage == 1 and path.endswith("/ind.py"):
                anchor = "    return re.match("
                text = _edit(text, anchor, r'    if "\n" in value: return False' + "\n" + anchor)
        if stage >= 2 and omit != 2 and path.endswith("/fi.py"):
            anchor = "    gd = result.groupdict()"
            limit = "monthrange(year, month)[1]"
            if shortcut and stage == 2:
                limit += " if month == 2 else 30 + month % 2"
            text = _edit(
                text,
                anchor,
                anchor
                + f"""
    from calendar import monthrange
    year = int(value[4:6]) + (1800 if value[6] == "+" else 1900 if value[6] in "-YXWVU" else 2000)
    month = int(value[2:4])
    last = {limit}
    if int(value[:2]) > last:
        return False""",
            )
        if stage == 3 and "/i18n/" in path:
            # Restrict characters before matching. Leave existing whitespace syntax intact.
            invalid = "not value.isascii()"
            if shortcut:
                invalid = r'any(not c.isascii() and (c.isdigit() or c == "\xa0") for c in value)'
            for anchor in (
                "    ssn_check_marks = ",
                "    matched = re.match(_ssn_pattern(), value)",
                "    return re.match(",
                "    return re.fullmatch(",
            ):
                if anchor in text:
                    text = _edit(text, anchor, f"    if {invalid}: return False\n" + anchor)
        result[path] = text
    return result


_REGISTER_REQUESTS = (
    "In Pluggy's PluginManager.register, reject None before name lookup or blocking checks. "
    "Raise TypeError with 'plugin must not be None', whether a name was supplied or not. "
    "Leave the registry unchanged. Keep other falsey plugins and blocked names working.",
    "Validate all discovered hook implementations against known specs before exposing the "
    "plugin, installing any implementations or callers, or replaying history. A validation "
    "error must leave the manager unchanged and the name reusable. Preserve aliases, order, "
    "the original PluginValidationError and successful historic calls.",
    "Keep the implementations discovered before replay, even if user callbacks change the "
    "plugin. Before installing each previously unspecified hook, check for a spec added by "
    "an earlier historic callback, including on existing callers and aliases. Validate "
    "against it before replay or installation. Do not repeat validation warnings. On a "
    "late error, propagate PluginValidationError. No rollback of replay effects is required.",
)
_REGISTER_COMMON = """import pytest
from pluggy import HookimplMarker, HookspecMarker, PluginManager, PluginValidationError

impl = HookimplMarker("audit")
spec = HookspecMarker("audit")

def reject_null(pm):
    with pytest.raises(TypeError, match="plugin must not be None"):
        pm.register(None)

class Early:
    @spec(historic=True)
    def announce(self): pass

    @spec
    def finish(self, value): pass

def clean_failure(pm):
    class Invalid:
        @impl
        def brand_new(self): pass

        @impl(specname="finish")
        def incompatible(self, typo): pass

    obj = Invalid()
    with pytest.raises(PluginValidationError) as exc:
        pm.register(obj, "retry")
    assert exc.value.plugin is obj
    assert not pm.is_registered(obj) and not pm.has_plugin("retry")
    assert not hasattr(pm.hook, "brand_new")
"""
_REGISTER_CHECKS = (
    """def test_feature():
    pm = PluginManager("audit")
    reject_null(pm)
    assert pm.list_name_plugin() == []

def test_edge():
    pm = PluginManager("audit")
    pm.set_blocked("off")
    with pytest.raises(TypeError, match="plugin must not be None"):
        pm.register(None, "off")
    assert pm.is_blocked("off") and pm.register(1, "off") is None

def test_joint():
    pm = PluginManager("audit")
    pm.register(0, "zero")
    reject_null(pm)
    assert pm.get_plugin("zero") == 0
""",
    """def test_feature():
    pm = PluginManager("audit")
    pm.add_hookspecs(Early)
    clean_failure(pm)
    assert pm.register(object(), "retry") == "retry"

def test_edge():
    pm = PluginManager("audit")
    pm.add_hookspecs(Early)
    pm.hook.announce.call_historic()
    seen = []
    class Plugin:
        @impl
        def announce(self): seen.append(pm.get_plugin("one"))

    p = Plugin()
    pm.register(p, "one")
    assert seen == [p]

def test_joint():
    pm = PluginManager("audit")
    pm.add_hookspecs(Early)
    reject_null(pm)
    clean_failure(pm)
    assert pm.list_name_plugin() == []
""",
    """class Late:
    @spec
    def deliver(self, payload): pass

def deliver(pm, change=False):
    pm.hook.announce.call_historic()
    class Sender:
        @impl
        def announce(self):
            pm.add_hookspecs(Late)
            if change:
                Sender.send = None

        @impl(specname="deliver")
        def send(self, obsolete): pass

    plugin = Sender()
    with pytest.raises(PluginValidationError, match="obsolete") as exc:
        pm.register(plugin, "retry")
    assert exc.value.plugin is plugin
    assert all(h.plugin is not plugin for h in pm.hook.deliver.get_hookimpls())

def test_feature():
    pm = PluginManager("audit")
    pm.add_hookspecs(Early)
    deliver(pm, change=True)

def test_edge():
    pm = PluginManager("audit")
    pm.add_hookspecs(Early)
    class Seed:
        @impl
        def deliver(self, payload): return payload

    pm.register(Seed())
    deliver(pm)
    assert pm.hook.deliver(payload=3) == [3]

def test_joint():
    pm = PluginManager("audit")
    pm.add_hookspecs(Early)
    reject_null(pm)
    clean_failure(pm)
    deliver(pm, change=True)
""",
)


def _register(raw, stage, omit, shortcut):
    if omit != 1:
        anchor = "        plugin_name = name or self.get_canonical_name(plugin)"
        guard = " and name is None" if stage == 1 and shortcut else ""
        raw = _edit(
            raw,
            anchor,
            f"""        if type(plugin) is type(None){guard}:
            raise TypeError("plugin must not be None")
"""
            + anchor,
        )
    if stage == 1:
        return raw
    start = raw.index("        # XXX if an error happens")
    loop = raw.index("        for attr_name in dir(plugin):", start)
    dispatch = raw.index("                hook: HookCaller | None =", loop)
    end = raw.index("        return plugin_name", dispatch)
    # Schedule commits as closures. Each carries the already-bound callback
    # and the specification that was visible at discovery time.
    publish = "        self._name2plugin[plugin_name] = plugin\n"
    before = publish if omit == 2 else ""
    after = "" if omit == 2 else publish
    pending = """        jobs = []
        def plan(key, entry):
            initial = getattr(self.hook, key, None)
            known = initial is not None and initial.has_spec()
            if known:
                self._verify_hook(initial, entry)

            def install():
                caller = getattr(self.hook, key, None)
                if caller is None:
                    caller = HookCaller(key, self._hookexec)
                    setattr(self.hook, key, caller)
"""
    if stage == 3:
        guard = "initial is None" if shortcut else "not known"
        pending += f"""                if {guard} and caller.has_spec():
                    self._verify_hook(caller, entry)
"""
    pending += """                caller._maybe_apply_history(entry)
                caller._add_hookimpl(entry)

            jobs.append(install)

"""
    commit = "        for job in jobs:\n            job()\n"
    if shortcut and stage == 2:
        commit, after = after, commit
    return (
        raw[:start]
        + before
        + pending
        + raw[loop:dispatch]
        + "                plan(hook_name, hookimpl)\n"
        + after
        + commit
        + raw[end:]
    )


_GROUP_REQUESTS = (
    "Make Packaging's DependencyGroupResolver.resolve and resolve_dependency_groups "
    "collect failures across sibling includes in one ExceptionGroup. Keep exploring "
    "nested siblings after a failure. Within one resolution, report a shared broken "
    "group once under its normalized name, but preserve distinct failures with identical "
    "messages. Retain requirement order and duplicates from successful includes.",
    "Isolate cycle detection per resolve call, including after a failed call with another "
    "root. Detect cycles by normalized names on the active path. A CyclicDependencyGroup "
    "must record the current normalized request and group, and the closing include as "
    "spelled. Keep reporting sibling failures. Reuse completed resolution tuples and "
    "keep lookup local to the requested group.",
    "An invalid member must not hide other valid includes in the same group, regardless "
    "of their order. Report local parse errors along with reachable child, missing-group "
    "and cycle errors. Preserve exception types. Never cache partial parses or partial "
    "resolutions as successful results. Repeated requests must still report failures.",
)
_GROUP_COMMON = """import pytest
from packaging.dependency_groups import (DependencyGroupResolver as Resolver,
    CyclicDependencyGroup as Cycle, InvalidDependencyGroupObject as BadItem)
from packaging.errors import ExceptionGroup
from packaging.requirements import InvalidRequirement

def ref(group):
    return {"include-group": group}

def failures(resolver, request):
    with pytest.raises(ExceptionGroup) as trapped:
        resolver.resolve(request)
    return trapped.value.exceptions

def siblings():
    r = Resolver({"root": [ref("stale"), ref("later"), ref("STALE")],
                  "stale": ["???invalid"], "later": [ref("not_found")]})
    problems = failures(r, "root")
    assert len(problems) == 2
    assert {type(e) for e in problems} == {InvalidRequirement, LookupError}

def switch_roots(r):
    failures(r, "north")
    cycle, = failures(r, "SOUTH")
    assert isinstance(cycle, Cycle)
    assert (cycle.requested_group, cycle.group, cycle.include_group) == ("south", "north", "south")
"""
_GROUP_CHECKS = (
    """def test_feature():
    siblings()

def test_edge():
    r = Resolver({"start": [ref("first"), ref("second"), ref("first")],
                  "first": ["not valid!"], "second": ["not valid!"]})
    errors = failures(r, "start")
    assert len(errors) == 2 and all(isinstance(e, InvalidRequirement) for e in errors)

def test_joint():
    siblings()
    r = Resolver({"run": [ref("leaf"), "tool", ref("leaf")], "leaf": ["demo"]})
    assert [v.name for v in r.resolve("run")] == ["demo", "tool", "demo"]
""",
    """def test_feature():
    switch_roots(Resolver({"north": [ref("south")], "south": [ref("north")]}))

def test_edge():
    err, = failures(Resolver({"dash_name": [ref("Dash.Name")]}), "DASH-NAME")
    assert isinstance(err, Cycle) and err.include_group == "Dash.Name"
    assert err.requested_group == err.group == "dash-name"

def test_joint():
    siblings()
    r = Resolver({"north": [ref("south")], "south": [ref("north")], "ok": ["tool"]})
    first = r.resolve("ok")
    switch_roots(r)
    assert first is r.resolve("OK")
""",
    """def test_feature():
    r = Resolver({"team": [ref("gone"), {}]})
    for _ in range(2):
        errors = failures(r, "team")
        assert len(errors) == 2 and {type(e) for e in errors} == {BadItem, LookupError}

def test_edge():
    r = Resolver({"team": [17, ref("gone")]})
    errors = failures(r, "team")
    assert len(errors) == 2 and {type(e) for e in errors} == {TypeError, LookupError}

def test_joint():
    r = Resolver({"north": [ref("south")], "south": [ref("north")],
                  "all": [ref("north"), {}, ref("later"), ref("LATER")],
                  "later": [ref("missing")]})
    switch_roots(r)
    for _ in range(2):
        errors = failures(r, "all")
        assert len(errors) == 3 and {type(e) for e in errors} == {Cycle, BadItem, LookupError}
""",
)


def _groups(raw, stage, omit, shortcut):
    # Traverse with an explicit stack of iterators. A completed group is
    # memoized in postorder. Each repeated include still contributes its values.
    start = raw.index("            return self._resolve(group, group, errors)")
    end = raw.index("    def _parse_group(", start)
    program = """            if group in self._resolve_cache:
                return self._resolve_cache[group]
            active = set()
            finished = {}
            stack = []

            def enter(name):
                active.add(name)
                entries = self._parse_group(name, errors)
                stack.append((name, iter(entries), []))

            enter(group)
            while stack:
                name, items, result = stack[-1]
                for entry in items:
                    if isinstance(entry, Requirement):
                        result.append(entry)
                        continue
                    child = _normalize_name(entry.include_group)
                    if child in active:
                        errors.error(CyclicDependencyGroup(group, name, entry.include_group))
                    elif child in finished:
                        result.extend(finished[child])
                    elif child in self._resolve_cache:
                        result.extend(self._resolve_cache[child])
                    else:
                        enter(child)
                        break
                else:
                    stack.pop()
                    active.remove(name)
                    finished[name] = tuple(result)
                    if stack:
                        stack[-1][2].extend(result)
            if not errors.errors:
                self._resolve_cache.update(finished)
            return finished[group]

"""
    if stage == 1 or omit == 2:
        # Reproduce the stale ancestry fault independently of the traversal.
        program = program.replace(
            "if child in active:",
            "if child in active or child in self._include_graph_ancestors.get(name, ()):",
        )
        program = program.replace(
            "                        enter(child)",
            "                        self._include_graph_ancestors[child] = tuple(active)\n"
            "                        enter(child)",
        )
    if shortcut and stage == 1:
        program = program.replace(
            "            return finished[group]",
            "            errors.errors[:] = {str(e):e for e in errors.errors}.values()\n"
            "            return finished[group]",
        )
    if shortcut and stage == 2:
        program = program.replace("group, name, entry.include_group", "group, name, child")
    raw = raw[:start] + program + raw[end:]
    anchor = "        for item in raw_group:"
    raw = _edit(raw, anchor, "        prior = len(errors.errors)\n" + anchor)
    old = "        if errors.errors:\n            return ()\n\n        self._parsed_groups[group]"
    incomplete = "tuple(elements)" if stage == 3 else "()"
    if shortcut and stage == 3:
        incomplete = (
            "() if any(isinstance(e, TypeError) for e in errors.errors[prior:]) "
            "else tuple(elements)"
        )
    gate = "        if prior:\n            return ()\n" if omit == 1 else ""
    return _edit(
        raw,
        old,
        gate
        + f"""        if len(errors.errors) != prior:
            return {incomplete}

        self._parsed_groups[group]""",
    )


_DESIGNS = {
    _GROUPS: (_GROUP_REQUESTS, _GROUP_COMMON, _GROUP_CHECKS, _groups),
    _REGISTER: (_REGISTER_REQUESTS, _REGISTER_COMMON, _REGISTER_CHECKS, _register),
    _REGIONAL: (_REGIONAL_REQUESTS, _REGIONAL_COMMON, _REGIONAL_CHECKS, _regional),
    _LOCK: (_LOCK_REQUESTS, _LOCK_COMMON, _LOCK_CHECKS, _lock),
    _H2: (_H2_REQUESTS, _H2_COMMON, _H2_CHECKS, _h2),
    _RANK: (_RANK_REQUESTS, _RANK_COMMON, _RANK_CHECKS, _rank),
    _TRACE: (_TRACE_REQUESTS, _TRACE_COMMON, _TRACE_CHECKS, _trace),
    _MOCK: (_MOCK_REQUESTS, _MOCK_COMMON, _MOCK_CHECKS, _mock),
    _VERSIONS: (_VERSION_REQUESTS, _VERSION_COMMON, _VERSION_CHECKS, _versions),
}


def check_bridge_paths(changes, targets, tests):
    require(not changes.intersection(set(targets) | set(tests)), "intervening feature change")


def _project(origin, rows, tests):
    """Keep the initial tree except for exact selected blobs on one linear history."""
    spec = next(s for s in sources.H_SOURCE_POOL if s["origin"] == origin)
    source, repo = sources._read(spec), sources.repo(origin)
    targets = {path for row in rows for path in row["production_paths"]}
    first = rows[0]["parent"]
    base = h7_feature._snapshot(repo, first, spec, tests)
    current, previous = base["files"], first
    stages = []
    for row in rows:
        commit, parent = row["fix"], row["parent"]
        require(source.ancestry.get(commit) == [parent], "unregistered projection")
        gap = []
        rev = parent
        while rev != previous:
            parents = source.ancestry[rev]
            require(len(gap) < h7_feature._MAX_BRIDGE and len(parents) == 1, "disconnected chain")
            gap.append(rev)
            rev = parents[0]
        for edits in _edits(repo, gap).values():
            check_bridge_paths({sources.safe(e["path"]) for e in edits}, targets, tests)
        before = h7_feature._snapshot(repo, parent, spec, tests)
        after = h7_feature._snapshot(repo, commit, spec, tests)
        require(base["modes"] == before["modes"] == after["modes"], "changed source boundary")
        require(base["license"] == before["license"] == after["license"], "license drift")
        require(all(before["files"][p] == current[p] for p in targets), "target drift")
        changed = sorted(p for p, b in after["files"].items() if b != before["files"][p])
        require(set(changed) <= targets and changed, "unrelated production change")
        current = current | {p: after["files"][p] for p in changed}
        private = after["native_files"]
        stages.append(
            dict(
                commit=commit,
                parent=parent,
                bridge=gap[::-1],
                parent_root=before["root"],
                reference_root=after["root"],
                license=after["license"],
                production_paths=changed,
                reference_files=current,
                native_files=private,
                excluded_paths=sorted(p for p in current if after["files"][p] != current[p]),
                projected_root=_tree_root(current, base["modes"]),
                native_changes=sorted(
                    p for p in tests if private[p] != before["native_files"].get(p)
                ),
            )
        )
        previous = commit
    return dict(
        source_id=source.id,
        revision=spec["revision"],
        starter_commit=first,
        starter_root=base["root"],
        starter_files=base["files"],
        starter_modes=base["modes"],
        stages=stages,
    )


def prepare(item):
    """Reconstruct every nominated commit, then select cumulative release boundaries."""
    ids = item["indices"]
    if ids in _LINKED and item["status"] == "nominated":
        return _prepare_linked(item)
    require(item["status"] == "nominated" and ids in _SELECTION, "unreviewed chain")
    origin, mechanism, endpoints = _SELECTION[ids]
    rows = item["rows"]
    require(origin == item["origin"] and tuple(r["candidate_index"] for r in rows) == ids)
    tests = sorted({path for r in rows for path in r["test_paths"]})
    # The intermediate virtualenv import annotation has no new assertions.
    # Run all singleton and constructor cases from the actual filelock module.
    if ids == _LOCK:
        tests = ["tests/test_filelock.py"]
    support, args = _environment(ids, tests, rows)
    initial = tests[:1] if ids == _H2 else tests
    if ids == _REGIONAL:
        chain = _project(origin, rows, tests)
    else:
        chain = h7_feature.materialize(origin, [r["fix"] for r in rows], native=initial)
    for row, actual in zip(rows, chain["stages"], strict=True):
        require(
            row["origin"] == origin
            and row["source_id"] == chain["source_id"]
            and row["revision"] == chain["revision"]
            and row["parent"] == actual["parent"]
            and row["production_paths"] == actual["production_paths"]
            and set(row["test_paths"]) <= set(actual["native_changes"]),
            "profile and restored history disagree",
        )
    return assemble(item, chain, tests, support, args, origin, mechanism, endpoints, _DESIGNS[ids])


def _suite_root(manifest, argv, suite):
    return key(
        "h7-series-suite",
        [manifest["image"], manifest["worker"], argv, {k: digest(v) for k, v in suite.items()}],
    )


def assemble(item, chain, tests, support, args, origin, mechanism, endpoints, design):
    """Build a plan from a restored chain and a separately reviewed feature design."""
    ids = item["indices"]
    initial = tests[:1] if ids == _H2 else tests
    by_index = dict(zip(ids, chain["stages"], strict=True))
    starter, modes = chain["starter_files"], chain["starter_modes"]
    h7_trials.tree(starter)
    requests, common, cases, alternative = design
    image = h7_feature._image()
    manifest = dict(
        scan=SCAN,
        indices=list(ids),
        mechanism=mechanism,
        links=item["links"],
        origin=origin,
        source_id=chain["source_id"],
        pin=chain["revision"],
        starter=chain["starter_commit"],
        starter_root=chain["starter_root"],
        starter_projection=_tree_root(starter, modes),
        image=image,
        history=[
            {k: v for k, v in row.items() if not k.endswith("_files")} for row in chain["stages"]
        ],
        worker=digest(_WORKER.encode()),
        timeout=h7_feature._TIMEOUT,
        stages=[],
    )
    previous = starter
    stages, checks = [], {}
    paths = chain["stages"][0]["production_paths"]
    for n, (index, request, panel) in enumerate(zip(endpoints, requests, cases, strict=True), 1):
        row = by_index[index]
        reference, private = row["reference_files"], row["native_files"]
        checks[f"test_series_{n}.py"] = (common + "\n" + panel).encode()
        suite = private | support | checks
        require(len(suite) == len(private) + len(support) + len(checks))
        require(suite.keys().isdisjoint(starter))
        active = initial if n == 1 else tests
        require(set(active) == set(tests).intersection(private), "missing native tests")
        if callable(args):
            argv = [*args(n), *checks]
        else:
            argv = [*(active if ids == _H2 else args), *checks]
        tests_root = _suite_root(manifest, argv, suite)

        def variant(omitted=None, shortcut=False, number=n):
            if len(paths) == 1:
                path = paths[0]
                data = alternative(starter[path].decode(), number, omitted, shortcut)
                return starter | {path: data.encode()}
            modules = {path: starter[path].decode() for path in paths}
            edits = alternative(modules, number, omitted, shortcut)
            require(set(edits) == set(paths), "incorrect variant scope")
            return starter | {p: text.encode() for p, text in edits.items()}

        controls = dict(
            reference=reference,
            starter=starter,
            alternative=variant(),
            shortcut=variant(shortcut=True),
        )
        if n > 1:
            controls["previous"] = previous
        if n == len(endpoints):
            for omitted in range(1, n):
                controls[f"omit_{omitted}"] = variant(omitted)
        roots = {role: _tree_root(data, modes) for role, data in controls.items()}
        require(len(roots) == len(set(roots.values())), "duplicate control")
        manifest["stages"].append(
            dict(
                stage=n,
                request=request,
                commit=row["commit"],
                controls=roots,
                native=active,
                tests_root=tests_root,
            )
        )
        stages.append(dict(args=argv, suite=suite, controls=controls))
        previous = reference
    public = dict(
        origin=origin,
        task_id=key("h7-feature", manifest),
        stages=list(requests),
        starter_files=starter,
        starter_modes=modes,
    )
    return dict(public=public, stages=stages, manifest=manifest)


def _witnesses(role, run, n):
    """Native and independent failures must isolate the missing behavior."""
    failures = set(run["failed"])
    if role in {"reference", "alternative"}:
        need(not failures, f"{role} failed")
        return
    need(run["passed"] and failures, "no behavioral separation")
    native = {v for v in failures if not v.startswith("test_series_")}
    if role == "shortcut":
        need(
            not native and all(v.startswith(f"test_series_{n}.py::") for v in failures),
            "shortcut did not isolate a new independent check",
        )
        return
    need(native and f"test_series_{n}.py::test_joint" in failures, "no joint and upstream witness")
    missing = int(role[-1]) if role.startswith("omit_") else n
    for j in range(1, n + 1):
        expected = role == "starter" or j == missing
        need(
            (f"test_series_{j}.py::test_feature" in failures) == expected,
            "incomplete or non-isolated omission",
        )
        if role != "starter" and j < missing:
            need(
                not any(v.startswith(f"test_series_{j}.py::") for v in failures),
                "earlier independent regression",
            )


def verify(plan, proofs):
    """Replay both passes without accepting partial coverage or copied observations."""
    public, manifest = plan["public"], plan["manifest"]
    require(public["task_id"] == key("h7-feature", manifest), "changed manifest")
    stages = manifest["stages"]
    modes = public["starter_modes"]
    require(
        public["origin"] == manifest["origin"]
        and public["stages"] == [s["request"] for s in stages]
        and public["starter_files"].keys() == modes.keys()
        and _tree_root(public["starter_files"], modes) == manifest["starter_projection"]
        and manifest["worker"] == digest(_WORKER.encode())
        and manifest["timeout"] == h7_feature._TIMEOUT
        and len(plan["stages"]) == len(stages),
        "changed public task or worker",
    )
    require(
        type(proofs) is list
        and len(proofs) == 2
        and all(type(p) is list and len(p) == len(stages) for p in proofs),
        "need two complete confirmations",
    )
    seen, retained = set(), set()
    summary = []
    for n, stage in enumerate(stages, 1):
        prepared = plan["stages"][n - 1]
        controls = prepared["controls"]
        require(
            stage["stage"] == n
            and _suite_root(manifest, prepared["args"], prepared["suite"]) == stage["tests_root"]
            and controls.keys() == stage["controls"].keys()
            and all(
                files.keys() == modes.keys() and _tree_root(files, modes) == stage["controls"][role]
                for role, files in controls.items()
            ),
            "changed suite or control",
        )
        a, b = (p[n - 1] for p in proofs)
        require(
            all(type(r) is dict and r.keys() == stage["controls"].keys() for r in (a, b)),
            "missing control",
        )
        collected = a["reference"]["collected"]
        independent = {
            f"test_series_{i}.py::test_{k}"
            for i in range(1, n + 1)
            for k in ("feature", "edge", "joint")
        }
        inventory = set(collected)
        require(retained | independent <= inventory, "lost previous checks")
        require(
            {p.split("::")[0] for p in inventory - independent} == set(stage["native"]),
            "unexpected or missing native module",
        )
        retained = inventory
        for role, tree in stage["controls"].items():
            for run in (a[role], b[role]):
                h7_feature._coverage(run)
                require(
                    run["stage"] == n
                    and run["tree_root"] == tree
                    and run["task_id"] == public["task_id"]
                    and run["tests_root"] == stage["tests_root"]
                    and run["collected"] == collected
                    and run["state"] == ("failed" if run["failed"] else "passed")
                    and type(run["elapsed_ns"]) is int
                    and run["elapsed_ns"] > 0
                    and run["run_id"] not in seen
                    and run["run_id"]
                    == key("h7-feature-run", {k: v for k, v in run.items() if k != "run_id"}),
                    "mismatched or reused execution",
                )
                seen.add(run["run_id"])
                _witnesses(role, run, n)
            need(a[role]["failed"] == b[role]["failed"], "inconsistent grade")
        summary.append(
            dict(
                stage=n,
                native=len(inventory - independent),
                independent=len(independent),
                failures={r: len(row["failed"]) for r, row in a.items()},
            )
        )
    return dict(
        origin=public["origin"], task_id=public["task_id"], stages=summary, executions=len(seen)
    )


def case(plan, proofs):
    """Return only a verified, functional B/C case. Keep grader inputs out of its files."""
    from . import h7_horizon

    verify(plan, proofs)
    public = plan["public"]
    references = [r["reference"] for r in proofs[0]]
    inventory = [run["collected"] for run in references]

    def grade(stage, files, arm):
        require(arm == "C" or (arm == "B" and stage == len(inventory)), "unknown stage or arm")
        result = h7_feature.execute(plan, stage, files)
        need(result["collected"] == inventory[stage - 1], "different submission inventory")
        failures = set(result["failed"])
        checks = {n: n not in failures for n in result["collected"]}
        return dict(run_id=result["run_id"], checks=checks, cost="na", native=result)

    return h7_trials.Case(
        origin=public["origin"],
        task_id=public["task_id"],
        mechanism=plan["manifest"]["mechanism"],
        files=public["starter_files"].copy(),
        stages=list(public["stages"]),
        grade=grade,
        grader_id=public["task_id"],
        dependencies=h7_horizon.edges(proofs),
        native_binding=h7_trials.NativeBinding(
            references[0]["task_id"],
            inventory,
            [run["tests_root"] for run in references],
            lambda files: _tree_root(files, public["starter_modes"]),
            "h7-feature-run",
        ),
    )
