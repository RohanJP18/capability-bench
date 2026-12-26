"""Pinned, offline project environments for historical discovery only."""

import io
import json
import re
import zipfile
from pathlib import Path

from experiments.full_application_rl.v12 import sandbox, sources
from experiments.full_application_rl.v13.local_generation import sources as history
from experiments.full_application_rl.v13.local_generation_v3 import (
    digest,
    h5_validation,
    key,
    require,
    valid_id,
)

LOCK = Path(__file__).with_suffix(".json")
PINS = json.loads(LOCK.read_bytes())
MODULES = {
    "tox-dev/filelock": (
        "pytest pluggy pygments pytest-asyncio pytest-timeout pytest-mock typing-extensions"
    ),
    "python-hyper/hyper-h2": "hpack hyperframe hypothesis sortedcontainers",
    "encode/httpcore": (
        "h2 h11 hyperframe hpack certifi anyio attrs trio outcome "
        "sortedcontainers sniffio idna typing-extensions pytest-trio"
    ),
    "build": "vcs-versioning packaging",
}
VERSIONS = {
    "tox-dev/filelock": "src/filelock/version.py",
    "python-hyper/hyper-h2": "src/h2/_version.py",
}
PLUGINS = {
    "tox-dev/filelock": ("pytest_asyncio.plugin", "pytest_timeout", "pytest_mock"),
    "python-hyper/hyper-h2": (),
    "encode/httpcore": ("anyio.pytest_plugin", "pytest_trio.plugin"),
}
BUILDER = """
import json,sys,pathlib
sys.path.insert(0,'/work/_builder')
from vcs_versioning import Configuration
from vcs_versioning._scm_version import meta
from vcs_versioning._version_schemes import format_version
from vcs_versioning._dump_version import dump_version
tag,distance,node=sys.argv[1].rsplit('-',2)
scm=meta(tag,distance=int(distance),node=node,config=Configuration())
dump_version('/work',format_version(scm),'generated.py',scm_version=scm)
print(json.dumps(pathlib.Path('/work/generated.py').read_text()))
"""


def prepare(cache, fetch):
    """Only fetch registered, hash-pinned wheels. No installation on the host."""
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name, pin in PINS.items():
        sha = pin["sha256"]
        require(valid_id(sha) and re.fullmatch(r"[a-z0-9-]+", name))
        path = cache / (sha + ".whl")
        if not path.exists():
            known = sources.ROOT / "upstream" / path.name
            if known.exists():
                raw = known.read_bytes()
            else:
                require(fetch, "missing locked wheel")
                version = pin["version"]
                require(re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", version))
                url = f"https://pypi.org/pypi/{name}/{version}/json"
                urls = [
                    a["url"]
                    for a in json.loads(sources.download(url))["urls"]
                    if a["digests"]["sha256"] == sha
                    and a["url"].startswith("https://files.pythonhosted.org/")
                    and a["filename"].endswith("none-any.whl")
                ]
                require(len(urls) == 1, "unavailable pure wheel")
                raw = sources.download(urls[0])
            require(digest(raw) == sha, "bad locked wheel")
            with path.open("xb") as sink:
                sink.write(raw)
        require(digest(path.read_bytes()) == sha, "bad locked wheel")


def bundle(profile, cache):
    prefix = "_builder/" if profile == "build" else "_property/"
    files = {}
    size = 0
    for name in MODULES[profile].split():
        sha = PINS[name]["sha256"]
        raw = (cache / (sha + ".whl")).read_bytes()
        require(digest(raw) == sha, "changed wheel")
        with zipfile.ZipFile(io.BytesIO(raw)) as wheel:
            for entry in wheel.infolist():
                if entry.is_dir():
                    continue
                dest = prefix + entry.filename
                size += entry.file_size
                require(
                    sources.valid(entry.filename)
                    and sources.valid(dest)
                    and dest not in files
                    and size <= 32 << 20,
                    "unsafe wheel contents",
                )
                files[dest] = wheel.read(entry)
    return files


def version(row, cache):
    """Build only the declared SCM module. No historical package setup code runs."""
    parent = row["parent"]
    require(history.OID.fullmatch(parent))
    tag = (
        history._git(
            history.repo(row["origin"]), "describe", "--tags", "--long", "--abbrev=12", parent
        )
        .decode()
        .strip()
    )
    require(
        re.fullmatch(r"v?\d+(?:\.\d+){1,3}-\d+-g[0-9a-f]{12,40}", tag)
        and parent.startswith(tag.rsplit("-g", 1)[1]),
        "unsupported parent tag",
    )
    source = json.loads(sandbox.run(bundle("build", cache), BUILDER, args=[tag]))
    require(isinstance(source, str) and 0 < len(source) < 16384, "bad version output")
    return tag, source.encode()


def prepare_task(row, task, cache):
    origin = row["origin"]
    require(task["source"]["origin"] == origin and task["task_id"] == row["task_id"])
    extra = bundle(origin, cache)
    tag = None
    if origin in VERSIONS:
        tag, extra[VERSIONS[origin]] = version(row, cache)
    for name in ("starter_files", "reference_files", "test_support_files"):
        require(not extra.keys() & task[name].keys(), "support collides with original tree")
    prepared = dict(task, test_support_files={**task["test_support_files"], **extra})
    identity = key(
        "h6-native-environment",
        [
            origin,
            tag,
            list(PLUGINS[origin]),
            sandbox.image_id(),
            digest(h5_validation._WORKER.encode()),
            {n: digest(b) for n, b in extra.items()},
        ],
    )
    return prepared, identity


def arguments(task):
    plugins = PLUGINS[task["source"]["origin"]]
    return [a for name in plugins for a in ("-p", name)] + task["source"]["acceptance_test_paths"]
