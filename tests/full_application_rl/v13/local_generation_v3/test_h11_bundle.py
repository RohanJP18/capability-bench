import io
import zipfile

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject
from tools import lg3_h11_bundle as bundle


def test_production_only_download():
    task = dict(
        arm="preview",
        id="c" * 64,
        origin="upstream/project",
        starter={"lib/value.py": b"x = 1\n"},
        reference={"lib/value.py": b"NEVER_EXPORT"},
        suite={"tests/test_it.py": b"PRIVATE"},
        prompt="fix value",
        roots=["lib"],
    )
    solution = dict(
        terminal="submitted", code={"lib/value.py": b"x = 2\n"}, calls=[{"results": "RAW"}]
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        bundle.add(archive, 1, task, [solution], b"License text")
    with zipfile.ZipFile(buf) as archive:
        assert archive.read("task-01/starter/lib/value.py") == b"x = 1\n"
        assert b"+x = 2" in archive.read("task-01/attempt-01.patch")
        assert archive.read("task-01/LICENSE") == b"License text"
        assert archive.read("task-01/request.txt") == task["prompt"].encode()
        all_bytes = b"".join(archive.read(p) for p in archive.namelist())
        assert not any(x in all_bytes for x in (b"RAW", b"PRIVATE", b"NEVER_EXPORT"))
    with zipfile.ZipFile(io.BytesIO(), "w") as archive, pytest.raises(Reject):
        bundle.add(archive, 1, dict(task, arm="filtered"), [solution], b"License text")
    with zipfile.ZipFile(io.BytesIO(), "w") as archive, pytest.raises(Reject):
        bundle.add(archive, 1, dict(task, prompt="hidden test data"), [solution], b"License text")


def test_h10_never_leaves_local_checkout(tmp_path):
    with pytest.raises(Reject):
        bundle.publish(tmp_path, "sample", None, {"config": {"source": "h10"}}, [], {})
    assert not list(tmp_path.iterdir())
