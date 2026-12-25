import pytest

from experiments.full_application_rl.v12 import provision as p


def test_key_commits_build_and_every_dependency():
    a = p.identity({"x": b"a", "y": b"b"}, "FROM test")
    assert a == p.identity({"y": b"b", "x": b"a"}, "FROM test")
    assert a != p.identity({"x": b"a", "y": b"x"}, "FROM test")
    assert a != p.identity({"x": b"a", "y": b"b"}, "FROM changed")


def test_refuse_unreviewed_or_invalid_paths():
    with pytest.raises(ValueError):
        p.execute({"x.py": "demo"}, "print(1)", permit="bad")
    with pytest.raises(ValueError):
        p.seal({"../x": "oops"}, "pass")


def test_registry_conflict(tmp_path):
    db = p.database(tmp_path)
    p.persist(db, "build", "1", {"image": "a"})
    p.persist(db, "build", "1", {"image": "a"})
    with pytest.raises(ValueError):
        p.persist(db, "build", "1", {"image": "b"})
    db.close()


def test_tampered_submission_does_not_reach_grader():
    for bad in ({"app.py": "new", "tests/fake.py": "ok"}, {"app.py": "bad"}, {}):
        with pytest.raises(ValueError):
            p.reconstruct(bad)
    assert p.reconstruct({"app.py": "new"}) == {"tests/fake.py": "original", "app.py": "new"}


def test_reviewed_session_bounds():
    with pytest.raises(ValueError):
        p.ReplayEpisode("not a registered scenario")
    scenario = p.ReplayEpisode("duration locale propagation", steps=2)
    assert set(scenario.reset()) == {
        "task",
        "repository",
        "requirement",
        "fixtures",
        "source",
        "paths",
    }
    with pytest.raises(ValueError):
        scenario.step("edit", [["intcomma", "return", "unsafe"]])
    with pytest.raises(ValueError):
        scenario.step("shell")
    with pytest.raises(ValueError):
        scenario.step("test")
    scenario.reset()
    assert scenario.left == 2
