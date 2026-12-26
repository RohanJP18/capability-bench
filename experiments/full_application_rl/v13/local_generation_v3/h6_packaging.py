"""Private H6 controls for prerelease scope in Packaging candidate 3330."""

from . import need
from .source_tasks import _tree_root

_RANGES = "src/packaging/ranges.py"
_TASK = "d9c4dab2804789a681cb2a3b4940b886c3c3001d8e47a73603c96e6e544fd0f9"
_ROOTS = {
    "starter": "67c285759503138d566c78922d7df160e509767a90e1dc9489e2ce6e46396799",
    "reference": "d37bbc1ffc900eca1c9cadc20baf033f3736f57c1fe403e185f9eec707532093",
}

# Observe the policy through public equality and filtering on all four trees.
_CHECKS = """from packaging.ranges import VersionRange
from packaging.specifiers import SpecifierSet


def test_empty_opt_in():
    # Clipping to no members leaves no policy to distinguish this from empty.
    capped = SpecifierSet(">=4.0b1,<3").to_range()
    assert capped == VersionRange.empty()


def test_union_keeps_lower_releases_stable():
    # The preview request already spans its entire range. No clipping needed.
    previews = SpecifierSet(">=5.0rc1").to_range()
    releases = SpecifierSet(">=4").to_range()
    candidates = ["4.3a1", "5.0rc1", "4.3"]
    assert list((releases | previews).filter(candidates)) == ["5.0rc1", "4.3"]


def test_widen_capped_preview_range():
    # The union restores membership above the cap, without restoring opt-in.
    previews = SpecifierSet(">=7.0rc1,<8").to_range()
    releases = SpecifierSet(">=6,<9").to_range()
    candidates = ["6.5b1", "7.0rc1", "8.1b1", "8.1", "7.2.dev3", "7.0rc1"]
    selected = list((previews | releases).filter(iter(candidates)))
    assert selected == ["7.0rc1", "8.1", "7.2.dev3", "7.0rc1"], f"selected {selected!r}"
"""


def design(task) -> dict:
    """Isolate clipping at construction and propagation through a widening union."""
    source = task["source"]
    paths = ["src/packaging/_ranges.py", _RANGES, "src/packaging/specifiers.py"]
    need(
        task["task_id"] == _TASK
        and source["origin"] == "pypa/packaging"
        and source["production_paths"] == paths,
        "unsupported Packaging history",
    )
    for tree, root in _ROOTS.items():
        files, modes = task[tree + "_files"], task[tree + "_modes"]
        need(
            files.keys() == modes.keys()
            and _tree_root(files, modes) == source[tree + "_root"] == root,
            f"unverified Packaging {tree} tree",
        )

    # Both partial repairs use the new interval representation and filter API.
    # The first keeps the starter's boolean OR at union. One opt-in grants
    # previews throughout the combined bounds, even below the requesting range.
    fixed = {path: task["reference_files"][path] for path in paths}
    ranges = fixed[_RANGES]
    bounds = b"new_bounds = tuple(_union_ranges(self._bounds, other._bounds))\n        "
    union = bounds + b"new_region = self._merged_region(other)"
    clip = b"intersect_ranges(_canonicalize(pre_region), bounds)"
    need(ranges.count(union) == ranges.count(clip) == 1, "ambiguous Packaging repair sites")
    clipped_only = ranges.replace(
        union,
        bounds + b"new_region = new_bounds if self._pre_region or other._pre_region else ()",
    )

    # The second merges regions faithfully but carries the original specifier's
    # opt-in past the cap. A later union can make that excess observable again.
    merged_only = ranges.replace(clip, b"_canonicalize(pre_region)")

    # Retaining just the outer endpoints works for a single interval but
    # silently opts in a stable-only hole when it is added back to the union.
    shortcut = ranges.replace(
        union,
        union + b"\n        if new_region:\n"
        b"            new_region = ((new_region[0][0], new_region[-1][1]),)",
    )
    return {
        "units": [paths, paths.copy()],
        "stages": [
            {
                "function": "packaging.ranges.VersionRange._build",
                "path": _RANGES,
                "effect": "prerelease opt-in clipped to the originating range",
                "test": "test_empty_opt_in",
            },
            {
                "function": "packaging.ranges.VersionRange.union",
                "path": _RANGES,
                "effect": "union admits previews only in contributing opt-in intervals",
                "test": "test_union_keeps_lower_releases_stable",
            },
        ],
        "checks": _CHECKS,
        "partials": [{**fixed, _RANGES: clipped_only}, {**fixed, _RANGES: merged_only}],
        "shortcut": {**fixed, _RANGES: shortcut},
        "effect_witness": "test_widen_capped_preview_range",
    }
