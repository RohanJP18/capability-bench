import pytest

from experiments.capability_training.training.records import Study


def test_store(tmp_path):
    with Study(tmp_path) as db:
        db.claim("demo", {"seed": 1})
        with pytest.raises(ValueError):
            db.claim("demo", {"seed": 1})
        with pytest.raises(ValueError):
            db.commit("unknown", {})
        db.commit("demo", {"rows": [{"reward": 1}]})
        with pytest.raises(ValueError):
            db.commit("demo", {})
    with Study(tmp_path) as db:
        assert db.read("demo")["rows"][0]["reward"] == 1
        assert db.done("demo")
        db.db.execute("update jobs set result='{}'")
        with pytest.raises(ValueError):
            db.read("demo")
