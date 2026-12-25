import ast

import pytest

from experiments.full_application_rl.v12.generation import compose, normalized, splice


def test_scope_and_ast():
    src = "def f(n):\n    return n+1\n\ndef g(n):\n    return n+1\n"
    edit = splice(src, "f", "n+1", "n-1")
    assert "n-1" in edit and edit.count("n+1") == 1
    assert normalized(edit) == normalized(ast.unparse(ast.parse(edit)))
    for old, new in [("bad", "ok"), ("n+1", "("), ("n+1", "n+1")]:
        with pytest.raises(ValueError):
            splice(src, "f", old, new)


def test_join():
    left = {"repo": "a", "functions": ["f"], "id": "x", "failed": ["1"]}
    right = {"repo": "a", "functions": ["g"], "id": "y", "failed": ["2"]}
    assert len(list(compose([left, right]))) == 1
    for change in ({"repo": "b"}, {"failed": ["1"]}, {"functions": ["f"]}):
        assert not list(compose([left, {**right, **change}]))
