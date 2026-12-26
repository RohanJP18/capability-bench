"""Build repository repair tasks from approved source history, without task templates."""

import ast
import hashlib
import json
import time
import warnings
from collections import Counter
from pathlib import Path

from . import Hold, key, need, require, valid_id

MAX_E2E_CANDIDATES_PER_SOURCE = 48
SOURCE_TEST_TIMEOUT_SECONDS = 60


class SourceCohortHold(Hold):
    """Carry bounded admission outcomes when a required source seat cannot fill."""

    def __init__(self, reason, attempts):
        super().__init__(reason)
        self.attempts = attempts


def _candidate_outcome_summary(attempts, origin):
    rows = [row for row in attempts if row["origin"] == origin]
    counts = {}
    for row in rows:
        decision = row.get("decision", "unknown")
        counts[decision] = counts.get(decision, 0) + 1
    details = []
    for row in rows[-4:]:
        reference = row.get("reference", {})
        starter = row.get("starter", {})
        detail = (
            f"{row['fix_commit'][:12]} ref={reference.get('state', 'not_run')} "
            f"failed={len(reference.get('failed', []))} "
            f"starter={starter.get('state', 'not_run')}"
        )
        output = reference.get("output", "").strip().splitlines()
        if output:
            detail += f" detail={output[-1][:160]}"
        details.append(detail)
    return f"attempts={counts}; recent={'; '.join(details)}"


def _tree_modes(git_dir, revision):
    from ..history import _git
    from ..local_generation.sources import safe

    raw = _git(git_dir, "ls-tree", "-rlz", revision)
    rows = {}
    for item in raw.removesuffix(b"\0").split(b"\0"):
        header, encoded_path = item.split(b"\t", 1)
        mode, kind, _oid, _size = header.decode("ascii").split()
        path = safe(encoded_path.decode("utf-8"))
        require(mode in {"100644", "100755"} and kind == "blob", "unsupported project tree item")
        rows[path] = mode
    return rows


def _tree_root(files, modes):
    return key(
        "source-task-tree",
        [[path, modes[path], hashlib.sha256(files[path]).hexdigest()] for path in sorted(files)],
    )


def _commit_message(git_dir, fix):
    from ..history import _objects

    raw = _objects(git_dir, [fix], "commit")[fix]
    _headers, separator, message = raw.partition(b"\n\n")
    need(bool(separator), "source repair commit message unavailable")
    try:
        result = message.decode("utf-8").strip()
    except UnicodeDecodeError as exc:
        raise Hold("source repair commit message is not UTF-8") from exc
    need(bool(result) and len(result.encode("utf-8")) <= 65536, "invalid source repair request")
    return result


def _edit_bytes(before, after):
    """Count removed and added line bytes, cancelling identical lines including moves."""
    old = Counter(before.splitlines(keepends=True))
    new = Counter(after.splitlines(keepends=True))
    return sum(len(line) * abs(old[line] - new[line]) for line in old.keys() | new.keys())


def _test_inventory(raw, path):
    """Match Python test definitions by class and name, independent of line numbers."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        try:
            tree = ast.parse(raw, filename=path)
        except (SyntaxError, ValueError, RecursionError) as exc:
            raise Hold("upstream changed test file cannot be parsed") from exc
    cases = {}
    scopes = [((), tree)]
    while scopes:
        prefix, scope = scopes.pop()
        for node in scope.body:
            if isinstance(node, ast.ClassDef):
                scopes.append(((*prefix, node.name), node))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith(
                "test_"
            ):
                cases[(*prefix, node.name)] = node
    return cases


def _test_changes(before, after, path):
    old = _test_inventory(before, path)
    new = _test_inventory(after, path)
    try:
        changed = [
            node
            for name, node in new.items()
            if name not in old or ast.dump(old[name]) != ast.dump(node)
        ]
    except RecursionError as exc:
        raise Hold("upstream changed test file cannot be parsed") from exc
    assertions = sum(isinstance(n, ast.Assert) for case in changed for n in ast.walk(case))
    return len(new), len(changed), assertions


def build_history_task(source, lead, restored):
    """Recreate one upstream fix as a real repository task.

    The starter is the actual fix commit tree with only its production blobs
    restored to the exact parent. Tests remain the real upstream tests from the
    fix commit. Reapplying the original production blobs must reproduce the
    complete fix tree.
    """
    from ..history import _objects
    from ..local_generation import sources as source_io

    require(type(source) is source_io.Source, "unrecognized pinned project source")
    require(type(lead) is dict and lead.get("origin") == source.record["plan"]["origin"])
    require(type(restored) is dict and restored.get("fix") == lead.get("fix"))
    need(restored.get("disposition") == "static_only", "historical repair did not restore")
    fix, parent = lead["fix"], lead["parent"]
    need(source.ancestry.get(fix) == [parent], "repair is not a direct source ancestor")
    project = source_io.repo(lead["origin"])
    fix_manifest, reference_files = source_io.read_tree(project, fix)
    parent_manifest, parent_files = source_io.read_tree(project, parent)
    fix_modes, parent_modes = _tree_modes(project, fix), _tree_modes(project, parent)
    fix_oids = {path: oid for path, oid, _sha, _size in fix_manifest}
    parent_oids = {path: oid for path, oid, _sha, _size in parent_manifest}
    legacy_starter = {path: [fix_modes[path], fix_oids[path]] for path in fix_oids}
    starter_files = dict(reference_files)
    starter_modes = dict(fix_modes)
    production_paths = []
    changed_tests = []
    blob_ids = sorted(
        {
            edit[field]
            for edit in (*lead["production"], *lead["tests"])
            for field in ("before", "after")
            if edit[field].strip("0")
        }
    )
    blobs = _objects(project, blob_ids, "blob")
    for edit in lead["production"]:
        path = edit["path"]
        need(
            path in fix_oids
            and path in parent_oids
            and fix_oids[path] == edit["after"]
            and parent_oids[path] == edit["before"]
            and fix_modes[path] == edit["new_mode"]
            and parent_modes[path] == edit["old_mode"],
            "source production edit differs from Git parent and fix",
        )
        starter_files[path] = blobs[edit["before"]]
        starter_modes[path] = edit["old_mode"]
        legacy_starter[path] = [edit["old_mode"], edit["before"]]
        production_paths.append(path)
    for edit in lead["tests"]:
        path = edit["path"]
        need(
            path in fix_oids and fix_oids[path] == edit["after"],
            "source test edit differs from fix commit",
        )
        changed_tests.append(path)
    reapplied = dict(starter_files)
    reapplied_modes = dict(starter_modes)
    for edit in lead["production"]:
        reapplied[edit["path"]] = blobs[edit["after"]]
        reapplied_modes[edit["path"]] = edit["new_mode"]
    need(
        reapplied == reference_files and reapplied_modes == fix_modes,
        "historical repair does not reconstruct the full fix tree",
    )
    need(
        source_io.key("git-files", legacy_starter) == restored["starter"],
        "source task starter differs from inherited history restoration",
    )
    need(
        all(starter_files[path] == reference_files[path] for path in changed_tests),
        "upstream test edits changed while constructing starter",
    )
    # Changed upstream tests are the task-specific acceptance tests. The frozen
    # registered suite is added so the full task contract is checked as well.
    test_paths = sorted(set(changed_tests))
    need(
        all(path in starter_files and path.endswith(".py") for path in test_paths),
        "changed upstream test path is absent or not Python",
    )
    registered_test_paths = sorted(
        path
        for path in source.record["plan"]["suite"]
        if path in starter_files and path.endswith(".py")
    )
    omitted_registered_test_paths = sorted(
        set(source.record["plan"]["suite"]) - set(registered_test_paths)
    )
    acceptance_test_paths = sorted(set(test_paths) | set(registered_test_paths))
    case_total = changed_cases = changed_assertions = 0
    for path in test_paths:
        total, cases, assertions = _test_changes(
            parent_files.get(path, b""), reference_files[path], path
        )
        case_total += total
        changed_cases += cases
        changed_assertions += assertions
    # Fixture-only changes can still expose a real regression in existing tests.
    need(case_total >= 1, "changed upstream tests contain no recognized test cases")
    source_roots = source.record["plan"]["roots"]
    package_roots = [
        root for root in source_roots if any(path.startswith(root + "/") for path in starter_files)
    ]
    need(package_roots, "source package root unavailable")
    commands = ["python -m pytest " + " ".join(acceptance_test_paths)]
    compatibility_shims = (
        ["mock-module-to-stdlib-unittest.mock"] if lead["origin"] == "tartley/colorama" else []
    )
    test_support_files = (
        {"mock.py": b"from unittest.mock import *\n"} if compatibility_shims else {}
    )
    commit_message = _commit_message(project, fix)
    task_id = key(
        "source-history-task",
        [
            source.id,
            source.record["oid"],
            fix,
            parent,
            lead["production"],
            lead["tests"],
            test_paths,
            acceptance_test_paths,
            _tree_root(starter_files, starter_modes),
            commit_message,
            compatibility_shims,
        ],
    )
    need(valid_id(task_id), "invalid source task identity")
    production_bytes = sum(
        _edit_bytes(parent_files[path], reference_files[path]) for path in production_paths
    )
    test_bytes = sum(
        _edit_bytes(parent_files.get(path, b""), reference_files[path]) for path in test_paths
    )
    advanced = _meets_advanced_complexity(
        len(production_paths), len(test_paths), changed_cases, production_bytes
    )
    tier = "advanced" if advanced else "core"
    prompt = (
        f"Project: {lead['origin']}\n"
        f"Upstream repair request:\n{commit_message}\n\n"
        f"The upstream tests for this repair are: {', '.join(changed_tests)}. "
        "Repair the project code so these tests and the registered suite files present in this "
        "snapshot pass. "
        f"Do not edit tests, project metadata, or unrelated files."
    )
    source_manifest = {
        "source_id": source.id,
        "origin": lead["origin"],
        "pinned_revision": source.record["oid"],
        "pinned_tree": source.record["tree"],
        "license_path": source.record["plan"]["license"],
        "license_sha256": source.record["licenses"][source.record["plan"]["license"]],
        "roots": source_roots,
        "registered_suite": source.record["plan"]["suite"],
        "parent_commit": parent,
        "fix_commit": fix,
        "issue_numbers": lead["issues"],
        "production_paths": sorted(production_paths),
        "changed_test_paths": sorted(set(changed_tests)),
        "test_paths": test_paths,
        "registered_test_paths": registered_test_paths,
        "omitted_registered_test_paths": omitted_registered_test_paths,
        "acceptance_test_paths": acceptance_test_paths,
        "starter_root": _tree_root(starter_files, starter_modes),
        "reference_root": _tree_root(reference_files, fix_modes),
        "production_edit_bytes": production_bytes,
        "test_edit_bytes": test_bytes,
        "production_file_count": len(production_paths),
        "changed_test_file_count": len(set(changed_tests)),
        "changed_test_case_count": changed_cases,
        "changed_test_assertion_count": changed_assertions,
        "complexity_rule": "changed_lines_and_test_definitions_v4",
        "complexity_tier": tier,
        "limits": {
            "actions": 32,
            "tokens": 8192,
            "seconds": 1200 if advanced else 600,
            "context": 16384,
            "per_turn": 2048,
            "command_seconds": 60,
        },
        "commands": commands,
        "compatibility_shims": compatibility_shims,
    }
    return {
        "task_id": task_id,
        "source_family_id": key("source-family", [source.id, lead["origin"]]),
        "source": source_manifest,
        "prompt": prompt,
        "starter_files": starter_files,
        "starter_modes": starter_modes,
        "reference_files": reference_files,
        "reference_modes": fix_modes,
        "upstream_commit_message": commit_message,
        "test_support_files": test_support_files,
    }


def _lead_metrics(lead, row):
    """Return exact edit-shape dimensions used to stratify source candidates."""
    if not row or row["fix"] != lead["fix"] or row.get("disposition") != "static_only":
        return None
    return {
        "production_paths": len(lead["production"]),
        "test_paths": len({edit["path"] for edit in lead["tests"]}),
        "joint_paths": len(lead["production"]) + len({edit["path"] for edit in lead["tests"]}),
        "candidate_id": row["fix"],
        "restored": row,
    }


def _meets_advanced_complexity(production_paths, test_paths, test_cases, production_bytes):
    """Require a large real code change and broad tests for the longer budget."""
    return (
        production_paths >= 3 and test_paths >= 2 and test_cases >= 10 and production_bytes >= 8192
    )


def _may_be_advanced(metrics):
    """Keep every candidate that can meet the advanced file/test threshold in scan."""
    return metrics["production_paths"] >= 3 and metrics["test_paths"] >= 2


def _select_advanced_origins(admitted, advanced_count):
    advanced_rows = [row for row in admitted if "advanced" in row["tiers"]]
    forced = {row["origin"] for row in advanced_rows if "core" not in row["tiers"]}
    need(
        len(advanced_rows) >= advanced_count,
        f"insufficient verified advanced source tasks: {len(advanced_rows)} of "
        f"{advanced_count} required projects, short by {advanced_count - len(advanced_rows)}",
    )
    need(
        len(forced) <= advanced_count,
        "too many source families lack a verified core task for the requested tier mix",
    )
    ranked = sorted(
        (row for row in advanced_rows if row["origin"] not in forced),
        key=lambda row: (
            row["tiers"]["advanced"][0]["source"]["production_edit_bytes"],
            row["tiers"]["advanced"][0]["source"]["changed_test_case_count"],
            row["tiers"]["advanced"][0]["source"]["production_file_count"],
            row["origin"],
        ),
        reverse=True,
    )
    selected = forced | {row["origin"] for row in ranked[: advanced_count - len(forced)]}
    return selected


def _has_failure_witness(task, reference, starter):
    """A failure must come from a changed test file and pass on the reference."""
    if (
        reference["state"] != "passed"
        or starter["state"] != "failed"
        or starter.get("exit_code") != 1
        or not reference.get("collected")
        or reference["collected"] != starter.get("collected")
    ):
        return False
    passed = set(reference["passed"])
    changed = set(task["source"]["test_paths"])
    return any(
        node in passed and node.partition("::")[0] in changed
        for node in starter.get("call_failures", [])
    )


def build_source_task_cohort(
    source_specs=None, *, family_count=10, advanced_count=4, preview=False
):
    """Build a deterministic cohort admitted by real clean-pass/starter-fail tests."""
    from ..local_generation import generators, sources

    if source_specs is None:
        source_specs = sources.OPEN[:family_count]
    require(
        type(family_count) is int
        and family_count == 10
        and type(source_specs) is list
        and len(source_specs) == family_count
        and all(spec in sources.OPEN[:family_count] for spec in source_specs)
        and len({row["origin"] for row in source_specs}) == len(source_specs),
        "source roster lacks distinct approved projects",
    )
    require(type(advanced_count) is int and advanced_count == 4, "invalid complexity mix")
    require(type(preview) is bool, "invalid preview flag")
    rows = []
    for spec in source_specs:
        source = sources._read(spec)
        # H admits larger real upstream changes than the inherited single-task
        # discovery path, so advanced work is not capped at three production files.
        history = generators.history_leads(source, max_production_files=8)
        restored = generators.restore(source, history["leads"])
        by_fix = {r["fix"]: r for r in restored}
        eligible = [
            (lead, metric)
            for lead in history["leads"]
            if lead["tests"]
            and (metric := _lead_metrics(lead, by_fix.get(lead["fix"]))) is not None
        ]
        need(eligible, f"no restorable source repair for {spec['origin']}")
        rows.append(
            {
                "source": source,
                "eligible": eligible,
                "origin": spec["origin"],
            }
        )
    need(family_count <= len(rows), "insufficient real source families")
    rows = sorted(rows, key=lambda row: row["origin"])
    admitted = []
    attempts = []
    for row in rows:
        candidates = sorted(
            row["eligible"],
            key=lambda pair: (
                pair[1]["joint_paths"],
                len(pair[0]["production"]),
                len(pair[0]["tests"]),
                pair[0]["fix"],
            ),
            reverse=True,
        )
        advanced_candidates = [pair for pair in candidates if _may_be_advanced(pair[1])]
        core_candidates = [pair for pair in candidates if not _may_be_advanced(pair[1])]
        scan = advanced_candidates[:16] + core_candidates[:32]
        tier_admissions = {}
        for lead, metric in scan[:MAX_E2E_CANDIDATES_PER_SOURCE]:
            try:
                task = build_history_task(row["source"], lead, metric["restored"])
            except Hold as exc:
                reason = str(exc)
                if reason not in {
                    "upstream changed test file cannot be parsed",
                    "changed upstream tests contain no recognized test cases",
                }:
                    raise
                attempts.append(
                    {
                        "origin": row["origin"],
                        "fix_commit": lead["fix"],
                        "decision": "reject_unusable_changed_tests",
                        "reason": reason,
                    }
                )
                continue
            tier = task["source"]["complexity_tier"]
            if tier in tier_admissions:
                continue
            reference = run_source_project_tests(
                task, tree="reference", timeout_seconds=SOURCE_TEST_TIMEOUT_SECONDS
            )
            attempt = {
                "origin": row["origin"],
                "fix_commit": lead["fix"],
                "task_id": task["task_id"],
                "tier": task["source"]["complexity_tier"],
                "reference": reference,
            }
            if reference["state"] == "infrastructure_hold":
                attempt["decision"] = "infrastructure_hold"
                raise SourceCohortHold("reference runner unavailable", [*attempts, attempt])
            if reference["state"] != "passed":
                attempt["decision"] = (
                    "reject_reference_collection_error"
                    if reference.get("exit_code") == 2
                    else "reject_reference_not_clean"
                )
                attempts.append(attempt)
                continue
            starter = run_source_project_tests(
                task, tree="starter", timeout_seconds=SOURCE_TEST_TIMEOUT_SECONDS
            )
            attempt["starter"] = starter
            if starter["state"] == "infrastructure_hold":
                attempt["decision"] = "infrastructure_hold"
                raise SourceCohortHold("starter runner unavailable", [*attempts, attempt])
            if not _has_failure_witness(task, reference, starter):
                attempt["decision"] = (
                    "reject_starter_collection_error"
                    if starter.get("exit_code") == 2
                    else "reject_no_relevant_failure"
                )
                attempts.append(attempt)
                continue
            attempt["decision"] = "admitted"
            attempts.append(attempt)
            tier_admissions[tier] = (task, attempt)
            if preview and tier == "advanced":
                break
            if set(tier_admissions) == {"core", "advanced"}:
                break
            if tier == "core" and not _may_be_advanced(metric):
                break
        if not tier_admissions:
            raise SourceCohortHold(
                f"no test-reproducing source repair: {row['origin']}; "
                f"{_candidate_outcome_summary(attempts, row['origin'])}",
                attempts,
            )
        admitted.append({"origin": row["origin"], "tiers": tier_admissions})

    if preview:
        # The diagnostic view has one seat per project and no assigned tier quotas.
        advanced_origins = {r["origin"] for r in admitted if "advanced" in r["tiers"]}
    else:
        try:
            advanced_origins = _select_advanced_origins(admitted, advanced_count)
        except Hold as exc:
            raise SourceCohortHold(str(exc), attempts) from exc
    selected = []
    selected_evidence = []
    for row in admitted:
        tier = "advanced" if row["origin"] in advanced_origins else "core"
        if tier not in row["tiers"]:
            raise SourceCohortHold(
                f"source has no verified {tier} task: {row['origin']}; "
                f"available tiers={sorted(row['tiers'])}",
                attempts,
            )
        task, evidence = row["tiers"][tier]
        selected.append(task)
        selected_evidence.append(evidence)
    need(len({task["source"]["origin"] for task in selected}) == family_count)
    mix_met = len(advanced_origins) == advanced_count
    need(preview or mix_met, "source cohort does not meet its structural tier mix")
    return {
        "tasks": selected,
        "validation": selected_evidence,
        "attempts": attempts,
        "diversity": source_task_diversity_report(selected),
        "target_advanced_count": advanced_count,
        "tier_mix_met": mix_met,
    }


def source_task_diversity_report(tasks):
    """Measure source, code, test, repair, starter and tier diversity from task records."""
    require(type(tasks) is list and tasks, "empty source task cohort")
    origins = [task["source"]["origin"] for task in tasks]
    need(len(origins) == len(set(origins)), "duplicate source project in task cohort")
    test_sets = [tuple(task["source"]["test_paths"]) for task in tasks]
    production_sets = [tuple(task["source"]["production_paths"]) for task in tasks]
    starter_roots = [task["source"]["starter_root"] for task in tasks]
    need(all(valid_id(value) for value in starter_roots), "invalid source task starter root")
    overlaps = []
    for left in range(len(tasks)):
        for right in range(left + 1, len(tasks)):
            overlaps.append(
                {
                    "left": origins[left],
                    "right": origins[right],
                    "shared_test_paths": sorted(set(test_sets[left]) & set(test_sets[right])),
                    "shared_production_paths": sorted(
                        set(production_sets[left]) & set(production_sets[right])
                    ),
                }
            )
    return {
        "task_count": len(tasks),
        "source_project_count": len(set(origins)),
        "source_projects": sorted(origins),
        "pinned_revision_count": len({task["source"]["pinned_revision"] for task in tasks}),
        "fix_commit_count": len({task["source"]["fix_commit"] for task in tasks}),
        "distinct_starter_roots": len(set(starter_roots)),
        "distinct_test_path_sets": len(set(test_sets)),
        "distinct_production_path_sets": len(set(production_sets)),
        "test_paths": sorted({path for task in tasks for path in task["source"]["test_paths"]}),
        "production_paths": sorted(
            {path for task in tasks for path in task["source"]["production_paths"]}
        ),
        "tier_counts": {
            tier: sum(task["source"]["complexity_tier"] == tier for task in tasks)
            for tier in ("core", "advanced")
        },
        "per_task": [
            {
                "origin": task["source"]["origin"],
                "task_id": task["task_id"],
                "starter_root": task["source"]["starter_root"],
                "test_paths": task["source"]["test_paths"],
                "production_paths": task["source"]["production_paths"],
                "production_edit_bytes": task["source"]["production_edit_bytes"],
                "test_edit_bytes": task["source"]["test_edit_bytes"],
                "changed_test_case_count": task["source"]["changed_test_case_count"],
                "changed_test_assertion_count": task["source"]["changed_test_assertion_count"],
                "complexity_rule": task["source"]["complexity_rule"],
                "tier": task["source"]["complexity_tier"],
                "limits": task["source"]["limits"],
            }
            for task in tasks
        ],
        "pairwise_overlaps": overlaps,
    }


def write_source_task(task, root):
    """Materialize exact task bytes in a fresh directory without following links."""
    files = {**task["starter_files"], **task.get("test_support_files", {})}
    support_modes = {name: "100644" for name in task.get("test_support_files", {})}
    modes = {**task["starter_modes"], **support_modes}
    return write_source_tree(files, modes, root)


def write_source_tree(files, modes, root):
    """Materialize one exact source tree with a fresh, contained path layout."""
    root = Path(root)
    require(root.is_absolute() and not root.exists(), "source task destination is not fresh")
    try:
        root.mkdir(parents=True, mode=0o700)
        for name, raw in files.items():
            require(
                type(name) is str
                and not name.startswith("/")
                and "\\" not in name
                and all(part not in ("", ".", "..") for part in name.split("/"))
                and type(raw) is bytes,
                "unsafe source task path",
            )
            target = root.joinpath(*name.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            need(root in target.resolve(strict=False).parents, "source task escaped its workspace")
            target.write_bytes(raw)
            target.chmod(0o755 if modes[name] == "100755" else 0o644)
    except OSError as exc:
        raise Hold("source task workspace setup failed") from exc
    return root


def run_source_project_tests(task, *, tree="starter", files=None, timeout_seconds=120):
    """Run actual upstream tests inside the pinned networkless V12 Docker sandbox."""
    from ...v12 import sandbox

    require(tree in ("starter", "reference"), "invalid source test tree")
    require(type(timeout_seconds) is int and 0 < timeout_seconds <= 600)
    if files is None:
        if tree == "starter":
            files = {**task["starter_files"], **task.get("test_support_files", {})}
        else:
            files = {**task["reference_files"], **task.get("test_support_files", {})}
    require(
        type(files) is dict
        and all(type(path) is str and type(raw) is bytes for path, raw in files.items()),
        "invalid submitted source tree",
    )
    arguments = [
        "-q",
        "-p",
        "no:cacheprovider",
        "--tb=short",
        *task["source"]["acceptance_test_paths"],
    ]
    import_paths = sorted(
        {
            "/tmp/work" + ("/" + root.rsplit("/", 1)[0] if "/" in root else "")
            for root in task["source"]["roots"]
        }
    )
    script = "\n".join(
        [
            "import contextlib,importlib,io,json,sys",
            f"sys.path[:0]={import_paths!r}",
            "importlib.invalidate_caches()",
            "import pytest",
            "class Log:",
            " def __init__(self): self.collected=[]; self.passed=[]; self.failed=[]; self.calls=[]",
            " def pytest_collection_finish(self, session):",
            "  self.collected=[x.nodeid for x in session.items]",
            " def pytest_runtest_logreport(self, report):",
            "  if report.failed:",
            "   self.failed.append(report.nodeid)",
            "   if report.when=='call': self.calls.append(report.nodeid)",
            "  elif report.when=='call' and report.passed: self.passed.append(report.nodeid)",
            "log=Log(); stream=io.StringIO()",
            "with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):",
            f" code=pytest.main({arguments!r},plugins=[log])",
            "print('LG3SOURCE'+json.dumps({'code':int(code),'collected':sorted(log.collected),",
            "'passed':sorted(log.passed),'failed':sorted(log.failed),",
            "'call_failures':sorted(log.calls),",
            "'output':stream.getvalue()[-12000:]}))",
        ]
    )
    started = time.monotonic_ns()
    property_tests = task["source"]["origin"] == "pypa/packaging" and any(
        path.startswith("tests/property/") for path in task["source"]["acceptance_test_paths"]
    )
    try:
        output = sandbox.batch(
            files, script, timeout=timeout_seconds, property_tests=property_tests
        )
    except (FileNotFoundError, ValueError) as exc:
        raise Hold("pinned sandbox dependencies are missing or invalid") from exc
    except sandbox.InfrastructureError as exc:
        return {
            "tree": tree,
            "state": "infrastructure_hold",
            "reason": str(exc),
            "exit_code": None,
            "output": "",
            "elapsed_ns": time.monotonic_ns() - started,
        }
    marker = output.rfind("LG3SOURCE")
    need(marker >= 0, "sandbox test result marker unavailable")
    try:
        result = json.loads(output[marker + len("LG3SOURCE") :].strip())
    except json.JSONDecodeError as exc:
        raise Hold("sandbox test result is invalid") from exc
    return {
        "tree": tree,
        "property_tests": property_tests,
        "state": "passed" if result["code"] == 0 else "failed",
        "exit_code": result["code"],
        "elapsed_ns": time.monotonic_ns() - started,
        "collected": result["collected"],
        "passed": result["passed"],
        "failed": result["failed"],
        "call_failures": result["call_failures"],
        "output": result["output"],
    }
