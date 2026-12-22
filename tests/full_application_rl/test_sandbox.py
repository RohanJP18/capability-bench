import pytest

from experiments.full_application_rl import sandbox as s


def test_payload():
    with pytest.raises(ValueError):
        s.execute({"../bad": "input"}, "test", [])
    for v in ["--network=none", "--read-only", "--cap-drop=ALL", "--pull=never"]:
        assert v in s.flags()
    assert not any(c.startswith("-v") for c in s.flags())


def test_json():
    assert s.score([1, 2], "1\n2\n") == 1
    for msg in ["1", "1\n2.0", "true\n2", "NaN\n2", "1\n2\n{}", "1\n2\n\n"]:
        assert s.score([1, 2], msg) == 0
    assert s.score([{"a": 2}], '{"a":1,"a":2}') == 0
