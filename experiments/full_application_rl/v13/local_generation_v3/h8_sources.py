"""H8 project admission. No working trees, network calls or per-feature selectors.

register_mirrors takes private [{origin, revision, split}] pins and existing bare
Git mirrors. Only provenance is read for reserved families. Use catalog for
development, preflight for split checks and load for the offline guest inputs.
"""

import ast
import os
import re
import sqlite3
import tempfile
import tomllib
from contextlib import closing
from pathlib import PurePosixPath

from ..history import _git
from ..local_generation import sources
from . import decode, digest, encode, h7_sources, key, require
from .h7_feature import _production

INTAKE = sources.ROOT.parent / "local-generation-v3/h-v8/intake"
LIMIT = 512 << 20
_TEST_DIRS = {"test", "tests", "testing"}
# Whitespace, numbering and owner normalized. Reject extra clauses or unknown variants.
_BSD3 = "4e8fc8482fead6fa86c83785b4ce599090a8df3722cb05f72d8372aea9172f91"


def register(catalog, exposures, rules):
    """Assign entire ancestry components, including aliases of exposed families."""
    owner, parents = {}, {}

    def root(name):
        while name != parents[name]:
            parents[name] = parents[parents[name]]
            name = parents[name]
        return name

    def merge(name, ancestors):
        require(
            type(name) is str
            and name.strip()
            and type(ancestors) is list
            and all(type(a) is str and a for a in ancestors)
            and len(ancestors) == len(set(ancestors)),
            "invalid ancestry",
        )
        parents.setdefault(name, name)
        for identity in ["origin:" + name.casefold(), *("oid:" + a for a in ancestors)]:
            a, b = root(name), root(owner.setdefault(identity, name))
            parents[max(a, b)] = min(a, b)

    for row in catalog:
        require(row.get("revision") in row.get("ancestors", []), "incomplete ancestry")
        merge(row["origin"], row["ancestors"])
    exposed = []
    for row in exposures:
        if type(row) is str:
            row = dict(origin=row)
        merge(row["origin"], row.get("ancestors", []))
        exposed.append(row["origin"])
    known = {root(name) for name in exposed}
    roles, results = {}, []
    for row in sorted(catalog, key=lambda r: (r["origin"], r["revision"])):
        family = root(row["origin"])
        role = row["split"]
        require(role in {"development", "calibration", "confirmation"}, "invalid split")
        require(
            roles.setdefault(family, role) == role
            and not (role == "confirmation" and family in known),
            "exposure across family",
        )
        results.append(dict(row, family=family))
    return results


def mirror(pin):
    """The only permitted mirror path. No user-supplied URLs or directory names."""
    require(
        type(pin) is dict
        and pin.keys() == {"origin", "revision", "split"}
        and type(pin["origin"]) is str
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9_.-]*", pin["origin"])
        and not pin["origin"].casefold().endswith(".git")
        and type(pin["revision"]) is str
        and sources.OID.fullmatch(pin["revision"])
        and pin["split"] in ("development", "confirmation"),
        "invalid H8 pin",
    )
    name = sources.safe(pin["origin"].replace("/", "--") + ".git")
    return sources.regular(sources.regular(sources.regular(INTAKE) / "mirrors") / name)


def _provenance(pin):
    path = mirror(pin)
    require(path.is_dir() and not any(p.is_symlink() for p in path.rglob("*")), "unsafe mirror")
    require(
        not any(
            (path / f).exists()
            for f in (
                "shallow",
                "info/grafts",
                "objects/info/alternates",
                "objects/info/http-alternates",
            )
        ),
        "incomplete history",
    )
    url = "https://github.com/" + pin["origin"] + ".git"
    require(
        _git(path, "rev-parse", "--is-bare-repository").strip() == b"true"
        and _git(path, "remote", "get-url", "--all", "origin").decode().splitlines() == [url]
        and not _git(path, "for-each-ref", "refs/replace"),
        "unverified Git origin",
    )
    rev = pin["revision"]
    require(
        _git(path, "rev-parse", "--verify", rev + "^{commit}").decode().strip() == rev,
        "not a pinned commit",
    )
    graph = {}
    for line in _git(path, "rev-list", "--parents", rev).decode().splitlines():
        oid, *parents = line.split()
        require(oid not in graph and sources.OID.fullmatch(oid), "invalid history")
        graph[oid] = parents
    require(
        rev in graph and all(p in graph for links in graph.values() for p in links),
        "incomplete ancestry",
    )
    return pin | dict(url=url, ancestors=sorted(graph), graph=sources.key("ancestry", graph))


def _prior():
    """Known H5/H7 registrations, full local histories and retained supplemental boundaries."""
    for row in sources.H_SOURCE_POOL + sources.H_FAILED_SOURCE_REGISTRATIONS:
        history = [row["revision"]]
        if row in sources.H_SOURCE_POOL:
            path = sources.repo(row["origin"])
            if path.is_dir():
                history = _git(path, "rev-list", row["revision"]).decode().splitlines()
        yield dict(origin=row["origin"], ancestors=history)
    for row in h7_sources.registry():
        yield dict(origin=row["origin"], ancestors=[row["revision"]])
    db = INTAKE.parents[1] / "h-v7/expansion/jobs.sqlite"
    if db.is_file():
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
            [(identity, raw)] = conn.execute("SELECT id,body FROM plan").fetchall()
        require(digest(raw) == identity, "stale supplemental provenance")
        plan = decode(raw)
        for spec, project in zip(plan["policy"]["registry"], plan["projects"], strict=True):
            ids = {v[0] for v in project.get("commits", [])} | set(project.get("boundary", []))
            yield dict(origin=spec["origin"], ancestors=sorted(ids))


def _license(files):
    names = [n for n in files if re.fullmatch(r"(?:MIT-)?LICEN[SC]E(?:\.(?:txt|md|rst))?", n, re.I)]
    require(len(names) == 1, "ambiguous or absent license")
    raw = files[names[0]]
    text = b" ".join(raw.split())
    if b"Permission is" in text:
        notice, marker, terms = text.partition(b"Permission is")
        require(
            re.fullmatch(rb"(?:(?:The )?MIT License(?: \(MIT\))? )?Copyright .+ ", notice, re.I)
            and digest(marker + terms) == h7_sources.MIT_TERMS,
            "unreviewed MIT terms",
        )
        spdx = "MIT"
    else:
        notice, marker, terms = text.partition(b"Redistribution and use")
        canonical = digest(marker + terms)
        terms = re.sub(rb" (?:[abc123]\.|\*) ", b" ", marker + terms)
        terms = re.sub(
            rb"Neither the name of (?:the copyright holder|the [\w.-]+ Developers|[\w.-]+) nor",
            b"Neither the name of OWNER nor",
            terms,
        )
        terms = re.sub(rb"THE (?:REGENTS|COPYRIGHT HOLDER) OR", b"THE COPYRIGHT OWNER OR", terms)
        notice = re.sub(
            rb"^[\w.-]+ is distributed with the 3-clause BSD license\. :: ", b"", notice
        )
        require(notice.startswith(b"Copyright "), "unreviewed terms")
        variants = {
            "444deefa17ff054193c0858fc9db260d377f14153002a428186e92e9b4552fa0": "BSD-2-Clause",
            "ddb2e39174564e7b1ccaee7d26cfdef8d224df7a4ecba867648f1ffd126a16f7": "BSD-3-Clause",
        }
        spdx = "BSD-3-Clause" if digest(terms) == _BSD3 else variants.get(canonical)
        require(spdx, "unreviewed BSD terms")
    return dict(license=names[0], license_sha256=digest(raw), license_spdx=spdx)


def roots(files):
    """Discover ordinary top-level packages in flat and src layouts."""
    found = []
    for name in files:
        parts = PurePosixPath(name).parts
        if (
            parts[-1] == "__init__.py"
            and (len(parts) == 2 or (len(parts) == 3 and parts[0] == "src"))
            and parts[-2].isidentifier()
            and not parts[-2].endswith("_tests")
            and parts[-2] not in _TEST_DIRS | {"docs", "examples", "scripts", "benchmarks"}
        ):
            found.append(str(PurePosixPath(name).parent))
    require(found, "unsupported package layout")
    return sorted(found)


def project(tree, package_roots):
    """Project the complete production packages and all upstream test directories."""
    public = {p: b for p, b in tree.items() if _production(p, package_roots)}
    directories = set()
    for name in tree:
        parts = PurePosixPath(name).parts
        if name.endswith(".py"):
            for i, part in enumerate(parts[:-1]):
                if part in _TEST_DIRS or part.endswith("_tests"):
                    directories.add("/".join(parts[: i + 1]) + "/")
                    break
    public = {p: b for p, b in public.items() if not p.startswith(tuple(directories))}
    private = {
        p: b for p, b in tree.items() if p.startswith(tuple(directories)) or p == "conftest.py"
    }
    # Preserve runtime data and metadata for the offline suite, outside editable Python.
    data_suffixes = {".po", ".mo", ".gz", ".bz2", ".json", ".csv", ".dat", ".txt"}
    prefixes = tuple(root + "/" for root in package_roots)
    private.update(
        {
            path: raw
            for path, raw in tree.items()
            if path == "pyproject.toml"
            or (path.startswith(prefixes) and PurePosixPath(path).suffix in data_suffixes)
        }
    )
    standalone = {
        n
        for n in tree
        if "/" not in n and (n.startswith("test_") and n.endswith(".py") or n.endswith("_test.py"))
    }
    private.update({n: tree[n] for n in standalone})
    for directory in directories:
        for parent in PurePosixPath(directory).parents:
            config = (parent / "conftest.py").as_posix()
            if config in tree:
                private[config] = tree[config]
    # Include test support that is outside the production packages.
    extras = {
        n.split("/")[0]
        for n in tree
        if n.count("/") == 1
        and n.endswith("/__init__.py")
        and n.split("/")[0] not in package_roots
        and n not in private
    }
    helpers = {
        n[:-3]: n
        for n in tree
        if "/" not in n and n.endswith(".py") and n not in private and n != "setup.py"
    }
    if helpers or extras:
        for name, raw in list(private.items()):
            if not name.endswith(".py"):
                continue
            for node in ast.walk(ast.parse(raw)):
                if isinstance(node, ast.Import):
                    modules = [entry.name for entry in node.names]
                elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                    modules = [node.module]
                else:
                    continue
                for module in modules:
                    module = module.partition(".")[0]
                    if module in helpers:
                        private[helpers[module]] = tree[helpers[module]]
                    if module in extras:
                        private.update(
                            {k: v for k, v in tree.items() if k.startswith(module + "/")}
                        )
                        extras.remove(module)
    require((directories or standalone) and public, "unsupported source layout")
    require(
        not private.keys() & public.keys()
        and sum(map(len, [*public.values(), *private.values()])) <= 32 << 20,
        "ambiguous source boundary",
    )
    return public, private, sorted(directories | standalone)


def _tag(pin):
    path = mirror(pin)
    tags = _git(path, "tag", "--points-at", pin["revision"]).decode().splitlines()
    require(
        len(tags) == 1 and re.fullmatch(r"v?[0-9]+(?:\.[0-9]+){2}", tags[0]),
        "need one exact release tag",
    )
    ref = "refs/tags/" + tags[0]
    obj, commit = _git(path, "rev-parse", ref, ref + "^{commit}").decode().splitlines()
    require(commit == pin["revision"] and sources.OID.fullmatch(obj), "tag mismatch")
    return tags[0], obj


def runtime(pin, files, packages):
    """Project only declared version surfaces for a clean, exactly tagged tree.

    These are in-memory runtime assets. Do not run a backend, infer an untagged
    development version, change source files or claim an installed wheel.
    """
    require(pin["split"] == "development", "reserved source closed")
    raw = files.get("pyproject.toml", b"")
    cfg = tomllib.loads(raw.decode("utf-8"))
    project, tool = cfg.get("project", {}), cfg.get("tool", {})
    backend = cfg.get("build-system", {}).get("build-backend")
    git = tool.get("setuptools-git-versioning", {})
    hatch = tool.get("hatch", {})
    setuptools = backend == "setuptools.build_meta" and (
        git.get("enabled") is True or "setuptools_scm" in tool
    )
    vcs = backend == "hatchling.build" and hatch.get("version", {}).get("source") == "vcs"
    if not (setuptools or vcs) or "version" not in project.get("dynamic", []):
        return {}, {}
    name = project.get("name", "")
    require(
        re.fullmatch(r"[a-z][a-z0-9_-]*", name) and "version" not in project,
        "unsupported version configuration",
    )
    tag, obj = _tag(pin)
    version = tag.removeprefix("v")
    require(
        re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", version), "unsupported version"
    )
    normalized = name.replace("-", "_")
    assets = {}
    if setuptools:
        require(
            git.keys() <= {"enabled", "dev_template", "dirty_template"}
            and tool.get("setuptools_scm", {}) == {}
            and any(root.split("/")[-1] == normalized for root in packages),
            "unsupported tag transform",
        )
        path = f"{normalized}-{version}.dist-info/METADATA"
        metadata = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n"
        for field, header in (("description", "Summary"), ("requires-python", "Requires-Python")):
            if field in project:
                value = project[field]
                require(type(value) is str and value.isprintable(), "invalid metadata")
                metadata += f"{header}: {value}\n"
        assets[path] = (metadata + "\n").encode()
    else:
        hooks = hatch.get("build", {}).get("hooks", {}).get("vcs", {})
        path = hooks.get("version-file")
        require(
            hatch["version"]
            in (
                {"source": "vcs"},
                {"source": "vcs", "raw-options": {"local_scheme": "no-local-version"}},
            )
            and hooks.keys() == {"version-file"}
            and path
            in {root + "/_version.py" for root in packages if root.split("/")[-1] == normalized},
            "unsupported VCS version hook",
        )
        assets[path] = f'__version__ = version = "{version}"\n'.encode()
    require(
        not {n.casefold() for n in files} & {p.casefold() for p in assets},
        "overlapping runtime asset",
    )
    binding = dict(
        tag=tag,
        tag_object=obj,
        version=version,
        backend=backend,
        pyproject=digest(raw),
        assets={name: digest(data) for name, data in assets.items()},
    )
    return binding, assets


def _development(pin):
    require(pin["split"] == "development", "reserved source closed")
    path = mirror(pin)
    rev = pin["revision"]
    _, files = sources.read_tree(path, rev)
    license_info = _license(files)
    packages = roots(files)
    public, private, suite = project(files, packages)
    binding, assets = runtime(pin, files, packages)
    private.update(assets)
    examples = 0
    for raw in public.values():
        for node in ast.walk(ast.parse(raw)):
            if isinstance(
                node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
            ) and not node.name.startswith("_"):
                examples += (ast.get_docstring(node) or "").count(">>>")
    return (
        dict(
            **license_info,
            **({"runtime": binding} if binding else {}),
            roots=packages,
            suite=suite,
            examples=examples,
            tree=_git(path, "rev-parse", rev + "^{tree}").decode().strip(),
            bytes=sum(map(len, files.values())),
        ),
        public,
        private,
    )


def _pin(row):
    return {k: row[k] for k in ("origin", "revision", "split")}


def _history():
    directory = sources.regular(sources.regular(INTAKE) / "registrations")
    rows = []
    for path in sorted(directory.glob("*.json")):
        raw = sources.regular(path).read_bytes()
        require(path.stem == digest(raw), "registration drift")
        rows.extend(decode(raw))
    return rows


def _registered():
    # Resolve a content-addressed chain, independent of listing or creation order.
    by_id = {key("h8/v1/registration", row): row for row in _history()}
    replaced = set()
    for row in by_id.values():
        if "previous" in row:
            parent = by_id.get(row["previous"])
            require(
                parent
                and parent["origin"] == row["origin"]
                and parent["split"] == row["split"] == "development"
                and row["revision"] in parent["ancestors"]
                and row["previous"] not in replaced,
                "invalid previous registration",
            )
            replaced.add(row["previous"])
    current = [row for k, row in by_id.items() if k not in replaced]
    require(
        len({t["origin"].casefold() for t in current}) == len(current), "duplicate registration"
    )
    return current


def register_mirrors(pins):
    """Append one immutable private batch. Never open a reserved source tree."""
    require(type(pins) is list and pins, "empty pin list")
    previous, history = _registered(), _history()
    old = {r["origin"].casefold(): r for r in previous}
    prior = list(_prior())
    known = {r["origin"].casefold() for r in prior}
    prior.extend(r for r in history if r["split"] == "development")
    rows = []
    for pin in pins:
        row = _provenance(pin)
        name = pin["origin"].casefold()
        require(name not in known, "prior exposure")
        if name in old:
            require(
                any(all(saved.get(k) == v for k, v in row.items()) for saved in history),
                "changed registration",
            )
        else:
            rows.append(row)
    names = [r["origin"].casefold().replace("/", "--") for r in [*previous, *rows]]
    require(len(names) == len(set(names)), "duplicate mirror")
    assigned = register([*previous, *rows], prior, {})
    fresh = []
    for row in assigned:
        if row["origin"].casefold() in old:
            require(row == old[row["origin"].casefold()], "changed family")
            continue
        if row["split"] == "development":
            row.update(_development(_pin(row))[0])
        fresh.append(row)
    if fresh:
        _publish("registrations", fresh)
    return assigned


def revise_development(pins):
    """Append a new recipe or historical pin for an already exposed development family."""
    items = catalog()
    replacements = []
    for pin in pins:
        mirror(pin)
        old = items.get(pin["origin"])
        require(
            old and pin["split"] == "development" and pin["revision"] in old.get("ancestors", []),
            "outside registered development history",
        )
        row = _provenance(pin) | _development(pin)[0] | dict(family=old["family"])
        if row != {k: v for k, v in old.items() if k != "previous"}:
            replacements.append(dict(row, previous=key("h8/v1/registration", old)))
    require(len({r["origin"] for r in replacements}) == len(replacements), "duplicate update")
    if replacements:
        _publish("registrations", replacements)
    return replacements


def _publish(folder, record):
    raw = encode(record)
    directory = sources.regular(sources.regular(INTAKE) / folder)
    directory.mkdir(mode=0o700, exist_ok=True)
    target = directory / (digest(raw) + ".json")
    if target.exists():
        require(sources.regular(target).read_bytes() == raw, "record drift")
        return target
    used = sum(p.stat().st_size for p in INTAKE.rglob("*") if p.is_file())
    require(used + len(raw) <= LIMIT, "intake limit")
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, target)
    return target


def catalog(*, include_reserved=False):
    """CLI mapping. The default omits all reserved origins."""
    result = {t["origin"]: dict(t, split="development") for t in sources.H_SOURCE_POOL}
    for row in _registered():
        if include_reserved or row["split"] == "development":
            require(row["origin"] not in result, "repeated origin")
            result[row["origin"]] = row
    return result


def preflight(origins, confirmation=None, *, pilot=False):
    items = catalog(include_reserved=True)
    if confirmation is None:
        confirmation = [k for k, r in items.items() if r["split"] == "confirmation"]
    require(type(origins) is list and origins and type(confirmation) is list, "missing origins")
    names = origins + confirmation
    require(
        len(names) == len(set(names)) and all(n in items for n in names),
        "exposure or unregistered project",
    )
    require(
        all(items[n]["split"] == "development" for n in origins)
        and all(items[n]["split"] == "confirmation" for n in confirmation),
        "exposure",
    )
    reserved = [items[n] for n in confirmation]
    require(
        not pilot or len({t.get("family", t["origin"]) for t in reserved}) >= 10,
        "need ten reserved families",
    )
    return dict(
        pins={n: items[n]["revision"] for n in names},
        confirmation=confirmation,
        reserve_id=key("h8/v1/reserve", reserved),
    )


def load(origin):
    item = catalog(include_reserved=True).get(origin)
    require(item, "unregistered project")
    require(item["split"] == "development", "reserved source closed")
    if "ancestors" in item:
        pin = _pin(item)
        provenance = _provenance(pin)
        metadata, public, private = _development(pin)
        active = {k: v for k, v in item.items() if k != "previous"}
        require(active == provenance | metadata | dict(family=item["family"]), "registration drift")
        snap = dict(
            origin=origin,
            revision=item["revision"],
            tree=item["tree"],
            license=item["license_sha256"],
            graph=item["graph"],
            suite=item["suite"],
            runtime=item.get("runtime", {}),
        )
        return snap, public, private, item["ancestors"]
    legacy = next(r for r in sources.H_SOURCE_POOL if r["origin"] == origin)
    source = sources._read(legacy)
    _, tree = sources.read_tree(sources.repo(origin), item["revision"])
    public, private, suite = project(tree, item["roots"])
    snap = dict(
        origin=origin,
        revision=item["revision"],
        tree=source.tree,
        license=digest(tree[item["license"]]),
        graph=source.record["graph"],
        suite=suite,
    )
    return snap, public, private, list(source.ancestry)


def inventory(r):
    return {k: r[k] for k in ("code", "tests", "passed", "failed", "skipped")}


def qualify(snapshot, runs):
    require(
        type(runs) is list
        and len(runs) == 2
        and all(type(r.get("nonce")) is str and r["nonce"].strip() for r in runs)
        and runs[0]["nonce"] != runs[1]["nonce"],
        "two fresh baselines",
    )
    for r in runs:
        require(
            type(r.get("code")) is int
            and r["code"] == 0
            and not r.get("collection")
            and not r.get("truncated")
            and not r.get("errors"),
            "invalid baseline",
        )
    first, second = map(inventory, runs)
    require(first == second, "unstable baseline")
    require(
        first["passed"]
        and not first["failed"]
        and sorted(first["passed"] + first["skipped"]) == first["tests"]
        and len(set(first["tests"])) == len(first["tests"]),
        "invalid baseline",
    )
    return key("h8/v1/snapshot", [snapshot, first])


def health(origin, execute, environment):
    """Run whole-project baselines through the caller's offline guest, keeping raw failures."""
    require(
        type(environment) is str and re.fullmatch("[0-9a-f]{64}", environment),
        "missing runtime binding",
    )
    snapshot, public, private, _ = load(origin)
    snapshot = dict(snapshot, environment=environment)
    runs = []
    result = dict(snapshot=snapshot, runs=runs, eligible=False)
    for _ in range(2):
        r = execute(public | private, sorted(public))
        runs.append(r)
        if r.get("collection") or r.get("code") or r.get("failed") or not r.get("passed"):
            return dict(result, reason="failed baseline")
    try:
        proof = qualify(snapshot, runs)
    except ValueError as exc:
        return dict(result, reason=str(exc))
    return dict(result, eligible=True, proof=proof)
