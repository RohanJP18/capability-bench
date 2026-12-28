"""A resolver's range algebra, round-trip conversion and constraint comparison.

All historical and alternative Python stays inert until the V12 guest runs it.
"""

import ast

from . import h7_extra, h7_projection, h7_series, key, require, source_tasks

ORIGIN = "pypa/packaging"
INDICES = (3330, 3090, 2837)
_RANGES = "src/packaging/ranges.py"
_SPECS = "src/packaging/specifiers.py"
_RANGE_TESTS = "tests/test_ranges.py"
_SPEC_TESTS = "tests/test_specifiers.py"
_TESTS = [_RANGE_TESTS, _SPEC_TESTS]
_STEPS = (
    """A resolver combines candidate sets from several requirements. Fix VersionRange so an
autodetected prerelease opt-in stays local to the versions that requested it. When converting
a SpecifierSet, an opting-in non-=== specifier opts in the set's entire surviving bounds.
Union and intersection combine both opt-in regions and clip to the new bounds, including holes.
Difference keeps only the left region, clipped. Complement clears the region. Widening later
must never restore a lost region. Include the canonical region in equality and hashing, but
ignore it for contains and set relations. Explicit configured True or False disables autodetection.
Only a range admitting arbitrary strings can contain another such range. Reject mixed policies.

Default filter must immediately yield opted-in previews (also surviving === preview literals).
Buffer ordinary previews until exhaustion and flush them only if no matching final appeared.
An eager preview does not count as a final. Preserve keyed items, duplicates, literal handling,
arbitrary-string buffering and explicit overrides. For example (>=1 | >=2b1) on [1.5a1,2b2,3]
yields [2b2,3], and without 3 yields [2b2,1.5a1]. Keep full()'s arbitrary-string flag through
double complement, empty unions and no-op subtraction. Drop it on empty intersection or when
subtraction shrinks the bounds. Union into nonempty bounds cannot revive an inert flag.""",
    """Add VersionRange.to_specifier_set() for resolvers exporting their computed constraints.
Return a single string-serializable SpecifierSet with the same configured policy, or None if
unrepresentable. Round-trip through to_range() must preserve structure including opt-in,
literals and arbitrary admission. Under configured False only release equivalence is required.
Canonicalize empty to <0, arbitrary-admitting full to the empty specifier string and a lone
literal to ===. Reject mixed or multiple literals, comma-containing literals, rejects, inert
arbitrary flags, partial opt-in, and strict non-local singletons. Versions-only full needs
a representable policy (>=0.dev0 opts in). A redundant >=0.dev0 may restore full opt-in.

Recover ordinary, compatible and wildcard bounds, local pins, epoch floors, pre/dev/post
successors and equivalent spellings of exclusive endpoints. Support disjoint unions whenever
the gaps can be expressed as != clauses, including local points, adjacent exclusions, runs of
development releases, nested wildcard families and a wildcard run followed by a dev run.
For example ==1.* | ==3.* can be written !=0.*,!=2.*,<4. Bound expansion to 128 exclusions
per contiguous gap, shared by prefix and dev runs. Stop after bounded work on oversized gaps.
Never approximate or sample the version space. Equivalent spellings are fine.""",
    """Expose is_subset(other), is_superset(other) and is_disjoint(other) on SpecifierSet.
Follow VersionRange relations under the shared configured policy, including holes, empty
sets, arbitrary admission and recovered ranges. Ignore differences in eager filtering when
deciding inclusion.
Require a SpecifierSet operand (TypeError mentioning SpecifierSet). Reject === on either side
(ValueError mentioning ===) and differing configured policies, including unset vs explicit
(ValueError mentioning pre-release). Preserve all range conversion and filtering behavior.""",
)

_COMMON = """import pytest
from packaging.ranges import VersionRange as Range
from packaging.specifiers import Specifier, SpecifierSet as Set
from packaging.version import Version

def r(spec, policy=None):
    return Set(spec, prereleases=policy).to_range()
"""

_CHECKS = (
    """def test_feature():
    for epoch in ("", "4!"):
        band = r(">=" + epoch + "7b1") & r("<" + epoch + "9")
        cut = (band - r("==" + epoch + "8.*")) | r(">=" + epoch + "6")
        pool = [epoch + v for v in ("6rc1", "6.1a2", "7rc1", "8.2a1", "9b2", "8.3")]
        assert list(cut.filter(pool)) == [pool[2], pool[-1]]
        assert list(cut.filter(pool[:-1])) == [pool[2],pool[1],pool[3],pool[4]]
        assert cut != r(">=" + epoch + "6")
        assert cut.is_subset(r(">=" + epoch + "6")) and r(">=" + epoch + "6").is_subset(cut)

def test_edge():
    opted = r(">=2!1.dev2,<2!3") | r(">=2!5b2,<2!6")
    wide = opted | r(">=2!0")
    assert wide != ~~wide
    assert ~~wide == r(">=2!0")
    assert len({wide, ~~wide, r(">=2!0")}) == 2
    assert (opted & r("<1")) | r(">=2!0") == ~~wide
    rows = [(i,Version(v)) for i,v in enumerate(
        ["2!4b1","2!1a1","2!5rc1","2!4b1","2!1a1","2!6","2!7.dev0"])]
    seen = []
    def stream():
        for row in rows:
            seen.append(row)
            yield row
    it = iter(wide.filter(stream(),key=lambda row: row[1]))
    assert next(it) is rows[1] and seen == rows[:2]
    assert list(it) == [rows[i] for i in (2,4,5)]
    assert list(wide.filter(rows, True, key=lambda row: row[1])) == rows
    assert list(wide.filter(rows, False, key=lambda row: row[1])) == [rows[5]]

def test_joint():
    # Both literal and interval admissions must survive on the same filtering path.
    live = (r(">=4a2,<5") | r(">=6") | r("===private") | r("===v03rc1")) - r("==8.*")
    values = ["6.2a1","PRIVATE","v03RC1","4b1","8","4.1rc2","6.2"]
    assert list(live.filter(values)) == [values[i] for i in (2,3,5,1,6)]
    assert list(live.filter(values[:-1])) == [values[i] for i in (2,3,5,0,1)]
    assert list(live.filter(values,False)) == ["PRIVATE","6.2"]
    assert live.contains("6.2a1") and not live.contains("8")
    assert not ((Range.full() - r(">=1")) | r(">=1")).contains("free")
""",
    """def recover(value, policy=None):
    result = value.to_specifier_set()
    assert isinstance(result, Set)
    parsed = Set(str(result), prereleases=policy).to_range()
    assert result.to_range() == parsed
    assert parsed == value or (policy is False and
        (parsed - value).is_empty and (value - parsed).is_empty)
    return result

def test_feature():
    for major in (3, 12, 101):
        v = str(major)
        both = r("=="+v+".2.*") | r("=="+v+".6.*")
        cut = both - r("=="+v+".2.7+gpu")
        actual = recover(cut)
        pool = [v+s for s in (".2.7+gpu",".2.7+cpu",".3",".4",".5",".6rc1",".6",".7")]
        assert list(actual.filter(pool, True)) == [pool[1], pool[5], pool[6]]
    assert str(Range.empty().to_specifier_set()) == "<0"
    assert str(Range.full().to_specifier_set()) == ""

def test_edge():
    for policy in (None, True, False):
        for spec in ("~=8!2.3.4.5",">2.7rc3,!=2.7rc5",">=4.2.dev0,<4.8",
                     "==3!0.*,!=3!0.dev0,!=3!0.dev1,<=3!0.8",
                     "!=0.dev0,!=0.dev1,!=1.2+cpu","!=4,!=4.post0.dev0,!=4.post0.dev1",
                     ">=1.2.post2,!=1.2.post2,!=1.2.post2.dev1", "===Rebuilt"):
            recover(r(spec,policy),policy)
        recover(~r(">=9.4",policy),policy)
    assert recover(Range.singleton("1!2+GPU")).contains("1!2+gpu")
    for value in (Range.singleton("3.1"), ~r(">1"), ~Range.full(),
                  r("===aa") | r("===bb"), r("==2.*") | r("==10000000.*"),
                  r("<7") | r(">=8!3.dev0"), Set([Specifier("===a,b")]).to_range()):
        assert value.to_specifier_set() is None

def test_joint():
    # Nonzero epochs and multi-level holes must compose with eager filtering.
    for e in ("2!", "12!"):
        merged = r("=="+e+"1.*") | r("=="+e+"4.2.*")
        for i in range(3):
            merged -= r("=="+e+"4.2.dev"+str(i))
        recovered = recover(merged)
        pool = [e+v for v in ("1.1rc1","1.2","2","4.1","4.2.dev1","4.2.dev3","4.2")]
        assert list(recovered.filter(pool)) == [pool[1],pool[-1]]
        assert list(recovered.filter(pool,True)) == [pool[i] for i in (0,1,5,6)]
    partial = r(">=2") | r(">=4b1,<6")
    assert partial.to_specifier_set() is None
    inside = recover(partial & r(">=5,<6"))
    assert list(inside.filter(["5.1rc1","5.2","6a2"])) == ["5.1rc1","5.2"]
""",
    """def test_feature():
    for family in ("3","14","5!2"):
        whole = Set("=="+family+".*")
        part = whole & Set("!="+family+".7.*")
        hole = Set("=="+family+".7.0+local")
        assert part.is_subset(whole) and whole.is_superset(part)
        assert not whole.is_subset(part) and not part.is_superset(whole)
        assert hole.is_disjoint(part) and not whole.is_disjoint(hole)
        assert hole.is_subset(whole) and not hole.is_subset(part)

def test_edge():
    for name in ("is_subset","is_superset","is_disjoint"):
        compare = getattr(Set(">=5rc1"), name)
        with pytest.raises(TypeError, match="SpecifierSet"):
            compare(r(">=5"))
        for bad in (Set(">=5rc1",True), Set(">=5rc1",False), Set("===foo,>=7")):
            with pytest.raises(ValueError):
                compare(bad)
    impossible = Set(">=3!1b1,<3!1rc3", prereleases=False)
    live = Set("==8.*", prereleases=False)
    assert impossible.is_subset(live) and impossible.is_disjoint(live)
    assert live.is_superset(impossible) and not live.is_subset(impossible)
    any_input, versions = Set(""), Set(">=0.dev0")
    assert not any_input.is_subset(versions) and versions.is_subset(any_input)
    assert not versions.is_superset(any_input) and any_input.is_superset(versions)

def test_joint():
    # Same bounds, unequal opt-in. Structural intersection is not a subset oracle.
    for epoch in ("","7!"):
        plain = r(">="+epoch+"3,<"+epoch+"6") - r("=="+epoch+"4.*")
        eager = plain & r(">="+epoch+"2rc2")
        partial = plain | (eager & r("<"+epoch+"4"))
        assert partial.to_specifier_set() is None
        a,b = plain.to_specifier_set(), eager.to_specifier_set()
        assert a.to_range() == plain and b.to_range() == eager and plain != eager
        assert a.is_subset(b) and b.is_subset(a) and a.is_superset(b)
        assert not a.is_disjoint(b)
        pool = [epoch + v for v in ("3.3rc2","4.1","5.3a1","5.5")]
        assert list(a.filter(pool)) == pool[-1:]
        assert list(b.filter(pool)) == [pool[i] for i in (0,2,3)]
        assert list(partial.filter(pool)) == [pool[0],pool[-1]]
        assert b.is_disjoint(Set("=="+epoch+"4.1+hotfix"))
""",
)

# Alternative design, starting at the unmodified parent. Reuse the parent's literal
# decision code for all operands and use a single streaming filter for all shapes.
_ALGEBRA = """    def _combine(self, other, op):
        self._check_policy_compat(other)
        left, right = self._bounds, other._bounds
        if op is _SetOp.DIFFERENCE:
            if not right and not other._admit:
                return self
            bounds = tuple(intersect_ranges(left, _complement_ranges(right)))
            arbitrary = self._admit_arbitrary and left == bounds
            eager = self._region
        else:
            eager = _union_ranges(self._region, other._region)
            if op is _SetOp.INTERSECTION:
                bounds = tuple(intersect_ranges(left, right))
                arbitrary = bool(bounds) and self._admit_arbitrary and other._admit_arbitrary
            else:
                bounds = tuple(_union_ranges(left, right))
                arbitrary = any(x._admit_arbitrary for x in (self, other)
                                if x._bounds or not bounds)
        return self._combine_literals(other, bounds, op=op, admit_arbitrary=arbitrary,
                                      prereleases=eager,
                                      prereleases_configured=self._prereleases_configured)

    def union(self, other):
        return self._combine(other, _SetOp.UNION)

    def intersection(self, other):
        return self._combine(other, _SetOp.INTERSECTION)

    def difference(self, other):
        return self._combine(other, _SetOp.DIFFERENCE)

    def complement(self):
        return self._build(tuple(_complement_ranges(self._bounds)), self._reject, self._admit,
                           self._admit_arbitrary,
                           prereleases_configured=self._prereleases_configured)

"""

_FILTER = """    def filter(self, iterable, prereleases=None, key=None):
        policy = self._prereleases_configured if prereleases is None else prereleases
        pending = []
        final = False
        for item in iterable:
            raw = key(item) if key is not None else item
            if not self.contains(raw, policy):
                continue
            v = coerce_version(raw)
            if policy is not None:
                yield item
            elif v is None:
                if final:
                    yield item
                else:
                    pending.append((True, item))
            elif not v.is_prerelease:
                if not final:
                    final = True
                    yield from (obj for literal, obj in pending if literal)
                    pending.clear()
                yield item
            elif str(raw).lower() in self._admit or matches_bounds_only(self._region, v):
                yield item
            elif not final:
                pending.append((False, item))
        yield from (obj for _, obj in pending)

"""


def _region(text, shortcut):
    edit = h7_series._edit
    text = edit(text, '"_prereleases",', '"_region",')
    text = edit(text, "    _prereleases: bool | None", "    _region: tuple[_Interval, ...]")
    text = edit(
        text,
        "instance._prereleases = prereleases",
        "instance._region = (() if prereleases_configured is not None else "
        "tuple(intersect_ranges(bounds, prereleases or ())))",
    )
    text = (
        text[: text.index("    def _combined_policy")]
        + text[text.index("    @classmethod\n    def empty") :]
    )
    text = (
        text[: text.index("    def intersection")]
        + _ALGEBRA
        + text[text.index("    def _combine_literals") :]
    )
    body = _FILTER
    if shortcut:
        # Classifying a matched literal by its normalized form loses original spellings.
        body = edit(body, "str(raw).lower()", "str(v).lower()")
    text = (
        text[: text.index("    @typing.overload\n    def filter")]
        + body
        + text[text.index("    @classmethod\n    def _from_specifier_set") :]
    )
    text = edit(
        text,
        "return result._with_policy(\n            resolved=specifier_set.prereleases,\n"
        "            configured=specifier_set._prereleases,\n        )",
        """return cls._build(result._bounds, result._admit, result._reject, result._admit_arbitrary,
                          prereleases=result._bounds if specifier_set.prereleases else (),
                          prereleases_configured=specifier_set._prereleases)""",
    )
    text = edit(
        text,
        "return self.difference(other).is_empty",
        "return (not self._arbitrary_active() or other._arbitrary_active()) and "
        "self.difference(other).is_empty",
    )
    text = text.replace("self._prereleases is", "self._prereleases_configured is")
    text = edit(text, "self._prereleases == other._prereleases", "self._region == other._region")
    return edit(text, "self._prereleases,", "self._region,")


# Construct witnesses for convex hull endpoints and tile the missing intervals
# greedily. Verify the candidates by parsing them, allowing equivalent spellings.
_RECOVERY = """
    def to_specifier_set(self):
        from .specifiers import SpecifierSet, InvalidSpecifier
        policy = self._prereleases_configured
        bounds = self._bounds
        if self._reject or self._admit_arbitrary and bounds != FULL_RANGE:
            return None
        if self.is_empty:
            return SpecifierSet("<0", prereleases=policy)
        if self._admit:
            if bounds or len(self._admit) != 1:
                return None
            literal, = self._admit
            if "," in literal:
                return None
            proposals = [["===" + literal]]
        elif bounds == FULL_RANGE:
            proposals = [[]] if self._admit_arbitrary else [[">=0.dev0"]]
        else:
            holes = []
            for (_, left), (right, _) in zip(bounds, bounds[1:]):
                terms = _hole(left, right)
                if terms is None:
                    return None
                holes.extend(terms)
            low, high = bounds[0][0], bounds[-1][1]
            proposals = [terms + holes for terms in _outer(low, high)]
        best = None
        for base in proposals:
            for terms in (base, base + [">=0.dev0"]) if policy is None else (base,):
                if best is not None and len(terms) >= len(best):
                    continue
                try:
                    result = SpecifierSet(",".join(terms), prereleases=policy)
                except InvalidSpecifier:
                    continue
                back = result.to_range()
                if back == self or policy is False and (
                    (back - self).is_empty and (self - back).is_empty
                ):
                    best = result
        return best


def _family(v):
    return (v.dev == 0 and v.pre is None and v.post is None and v.local is None)


def _hole(left, right):
    # Start at the first missing point. A local can be removed alone.
    a, b = left.version, right.version
    if isinstance(a, BoundaryVersion):
        a = least_version_above(a)
    elif left.inclusive:
        return None
    if a is None:
        return None
    if a == b and a.local and not right.inclusive:
        return ["!=" + str(a)]
    if isinstance(b, BoundaryVersion):
        if b.kind != BoundaryKind.AFTER_LOCALS:
            return None
        stop = least_version_above(b)
    elif right.inclusive:
        stop = b
    else:
        return None
    if not stop or a.epoch != stop.epoch:
        return None
    result = []
    while a < stop and len(result) < 128:
        # At a release floor jump over the widest entire prefix that fits.
        if _family(a):
            from ._ranges import trim_release
            seq = trim_release(a.release)
            end = trim_release(stop.release)
            if seq != end:
                width = max(len(seq),len(end))
                seq += (0,) * (width-len(seq))
                end += (0,) * (width-len(end))
                pos = next(i for i in range(width) if seq[i] != end[i])
                if any(seq[pos+1:]):
                    return None
                base = a.__replace__(dev=None, release=seq[:pos+1])
                result.append("!=" + str(base) + ".*")
                a = a.__replace__(release=seq[:pos] + (seq[pos]+1,))
                continue
        result.append("!=" + str(a))
        a = least_version_above(BoundaryVersion(a, BoundaryKind.AFTER_LOCALS))
    return result if a == stop else None


def _lower(bound):
    from ._ranges import trim_release
    v = bound.version
    if v is None:
        yield []
        return
    if isinstance(v, BoundaryVersion):
        x = v.version
        if v.kind == BoundaryKind.AFTER_POSTS:
            yield [">" + str(x)]
            return
        yield [">=" + str(x), "!=" + str(x)]
        v = least_version_above(v)
    elif not bound.inclusive:
        return
    yield [">=" + str(v)]
    if v.dev is None or v.pre or v.dev > 128:
        return
    # Reach a dev run without opting into previews: enter from an earlier
    # family or a post-release, then peel off the excluded leading points.
    run = ["!=" + str(v.__replace__(dev=n)) for n in range(v.dev)]
    if v.post == 0:
        anchor = str(v.__replace__(post=None,dev=None))
        yield [">=" + anchor, "!=" + anchor] + run
    elif v.post is not None:
        yield [">" + str(v.__replace__(post=v.post-1,dev=None))] + run
    elif not any(v.release):
        yield ([f"=={v.epoch}!0.*"] if v.epoch else []) + run
    else:
        release = trim_release(v.release)
        prev = (*release[:-1],release[-1]-1)
        prefix = str(v.__replace__(release=prev,dev=None))
        yield ([">=" + prefix] if any(prev) or v.epoch else []) + ["!=" + prefix + ".*"] + run


def _upper(bound):
    v = bound.version
    if v is None:
        yield []
    elif isinstance(v, BoundaryVersion):
        if v.kind == BoundaryKind.AFTER_LOCALS:
            yield ["<=" + str(v.version)]
        successor = least_version_above(v)
        if successor:
            yield ["<" + str(successor)]
    elif not bound.inclusive:
        yield ["<" + str(v)]
        if v.dev == 0:
            yield ["<" + str(v.__replace__(dev=None))]
        yield ["<=" + str(v), "!=" + str(v)]


def _outer(lo, hi):
    x, y = lo.version, hi.version
    if isinstance(x, Version):
        if hi.inclusive:
            yield ["==" + str(x)]
        if _family(x) and isinstance(y, Version) and _family(y):
            width = max(len(x.release), len(y.release))
            parts = x.release + (0,) * (width-len(x.release))
            yield ["==" + str(x.__replace__(dev=None, release=parts)) + ".*"]
    for left in _lower(lo):
        for right in _upper(hi):
            yield left + right
"""

_RELATIONS = """
    def _relation(self, other):
        if not isinstance(other, SpecifierSet):
            raise TypeError("requires SpecifierSet")
        if any(s.operator == "===" for group in (self, other) for s in group):
            raise ValueError("unsupported ===")
        return self.to_range(), other.to_range()

    def is_subset(self, other):
        a, b = self._relation(other)
        return (not a._arbitrary_active() or b._arbitrary_active()) and (a - b).is_empty

    def is_superset(self, other):
        a, b = self._relation(other)
        return (not b._arbitrary_active() or a._arbitrary_active()) and (b - a).is_empty

    def is_disjoint(self, other):
        a, b = self._relation(other)
        return (a & b).is_empty
"""


def _alternative(modules, stage, omit, shortcut):
    text = modules[_RANGES]
    if omit != 1:
        text = _region(text, shortcut and stage == 1)
    if stage >= 2 and omit != 2:
        recovery = _RECOVERY
        if shortcut and stage == 2:
            # A one-level prefix encoder misses nested families within one gap.
            recovery = h7_series._edit(
                recovery, "if any(seq[pos+1:]):", "if any(seq[pos+1:]) or any(end[pos+1:]):"
            )
        text += recovery
    if stage == 3:
        relations = _RELATIONS
        if shortcut:
            relations = h7_series._edit(relations, "(a - b).is_empty", "(a & b) == a")
        anchor = "        return VersionRange._from_specifier_set(self)\n"
        modules[_SPECS] = h7_series._edit(modules[_SPECS], anchor, anchor + relations)
    return modules | {_RANGES: text}


def _nodes(suite):
    """Select upstream behavior, without prescribing private fields or exact encodings."""
    for names, case in source_tasks._test_inventory(suite[_RANGE_TESTS], _RANGE_TESTS).items():
        private = any(
            isinstance(n, ast.Attribute)
            and n.attr.startswith("_")
            and not n.attr.startswith("__")
            and n.attr != "_same_versions"
            for n in ast.walk(case)
        )
        spelling = any(
            isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "str"
            for n in ast.walk(case)
        ) and any(
            isinstance(n, ast.Attribute) and n.attr == "to_specifier_set" for n in ast.walk(case)
        )
        if not private and not spelling:
            yield "::".join((_RANGE_TESTS, *names)), (ast.unparse(case) + "\n").encode()
    for names, case in source_tasks._test_inventory(suite[_SPEC_TESTS], _SPEC_TESTS).items():
        if names[0] == "TestSpecifierSetToRangeEquivalence" or (
            names[0] == "TestSpecifierSet"
            and names[-1].startswith(
                ("test_is_subset", "test_is_superset", "test_is_disjoint", "test_set_relations_")
            )
        ):
            yield "::".join((_SPEC_TESTS, *names)), (ast.unparse(case) + "\n").encode()


def _native(stages):
    """Keep the original harness. Later marker fixtures require unrelated production changes."""
    fixtures = {
        p: stages[0]["native_files"][p]
        for p in ("tests/__init__.py", "tests/test_version.py", "tests/conftest.py")
    }
    targets = []
    prior = {}
    for i, stage in enumerate(stages):
        files = stage["native_files"]
        suite = fixtures | {p: files[p] for p in _TESTS}
        if i:
            # The cap is a contract value, not a private name required of submissions.
            # Pin it in the test imports so collection works even on the parent.
            require(b"\n_MAX_EXCLUSION_RUN = 128\n" in stage["reference_files"][_RANGES])
            suite[_RANGE_TESTS] = h7_series._edit(
                suite[_RANGE_TESTS],
                b"from packaging.ranges import _MAX_EXCLUSION_RUN, VersionRange",
                b"from packaging.ranges import VersionRange\n_MAX_EXCLUSION_RUN = 128",
            )
        nodes = dict(_nodes(suite))
        require(prior.keys() < nodes.keys(), "native behavior lost or no new witness")
        for name, old in prior.items():
            if old != nodes[name]:
                h7_projection.advance(old, old, nodes[name])
        targets.append(sorted(nodes))
        stage["native_files"] = suite
        prior = nodes
    return targets


def prepare(rows, census, *, clarified=False):
    require(
        key("h7-scan", census) == h7_series.SCAN
        and key("h7-input", rows) == census["source_digest"],
        "wrong historical corpus",
    )
    selected = [rows[i - 1] for i in INDICES]
    chain = h7_series._project(ORIGIN, selected, _TESTS)
    for index, row, stage in zip(INDICES, selected, chain["stages"], strict=True):
        require(
            row["origin"] == ORIGIN
            and row["candidate_index"] == index
            and row["revision"] == chain["revision"]
            and row["source_id"] == chain["source_id"]
            and row["parent"] == stage["parent"]
            and row["fix"] == stage["commit"]
            and row["production_paths"] == stage["production_paths"]
            and set(row["test_paths"]).intersection(_TESTS) == set(stage["native_changes"]),
            "range history changed",
        )
    requests = _STEPS
    if clarified:
        # Keep all controls unchanged. The first pilot relaxed a boundary the grader checks.
        old = "Under configured False only release equivalence is required."
        require(_STEPS[1].count(old) == 1, "changed original policy")
        new = (
            "Under configured False, keep exact representable bounds for inclusive upper "
            "limits and the complements of exclusive limits. Keep unbounded sides unbounded "
            "and preserve synthetic .dev0 boundaries, including across post releases. "
            "The result must still agree under an explicit prereleases=True override for "
            "these bounds. Elsewhere under configured False, equivalent release membership "
            "is sufficient."
        )
        requests = (_STEPS[0], _STEPS[1].replace(old, new), _STEPS[2])
    nodes = _native(chain["stages"])
    support, _ = h7_series._environment(h7_series._VERSIONS, _TESTS, selected)
    item = dict(
        indices=INDICES,
        links=[
            dict(
                method="shared-state",
                symbol="VersionRange._pre_region",
                consumers=["VersionRange.filter", "VersionRange.to_specifier_set"],
            ),
            dict(
                method="data-flow",
                source="VersionRange.to_specifier_set",
                via="SpecifierSet.to_range",
                target="SpecifierSet.is_subset",
            ),
        ],
    )
    return h7_series.assemble(
        item,
        chain,
        _TESTS,
        support,
        lambda i: nodes[i - 1],
        ORIGIN,
        "Prerelease regions, inverse range encoding and constraint relations",
        INDICES,
        (requests, _COMMON, _CHECKS, _alternative),
    )


def check_witnesses(stage, controls):
    """Each omission must fail a native case from its own milestone."""
    witnesses = ("::TestUnionOverflowRegression::", "::TestToSpecifierSet::", "::test_is_subset[")
    for role, run in controls.items():
        if role == "shortcut":
            require(f"test_series_{stage}.py::test_joint" in run["failed"], "joint survived")
        elif role in ("starter", "previous") or role.startswith("omit_"):
            missing = int(role[-1]) if role.startswith("omit_") else stage
            targets = witnesses[:stage] if role == "starter" else [witnesses[missing - 1]]
            require(
                all(any(target in name for name in run["failed"]) for target in targets),
                "missing milestone-specific native failure",
            )


def verify(plan, proofs):
    """In addition to series verification, bind every native test and physical start."""
    summary = h7_series.verify(plan, proofs)
    starts = set()
    for batch in proofs:
        for i, controls in enumerate(batch, 1):
            expected = {n for n in plan["stages"][i - 1]["args"] if n.startswith("tests/")}
            collected = controls["reference"]["collected"]
            require(
                {n.partition("[")[0] for n in collected if n.startswith("tests/")} == expected,
                "incomplete native targets",
            )
            check_witnesses(i, controls)
            for run in controls.values():
                h7_extra.check_environment(run)
                start = run["started_ns"]
                require(type(start) is int and start > 0 and start not in starts, "reused start")
                starts.add(start)
    return summary
