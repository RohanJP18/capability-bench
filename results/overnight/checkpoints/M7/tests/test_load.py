import json

from capability_bench.performance.load_test import catalog, exercise


def test_small_matrix(tmp_path):
    path, n = catalog(tmp_path, 5)
    exercise(tmp_path, path, n, 2, 1)
    exercise(tmp_path, path, n, 2, 1, True)
    row = json.loads((tmp_path / "run-tasks-5-2-1-replay.json").read_text())
    assert row["stats"]["skipped"] == 5 and row["counts"]["attempts"] == n
