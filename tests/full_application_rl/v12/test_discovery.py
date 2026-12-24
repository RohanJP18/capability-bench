"""Integration tests read a frozen local campaign. No model calls, pulls or writes."""

import json
import sqlite3

import pytest

from experiments.full_application_rl.v12.audit import audit_control
from experiments.full_application_rl.v12.curation import messages
from experiments.full_application_rl.v12.evaluation import start_tree
from experiments.full_application_rl.v12.generation import task_view
from experiments.full_application_rl.v12.sources import REPOS, ROOT
from experiments.full_application_rl.v12.verification import expected, read


@pytest.fixture(scope="module")
def evidence():
    db_path = ROOT / "discovery.sqlite3"
    if not (ROOT / "evaluation.json").exists() or not db_path.exists():
        pytest.skip("requires local V12 discovery")
    db = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)
    yield db
    db.close()


def test_history_is_real(evidence):
    records = read(evidence, "history")
    assert set(records) == {"boltons", "more"}
    for repo, h in records.items():
        assert (h["parent"], h["fix"]) == REPOS[repo][1:3]
        assert len(h["fail_to_pass"]) == 1 and len(h["pass_to_pass"]) > 0


def test_historical_and_procedural_controls(evidence):
    rows = read(evidence, "partition")
    obs = read(evidence, "observations")
    assert {r["origin"] for r in rows.values()} == {"historical", "procedural", "compound"}
    for row in rows.values():
        audit_control(row, obs, expected(row["repo"]))
        view = task_view(row)
        assert {"edits", "failed", "alternate", "parents", "negative"}.isdisjoint(view)
        for key, example in zip(row["functions"], view["requirements"], strict=True):
            assert f"{key}/{row['visible'][key]}" not in row["fail_to_pass"]
            assert "expected" in example
    for row in [r for r in rows.values() if r["origin"] == "historical"]:
        assert REPOS[row["repo"]][3] not in start_tree(row)


def test_heldout_and_native_failures_never_exported(evidence):
    pid = json.loads((ROOT / "evaluation.json").read_text())["protocol"]
    attempts = read(evidence, "attempts/" + pid)
    curated = read(evidence, "curated/" + pid)
    assert curated and len(attempts) == 2 * len(read(evidence, "protocol/" + pid)["frozen"]["ids"])
    for task, item in curated.items():
        attempt = attempts[task + "/search"]
        assert attempt["split"] == "train" and attempt["reward"] == 1
        assert messages(attempt) == item
    assert all(
        r["task"] not in curated
        for r in attempts.values()
        if r["policy"] == "search" and r["reward"] != 1
    )
