import pytest

from experiments.capability_training import pilot as p


def test_actions():
    files = {"a.py": "one\ntwo\n", "b.py": "pass\n"}
    assert p.apply(files, '[["a.py","one","fixed"]]') == {"a.py": "fixed\ntwo\n"}
    for invalid in [
        "[]",
        '[["../x","a","x"]]',
        '[["b.py","","z"]]',
        '[["a.py","o",""]]',
        '[["a.py","one","foo"],["x","y","z"]]',
        "{}",
        "not json",
    ]:
        with pytest.raises(ValueError):
            p.apply(files, invalid)
    assert files["a.py"] == "one\ntwo\n"


def test_precommit(tmp_path):
    with p.Ledger(tmp_path) as db:
        db.start("o1", "openai", "a", 0.5)
        with pytest.raises(ValueError):
            db.start("o1", "openai", "a", 0.5)
        with pytest.raises(ValueError):
            db.start("o2", "openai", "a", 4.75)
    with p.Ledger(tmp_path) as db:
        with pytest.raises(ValueError):
            db.start("o1", "openai", "a", 0.5)
        db.finish("o1", {"reward": None, "status": "network"})
        with pytest.raises(ValueError):
            db.finish("o1", {})
