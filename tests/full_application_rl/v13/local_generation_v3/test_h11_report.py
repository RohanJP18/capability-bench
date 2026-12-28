"""Public Actions artifacts for synthetic H11 and H12 diagnostic runs."""

import html
import json
from copy import deepcopy
from hashlib import sha256

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import encode, h11_report

SECOND = 1_000_000_000


def pair(success):
    return dict(
        status="pass" if success else "fail",
        passed=8 if success else 7,
        failed=int(not success),
        skipped=1,
        total=9,
        elapsed_ns=SECOND,
        evidence=b"private",
    )


def draw(status, seconds=61):
    return dict(
        status=status,
        reason={"solved": "ok", "failed": "checks_failed", "unscored": "transport"}[status],
        elapsed_ns=seconds * SECOND,
        tokens=1010,
        cost_micros=12345,
        changed=2,
        grade=None if status == "unscored" else pair(status == "solved"),
        transcript=b"private",
    )


def task(*draws, arm="filtered", number=1):
    return dict(
        id=f"{number:064x}",
        origin="owner/example.py",
        arm=arm,
        prompt="Preserve dotted keys.\nEdit only src/library.py.",
        oracle=pair(True),
        noop=pair(False),
        draws=list(draws),
        patch=b"private",
    )


def run(*tasks, attempts=3, mode="api"):
    return dict(
        mode=mode,
        model="gpt-5.5",
        count=len(tasks),
        attempts=attempts,
        seconds=1800,
        budget_micros=5_000_000,
        scanned=40,
        rejected={"source_unavailable": 2},
        tasks=list(tasks),
        logs=b"private",
    )


def test_allowlist_copies_only_public_evidence_and_recomputes_aggregates():
    raw = run(task(draw("solved"), draw("failed"), draw("unscored")))
    raw["overall"] = raw["by_arm"] = raw["tasks"][0]["stats"] = {"fake": "private"}
    original = deepcopy(raw)
    data = h11_report.public(raw)
    assert raw == original
    assert "private" not in encode(data).decode()
    assert h11_report.public(data) == data
    assert h11_report.markdown(data) == h11_report.markdown(raw)
    row = data["tasks"][0]
    assert row["prompt"] == raw["tasks"][0]["prompt"]
    assert row["draws"][2]["grade"] is None
    assert row["draws"][1]["grade"] == row["noop"]
    assert row["oracle"] == {k: v for k, v in pair(True).items() if k != "evidence"}
    assert data["overall"] == data["by_arm"]["filtered"]
    assert data["overall"]["solve_rate"] == {"numerator": 1, "denominator": 2}
    assert data["overall"]["unscored_usage"] == dict(
        tokens=1010, cost_micros=12345, elapsed_ns=61 * SECOND
    )
    assert data["overall"]["tokens"] == 3030
    assert data["overall"]["cost_micros"] == 37035
    row["draws"][0]["grade"]["passed"] = 0
    assert raw == original


@pytest.mark.parametrize("attempts", range(7))
def test_per_task_binary_population_variance_only_for_complete_repeated_draws(attempts):
    solved = attempts // 2
    draws = [draw("solved")] * solved + [draw("failed")] * (attempts - solved)
    data = h11_report.public(run(task(*draws), attempts=attempts))
    stats = data["tasks"][0]["stats"]
    expected = (
        dict(numerator=solved * (attempts - solved), denominator=attempts**2)
        if attempts >= 2
        else None
    )
    assert stats["variance"] == expected
    assert "variance" not in data["overall"]
    assert "variance" not in data["by_arm"]["filtered"]
    md = h11_report.markdown(data)
    assert ("p(1-p)" in md) == (attempts >= 2)
    if attempts:
        assert f"{attempts}/{attempts}" in md
    if attempts == 6:
        assert "0.250" in md and "small sample" in md.lower()
        assert "3 solves and 3 failures" in md and "1 of 1" in md
    else:
        assert "3 solves and 3 failures" not in md


@pytest.mark.parametrize("statuses", [["solved", "failed"], ["solved", "failed", "unscored"]])
def test_no_variance_if_missing_or_unscored(statuses):
    data = h11_report.public(run(task(*map(draw, statuses))))
    assert data["tasks"][0]["stats"]["variance"] is None
    md = h11_report.markdown(data)
    assert "0.250" not in md and "incomplete" in md.lower()


def test_scored_denominator_arms_separate_and_even_median_of_successes_only():
    raw = run(
        task(draw("solved", 60), draw("solved", 70)),
        task(draw("failed"), draw("failed"), arm="supported", number=2),
        task(draw("unscored"), draw("failed"), arm="preview", number=3),
        attempts=2,
    )
    data = h11_report.public(raw)
    assert data["overall"]["median_solved_ns"] == 65 * SECOND
    assert data["overall"]["solve_rate"] == dict(numerator=2, denominator=5)
    assert data["by_arm"]["supported"]["median_solved_ns"] is None
    assert data["by_arm"]["preview"]["unscored"] == 1
    for row in data["tasks"][:2]:
        assert row["stats"]["variance"]["numerator"] == 0
    assert data["tasks"][2]["stats"]["variance"] is None
    md = h11_report.markdown(raw)
    for label in ("filtered", "supported", "preview", "2/5", "40.0%", "1m 05s", "0.000"):
        assert label in md


def test_pilot_summary_makes_controls_attempts_and_exposure_visible():
    md = h11_report.markdown(run(task(draw("solved"), draw("failed"), draw("unscored"))))
    for text in (
        "H11",
        "gpt-5.5",
        "Oracle",
        "No-op",
        "Pass",
        "Fail",
        "1/3",
        "2/3",
        "3/3",
        "owner/example.py",
        "Preserve dotted keys.",
        "source_unavailable",
        "checks_failed",
        "transport",
        "8/8",
        "7/8",
        "1m 01s",
        "1,010",
        "$0.012345",
        "$0.037035",
        "$5.00",
        "Unscored",
        "1/2",
        "50.0%",
        "Median",
        "Tokens",
        "Changed",
    ):
        assert text in md
    assert "qualified" not in md.lower()
    assert "cost" in md.lower()
    assert "<details open>" in md
    assert md.count("$0.012345") >= 4


def test_no_agent_and_no_selection_are_not_zero_percent_solves():
    controls = run(task(), attempts=0, mode="controls")
    controls["tasks"][0].update(oracle=pair(False), noop=pair(True))
    md = h11_report.markdown(controls)
    assert "unexpected" in md.lower()
    assert "No agent attempts" in md
    assert "0.0%" not in md and "0/0" not in md
    empty = run(mode="replay")
    assert h11_report.public(empty)["overall"]["solve_rate"] is None
    assert "No tasks" in h11_report.markdown(empty)


def test_reserved_markup_cannot_exit_the_prompt_or_add_commands_links_and_mentions():
    payload = (
        "Preserve [link](https://bad.example) @others <img src=x> | **bold**\n"
        "</details>\n~~~\nwww.bad.example"
    )
    raw = run(task(draw("failed")))
    raw["tasks"][0]["prompt"] = payload
    raw["tasks"][0]["origin"] = "name/</summary>"
    raw["tasks"][0]["draws"][0]["reason"] = "::error::bad"
    raw["model"] = "@everyone"
    raw["rejected"] = {"[link](url)": 2, "<script>": 3}
    md = h11_report.markdown(raw)
    assert "Preserve" in md
    for signal in (
        "[link]",
        "https://",
        "<img",
        "@",
        "::",
        "##[",
        "${{",
        "www.",
        "<script>",
        "~~~",
    ):
        assert signal not in md
    assert md.count("</details>") == md.count("</summary>") == 1
    assert sum(h11_report.public(raw)["rejected"].values()) == 5


@pytest.mark.parametrize(
    "secret",
    [
        "sk-proj-fakeKey",
        "ghp_faketest",
        "github_pat_sample",
        "AKIA" + "Z" * 16,
        "Authorization: Bearer fake",
        "OPENAI_API_KEY=test",
        "password=hunter",
        "-----BEGIN PRIVATE KEY-----",
        "hidden_tests/test_private.py",
        "/Users/test/.codex/auth.json",
        "private_receipts",
        "internal_trace",
        "cafebabe" * 5,
        "a1B2" * 10,
        "sk-\u200bproj-split",
        "invalid\ud800text",
    ],
)
def test_never_echo_sensitive_values_in_public_strings(secret):
    raw = run(task(draw("failed")))
    raw.update(model=secret, rejected={secret: 1})
    raw["tasks"][0].update(origin=f"owner/{secret}", prompt=f"Fix it. {secret}")
    raw["tasks"][0]["draws"][0]["reason"] = secret
    data = h11_report.public(raw)
    assert secret not in json.dumps(data, ensure_ascii=False)
    assert secret not in h11_report.markdown(raw)
    assert data["tasks"][0]["prompt"] == "withheld"
    assert encode(data)


@pytest.mark.parametrize("invalid", [False, -1, 1.0, b"private", "private", {"secret": "private"}])
def test_malformed_metric_fails_closed_without_echo(invalid):
    raw = run(task(draw("solved")))
    raw["tasks"][0]["draws"][0]["grade"]["passed"] = invalid
    with pytest.raises(ValueError, match="^Invalid H11 report$"):
        h11_report.markdown(raw)


def test_largest_diagnostic_is_bounded_and_each_attempt_identifiable():
    tasks = [task(*[draw("failed")] * 6, number=i) for i in range(20)]
    for row in tasks:
        row["prompt"] = "A line.\n" * 1100
    md = h11_report.markdown(run(*tasks, attempts=6, mode="codex"))
    assert md.count("<details>") == 20
    assert md.count("checks_failed") == 120
    assert len(md.encode()) < 1024 * 1024


def test_one_draw_and_literal_prompt_rendering():
    raw = run(task(draw("solved")), attempts=1)
    text = "Support 'task_name' in config. Match a < b & b > c. Keep #42 and @dev literal."
    raw["tasks"][0]["prompt"] = text
    raw["tasks"][0]["origin"] = "pytest/pytest"
    raw["rejected"] = {"task_failed": 2}
    data = h11_report.public(raw)
    assert data["rejected"] == raw["rejected"]
    md = h11_report.markdown(raw)
    assert text in html.unescape(md)
    assert "1 attempts" not in md and "1/1 attempts" not in md
    assert "1 attempt per task" in md
    assert "pytest/pytest" in md
    assert "small sample" in md.lower()
    assert "@dev" not in md and "#42 " not in md


@pytest.mark.parametrize(
    "payload",
    [
        "GITHUB_TOKEN",
        "OPENAI_TOKEN",
        "token = 123",
        "Bearer dummy",
        "xoxb-test",
        "tests/answer.py::test_method",
        "conftest.py",
        ".git/config",
        "C:\\Users\\alice\\data",
        "sk_live_example",
        "dummy-credential-never-log",
        "glpat-example",
        "https://user:password123@example.dev",
        "http://user:pass@example.dev",
        "EC2_SESSION_TOKEN",
        "/github/workspace/artifacts",
        "/work/output",
        "##[error]injected",
        "::warning::text",
        "::notice file=x::payload",
        "${{ x }}",
    ],
)
def test_disallow_credentials_and_private_paths(payload):
    raw = run(task())
    raw["tasks"][0]["prompt"] = payload
    assert h11_report.public(raw)["tasks"][0]["prompt"] == "withheld"


def test_oversized_inputs_cannot_hide_sensitive_suffix_or_flood_the_summary():
    raw = run(task())
    raw["tasks"][0]["prompt"] = "safe " * 7000 + "sk-proj-dont-publish"
    raw["rejected"] = {f"reason_{i}": 1 for i in range(1000)}
    assert h11_report.public(raw)["tasks"][0]["prompt"] == "withheld"
    assert len(h11_report.markdown(raw)) < 5000


def test_reject_excess_draws_and_untrusted_enums():
    raw = run(task(draw("failed")))
    for invalid in (
        dict(raw, mode="<script>"),
        dict(raw, attempts=7),
        dict(raw, attempts=0),
        dict(raw, tasks=raw["tasks"] * 21),
        dict(raw, tasks=[dict(raw["tasks"][0], arm="other")]),
        dict(raw, tasks=[dict(raw["tasks"][0], id="not a digest")]),
        run(task(dict(draw("failed"), status="transport"))),
        run(dict(task(), noop=dict(pair(False), status="private"))),
    ):
        with pytest.raises(ValueError, match="^Invalid H11 report$"):
            h11_report.markdown(invalid)


def test_all_unscored_cost_is_preserved_without_a_solve_rate():
    data = h11_report.public(run(task(draw("unscored")), attempts=1))
    assert data["overall"]["solve_rate"] is None
    assert data["overall"]["unscored_usage"]["cost_micros"] == data["overall"]["cost_micros"]
    assert data["tasks"][0]["stats"]["variance"] is None
    assert "0.0%" not in h11_report.markdown(data)


def test_h11_snapshot_matches_pre_chain_replay():
    raw = run(
        task(*([draw("solved")] * 3 + [draw("failed")] * 3)),
        task(draw("unscored"), number=2, arm="preview"),
        attempts=6,
    )
    data = h11_report.public(raw)
    # Fingerprint of the canonical JSON produced by H11 before chain support.
    expected = "d33747c3ff56aab38efbfae9f89f9641a036e851e243df869f5b689e818a0d95"
    assert sha256(encode(data)).hexdigest() == expected
    assert h11_report.public(json.loads(encode(data))) == data
    assert all("chain" not in row for row in data["tasks"])
    assert "H12" not in h11_report.markdown(raw)


def chain_task(*draws, signal="reopened", number=1):
    row = task(*draws, arm="preview", number=number)
    row["noop"].update(passed=5, failed=3)
    row["chain"] = dict(
        first=dict(pair(False), witness_nodes=["tests/test_private.py::test_hidden"]),
        signal=signal,
        changes=2,
        late_failures=1,
        early_fixed=2,
        source="private",
    )
    return row


@pytest.mark.parametrize(
    ("signal", "description"),
    [
        ("reopened", "reopened issue"),
        ("linked", "shared issue"),
        ("regression", "regression"),
        ("followup", "follow-up"),
        ("shared_behavior", "shared behavior"),
    ],
)
def test_chain_projection_keeps_only_public_counts_and_signal(signal, description):
    raw = run(chain_task(draw("solved"), signal=signal), attempts=1)
    original = deepcopy(raw)
    data = h11_report.public(raw)
    chain = data["tasks"][0]["chain"]
    assert chain == dict(
        first={k: v for k, v in pair(False).items() if k != "evidence"},
        signal=signal,
        changes=2,
        late_failures=1,
        early_fixed=2,
    )
    assert data["overall"]["attempts"] == data["overall"]["solved"] == 1
    assert h11_report.public(json.loads(encode(data))) == data
    md = h11_report.markdown(raw)
    assert md == h11_report.markdown(data)
    assert description in md
    for marker in ("private", "witness_nodes", "test_hidden"):
        assert marker not in md and marker not in encode(data).decode()
    chain["first"]["passed"] = 0
    assert raw == original


@pytest.mark.parametrize(
    "change",
    [
        {"changes": 1},
        {"changes": 2.0},
        {"changes": 2**63},
        {"late_failures": 0},
        {"late_failures": True},
        {"early_fixed": -1},
        {"early_fixed": 0},
        {"early_fixed": "private"},
        {"signal": "reopened\n::error::private"},
        {"signal": ["private"]},
        {"first": None},
        {"first": dict(pair(False), status="private")},
        {"first": dict(pair(False), failed=False)},
    ],
)
def test_invalid_chain_fails_closed_without_echo(change):
    raw = run(chain_task())
    raw["tasks"][0]["chain"].update(change)
    for project in (h11_report.public, h11_report.markdown):
        with pytest.raises(ValueError, match="^Invalid H11 report$"):
            project(raw)


def test_chain_if_present_must_be_a_complete_record():
    row = chain_task()
    fields = ("first", "signal", "changes", "late_failures", "early_fixed")
    incomplete = [{k: v for k, v in row["chain"].items() if k != field} for field in fields]
    for invalid in (None, [], "private", *incomplete):
        with pytest.raises(ValueError, match="^Invalid H11 report$"):
            h11_report.public(run(dict(row, chain=invalid)))


def test_controls_compare_all_three_versions_in_order_using_the_same_tests():
    raw = run(chain_task(signal="shared_behavior"), attempts=0, mode="controls")
    md = h11_report.markdown(raw)
    assert "H12" in md and "No agent attempts" in md
    assert "| Untouched | Original fix | Final |" in md
    assert "| Fail 5/8 | Fail 7/8 | Pass 8/8 |" in md
    assert "same tests" in md
    assert "2 changes" in md and "shared behavior" in md
    assert "resolved 2 earlier failures" in md and "failed 1 later check." in md
    assert "**Original fix** · Fail · 7 passed, 1 failed, 1 skipped · 1s" in md
    assert "unexpected" not in md and "Difficulty" not in md


def test_mixed_report_keeps_controls_specific_to_each_task():
    row = chain_task(signal="followup", number=2)
    row["chain"].update(first=dict(pair(False), passed=6, failed=2), early_fixed=1, late_failures=2)
    md = h11_report.markdown(run(task(), row, attempts=0, mode="controls"))
    assert "H11" in md and "H12" in md
    assert "| Fail 7/8 | n/a | Pass 8/8 |" in md
    assert "| Fail 5/8 | Fail 6/8 | Pass 8/8 |" in md
    assert "resolved 1 earlier failure" in md and "failed 2 later checks." in md
    assert md.count("**Original fix**") == 1
    assert "follow-up" in md


@pytest.mark.parametrize(
    ("solves", "label"),
    [
        (0, "Fairness audit required"),
        (1, "Very difficult"),
        (2, "Difficult"),
        (3, "Ideal for reward variance"),
        (4, "Moderate"),
        (5, "Easy"),
        (6, "Easy"),
    ],
)
def test_six_scored_attempts_show_pilot_difficulty_in_markdown_only(solves, label):
    draws = [draw("solved")] * solves + [draw("failed")] * (6 - solves)
    raw = run(chain_task(*draws), attempts=6)
    raw["tasks"][0].update(difficulty="private", stats={"solved": 99})
    data = h11_report.public(raw)
    assert "difficulty" not in encode(data).decode()
    md = h11_report.markdown(data)
    assert "| Difficulty |" in md and "preliminary" in md.lower()
    row = next(line for line in md.splitlines() if line.startswith("| 1. "))
    assert f"| {solves}/6 " in row and f"| {label} |" in row
    assert "private" not in md


@pytest.mark.parametrize("attempts", range(6))
def test_short_runs_cannot_establish_a_difficulty_label(attempts):
    raw = run(chain_task(*[draw("failed")] * attempts), attempts=attempts)
    md = h11_report.markdown(raw)
    assert "Difficulty" not in md and "Fairness audit required" not in md


def test_difficulty_uses_each_tasks_scored_attempts_even_in_a_mixed_report():
    raw = run(
        task(*[draw("solved")] * 6),
        chain_task(*[draw("failed")] * 5, number=2),
        chain_task(*[draw("failed")] * 5, draw("unscored"), number=3),
        chain_task(*[draw("failed")] * 6, number=4),
        attempts=6,
    )
    md = h11_report.markdown(raw)
    rows = [line for line in md.splitlines() if "`owner/example.py`" in line]
    assert [line.split("|")[-2].strip() for line in rows] == [
        "Easy",
        "n/a",
        "n/a",
        "Fairness audit required",
    ]
    assert "0 of 2" in md


def test_six_attempts_with_one_unscored_do_not_trigger_difficulty_or_audit():
    raw = run(chain_task(*[draw("failed")] * 5, draw("unscored")), attempts=6)
    md = h11_report.markdown(raw)
    assert "Difficulty" not in md and "Fairness audit required" not in md
    assert "3 solves and 3 failures" not in md
    assert "0/5 (0.0%)" in md and "Incomplete" in md
