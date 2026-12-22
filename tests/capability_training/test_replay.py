import pytest

from experiments.capability_training import replay


def test_staging(tmp_path):
    assert not any(
        p.name in {"study.sqlite", "grades.sqlite", "freeze-test.json"} or "adapters" in p.parts
        for p in replay.inputs()
    )
    with pytest.raises(FileExistsError):
        replay.stage(tmp_path)
    assert not any(tmp_path.iterdir())
