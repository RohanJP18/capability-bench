import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold
from tools import lg3_h12 as h


def test_intervening_edit_and_ambiguity():
    old = b"one\ntwo\nthree\nfour\nfive\n"
    new = old.replace(b"one", b"two-words")
    later = new + b"six\n"
    assert h.undo(old, new, later) == old + b"six\n"
    with pytest.raises(Hold):
        h.undo(old, new, new + new)
    with pytest.raises(Hold):
        h.undo(old, new, b"unrelated\n")


def test_specificity():
    def change(title, issues=()):
        return dict(
            title=title, issues=issues, package=["pkg/core.py"], tests=["tests/test_core.py"]
        )

    first = change("Add handling for nested_context (#456)", [456])
    assert not h.signal(first, change("Fix issue with unrelated handling"))
    assert h.signal(first, change("Fix nested_context during cleanup")) == "followup"
    assert h.signal(first, change("Regression in nested_context")) == "regression"
    assert h.signal(first, change("Correct remaining issue", [456])) == "linked"


def test_only_a_reopen_between_the_changes_has_priority():
    row = dict(
        origin="pallets/click",
        signal="linked",
        early=dict(issues=[9], at=100),
        late=dict(issues=[9], at=200),
    )
    calls = []

    def fetch(origin, issue):
        calls.append((origin, issue))
        return dict(
            issue=issue,
            pairs=[
                dict(
                    closed=dict(created_at="1970-01-01T00:01:42Z"),
                    reopened=dict(created_at="1970-01-01T00:02:45Z"),
                )
            ],
            reason="",
        )

    result = h.enrich([row, row], 1, fetch)
    assert result[0]["signal"] == "reopened" and len(calls) == 1
    assert row["signal"] == "linked"
    assert h.enrich([dict(row, early=dict(issues=[9], at=189))], 1, fetch)[0]["signal"] == "linked"
    assert h.enrich([row], 0, fetch) == [row]


def test_unrelated_pr_events_do_not_count():
    row = dict(
        origin="pallets/click",
        signal="followup",
        early=dict(issues=[9], at=100),
        late=dict(issues=[10], at=200),
    )

    def fetch(origin, issue):
        return dict(
            issue=issue,
            pairs=[
                dict(
                    closed=dict(created_at="1970-01-01T00:01:42Z"),
                    reopened=dict(created_at="1970-01-01T00:02:45Z"),
                )
            ],
            reason="",
        )

    assert h.enrich([row], 2, fetch)[0]["signal"] == "followup"


def test_public_error_format_never_contains_computation():
    assert h.messages([b'raise BadInput(f"Invalid item {secret_data[0]!r}")']) == {
        "BadInput - Invalid item {value!r}"
    }


def test_both_headlines_survive_and_no_private_suite():
    task = dict(
        prompt="Title\n\nPublic behavior\nVisible\n\nPreserve existing behavior",
        starter={"pkg.py": b"pass"},
        reference={"pkg.py": b"pass"},
        suite={"test_hidden.py": b"never disclose"},
    )
    result = h.prompt(task, ["Handle nested sessions", "Restore state after interruption"])
    assert "Handle nested" in result and "Restore state" in result and "Visible" in result
    assert "never disclose" not in result


def test_dupe_bare_method_names_require_exact_scope():
    from experiments.full_application_rl.v13.local_generation_v3 import h12_proof

    before = {"test_x.py": b"class Old:\n def test_api(self): pass\n"}
    after = {"test_x.py": before["test_x.py"] + b"class New:\n def test_api(self): pass\n"}
    assert h12_proof.test_scope(before, after, ["test_x.py"]) == ["test_x.py::New::test_api"]


def test_scan_from_pinned_git_to_replay(tmp_path, monkeypatch):
    import json
    import subprocess

    from experiments.full_application_rl.v13.local_generation_v3 import Reject
    from tools import lg3_h11 as cli

    project = tmp_path / "project"
    project.mkdir()

    def git(*args):
        return subprocess.check_output(["git", "-C", str(project), *args]).decode().strip()

    git("init", "-q")
    git("config", "user.name", "Local")
    git("config", "user.email", "bench@example.invalid")
    (project / "LICENSE").write_text("Fixture")
    (project / "pkg").mkdir()
    (project / "tests").mkdir()
    origin = "pallets/click"
    spec = dict(origin=origin, roots=["pkg"], suite=[], license="LICENSE")

    def commit(title, code, tests):
        (project / "pkg" / "__init__.py").write_text(code)
        (project / "tests" / "test_math.py").write_text(tests)
        git("add", ".")
        git("-c", "commit.gpgsign=false", "commit", "-q", "-m", title)
        return git("rev-parse", "HEAD")

    base = "def magnitude(x): return 0\n"
    early = "def magnitude(x): return x\n"
    t1 = "def test_positive(): assert True\n"
    t2 = t1 + "def test_negative(): assert True\n"
    commit("Initial", base, "")
    commit("Support positive magnitude inputs #12", early, t1)
    spec["revision"] = commit(
        "Fix magnitude for negative numbers #12", "def magnitude(x): return abs(x)\n", t2
    )
    monkeypatch.setattr(h, "project", lambda name: (spec, project / ".git"))
    rows = h.catalog(origin)
    assert len(rows) == 1 and rows[0]["signal"] == "linked"
    task, first = h.materialize(rows[0])
    assert task["starter"]["pkg/__init__.py"] == base.encode()
    assert first["pkg/__init__.py"] == early.encode()
    assert "negative numbers" in task["prompt"] and "abs(" not in task["prompt"]
    nodes = ["tests/test_math.py::test_positive", "tests/test_math.py::test_negative"]
    calls = []

    def guest(files, script, args, **kwargs):
        code = files["pkg/__init__.py"].decode()
        failed = nodes if code == base else nodes[1:] if code == early else []
        calls.append(code)
        return json.dumps(
            dict(
                challenge=args[0]["challenge"],
                worker=f"{len(calls):064x}",
                collected=nodes,
                passed=[n for n in nodes if n not in failed],
                failed=failed,
                skipped=[],
                exit_code=int(bool(failed)),
                problem="",
                api=[],
                issues={
                    n: dict(type="AssertionError", path="tests/test_math.py", line=1, api="")
                    for n in failed
                },
            )
        )

    monkeypatch.setattr(cli.grade.sandbox, "batch", guest)
    from types import SimpleNamespace

    monkeypatch.setattr(
        cli, "shutil", SimpleNamespace(disk_usage=lambda root: SimpleNamespace(free=1 << 30))
    )
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    args = ["--root", str(tmp_path / "ledger"), "--edition", "demo"]
    result = cli.main(["prepare", *args, "--source", "history-chain", "--chain-origin", origin])
    assert result["tasks"][0]["chain"]["late_failures"] == 1 and len(calls) == 6
    assert cli.main(["grade", *args]) == cli.main(["replay", *args])
    assert len(calls) == 6
    with cli.store.open_db(tmp_path / "ledger") as db:
        raw = cli.store.get(db, "demo", "candidate/0")
        raw["partial"] = raw["task"]["reference"]
        with pytest.raises(Reject, match="partial fix drift"):
            cli.controls(task, raw, set(), replay=True)


def test_public_attribute_resolution_is_described_when_it_moves_to_a_getter():
    old = b"""
class Session:
    def __init__(self):
        if self.mode is True:
            self.mode = self.policy
"""
    new = b"""
class Session:
    def __init__(self): pass
    def get_mode(self):
        return self.policy
"""
    [clause] = h.binding_changes(old, new)
    assert "Session.mode" in clause and "True" in clause and "get_mode()" in clause
    assert "policy" in clause and "self." not in clause
    assert not h.binding_changes(old, old)
    assert not h.binding_changes(old, new.replace(b"policy", b"unrelated"))
    assert not h.binding_changes(old.replace(b"mode", b"_mode"), new.replace(b"mode", b"_mode"))


def test_diversity_within_evidence_tier_preserves_best_in_project():
    def row(origin, kind, score):
        return dict(
            origin=origin,
            signal=kind,
            score=score,
            gap=2,
            early=dict(revision="a"),
            late=dict(revision="b"),
        )

    a = row("a", "followup", 5)
    b = row("a", "followup", 3)
    c = row("b", "followup", 1)
    d = row("a", "linked", 1)
    assert h.order([b, c, d, a]) == h.order([a, b, c, d]) == [d, a, c, b]


def test_invalid_config(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v3 import Reject
    from tools import lg3_h11 as cli

    with pytest.raises(Reject, match="six attempts"):
        cli.main(
            ["prepare", "--source", "history-chain", "--attempts", "4", "--budget-cents", "500"]
        )
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(Reject, match="private source"):
        cli.main(["prepare", "--source", "history-chain", "--chain-origin", "some/repo"])
    with pytest.raises(Reject, match="invalid issue"):
        cli.main(["prepare", "--source", "history-chain", "--issue-limit", "1"])


def test_recovery_preserves_every_existing_receipt():
    from experiments.full_application_rl.v13.local_generation_v3 import Reject
    from tools import lg3_h11 as cli

    first = {"execution_id": "first"}
    second = {"execution_id": "second"}
    outage = dict(submission=[first], hold="sandbox unavailable or timed out")
    good = dict(submission=[first, second])
    assert cli._recovery(outage, None) == dict(submission=[first])
    assert cli._recovery(outage, good) == good
    assert cli._recovery(good, None) == good
    with pytest.raises(Reject):
        cli._recovery(good, dict(submission=[second, first]))
    with pytest.raises(Reject):
        cli._recovery(outage, dict(submission=[second, first]))
    with pytest.raises(Reject):
        cli._recovery(dict(submission=[], hold="inconsistent physical grades"), good)
