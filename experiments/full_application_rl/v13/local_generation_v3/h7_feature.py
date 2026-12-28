"""H7 development features. Only V12 executes historical or submitted Python."""

import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path, PurePosixPath

from ...v12 import sandbox
from ..history import _edits, _objects
from ..local_generation import sources
from . import Hold, decode, digest, encode, key, need, require, valid_id
from .h5_validation import _WORKER
from .source_tasks import _tree_modes, _tree_root

DATABASE = Path("results/full-application-rl/v13/local-generation-v3/h-v7/feature/proof.sqlite")
_TIMEOUT = 120
_MAX_BRIDGE = 32
_ORIGIN = "hukkin/tomli"
_OBJECTIVE = "TOML 1.1"
_COMMITS = (
    "0921abf5cea9f937565e37793d5061a128c22ac5",
    "2a2aa62f1bc71b89b74d41dd2ab67b5dd24bc129",
    "12314bde5b89a8bdc32de7403a2a4cf786187bbc",
    "9eb2125ef49071e673d42e383b5221a268665193",
)
_NATIVE = ("tests/test_data.py", "tests/test_error.py", "tests/test_misc.py")
_WITNESS = "tests/test_data.py::TestData::test_valid"


def _production(path, roots):
    name = PurePosixPath(path)
    return (
        sources.production(path, roots)
        and not set(name.parts) & {"test", "testing", "__pycache__"}
        and not name.name.startswith(("test_", "conftest."))
        and not name.name.endswith("_test.py")
    )


def _snapshot(repo, rev, spec, native):
    """Validate the whole tree before projecting production and private fixture directories."""
    _, files = sources.read_tree(repo, rev)
    modes = _tree_modes(repo, rev)
    require(files.keys() == modes.keys() and spec["license"] in files, "unlicensed snapshot")
    production = {p: b for p, b in files.items() if _production(p, spec["roots"])}
    dirs = tuple(str(PurePosixPath(p).parent) + "/" for p in native)
    private = {p: b for p, b in files.items() if p.startswith(dirs)}
    require(production and production.keys().isdisjoint(private), "ambiguous source boundary")
    require(sum(map(len, [*production.values(), *private.values()])) <= 32 << 20, "large input")
    return dict(
        files=production,
        modes={p: modes[p] for p in production},
        native_files=private,
        root=_tree_root(files, modes),
        license=digest(files[spec["license"]]),
    )


def _bridge(source, repo, previous, parent):
    """Permit only single-parent gaps without production changes, even transient ones."""
    gap = []
    while previous != parent:
        parents = source.ancestry[parent]
        require(len(gap) < _MAX_BRIDGE and len(parents) == 1, "disconnected or excessive gap")
        gap.append(parent)
        parent = parents[0]
    roots = source.record["plan"]["roots"]
    for edits in _edits(repo, gap).values():
        require(
            not any(_production(sources.safe(e["path"]), roots) for e in edits),
            "unselected production change",
        )
    return gap[::-1]


def materialize(origin, commits, *, native, objective=None):
    """Restore a nominated chain. This alone gives no behavioral or admission credit.

    A compatible chain uses 2-5 single-parent changes on a registered ancestry,
    fixed source modules and native tests with fixtures in their own directories.
    If supplied, objective is the literal common upstream subject prefix.
    """
    require(
        isinstance(commits, (list, tuple))
        and 2 <= len(commits) <= 5
        and all(type(c) is str and sources.OID.fullmatch(c) for c in commits)
        and len(set(commits)) == len(commits),
        "invalid feature commits",
    )
    require(
        isinstance(native, (list, tuple))
        and native
        and all(
            type(p) is str
            and p.endswith(".py")
            and set(PurePosixPath(p).parts[:-1]) & {"test", "tests", "testing"}
            for p in native
        )
        and len(set(native)) == len(native),
        "invalid native suite",
    )
    spec = next((s for s in sources.H_SOURCE_POOL if s["origin"] == origin), None)
    require(spec is not None, "unregistered origin")
    source = sources._read(spec)
    repo = sources.repo(origin)
    require(all(len(source.ancestry.get(c, [])) == 1 for c in commits), "outside linear history")
    if objective is not None:
        prefix = (objective + ": ").encode()
        require(
            all(
                raw.partition(b"\n\n")[2].startswith(prefix)
                for raw in _objects(repo, list(commits), "commit").values()
            ),
            "unrelated objective",
        )
    starter = source.ancestry[commits[0]][0]
    before = _snapshot(repo, starter, spec, native)
    chain = dict(
        origin=origin,
        revision=spec["revision"],
        source_id=source.id,
        starter_commit=starter,
        starter_root=before["root"],
        starter_files=before["files"],
        starter_modes=before["modes"],
        stages=[],
    )
    previous = starter
    seen = {_tree_root(before["files"], before["modes"])}
    for commit in commits:
        parent = source.ancestry[commit][0]
        gap = _bridge(source, repo, previous, parent)
        if gap:
            bridge_end = _snapshot(repo, parent, spec, native)
            require(
                before["files"] == bridge_end["files"] and before["modes"] == bridge_end["modes"],
                "production discontinuity",
            )
            before = bridge_end
        after = _snapshot(repo, commit, spec, native)
        require(before["modes"] == after["modes"], "source boundary or mode changed")
        root = _tree_root(after["files"], after["modes"])
        require(root not in seen, "repeated production state")
        seen.add(root)
        require(set(native) <= after["native_files"].keys(), "missing native suite")
        paths = sorted(p for p, b in after["files"].items() if b != before["files"][p])
        changes = sorted(
            p for p, b in after["native_files"].items() if b != before["native_files"].get(p)
        )
        require(paths and changes, "no production or native change")
        chain["stages"].append(
            dict(
                commit=commit,
                parent=parent,
                bridge=gap,
                parent_root=before["root"],
                reference_root=after["root"],
                license=after["license"],
                production_paths=paths,
                native_changes=changes,
                reference_files=after["files"],
                native_files=after["native_files"],
            )
        )
        before, previous = after, commit
    return chain


# An earlier snapshot may still require rejection of later syntax. Preserve
# that snapshot's tests intact, and retain all positive milestones separately.
_INTRO = (
    "Extend Tomli's load and loads on Python 3.12. Implement only the syntax below. "
    "Keep all other behavior, including existing errors and source positions. "
    "Edit any supplied Python source, keeping the same set of modules. "
    "Use only the supplied source and standard library."
)
_REQUIREMENTS = (
    r"Decode \e as the escape character U+001B in basic strings, including multiline "
    r"strings and double-quoted keys. Literal strings stay literal. A doubled backslash "
    r"still produces a single backslash without starting a second escape.",
    "Allow newlines and comments inside inline tables after the opening brace, after "
    "values and after commas. Allow one trailing comma. Apply this recursively, "
    "including empty tables with comments. Keep commas mandatory between entries, "
    "and preserve dotted-key, duplicate-key and closed-table rules.",
    r"Decode \xHH in basic strings and double-quoted keys. Consume exactly two ASCII "
    r"hexadecimal digits in either case, producing one Unicode character U+0000 to "
    r"U+00FF per escape. Leave following characters alone. Malformed escapes must "
    r"raise TOMLDecodeError. Keep literal strings and existing escapes unchanged.",
    "Let local times, local date-times and offset date-times omit seconds. HH:MM means "
    "HH:MM:00. Keep existing separators, offsets and Python result types. Fractional "
    "digits still require explicit seconds. Reject invalid or incomplete times.",
)
_CHECKS = (
    r'''import pytest
import tomli

def test_feature():
    assert tomli.loads(r'"\e" = "a\eb"') == {"\x1b": "a\x1bb"}

def test_combined():
    doc = 'lines = """\\e\nx\\e"""\nplain = \'\\e\''
    assert tomli.loads(doc) == {"lines": "\x1b\nx\x1b", "plain": "\\e"}

def test_legacy():
    assert tomli.loads(r'v = "\\e"')["v"] == r"\e"
    with pytest.raises(tomli.TOMLDecodeError):
        tomli.loads(r'v = "\E"')
''',
    r"""import pytest
import tomli

def test_feature():
    doc = "x = { # a\n a.b = 3 # b\n , a.c = { # empty\n }, # c\n}"
    assert tomli.loads(doc) == {"x": {"a": {"b": 3, "c": {}}}}

def test_combined():
    doc = 'rows = [{\r\n "a\\e" = {x = "#,}\\e",}, # }}\r\n}]'
    assert tomli.loads(doc) == {"rows": [{"a\x1b": {"x": "#,}\x1b"}}]}

def test_legacy():
    for body in (",", "a=1,,", "a=1\nb=2", "a=1,\na=1", "a={},\na.b=1", "a\n=1"):
        with pytest.raises(tomli.TOMLDecodeError):
            tomli.loads("obj = {" + body + "}")
""",
    r'''import pytest
import tomli

def test_feature():
    for n in range(256):
        assert tomli.loads(f'v = "\\x{n:02X}a"')["v"] == chr(n) + "a"

def test_combined():
    doc = 'a = { # marker\n "\\x2e" = """\\x00\\xff\\e\\x41B""",\n}'
    assert tomli.loads(doc) == {"a": {".": "\x00\xff\x1bAB"}}

def test_legacy():
    assert tomli.loads("a = '\\x01'") == {"a": r"\x01"}
    for suffix in ("", "a", "zz", "+F", "\u0661F", " f"):
        with pytest.raises(tomli.TOMLDecodeError):
            tomli.loads('a = "\\x' + suffix + '"')
''',
    r"""import datetime as dt
import io
import pytest
import tomli

def test_feature():
    doc = "a = [23:59, 2024-02-29t03:07z, 1999-12-31 12:01, 01:02:03.1234567]"
    assert tomli.loads(doc)["a"] == [
        dt.time(23, 59), dt.datetime(2024, 2, 29, 3, 7, tzinfo=dt.timezone.utc),
        dt.datetime(1999, 12, 31, 12, 1), dt.time(1, 2, 3, 123456),
    ]

def test_combined():
    doc = b'rows = [{ # log\n "\\x6b\\e" = [00:00, 2028-02-29T03:04+05:45],\n}]'
    row = tomli.load(io.BytesIO(doc))["rows"][0]
    clock, stamp = row["k\x1b"]
    assert clock == dt.time(0) and stamp.isoformat() == "2028-02-29T03:04:00+05:45"

def test_legacy():
    for v in ("24:00", "1:02", "03:60", "12:34.", "12:34.5", "20:21:", "12:01Z",
              "2020-02-29T03:45.12-07:00", "2000-01-01t12:34+10"):
        with pytest.raises(tomli.TOMLDecodeError):
            tomli.loads("x = " + v)
    assert tomli.loads("d=1999-12-31")["d"] == dt.date(1999, 12, 31)
""",
)
_PARSER = "src/tomli/_parser.py"
_RE = "src/tomli/_re.py"


def _replace(data, before, after):
    need(data.count(before) == 1, "ambiguous control site")
    return data.replace(before, after)


def _variant(starter, stage, *, omit=None, shortcut=False):
    """Independent cumulative implementation from the parent, with single omissions."""
    parser, regex = starter[_PARSER], starter[_RE]
    if omit != 1:
        # A shortcut recognizes ESC only in single-line strings.
        branch = rb'    if escape_id == "\\e"'
        if shortcut and stage == 1:
            branch += b" and not multiline"
        anchor = b"    escape_id = src[pos : pos + 2]\n"
        parser = _replace(parser, anchor, anchor + branch + b":\n        return pos + 2, chr(27)\n")
    if stage >= 2 and omit != 2:
        # Check for a terminator at the head of each iteration. The shortcut
        # assumes a comma, when present, always appears on the value's line.
        start = parser.index(b"def parse_inline_table(")
        end = parser.index(b"def parse_basic_str_escape(", start)
        function = parser[start:end]
        ws = b"pos = skip_chars(src, pos, TOML_WS)"
        skip = b"pos = skip_comments_and_array_ws(src, pos)"
        function = _replace(
            function,
            b"    " + ws + b'\n    if src.startswith("}", pos):\n'
            b"        return pos + 1, nested_dict.dict\n    while True:\n",
            b"    while True:\n        " + skip + b'\n        if src.startswith("}", pos):\n'
            b"            return pos + 1, nested_dict.dict\n",
        )
        function = _replace(function, b"        pos += 1\n        " + ws, b"        pos += 1")
        if shortcut and stage == 2:
            skip = (
                b"prev = pos\n        " + skip + b"\n"
                b'        if src.startswith(",", pos) and "\\n" in src[prev:pos]:\n'
                b'            raise TOMLDecodeError("Expected comma", src, pos)'
            )
        parser = parser[:start] + _replace(function, ws, skip) + parser[end:]
    if stage >= 3 and omit != 3:
        # Match exactly two digits at the cursor. A broad decimal digit
        # character class silently accepts non-ASCII digits.
        digits = rb"\d" if shortcut and stage == 3 else b"0-9"
        regex += b'\nRE_HEX_PAIR = re.compile(r"[' + digits + b'A-Fa-f]{2}")\n'
        anchor = rb'    if escape_id == "\\u":'
        parser = _replace(
            parser,
            anchor,
            rb"""    if escape_id == "\\x":
        from ._re import RE_HEX_PAIR
        pair = RE_HEX_PAIR.match(src, pos)
        if pair is None:
            raise TOMLDecodeError("Invalid hex value", src, pos)
        return pair.end(), chr(int(pair.group(), 16))
"""
            + anchor,
        )
    if stage >= 4:
        # Keep the original capture order for both time and date-time.
        seconds = b":([0-5][0-9])"
        fraction = rb"(?:\.([0-9]{1,6})[0-9]*)?"
        pattern = b"(?:" + seconds + fraction + b")?"
        if shortcut:
            pattern = b"(?:" + seconds + b")?" + fraction
        regex = _replace(regex, seconds + fraction, pattern)
        need(regex.count(b"int(sec_str)") == 2)
        regex = regex.replace(b"int(sec_str)", b'int(sec_str or "0")')
    return starter | {_PARSER: parser, _RE: regex}


def _image():
    try:
        image = sandbox.image_id()
    except OSError as exc:
        raise Hold("V12 image unavailable") from exc
    need(image.startswith("sha256:") and valid_id(image[7:]), "invalid V12 image")
    return image


def prepare():
    """Build the reviewed Tomli edition, without executing or admitting anything."""
    chain = materialize(_ORIGIN, _COMMITS, native=_NATIVE, objective=_OBJECTIVE)
    starter, modes = chain["starter_files"], chain["starter_modes"]
    image = _image()
    public = dict(origin=_ORIGIN, starter_files=starter, starter_modes=modes, stages=[])
    manifest = {
        k: chain[k] for k in ("origin", "revision", "source_id", "starter_commit", "starter_root")
    }
    manifest.update(
        objective=_OBJECTIVE,
        starter_projection=_tree_root(starter, modes),
        image=image,
        worker=digest(_WORKER.encode()),
        timeout=_TIMEOUT,
        native=list(_NATIVE),
        witness=_WITNESS,
        stages=[],
    )
    stages = []
    request = _INTRO
    checks = {}
    previous = starter
    for i, (row, rule, cases) in enumerate(
        zip(chain["stages"], _REQUIREMENTS, _CHECKS, strict=True), 1
    ):
        request += f"\n\n{i}. {rule}"
        public["stages"].append(dict(stage=i, request=request))
        reference = row.pop("reference_files")
        native = row.pop("native_files")
        checks[f"test_h7_{i}.py"] = cases.encode()
        require(not checks.keys() & (starter.keys() | native.keys()))
        suite = native | checks
        args = [*_NATIVE, *checks]
        tests_root = key(
            "h7-feature-suite",
            [image, manifest["worker"], args, {p: digest(b) for p, b in suite.items()}],
        )
        controls = dict(
            reference=reference,
            starter=starter,
            alternative=_variant(starter, i),
            shortcut=_variant(starter, i, shortcut=True),
        )
        if i > 1:
            controls["previous"] = previous
        if i == len(_COMMITS):
            for omitted in range(1, i):
                controls[f"omit_{omitted}"] = _variant(starter, i, omit=omitted)
        roots = {role: _tree_root(files, modes) for role, files in controls.items()}
        need(len(set(roots.values())) == len(roots), "duplicate control")
        manifest["stages"].append(
            dict(row, stage=i, request=request, tests_root=tests_root, controls=roots)
        )
        stages.append(dict(controls=controls, suite=suite, args=args))
        previous = reference
    public["task_id"] = key("h7-feature", manifest)
    return dict(public=public, manifest=manifest, stages=stages)


def _validate_submission(public, stage, files):
    require(type(stage) is int and 1 <= stage <= len(public["stages"]), "invalid stage")
    require(
        type(files) is dict
        and files.keys() == public["starter_files"].keys()
        and all(type(p) is str and type(b) is bytes and len(b) <= 2 << 20 for p, b in files.items())
        and sum(map(len, files.values())) <= 8 << 20,
        "invalid submitted Python tree",
    )


def _coverage(result):
    collected, passed, failed, calls = (
        result.get(field) for field in ("collected", "passed", "failed", "call_failures")
    )
    need(
        all(
            type(a) is list and all(type(n) is str for n in a)
            for a in (collected, passed, failed, calls)
        )
        and collected
        and len(set(collected)) == len(collected)
        and sorted(passed + failed) == collected
        and failed == calls
        and type(result.get("exit_code")) is int
        and result["exit_code"] == int(bool(failed)),
        "incomplete collection, skipped test or non-call failure",
    )


def execute(plan, stage, files):
    """Use a fresh, networkless V12 guest and a private suite for this exact stage."""
    public = plan["public"]
    _validate_submission(public, stage, files)
    inputs = plan["stages"][stage - 1]
    manifest = plan["manifest"]
    need(_image() == manifest["image"], "V12 image changed")
    started = time.monotonic_ns()
    try:
        raw = sandbox.run(files | inputs["suite"], _WORKER, inputs["args"], timeout=_TIMEOUT)
        result = json.loads(raw.rsplit("H5OUTPUT", 1)[1])
    except (sandbox.InfrastructureError, IndexError, ValueError, OSError) as exc:
        raise Hold("V12 grade unavailable") from exc
    elapsed = time.monotonic_ns() - started
    need(type(result) is dict, "missing test report")
    _coverage(result)
    result.update(
        task_id=public["task_id"],
        stage=stage,
        tree_root=_tree_root(files, public["starter_modes"]),
        tests_root=manifest["stages"][stage - 1]["tests_root"],
        state="failed" if result["failed"] else "passed",
        started_ns=started,
        elapsed_ns=elapsed,
    )
    result["run_id"] = key("h7-feature-run", result)
    return result


def _node(stage, name):
    return f"test_h7_{stage}.py::test_{name}"


def _witnesses(role, stage, run):
    failed = set(run["failed"])
    if role in ("reference", "alternative"):
        need(not failed, "positive control rejected")
        return
    need(
        run["passed"]
        and failed
        and failed.intersection(_node(stage, n) for n in ("feature", "combined", "legacy")),
        "no independent witness",
    )
    if role == "shortcut":
        need(
            all(n.startswith(f"test_h7_{stage}.py::") for n in failed),
            "shortcut did not preserve native and earlier behavior",
        )
        return
    need(_WITNESS in failed and _node(stage, "combined") in failed, "missing joint witness")
    need(
        all(n == _WITNESS or n.startswith("test_h7_") for n in failed),
        "unrelated native regression",
    )
    missing = (
        set(range(1, stage + 1))
        if role == "starter"
        else {int(role.removeprefix("omit_")) if role.startswith("omit_") else stage}
    )
    for i in range(1, stage + 1):
        need((_node(i, "feature") in failed) == (i in missing), "incorrect isolated omission")
        need(_node(i, "legacy") in run["passed"], "legacy behavior lost")
        if i < min(missing):
            need(_node(i, "combined") in run["passed"], "previous milestone lost")


def verify(plan, proof):
    """Rebind observations to reconstructed controls and require real call failures."""
    task_id = plan["public"]["task_id"]
    expected = plan["manifest"]["stages"]
    require(task_id == key("h7-feature", plan["manifest"]), "changed feature")
    require(type(proof) is list and len(proof) == len(expected), "missing stage")
    summary = []
    seen = set()
    for i, (stage, runs) in enumerate(zip(expected, proof, strict=True), 1):
        require(type(runs) is dict and runs.keys() == stage["controls"].keys(), "control roster")
        inventory = runs["reference"]["collected"]
        require(
            all(any(n.startswith(path + "::") for n in inventory) for path in _NATIVE)
            and _WITNESS in inventory
            and all(
                _node(j, name) in inventory
                for j in range(1, i + 1)
                for name in ("feature", "combined", "legacy")
            ),
            "missing required checks",
        )
        for role, run in runs.items():
            _coverage(run)
            require(
                run["task_id"] == task_id
                and run["stage"] == i
                and run["tree_root"] == stage["controls"][role]
                and run["tests_root"] == stage["tests_root"]
                and run["collected"] == inventory
                and run["state"] == ("failed" if run["failed"] else "passed")
                and type(run["elapsed_ns"]) is int
                and run["elapsed_ns"] > 0
                and run["run_id"] not in seen
                and run["run_id"]
                == key("h7-feature-run", {k: v for k, v in run.items() if k != "run_id"}),
                "changed or reused grade",
            )
            seen.add(run["run_id"])
            _witnesses(role, i, run)
        summary.append(
            dict(
                stage=i,
                collected=len(inventory),
                native=sum(n.startswith("tests/") for n in inventory),
                failures={role: len(r["failed"]) for role, r in runs.items()},
            )
        )
    return dict(task_id=task_id, stages=summary)


def verify_pair(plan, proofs):
    require(type(proofs) is list and len(proofs) == 2, "need two verification passes")
    first, second = proofs
    summary = verify(plan, first)
    need(summary == verify(plan, second), "unstable outcomes")
    ids = set()
    for left, right in zip(first, second, strict=True):
        for role, run in left.items():
            other = right[role]
            for field in ("collected", "passed", "failed"):
                need(run[field] == other[field], "unstable witness")
            ids.update([run["run_id"], other["run_id"]])
    require(len(ids) == 2 * sum(map(len, first)), "replayed physical execution")
    return dict(summary, executions=len(ids), verification_passes=2)


def read_admission(db, task_id):
    """Cross-check the local admission against every original run row."""
    row = db.execute(
        "SELECT a.attempt, a.body, a.checksum, t.manifest FROM admissions a "
        "JOIN attempts t ON a.attempt=t.attempt AND a.task_id=t.task_id WHERE a.task_id=?",
        (task_id,),
    ).fetchone()
    need(row is not None, "no admission for this feature edition")
    attempt, body, checksum, manifest = row
    require(digest(body) == checksum, "damaged admission")
    require(key("h7-feature", decode(manifest)) == task_id, "changed historical manifest")
    proofs = decode(body)
    records = {
        (batch, stage, role): (run["run_id"], encode(run))
        for batch, proof in enumerate(proofs, 1)
        for stage, runs in enumerate(proof, 1)
        for role, run in runs.items()
    }
    for batch, stage, role, identity, data in db.execute(
        "SELECT batch, stage, role, run_id, body FROM runs WHERE attempt=?", (attempt,)
    ):
        require(
            records.pop((batch, stage, role), None) == (identity, data),
            "changed execution record",
        )
    require(not records, "missing execution records")
    return proofs


def load_proof(task_id):
    need(DATABASE.is_file(), "missing H7 feature proof")
    try:
        with closing(sqlite3.connect(DATABASE.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            return read_admission(db, task_id)
    except sqlite3.Error as exc:
        raise Hold("feature ledger unavailable") from exc


def tasks():
    """Return verified public tasks. Reveal requests only through the active stage."""
    plan = prepare()
    public = plan["public"]
    verify_pair(plan, load_proof(public["task_id"]))
    return [public]


def grade(task, stage, files):
    """Grade a complete Python tree. Test details remain private to the evaluator."""
    plan = prepare()
    require(task == plan["public"], "changed public task")
    _validate_submission(task, stage, files)
    proofs = load_proof(task["task_id"])
    verify_pair(plan, proofs)
    result = execute(plan, stage, files)
    need(
        result["collected"] == proofs[0][stage - 1]["reference"]["collected"],
        "submitted test inventory changed",
    )
    return result
