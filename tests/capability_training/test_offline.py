import pytest

from experiments.capability_training.verification import offline as of


def test_token_overlap():
    train = [dict(files={"x.py": "if x>2: return True\n"}, new="return 1+2", old="return 2")]
    test = [dict(id="t", new="return 1 + 2", old="return False", alternate="return 4")]
    assert of.overlap(train, test) == {"new": ["t"], "old": [], "alternate": []}
    test[0].update(new="return 1-2")
    assert not any(of.overlap(train, test).values())


def test_unapproved(tmp_path):
    x = tmp_path / "local.env"
    x.write_bytes(b"test")
    with pytest.raises(ValueError):
        of.accept_path(x)
    for s in [
        "../secret.py",
        "user.profile",
        "/model.bin",
        "tests/.env",
        "tests/private.key",
        "C:\\secret.sqlite",
        "tmp/x.pyc",
    ]:
        with pytest.raises(ValueError):
            of.accept_path(of.Path(s))
    of.accept_path(of.Path("tests/test_foo.py"))


def test_portable_rejects_fabricated_traces():
    with pytest.raises(ValueError):
        of.roster([])


def test_repeat():
    sample = dict(id="A", line="x", grade_key="a", reward=0, reason="candidate_exit")
    receipt = dict(sample, match=True, from_cache=False)
    of.recheck([sample, sample], [receipt])
    for bad in [
        [],
        [dict(receipt, reason="format")],
        [dict(receipt, from_cache=True)],
        [receipt, receipt],
    ]:
        with pytest.raises(ValueError):
            of.recheck([sample], bad)
