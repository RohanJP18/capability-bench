"""No-checkout Git intake. Discovery pins are independent of the original V13 roster."""

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from ..history import _git, _objects

ROOT = Path(__file__).resolve().parents[4] / "results/full-application-rl/v13/local-generation-v1"
OPEN = [
    {
        "origin": "hukkin/tomli",
        "revision": "43a86ade8b795c6ef9b4ec53372a607cd1ed426f",
        "license": "LICENSE",
        "roots": ["src/tomli"],
        "suite": ["tests/test_error.py"],
    },
    {
        "origin": "jmespath/jmespath.py",
        "revision": "2812594e69d43098ef60f81f4efc404c071b0418",
        "license": "LICENSE",
        "roots": ["jmespath"],
        "suite": [
            "tests/test_custom_functions.py",
            "tests/test_functions.py",
            "tests/test_lexer.py",
            "tests/test_parser.py",
            "tests/test_search.py",
        ],
    },
    {
        "origin": "pallets/click",
        "revision": "656c391b60c93f2cb052967f7e9c66a8d678900d",
        "license": "LICENSE.txt",
        "roots": ["src/click"],
        "suite": [
            "tests/test_defaults.py",
            "tests/test_formatting.py",
            "tests/test_normalization.py",
            "tests/test_parser.py",
        ],
    },
    {
        "origin": "pallets/markupsafe",
        "revision": "4e111271b1494995708a9e878a10829b5e10c7ba",
        "license": "LICENSE.txt",
        "roots": ["src/markupsafe"],
        "suite": ["tests/test_escape.py", "tests/test_markupsafe.py"],
    },
    {
        "origin": "pypa/packaging",
        "revision": "51b50e70b51e377dd3f3de6eb32abffb73918c67",
        "license": "LICENSE",
        "roots": ["src/packaging"],
        "suite": ["tests/test_utils.py", "tests/test_requirements.py"],
    },
    {
        "origin": "pytest-dev/iniconfig",
        "revision": "3ea727eafdc787a008a9ba5f481abd4623607941",
        "license": "LICENSE",
        "roots": ["src/iniconfig"],
        "suite": ["testing/test_iniconfig.py"],
    },
    {
        "origin": "python-hyper/h11",
        "revision": "db194cfc436a6f803cc5f0640029f5453d025f0e",
        "license": "LICENSE.txt",
        "roots": ["h11"],
        "suite": [
            "h11/tests/test_receivebuffer.py",
            "h11/tests/test_events.py",
            "h11/tests/test_headers.py",
            "h11/tests/test_state.py",
            "h11/tests/test_util.py",
            "h11/tests/test_io.py",
        ],
    },
    {
        "origin": "python-validators/validators",
        "revision": "22786cc6e7283a0fa452c179797e447f798db9f0",
        "license": "LICENSE.txt",
        "roots": ["src/validators"],
        "suite": [
            "tests/test_between.py",
            "tests/test_length.py",
            "tests/test_slug.py",
            "tests/test_cron.py",
        ],
    },
    {
        "origin": "tartley/colorama",
        "revision": "841634ed2a0da5d5ac2d867db533da8131266cb2",
        "license": "LICENSE.txt",
        "roots": ["colorama"],
        "suite": ["colorama/tests/ansi_test.py", "colorama/tests/ansitowin32_test.py"],
    },
    {
        "origin": "tkem/cachetools",
        "revision": "e1d6511a04d61a819c61691965b5bbdc7511418c",
        "license": "LICENSE",
        "roots": ["src/cachetools"],
        "suite": [
            "tests/test_cache.py",
            "tests/test_fifo.py",
            "tests/test_func.py",
            "tests/test_keys.py",
            "tests/test_lfu.py",
            "tests/test_lru.py",
            "tests/test_rr.py",
            "tests/test_ttl.py",
            "tests/test_tlru.py",
        ],
    },
    {
        "origin": "ubernostrum/webcolors",
        "revision": "0c51232c0afc0b2f68b56850a4b6aaf46cda9d0a",
        "license": "LICENSE",
        "roots": ["src/webcolors"],
        "suite": ["tests/test_conversion.py", "tests/test_html5.py", "tests/test_normalization.py"],
    },
]
H_SOURCE_POOL_PATH = Path(__file__).with_name("h_source_pool.json")
OID = re.compile("[a-f0-9]{40}")
HEX = re.compile("[a-f0-9]{64}")


def require(ok, why="invalid record"):
    if not ok:
        raise ValueError(why)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(obj):
    def check(x):
        if type(x) is str:
            x.encode()
        elif type(x) is list:
            for e in x:
                check(e)
        elif type(x) is dict:
            for k, v in x.items():
                require(type(k) is str)
                k.encode()
                check(v)
        else:
            require(type(x) in (int, bool, type(None)))

    check(obj)
    return json.dumps(
        obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def decode(raw):
    obj = json.loads(raw)
    require(encode(obj) == raw, "noncanonical JSON")
    return obj


def key(domain, value):
    return sha(encode(["lg1", domain, value]))


def safe(name):
    require(type(name) is str and 0 < len(name) < 250 and unicodedata.is_normalized("NFC", name))
    for part in name.split("/"):
        require(part and part[-1] not in ". " and part.casefold() != ".git")
        require(not re.search(r'[\x00-\x1f\\:*?"<>|]', part))
        require(
            not re.fullmatch(
                r"(aux|prn|con|nul|com[0-9¹²³]|lpt[0-9¹²³])", part.split(".")[0].rstrip(), re.I
            )
        )
    return name


def _h_catalog(document):
    require(
        type(document) is dict
        and set(document) == {"schema_version", "sources", "failed_registrations"}
        and type(document["schema_version"]) is int
        and document["schema_version"] == 1
        and type(document["sources"]) is list
        and type(document["failed_registrations"]) is list,
        "invalid H source catalog envelope",
    )
    names = {r["origin"].casefold().replace("/", "--") for r in OPEN}
    revisions = {r["revision"] for r in OPEN}
    fields = {"origin", "revision", "license", "license_spdx", "roots", "suite"}
    for group in ("sources", "failed_registrations"):
        rejected = group == "failed_registrations"
        expected = fields | {"registration_state", "reason"} if rejected else fields
        for row in document[group]:
            require(
                type(row) is dict
                and set(row) == expected
                and type(row["origin"]) is str
                and re.fullmatch(
                    r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9_.-]*", row["origin"]
                )
                and type(row["revision"]) is str
                and OID.fullmatch(row["revision"])
                and row["license_spdx"] in ("MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause")
                and safe(row["license"]).startswith("LICENSE")
                and type(row["roots"]) is list
                and row["roots"]
                and all(safe(root) for root in row["roots"])
                and row["suite"] == [],
                "invalid H source catalog row",
            )
            name = row["origin"].casefold().replace("/", "--")
            require(name not in names and row["revision"] not in revisions, "duplicate H source")
            names.add(name)
            revisions.add(row["revision"])
            if rejected:
                require(
                    row["registration_state"] == "excluded_by_source_reader"
                    and type(row["reason"]) is str
                    and row["reason"].strip(),
                    "invalid H source registration rejection",
                )
    return document["sources"], document["failed_registrations"]


H_EXTRA_SOURCES, H_FAILED_SOURCE_REGISTRATIONS = _h_catalog(
    json.loads(H_SOURCE_POOL_PATH.read_text(encoding="utf-8"))
)
H_SOURCE_POOL = OPEN + H_EXTRA_SOURCES


def regular(path):
    require(not path.is_symlink() and not path.is_junction(), "path redirect")
    return path


def repo(origin):
    require(origin in [x["origin"] for x in H_SOURCE_POOL], "outside development roster")
    return regular(regular(regular(ROOT) / "inputs") / (origin.replace("/", "--") + ".git"))


def entries(raw):
    paths = {}
    names = {}
    total = 0
    for row in raw.removesuffix(b"\0").split(b"\0"):
        stat, location = row.split(b"\t", 1)
        mode, kind, oid, size = stat.decode().split()
        require(mode in {"100644", "100755"} and kind == "blob" and OID.fullmatch(oid))
        name = safe(location.decode())
        prefix = ""
        for chunk in name.split("/"):
            prefix += chunk + "/"
            require(names.setdefault(prefix.casefold(), prefix) == prefix, "case alias")
        require(name not in paths and len(paths) < 20000)
        n = int(size)
        total += n
        require(0 <= n <= 16 << 20 and total <= 256 << 20, "large tree")
        paths[name] = (oid, n)
    return paths


def read_tree(p, revision):
    require(OID.fullmatch(revision))
    paths = entries(_git(p, "ls-tree", "-rlz", revision))
    batch = {}
    size = 0
    blobs = {}
    for oid, n in paths.values():
        if size + n > 16 << 20:
            blobs.update(_objects(p, list(batch), "blob"))
            batch = {}
            size = 0
        batch[oid] = n
        size += n
    blobs.update(_objects(p, list(batch), "blob"))
    manifest = []
    files = {}
    for name, (oid, n) in sorted(paths.items()):
        raw = blobs[oid]
        require(
            len(raw) == n
            and hashlib.sha1(b"blob " + str(n).encode() + b"\0" + raw).hexdigest() == oid
        )
        manifest.append([name, oid, sha(raw), n])
        files[name] = raw
    return manifest, files


@dataclass(frozen=True)
class Source:
    record: dict
    files: dict
    ancestry: dict

    @property
    def tree(self):
        return self.record["tree"]

    @property
    def id(self):
        return key("source", self.record)


def production(name, roots):
    return (
        name.endswith(".py")
        and any(name.startswith(root + "/") for root in roots)
        and "/tests/" not in name
    )


def subset(files, roots, suite):
    selected = set(suite)
    selected.update(n for n in files if production(n, roots))
    for test in suite:
        for prefix in Path(test).parents:
            for x in ("__init__.py", "conftest.py", "helpers.py", "utils.py", "full_colors.py"):
                path = (prefix / x).as_posix()
                if path in files:
                    selected.add(path)
    require(selected <= files.keys() and all(t.endswith(".py") for t in suite))
    return {n: files[n] for n in sorted(selected)}


def _read(item):
    require(item in H_SOURCE_POOL + REGRESSION, "not a reviewed package and suite")
    p = repo(item["origin"])
    for name in ("shallow", "info/grafts", "objects/info/alternates"):
        require(not (p / name).exists(), "incomplete history")
    url = "https://github.com/" + item["origin"] + ".git"
    require(_git(p, "remote", "get-url", "origin").decode().strip() == url)
    require(_git(p, "rev-parse", "--is-bare-repository").strip() == b"true")
    revision = item["revision"]
    tree = _git(p, "rev-parse", revision + "^{tree}").decode().strip()
    ancestors = {}
    for row in _git(p, "rev-list", "--topo-order", "--parents", revision).decode().splitlines():
        oid, *parents = row.split()
        require(oid not in ancestors and OID.fullmatch(oid))
        ancestors[oid] = parents
    require(
        revision in ancestors and all(v in ancestors for links in ancestors.values() for v in links)
    )
    manifest, files = read_tree(p, revision)
    licenses = {k: sha(v) for k, v in files.items() if k.startswith("LICENSE")}
    require(item["license"] in licenses)
    chosen = subset(files, item["roots"], item["suite"])
    excluded = {k: "outside reviewed native subset" for k in files if k not in chosen}
    record = dict(
        plan=item,
        url=url,
        oid=revision,
        tree=tree,
        parents=ancestors[revision],
        graph=key("ancestry", ancestors),
        licenses=licenses,
        manifest=manifest,
        included={k: sha(v) for k, v in chosen.items()},
        excluded=excluded,
        role="UNASSIGNED",
    )
    return Source(record, chosen, ancestors)


def prepare(item):
    require(item in OPEN + REGRESSION, "outside development roster")
    return dict(item, approval=_read(item).id)


_reviewed = set()


def reviewed(source):
    return type(source) is Source and source.id in _reviewed


def intake(plan):
    item = plan.copy()
    approval = item.pop("approval", None)
    require(item in OPEN + REGRESSION, "outside development roster")
    source = _read(item)
    require(approval == source.id, "missing or changed source approval")
    _reviewed.add(approval)
    return source


def place(rows):
    """Derive slot order from authenticated eligibility projections and complete ancestry."""
    ranked = sorted(rows, key=lambda r: sha(("lg1/" + r["origin"]).encode()))
    parent = {}
    owners = {}

    def root(x):
        while x != parent[x]:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, r in enumerate(ranked):
        require(r["ancestors"] and all(r["ancestors"]))
        require(type(r["eligible"]) is bool and type(r["new"]) is bool)
        if r["eligible"]:
            require(r["prior"] in (None, "train", "dev") and r["new"] == (r["prior"] is None))
        parent[i] = i
        for oid in r["ancestors"]:
            a, b = root(owners.setdefault(oid, i)), root(i)
            parent[max(a, b)] = min(a, b)
    eligible = [r for i, r in enumerate(ranked) if root(i) == i and r["eligible"] is True]
    require(len({r["origin"] for r in ranked}) == len(ranked))
    newcomers = [r["origin"] for r in eligible if r["new"] is True and r["prior"] is None]
    require(len(newcomers) >= 3, "unseen capacity")
    evaluation = newcomers[:2]
    dev = [newcomers[2]]
    for r in eligible:
        if len(dev) < 3 and r["prior"] in (None, "dev") and r["origin"] not in evaluation + dev:
            dev.append(r["origin"])
    train = [
        r["origin"]
        for r in eligible
        if r["prior"] in (None, "train") and r["origin"] not in evaluation + dev
    ][:5]
    require(len(dev) == 3 and len(train) == 5, "role capacity")
    return train + dev + evaluation, evaluation


def issue_key(ticket, archive, body, lead):
    """Content and time lock only. Authenticity and independent text review are separate."""
    require(archive and body and sha(body) == ticket["body"] and sha(archive) == ticket["archive"])
    require(ticket["origin"] == lead["origin"] and lead["issues"] == [ticket["number"]])
    require(ticket["uri"] == f"https://github.com/{lead['origin']}/issues/{ticket['number']}")
    dates = [ticket["created"], ticket["revision"], lead["author"], lead["committer"]]
    require(all(type(n) is int and n > 0 for n in dates))
    require(dates[0] <= dates[1] < min(dates[2:]))
    require(OID.fullmatch(lead["parent"]) and OID.fullmatch(lead["fix"]) and lead["tests"])
    return key("history-suite", [lead, ticket])


# Explicitly reviewed production roots and native suites for the historical discovery lane.
REGRESSION = [
    {
        "license": "LICENSE.txt",
        "origin": "pallets/click",
        "revision": "0551bf53588ae87f462d336f24f853a156fefe3a",
        "roots": ["src/click"],
        "suite": ["tests/test_formatting.py"],
    },
    {
        "license": "LICENSE.txt",
        "origin": "pallets/click",
        "revision": "1241abaed4e441582a21f4bf90c8482de02b92df",
        "roots": ["src/click"],
        "suite": ["tests/test_formatting.py"],
    },
    {
        "license": "LICENSE",
        "origin": "pypa/packaging",
        "revision": "5a7d3386d2777180a381eb947f21293124ce8df5",
        "roots": ["src/packaging"],
        "suite": ["tests/test_requirements.py"],
    },
    {
        "license": "LICENSE",
        "origin": "pypa/packaging",
        "revision": "5c163f5382fb6cba408b7c42efb8a03ffa041f4b",
        "roots": ["src/packaging"],
        "suite": ["tests/test_requirements.py"],
    },
    {
        "license": "LICENSE",
        "origin": "python-validators/validators",
        "revision": "f7aa59305445b43daac1065cfc51c63f96527dca",
        "roots": ["src/validators"],
        "suite": ["tests/test_between.py"],
    },
    {
        "license": "LICENSE",
        "origin": "tkem/cachetools",
        "revision": "ec33a65abac52f1e04a3946274b3ccbfcd819f0b",
        "roots": ["src/cachetools"],
        "suite": ["tests/test_ttl.py"],
    },
    {
        "license": "LICENSE",
        "origin": "tkem/cachetools",
        "revision": "5af4208d6c182176b7d620ec04632664ec6e30a2",
        "roots": ["src/cachetools"],
        "suite": ["tests/test_tlru.py", "tests/test_ttl.py"],
    },
    {
        "license": "LICENSE",
        "origin": "tkem/cachetools",
        "revision": "a14178f0cd3d03db5604e1518e0954cf4bd04645",
        "roots": ["src/cachetools"],
        "suite": ["tests/test_lfu.py"],
    },
    {
        "license": "LICENSE",
        "origin": "tkem/cachetools",
        "revision": "e96310286ed0f5a8bcb5a2f52adc1bab7ebe8634",
        "roots": ["src/cachetools"],
        "suite": ["tests/test_lfu.py"],
    },
    {
        "license": "LICENSE",
        "origin": "tkem/cachetools",
        "revision": "bcf9e8176ebe16da58751fce971c98ffe045ede1",
        "roots": ["src/cachetools"],
        "suite": ["tests/test_rr.py"],
    },
    {
        "license": "LICENSE",
        "origin": "ubernostrum/webcolors",
        "revision": "9631d16c9257f6dd4d046bd34321a84ec5316c2b",
        "roots": ["src/webcolors"],
        "suite": ["tests/test_html5.py"],
    },
    {
        "license": "LICENSE",
        "origin": "ubernostrum/webcolors",
        "revision": "340eb9bc6d871fb48ba788135f6f98ef732e3fe2",
        "roots": ["src/webcolors"],
        "suite": ["tests/test_normalization.py"],
    },
]


def historical(source):
    """Return the sole-parent implementation behind an unchanged fix-side native suite."""
    from ..history import _edits

    p = source.record["plan"]
    require(p in REGRESSION and len(source.record["parents"]) == 1)
    git = repo(p["origin"])
    parent = source.record["parents"][0]
    manifest, files = read_tree(git, parent)
    fix = p["revision"]
    edits = _edits(git, [fix])[fix]
    relevant = [e for e in edits if production(e["path"], p["roots"])]
    require(1 <= len(relevant) <= 3 and all(e["status"] == "M" for e in relevant))
    require(set(p["suite"]) <= set(e["path"] for e in edits))
    old = source.files.copy()
    for change in relevant:
        name = change["path"]
        old[name] = files[name]
        require(source.files[name] != old[name])
    return Source(source.record, old, source.ancestry)
