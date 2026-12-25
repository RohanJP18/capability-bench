import io
import tarfile

import pytest

from experiments.full_application_rl.v12.sources import REPOS, extract, snapshot_id


def archive(*names):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as t:
        for name in names:
            entry = tarfile.TarInfo("upstream/" + name)
            entry.size = 2
            t.addfile(entry, io.BytesIO(b"ok"))
    return data.getvalue()


def test_import():
    assert len(REPOS) >= 5
    source = extract(archive("src/main.py", "LICENSE", ".github/ignore.yml"))
    assert source == {"src/main.py": "ok", "LICENSE": "ok"}
    assert snapshot_id(source) == snapshot_id(dict(reversed(source.items())))
    assert snapshot_id(source) != snapshot_id({"src/main.py": "no"})
    for names in [("../escape.py",), ("a.py", "a.py"), (r"..\a.py",)]:
        with pytest.raises(ValueError):
            extract(archive(*names))
