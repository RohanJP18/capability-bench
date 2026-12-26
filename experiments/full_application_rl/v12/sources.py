"""Read-only acquisition of pinned upstream trees. No host imports or archive extraction."""

import hashlib
import io
import json
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path("results/full-application-rl/v12")
REPOS = {
    "boltons": (
        "mahmoud/boltons",
        "3970a80f63807392e512340c25dc2db473bcba70",
        "4aa77cddb5d06def130df6f09aefab4018fa487c",
        "tests/test_iterutils.py",
    ),
    "more": (
        "more-itertools/more-itertools",
        "5d946b3590bfe92f1465c1b9b9830dd434745c84",
        "f51a53bfd2fe9504063a33ef5f4a73e30d82d0e2",
        "tests/test_more.py",
    ),
    "humanize": (
        "python-humanize/humanize",
        "073a00b4cae648cb79e494eefb0389f5b038ffce",
        None,
        "tests/test_number.py",
    ),
    "inflection": (
        "jpvanhal/inflection",
        "b00d4d348b32ef5823221b20ee4cbd1d2d924462",
        None,
        "test_inflection.py",
    ),
    "toolz": (
        "pytoolz/toolz",
        "07f30a9c75e07a4b7095d0ec93ba4e963504f259",
        None,
        "toolz/tests/test_itertoolz.py",
    ),
}
TREES = {
    "073a00b4": "27d6c83466f6e62d678ecdb4018c2001456b893b9f9cda2056a296f3d036f6d5",
    "07f30a9c": "6855ab50c4570600729d09b751eb3981cc2c600707edd770d81b7cf4a539a1e9",
    "3970a80f": "4a595e4296647e9a1726c8c9c02665470db3bb6425d637dde2ae91e580df5a63",
    "4aa77cdd": "0f00b771a3cdbd74ca3afa7972850430c4a2ad1d9e0a60c15e85bb3dbdcd2962",
    "5d946b35": "1abf37d3097326b3f932c8c1947c3dc82d287d24f2fa22a06be8f6be41f7b02e",
    "b00d4d34": "459e2b5d23c9f0dbb7bc65bba14b496f0cfec449df233dadd5ba6cad861a771a",
    "f51a53bf": "5ccba869a6d83ca9bd2c56bfefda247363e402c2d9013431a41698e803b10933",
}
WHEELS = {
    "nose/1.3.7": "9ff7c6cc443f8c51994b34a667bbcf45afd6d945be7477b52e97516fd17c53ac",
    "ply/3.11": "096f9b8350b65ebd2fd1346b12452efe5b9607f7482813ffca50c22722a807ce",
    "pytest/8.3.5": "c69214aa47deac29fad6c2a4f590b9c4a9fdb16a403176fe154b79c0b4d4d820",
    "pluggy/1.5.0": "44e1ad92c8ca002de6377e165f3e0f1be63266ab4d554740532335b9d75ea669",
    "packaging/24.2": "09abb1bccd265c01f4a3aa3f7a7db064b36514d2cba19a2f694fe6150451a759",
    "iniconfig/2.0.0": "b6a85871a79d2e3b22d2d1b94ac2824226a63c6b741c88f7ae975f18b6778374",
}

# Only for H snapshots whose upstream acceptance suite includes property tests.
# Keep the original environment and its identity unchanged for other callers.
PROPERTY_WHEELS = {
    "hypothesis/6.151.9": "7b7220585c67759b1b1ef839b1e6e9e3d82ed468cfc1ece43c67184848d7edd9",
    "sortedcontainers/2.4.0": "a163dcaede0f1c021485e957a39245190e74249897e2ae4b2aa38595db237ee0",
}


def dump(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def snapshot_id(value):
    return sha(dump(value).encode())


def valid(name):
    return (
        bool(name)
        and not any(part in ("", ".", "..") for part in name.split("/"))
        and not any(c in name for c in "\\:\x00\n\r")
        and len(name) < 250
    )


def extract(blob):
    tree = {}
    total = 0
    with tarfile.open(fileobj=io.BytesIO(blob)) as archive:
        for member in archive:
            if not member.isfile():
                continue
            name = member.name.partition("/")[2]
            if not valid(name) or name in tree:
                raise ValueError("invalid upstream path")
            if not (
                name.endswith(".py")
                or name.lower().startswith(("license", "licence", "copying", "notice"))
            ):
                continue
            total += member.size
            if total > 12_000_000 or len(tree) >= 2000:
                raise ValueError("source limit")
            tree[name] = archive.extractfile(member).read().decode("utf-8")
    return tree


def download(url):
    with urllib.request.urlopen(url, timeout=40) as f:
        data = f.read(25_000_001)
        if len(data) > 25_000_000:
            raise ValueError("archive limit")
        return data


def get(name, fixed=False, fetch=False):
    repo, base, fix, _ = REPOS[name]
    commit = fix if fixed else base
    if not commit:
        raise ValueError("no historical fix")
    path = ROOT / "upstream" / (commit + ".tgz")
    if fetch and not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        blob = download(f"https://codeload.github.com/{repo}/tar.gz/{commit}")
        extract(blob)
        path.write_bytes(blob)
    blob = path.read_bytes()
    tree = extract(blob)
    if snapshot_id(tree) != TREES[commit[:8]]:
        raise ValueError("tree does not match the reviewed snapshot")
    lock = path.with_suffix(".lock.json")
    rec = dict(
        repository=repo,
        commit=commit,
        archive=sha(blob),
        tree=snapshot_id(tree),
        licenses=[
            f for f in tree if f.lower().startswith(("license", "licence", "copying", "notice"))
        ],
    )
    if fetch and not lock.exists():
        lock.write_text(dump(rec))
    if json.loads(lock.read_text()) != rec:
        raise ValueError("source digest mismatch")
    return tree


def deps(fetch=False, *, property_tests=False):
    files = {}
    wheels = WHEELS | PROPERTY_WHEELS if property_tests else WHEELS
    for name, digest in wheels.items():
        path = ROOT / "upstream" / (digest + ".whl")
        if fetch and not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            rows = json.loads(download(f"https://pypi.org/pypi/{name}/json"))["urls"]
            url = next(
                r["url"]
                for r in rows
                if r["digests"]["sha256"] == digest
                and r["url"].startswith("https://files.pythonhosted.org/")
            )
            data = download(url)
            if sha(data) != digest:
                raise ValueError("download digest mismatch")
            path.write_bytes(data)
        data = path.read_bytes()
        if sha(data) != digest:
            raise ValueError("dependency digest mismatch")
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for entry in z.namelist():
                if valid(entry) and not entry.endswith("/"):
                    files["deps/" + entry] = z.read(entry)
    return files


if __name__ == "__main__":
    for key, (_, _, change, suite) in REPOS.items():
        for flag in range(1 + bool(change)):
            tree = get(key, flag, True)
            print(
                key,
                flag,
                len(tree),
                suite in tree,
                [n for n in tree if "test_" in n][:6],
                flush=True,
            )
    print("dependency files", len(deps(True)))
