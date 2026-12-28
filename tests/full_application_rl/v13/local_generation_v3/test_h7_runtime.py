"""Locked guest environments for diagnostic source verification."""

import io
import zipfile

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject, digest
from tools import lg3_h7_runtime as runtime


def wheel(name):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr(name, b"pass")
    return data.getvalue()


def test_byte_pins_and_no_project_shadowing():
    raw = wheel("toml/__init__.py")
    assert runtime.unpack(raw, digest(raw), "toml") == {"_property/toml/__init__.py": b"pass"}
    with pytest.raises(Reject):
        runtime.unpack(raw + b"x", digest(raw), "toml")
    for path in (
        "../escape.py",
        "build/__init__.py",
        "source.py",
        "toml/../../a.py",
        "toml/init.pth",
    ):
        raw = wheel(path)
        with pytest.raises(Reject):
            runtime.unpack(raw, digest(raw), "toml")


def test_aggregate_by_first_endpoint_without_losing_attempts():
    rows = [dict(candidate_index=i, origin="pypa/build", fix=str(i)) for i in range(1, 6)]
    req = [
        dict(positions=ids, state="reference_failed", stages=[dict(commit="1")])
        for ids in [[1, 2, 3], [1, 3, 4], [1, 4, 5]]
    ]
    requests = runtime.requests(rows, req)
    assert len(requests) == 1 and requests[0]["positions"] == [1]
    assert requests[0]["affected"] == [[1, 2, 3], [1, 3, 4], [1, 4, 5]]
    req[0]["stages"][0]["commit"] = "2"
    with pytest.raises(Reject):
        runtime.requests(rows, req)


def test_no_automatic_download_without_flag(tmp_path):
    with pytest.raises(FileNotFoundError):
        runtime.support(tmp_path, fetch=False)
