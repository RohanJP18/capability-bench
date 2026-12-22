import pytest

from experiments.full_application_rl.v10 import __main__ as cli


@pytest.mark.parametrize(
    "cmd", ["prepare", "validate", "profile", "train", "evaluate", "regrade", "audit", "bundle"]
)
def test_stages_have_distinct_modules_and_functions(cmd):
    fn = cli.resolve(cmd)
    assert callable(fn)
    assert fn.__module__.startswith("experiments.full_application_rl.v10.")


def test_unknown_stages_stopped():
    with pytest.raises(ValueError):
        cli.resolve("upload")
