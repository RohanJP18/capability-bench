"""Offline tests. No imported or executed third-party programs."""

import json
from pathlib import Path

import pytest

from experiments.capability_training.training import public_data as public

PATCH = """From aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa Mon Sep 17 00:00:00 2001
Subject: [PATCH 1/1] [3.2.x] Fixed #42 -- Handled the first item correctly.

diff --git a/django/example.py b/django/example.py
--- a/django/example.py
+++ b/django/example.py
@@ -2,6 +2,6 @@
 def first(items):
     if not items:
         return None
-    return items[1]
+    return items[0]
\x20
 # end
diff --git a/tests/test_example.py b/tests/test_example.py
--- a/tests/test_example.py
+++ b/tests/test_example.py
@@ -1 +1 @@
-print(1)
+print(0)
"""
SOURCE = b"""raise RuntimeError('must not execute')
def first(items):
    if not items:
        return None
    return items[0]

# end
"""


def test_public_projection_and_line_replacement():
    (edit,) = public.candidates(PATCH)
    assert edit["line"] == 5
    row = public.materialize(edit, SOURCE)
    assert row["target"] == "example.py"
    assert row["split"] == "train"
    assert row["new"] == "return items[0]"
    context = row["files"]["example.py"]
    assert "return items[0]" not in context
    assert context.replace(row["old"], row["new"]).encode() == SOURCE


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("Fixed #42", "Refactored"),
        ("Handled", "Fixed security issue and handled"),
        ("tests/test_example.py", "django/second.py"),
        ("return items[0]", "return items[1] # same AST"),
        ("return items[0]", "return items[0]\n+    pass"),
        ("return items[0]", "return items["),
        ("return items[0]", " return items[0]"),
        ("Handled", "Use return items[0]. Handled"),
    ],
)
def test_reject_invalid_candidates(before, after):
    assert not list(public.candidates(PATCH.replace(before, after)))


def test_reject_inconsistent_source():
    (edit,) = public.candidates(PATCH)
    with pytest.raises(ValueError, match="upstream patch"):
        public.materialize(edit, SOURCE.replace(b"items[0]", b"items[3]"))
    assert public.materialize(edit, SOURCE + b"def other(items):\n    return items[1]\n") is None
    assert public.materialize(edit, SOURCE + b"def other(items):\n    return items[0]\n") is None
    assert public.materialize(edit, SOURCE + b"if (:\n") is None


def test_reject_expression_fragment():
    (edit,) = public.candidates(PATCH)
    edit.update(before="    index=1,", after="    index=0,")
    source = b"\n\n\nfetch(\n    index=0,\n)\n# end\n"
    assert public.materialize(edit, source) is None


@pytest.fixture
def snapshot(monkeypatch):
    """Independently pin a tiny test corpus, never require local run artifacts."""
    (edit,) = public.candidates(PATCH)
    row = public.materialize(edit, SOURCE)
    evidence = dict(**edit, sha256=public.digest(SOURCE))
    data = {
        "control": public.encode([row]),
        "evidence": public.encode([evidence]),
    }
    metadata = {"accepted": 1}
    files = {}
    for name, payload in data.items():
        files[f"{name}.jsonl"] = payload
        metadata[name + "_sha256"] = public.digest(payload)
    manifest = json.dumps(metadata).encode()
    files["manifest.json"] = manifest
    files["LICENSE"] = b"notice"
    monkeypatch.setattr(Path, "read_bytes", lambda path: files[path.name])
    monkeypatch.setattr(public, "MANIFEST_SHA", public.digest(manifest))
    monkeypatch.setattr(public, "LICENSE_SHA", public.digest(b"notice"))
    return files


@pytest.mark.parametrize("name", ["manifest.json", "LICENSE", "control.jsonl", "evidence.jsonl"])
def test_offline_validation_detects_tampering(snapshot, name):
    assert public.validate()[0]["id"] == "django-42"
    snapshot[name] = b"changed"
    with pytest.raises(ValueError):
        public.validate()
