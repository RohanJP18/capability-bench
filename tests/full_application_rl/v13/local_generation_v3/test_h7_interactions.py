"""Cross-module screening is blind to solver outcomes and must preserve losses."""

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject
from experiments.full_application_rl.v13.local_generation_v3 import h7_interactions as ix


def history(n=4):
    rows = []
    links = []
    for i in range(1, n + 1):
        entry = "api.py:dispatch"
        leaf = f"state.py:update{i}"
        rows.append(
            dict(
                candidate_index=i,
                origin="sample",
                revision="one",
                starter_root=f"s{i}",
                shape=f"shape{i}",
                task_id=f"task{i}",
                fix=f"fix{i}",
                issues=[],
                production_paths=["api.py", "state.py"],
                test_paths=["tests/test_state.py"],
                changed_test_case_count=1,
                changed_test_assertion_count=1,
                analysis=dict(functions=[entry, leaf], possible_calls=[[entry, leaf]]),
            )
        )
        if i > 1:
            links.append(
                dict(
                    origin="sample",
                    distance=1,
                    indices=[i - 1, i],
                    available=True,
                    basis=["symbol", "test"],
                )
            )
    return rows, links


def test_score_blind_alternatives_and_overlap():
    rows, links = history()
    first = ix.screen(rows, links)
    assert first["proposed"] == 3
    assert first["excluded"] == {"shared_change": 2}
    assert first["selected"][0]["positions"] == [1, 2, 3, 4]
    assert first["selected"][0]["cross_module_calls"] == 4
    assert first["selected"][0]["verified"] is False
    assert not first["admitted"]
    for r in rows:
        r.update(solved=False, time=1000)
    assert first == ix.screen(rows[::-1], links[::-1])


@pytest.mark.parametrize(
    "change",
    ["wrong_family", "wrong_pin", "false_link", "distance", "loop", "duplicate", "invented_call"],
)
def test_invalid_joins_do_not_survive(change):
    rows, links = history(3)
    if change == "wrong_family":
        rows[0]["origin"] = "other"
    if change == "wrong_pin":
        rows[0]["revision"] = "changed"
    if change == "false_link":
        rows[0]["analysis"] = {"functions": [], "possible_calls": []}
    if change == "distance":
        links[0]["distance"] = 13
    if change == "loop":
        links.append(links[0] | {"indices": [3, 1]})
    if change == "duplicate":
        links.append(links[0])
    if change == "invented_call":
        rows[0]["analysis"]["possible_calls"][0][1] = "hidden.py:other"
    with pytest.raises(Reject):
        ix.screen(rows, links)


def test_missing_static_and_test_evidence():
    rows, links = history(3)
    links[1]["available"] = False
    links[0]["available"] = False
    assert ix.screen(rows, links)["excluded"] == {"missing_history": 1}
    rows, links = history(3)
    for r in rows:
        r["analysis"]["possible_calls"] = []
    assert ix.screen(rows, links)["excluded"] == {"no_cross_module_call": 1}
    rows, links = history(3)
    rows[0].update(changed_test_case_count=0, changed_test_assertion_count=0)
    assert ix.screen(rows, links)["excluded"] == {"no_case_or_assertion": 1}
    rows, links = history(3)
    rows[0]["test_paths"] = ["tests/test_other.py"]
    links[0]["basis"] = ["symbol"]
    assert ix.screen(rows, links)["excluded"] == {"different_native_suites": 1}


def test_relabelled_and_shared_start_exclusions():
    for field, reason in [("shape", "same_edit_sequence"), ("starter_root", "same_starter")]:
        rows, links = history(6)
        for offset in range(3):
            rows[offset][field] = rows[offset + 3][field]
        result = ix.screen(rows, links[:2] + links[3:])
        assert result["excluded"] == {reason: 1}
        assert len(result["selected"]) == 1


def test_canonical_bound_on_dense_dag():
    rows, links = history(14)
    dense = [
        links[0] | dict(indices=[i, j], distance=j - i)
        for i in range(1, 15)
        for j in range(i + 1, min(i + 13, 15))
    ]
    result = ix.screen(rows, dense)
    assert result["truncated_endpoints"] and result["proposed"] <= len(rows) * ix.MAX_PER_END
    assert result["proposed"] == sum(result["excluded"].values()) + len(result["selected"])
    assert result == ix.screen(rows, dense[::-1])


def test_full_interval_uses_every_link_and_only_original_files():
    rows, _ = history(3)
    for i, row in enumerate(rows):
        row["parent"] = f"p{i}"
        row["source_id"] = "upstream"
    chain = dict(
        source_id="upstream",
        revision="one",
        starter_commit="p0",
        stages=[
            dict(
                commit=r["fix"],
                parent=r["parent"],
                production_paths=r["production_paths"],
                native_changes=r["test_paths"],
            )
            for r in rows
        ],
    )
    ix.verify_endpoints(rows, chain)
    chain["stages"][1]["production_paths"] = ["state.py"]
    with pytest.raises(Reject):
        ix.verify_endpoints(rows, chain)


def test_closed_interval_execution_replays_losses_and_verifies_queue(tmp_path):
    import sqlite3

    from tools import lg3_h7_interactions as cli

    queue = [dict(positions=[1, 2, 3]), dict(positions=[4, 5, 6])]

    def judge(job):
        return dict(state="boundary_changed", stages=[])

    result = cli.evaluate(tmp_path, queue, "image", judge)
    assert result["states"] == {"boundary_changed": 2}
    assert result["physical"] == 0 and result["admitted"] == 0
    assert result == cli.evaluate(tmp_path, queue, "image", None)
    with pytest.raises(Reject):
        cli.evaluate(tmp_path, queue[::-1], "image", None)
    with sqlite3.connect(tmp_path / "interaction.sqlite") as db:
        db.execute("update records set body=?", (b"{}",))
    with pytest.raises(Reject):
        cli.evaluate(tmp_path, queue, "image", None)


def test_contiguous_milestones_keep_intervening_work():
    ancestry = {"c": ["b"], "b": ["a"], "a": ["base"]}
    edits = {
        i: [dict(path="app/state.py", old_mode="100644", new_mode="100644", status="M")]
        for i in ancestry
    }
    assert ix.interval(ancestry, "a", "c") == ["b", "c"]
    ix.validate_span(edits, ["app"], {"app/state.py"}, "LICENSE")
    edits["b"][0]["path"] = "app/unrelated.py"
    with pytest.raises(Reject, match="unrelated"):
        ix.validate_span(edits, ["app"], {"app/state.py"}, "LICENSE")
    edits["b"][0]["path"] = "LICENSE"
    with pytest.raises(Reject, match="license"):
        ix.validate_span(edits, ["app"], {"app/state.py"}, "LICENSE")
    edits["b"][0].update(path="app/state.py", status="A", old_mode="000000")
    with pytest.raises(Reject, match="boundary"):
        ix.validate_span(edits, ["app"], {"app/state.py"}, "LICENSE")


@pytest.mark.parametrize("parents", [[], ["a", "b"], ["c"], ["d"]])
def test_span_must_be_linear_and_bounded(parents):
    with pytest.raises(Reject):
        ix.interval({"c": parents}, "a", "c")
    with pytest.raises(Reject):
        ix.interval({str(i): [str(i - 1)] for i in range(1, 14)}, "0", "13")


def test_retention_replays_all_earlier_checks_on_later_endpoints():
    from tools import lg3_h7_interactions as cli

    attempts = []

    def observe(files, tests):
        attempts.append((files["app.py"], files["test_app.py"]))
        return dict(collected=["check"], passed=["check"], failed=[], call_failures=[], exit_code=0)

    stages = [
        dict(
            commit=str(i),
            reference_files={"app.py": str(i).encode()},
            native_files={"test_app.py": str(i).encode()},
        )
        for i in range(3)
    ]
    records = [
        dict(commit=str(i), reference=observe(s["reference_files"] | s["native_files"], []))
        for i, s in enumerate(stages)
    ]
    attempts.clear()
    group = [dict(test_paths=["test_app.py"])] * 3
    assert cli.retain(group, stages, records, observe)["state"] == "retained"
    assert attempts == [(b"1", b"0"), (b"2", b"0"), (b"2", b"1")]

    def drift(files, tests):
        return dict(
            collected=["changed"], passed=["changed"], failed=[], call_failures=[], exit_code=0
        )

    assert cli.retain(group, stages, records, drift)["state"] == "inventory"

    def failure(files, tests):
        return dict(
            collected=["check"], passed=[], failed=["check"], call_failures=["check"], exit_code=1
        )

    assert cli.retain(group, stages, records, failure)["state"] == "regression"
