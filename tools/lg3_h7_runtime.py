"""Recheck blocked first endpoints using pinned pure Python inputs in the offline V12 guest."""

import argparse
import io
import json
import sqlite3
import zipfile
from collections import defaultdict
from contextlib import closing

from experiments.full_application_rl.v12 import sandbox, sources
from experiments.full_application_rl.v13.local_generation_v3 import (
    decode,
    digest,
    h7_series,
    key,
    require,
)
from tools import lg3_h7_interactions as search
from tools import lg3_h_runtime as runtime
from tools.lg3_h7 import ROOT, _pool

BASE = ROOT / "h-v7" / "interactions" / "contiguous" / "all-windows"
EDITION = "ded457f90fee0bf07cdf0b55578af1850de184dd29757c6a305a313f425d0f2f"
PINS = {
    "pep517": ("0.13.1", "31b206f67165b3536dd577c5c3f1518e8fbaf38cbc57efff8369a392feff1721"),
    "pyproject-hooks": (
        "1.2.0",
        "9e5c6bfa8dcc30091c74b0cf803c81fdd29d94f01992a7707bc97babb1141913",
    ),
    "toml": ("0.10.2", "806143ae5bfb6a3c6e736a764057db0e6a0e05e338b5630894a5f779cabb4f9b"),
    "tomli": ("2.2.1", "cb55c73c5f4408779d0cf3eef9f762b9c9f147a77de7b258bef0a5628adc85cc"),
}


def unpack(raw, sha, name):
    require(digest(raw) == sha, "changed guest package")
    inputs = {}
    size = 0
    with zipfile.ZipFile(io.BytesIO(raw)) as wheel:
        for entry in wheel.infolist():
            if entry.is_dir():
                continue
            path = entry.filename
            target = "_property/" + path
            size += entry.file_size
            require(
                sources.valid(path)
                and target not in inputs
                and size <= 4 << 20
                and not path.endswith((".pth", ".so", ".dylib"))
                and (
                    path.startswith(name + "/")
                    or (
                        path.startswith(name + "-")
                        and path.partition("/")[0].endswith(".dist-info")
                    )
                ),
                "unsafe package",
            )
            inputs[target] = wheel.read(entry)
    require("_property/" + name + "/__init__.py" in inputs, "incomplete guest package")
    return inputs


def support(root, *, fetch=False):
    files = {}
    for name, (version, sha) in PINS.items():
        path = root / (sha + ".whl")
        if fetch and not path.exists():
            url = f"https://pypi.org/pypi/{name}/{version}/json"
            links = [
                item["url"]
                for item in json.loads(sources.download(url))["urls"]
                if item["digests"]["sha256"] == sha
                and item["url"].startswith("https://files.pythonhosted.org/")
                and item["filename"].endswith("none-any.whl")
            ]
            require(len(links) == 1, "missing locked guest wheel")
            raw = sources.download(links[0])
            unpack(raw, sha, name.replace("-", "_"))
            with path.open("xb") as stream:
                stream.write(raw)
        files.update(unpack(path.read_bytes(), sha, name.replace("-", "_")))
    return files


def requests(rows, results):
    groups = defaultdict(list)
    for result in results:
        if result["state"] != "reference_failed":
            continue
        i = result["positions"][0]
        first = rows[i - 1]
        require(
            first["candidate_index"] == i
            and len(result["stages"]) == 1
            and result["stages"][0]["commit"] == first["fix"],
            "unbound failure",
        )
        if first["origin"] in ("pypa/build", "tox-dev/filelock"):
            groups[i].append(result["positions"])
    return [
        dict(positions=[i], group=[rows[i - 1]], affected=affected)
        for i, affected in sorted(groups.items())
    ]


def run(*, replay, fetch):
    root = BASE / "runtime"
    if not replay:
        root.mkdir(mode=0o700, exist_ok=True)
    path = BASE / "interaction.sqlite"
    failures = []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for i, edition, body, checksum in db.execute("select * from records order by id"):
            require(
                edition == EDITION and i == len(failures) and digest(body) == checksum, "bad input"
            )
            failures.append(decode(body))
    require(len(failures) == 287, "incomplete search")
    rows, _ = _pool(ROOT / "h-v5" / "pool1")
    rows.sort(key=lambda r: r["candidate_index"])
    require(
        key("h7-input", rows)
        == decode((BASE.parent.parent / "private.json").read_bytes())["stream"],
        "changed sources",
    )
    queue = requests(rows, failures)
    cache = h7_series._CACHE / "continuation"
    extras = support(root, fetch=fetch)
    modules = runtime.bundle("tox-dev/filelock", cache)
    builder = extras | {p: b for p, b in modules.items() if p.startswith("_property/pytest_mock")}
    resources = {}
    for job in queue:
        row = job["group"][0]
        plugins = ["pytest_mock"]
        if row["origin"] == "pypa/build":
            files = builder
        else:
            plugins = list(runtime.PLUGINS[row["origin"]])
            _, raw = runtime.version(row, cache)
            files = modules | {runtime.VERSIONS[row["origin"]]: raw}
        resources[row["candidate_index"]] = files
        job.update(
            package=key("h7-guest", {k: digest(b) for k, b in files.items()}), plugins=plugins
        )

    def execute(job):
        return search.probe(job, support=resources[job["positions"][0]])

    return dict(
        affected=sum(len(r["affected"]) for r in queue),
        endpoints=len(queue),
        **search.evaluate(root, queue, sandbox.image_id(), None if replay else execute),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "replay"))
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    require(not args.fetch or args.action == "run", "no downloads on replay")
    print(json.dumps(run(replay=args.action == "replay", fetch=args.fetch), indent=2))
