"""Read reviewed bare Git objects as data. No checkout, repository imports or dispatch."""

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from graphlib import TopologicalSorter
from pathlib import Path

from ...v12.sources import REPOS, WHEELS
from ..history import _git
from ..local_generation import runtime
from ..local_generation import sources as lg1
from ..local_generation.sources import HEX, OID, Source, decode, encode, require, safe, sha
from ..local_generation.sources import production as production

ROOT = lg1.ROOT.with_name("local-generation-v2")
_OPEN = "67139ec300aae7d0813ae0b81a964a331584c4bd09a8c178cf1cb4f597711ff0"
_ROW = {"origin", "revision", "license", "roots", "suite", "approval"}
_PAIRS = 1_000_000


def key(domain, payload):
    return sha(encode(["lg2", domain, payload]))


def _path(base, *parts):
    path = base
    for part in parts:
        path = lg1.regular(path / part)
    return path


def _root(root):
    return _path(
        Path(__file__).resolve().parents[4], "results", "full-application-rl", "v13", root.name
    )


def rows(name="open"):
    """Return a fresh copy of the externally locked, exposed discovery manifest."""
    require(name in ("open", "flow"), "unknown discovery registration")
    path = _path(_root(lg1.ROOT), "intake", "scale-v09", "input.json")
    require(path.stat().st_size <= 1 << 20)
    plan = decode(path.read_bytes())
    require(lg1.key("input", plan) == _OPEN, "LG1 input lock")
    return plan["sources"] if name == "open" else [plan["sources"][-1]]


def _origin(name):
    require(
        type(name) is str
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}", name),
        "invalid origin",
    )
    safe(name)
    return name


def _paths(values):
    require(type(values) is list and 0 < len(values) <= 20000)
    require(len({safe(x).casefold() for x in values}) == len(values))


def _plan(row):
    require(type(row) is dict and set(row) == _ROW, "source plan fields")
    _origin(row["origin"])
    require(type(row["approval"]) is str and HEX.fullmatch(row["approval"]))
    require(type(row["revision"]) is str and OID.fullmatch(row["revision"]))
    safe(row["license"])
    _paths(row["roots"])
    _paths(row["suite"])
    require(all(p.endswith(".py") and not production(p, row["roots"]) for p in row["suite"]))
    plan = decode(encode(row))
    del plan["approval"]
    return plan


def tree_entries(raw):
    """LG1 byte/size/path checks plus full mode manifest and file-directory collisions."""
    require(raw.endswith(b"\0"))
    paths = lg1.entries(raw)
    modes = {}
    for name, entry in zip(paths, raw[:-1].split(b"\0"), strict=True):
        prefix = name.partition("/")[0]
        for part in name.split("/")[1:]:
            require(prefix not in paths, "file-directory alias")
            prefix += "/" + part
        modes[name] = entry.split(b" ", 1)[0].decode()
    return paths, modes


def _bare(root, origin, revision):
    path = _path(_root(root), "inputs", safe(origin.replace("/", "--") + ".git"))
    if not path.is_dir():
        raise FileNotFoundError("missing bare source")
    for name in (
        "shallow",
        "info/grafts",
        "objects/info/alternates",
        "objects/info/http-alternates",
        "commondir",
    ):
        require(not _path(path, *name.split("/")).exists(), "incomplete or redirected history")
    for directory, dirs, files in os.walk(path, onerror=_unreadable):
        for part in (*dirs, *files):
            lg1.regular(Path(directory) / part)
    config = _git(path, "config", "--local", "--no-includes", "--name-only", "--list")
    for field in config.lower().splitlines():
        require(not field.startswith((b"include.", b"includeif.", b"url.")), "Git redirection")
    url = "https://github.com/" + origin + ".git"
    require(_git(path, "remote", "get-url", "--all", "origin").decode().splitlines() == [url])
    require(_git(path, "rev-parse", "--is-bare-repository").strip() == b"true")
    tip = _git(path, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    require(OID.fullmatch(tip) and OID.fullmatch(revision))
    if revision != tip:
        # Select a full commit by immutable OID. Never move HEAD or follow a tag.
        resolved = _git(path, "rev-parse", "--verify", revision + "^{commit}").decode().strip()
        require(resolved == revision)
        _git(path, "merge-base", "--is-ancestor", revision, tip)
    return path, url


def _unreadable(error):
    raise error


def _graph(revision, graph):
    require(type(graph) is dict and 0 < len(graph) <= _PAIRS and revision in graph)
    heads = set(graph)
    for oid, parents in graph.items():
        require(type(oid) is str and OID.fullmatch(oid) and type(parents) is list)
        require(all(type(p) is str and p in graph for p in parents), "missing parent")
        require(len(set(parents)) == len(parents))
        heads.difference_update(parents)
    require(heads == {revision}, "detached ancestry")
    # With one head in a finite DAG all commits must be reachable from it.
    TopologicalSorter(graph).prepare()


@dataclass(frozen=True)
class _Snapshot(Source):
    """Keep mode and projection evidence outside LG1's source ID and wire record."""

    approval: str
    git_modes: tuple
    support: tuple


def _snapshot(row, root, support=()):
    plan = _plan(row)
    path, url = _bare(root, plan["origin"], plan["revision"])
    for digest in WHEELS.values():
        wheel = _path(_root(root).parent.parent, "v12", "upstream", digest + ".whl")
        require(wheel.stat().st_size <= 16 << 20 and sha(wheel.read_bytes()) == digest)
    revision = plan["revision"]
    tree = _git(path, "rev-parse", revision + "^{tree}").decode().strip()
    require(OID.fullmatch(tree))
    graph = {}
    for line in _git(path, "rev-list", "--topo-order", "--parents", revision).decode().splitlines():
        oid, *parents = line.split()
        require(oid not in graph and len(graph) < _PAIRS)
        graph[oid] = parents
    _graph(revision, graph)
    entries, git_modes = tree_entries(_git(path, "ls-tree", "-rlz", revision))
    manifest, files = lg1.read_tree(path, revision)
    require(entries == {p: (oid, n) for p, oid, _, n in manifest})
    licenses = {p: sha(v) for p, v in files.items() if p.startswith("LICENSE")}
    require(plan["license"] in licenses and files[plan["license"]])
    chosen = lg1.subset(files, plan["roots"], plan["suite"])
    for root_name in plan["roots"]:
        require(any(production(p, [root_name]) for p in chosen), "empty production root")
    for p in support:
        require(p in files and p not in chosen, "unapproved public support")
        chosen[p] = files[p]
    require(all(git_modes[p] == "100644" for p in chosen), "projected executable")
    record = dict(
        plan=plan,
        url=url,
        oid=revision,
        tree=tree,
        parents=graph[revision],
        graph=lg1.key("ancestry", graph),
        licenses=licenses,
        manifest=manifest,
        included={p: sha(v) for p, v in chosen.items()},
        excluded={p: "outside reviewed native subset" for p in files if p not in chosen},
        role="UNASSIGNED",
    )
    source = _Snapshot(
        record, chosen, graph, row["approval"], tuple(sorted(git_modes.items())), tuple(support)
    )
    require(source.id == source.approval, "source approval mismatch")
    return source


def load(row):
    """Exposed discovery only. Neither a supplied approval nor an arbitrary path grants trust."""
    _plan(row)
    require(row in rows(), "not a reviewed open registration")
    return _snapshot(row, lg1.ROOT)


def modes(source):
    require(isinstance(source, _Snapshot) and source.id == source.approval, "unknown snapshot")
    values = dict(source.git_modes)
    require(len(values) == len(source.git_modes) == len(source.record["manifest"]))
    require(all(name in values for name, *_ in source.record["manifest"]))
    require(all(values[p] == "100644" for p in source.record["included"]), "unsupported mode")
    return values


def check_modes(files, observed):
    """Validate one launch or completion manifest of POSIX permission bits."""
    require(type(observed) is dict and files and observed.keys() == files.keys())
    require(all(type(n) is int and n == 0o644 for n in observed.values()), "workspace mode")


def _projection(source, files, public):
    git_modes = modes(source)
    plan = source.record["plan"]
    included = source.record["included"]
    require(type(files) is dict and files.keys() == source.files.keys() == included.keys())
    if source.support:
        subset = lg1.subset(source.files, plan["roots"], plan["suite"])
        require(set(source.support) == included.keys() - subset.keys(), "private support alias")
    result = []
    total = 0
    for path in sorted(files):
        raw = files[path]
        require(type(raw) is bytes and len(raw) <= 16 << 20)
        total += len(raw)
        require(total <= 256 << 20)
        require(type(source.files[path]) is bytes and sha(source.files[path]) == included[path])
        if not public or production(path, plan["roots"]) or path in source.support:
            result.append([path, git_modes[path], sha(raw)])
    return result


def starter(source, files):
    """Deduplication key. F1 retains only the canonical origin in each admitted component."""
    projected = _projection(source, files, True)
    return key("public", [source.record["plan"]["origin"], projected])


def workspace(source, files):
    return key("tree", _projection(source, files, False))


def revisions(sources):
    """Validate full signed DAGs, including consistent parent lists at every shared OID."""
    require(sources, "empty source universe")
    result = {}
    seen = set()
    parents = {}
    count = 0
    for source in sources:
        record, graph = source.record, source.ancestry
        origin = _origin(record["plan"]["origin"])
        require(origin.casefold() not in seen, "duplicate family")
        seen.add(origin.casefold())
        count += len(graph)
        require(count <= _PAIRS, "ancestry budget")
        revision = record["oid"]
        _graph(revision, graph)
        require(revision == record["plan"]["revision"] and record["parents"] == graph[revision])
        require(record["graph"] == lg1.key("ancestry", graph), "ancestry drift")
        for oid, links in graph.items():
            require(parents.setdefault(oid, links) == links, "conflicting parent lists")
        result[origin] = sorted(graph)
    return result


def _rank(origin):
    return sha(("lg1/" + origin).encode())


def ancestry(sources):
    """Collapse all shared revisions before role or eligibility filtering, including bridges."""
    index = revisions(sources)
    names = sorted(index, key=_rank)
    parent = list(range(len(names)))
    owners = {}

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, family in enumerate(names):
        for revision in index[family]:
            a, b = root(i), root(owners.setdefault(revision, i))
            parent[max(a, b)] = min(a, b)
    return {name: names[root(i)] for i, name in enumerate(names)}


def _fields(data, names):
    require(type(data) is dict and set(data) == set(names.split()), "unexpected fields")


def _id(value):
    require(type(value) is str and HEX.fullmatch(value), "invalid ID")
    return value


def _selectors(suite, selectors):
    require(type(selectors) is list and selectors and len(selectors) <= 20000)
    for value in selectors:
        require(
            type(value) is str and 0 < len(value) <= 4096 and not re.search(r"[\x00-\x1f]", value)
        )
        path, *node = value.split("::")
        require(path in suite and all(node) and not path.startswith("-"))
    require(len(selectors) == len(set(selectors)), "duplicate selector")


def _phases(data, selectors):
    nodes, imports = data["nodes"], data["imports"]
    require(data["trace"] is None and imports)
    require(nodes and all(type(n) is str and n for n in nodes) and len(set(nodes)) == len(nodes))
    rows = iter(data["rows"])
    passed = 0
    failed = False
    matched = set()
    for node in nodes:
        require(node.partition("::")[2], "missing test node")
        selectors_here = [s for s in selectors if node == s or node.startswith((s + "::", s + "["))]
        require(len(selectors_here) == 1, "unregistered or ambiguous node")
        matched.add(selectors_here[0])
        setup = next(rows, None)
        if setup != [node, "setup", "skipped", None, False]:
            require(setup == [node, "setup", "passed", None, False])
            call = next(rows, None)
            require(call is not None and call[:2] == [node, "call"])
            if call[2] == "failed":
                reason = call[3]
                require(type(reason) is list and len(reason) == 4)
                require(reason[:2] == ["assertion", node.partition("::")[0]])
                require(type(reason[2]) is int and reason[2] > 0 and type(reason[3]) is str)
                failed = True
            else:
                require(call[2] in ("passed", "skipped") and call[3] is None)
                passed += call[2] == "passed"
        require(next(rows, None) == [node, "teardown", "passed", None, False])
    require(matched == set(selectors) and (passed or failed) and next(rows, None) is None)
    require(data["code"] == int(failed), "inventory")


def _native(source, selectors, result, repeat):
    """Rebuild the full LG2 clean request and check F3 independently of the roster."""
    from . import tracing

    _fields(result, "request request_id data wall")
    req, data = result["request"], result["data"]
    require(type(req) is dict and type(data) is dict)
    nonce = req.get("nonce")
    require(type(nonce) is str and re.fullmatch("[a-f0-9]{32}", nonce))
    study, producer = req.get("study"), _id(req.get("producer"))
    plan = source.record["plan"]
    if study in ("open", "flow"):
        expected = tracing.request(
            source, source.files, study, "native", -1, repeat, producer, nonce=nonce
        )
    else:
        files = source.record["included"]
        expected = dict(
            study=_id(study),
            domain="native",
            source=source.id,
            files=files,
            tree=workspace(source, source.files),
            variant=sha(encode(files)),
            mask=-1,
            repeat=repeat,
            nonce=nonce,
            producer=producer,
            marker=repeat == 0,
            suite=plan["suite"],
            selectors=selectors,
            production=sorted(p for p in files if production(p, plan["roots"])),
            donors=None,
            base=runtime.sandbox.BASE,
            wheels=WHEELS,
            edge=None,
            inputs=[],
            trace=False,
        )
    require(encode(expected) == encode(req) and req["selectors"] == selectors, "baseline request")
    require(key("native", req) == result["request_id"])
    # The parent wire validator checks exact data shape, phase types and resource bounds.
    legacy = "source nonce repeat trace marker files suite production variant base wheels"
    runtime._protocol(dict(result, request={k: req[k] for k in legacy.split()}))
    tracing.envelope(req, data)
    require(set(data["imports"]) <= set(req["production"]))
    _phases(data, selectors)
    if study == "open":
        require(source.id in runtime._OPEN_PINS and data["code"] == 0)
        skipped = [[n, w] for n, w, v, *_ in data["rows"] if v == "skipped"]
        require(lg1.key("observed-skips", skipped) == runtime._OPEN_DOMAINS[source.id][0])
        identity = lg1.key("open-node-imports", [data["nodes"], data["imports"]])
        require(identity == runtime._OPEN_PINS[source.id][0], "open inventory drift")
    if study == "flow":
        tracing.verify(source, source.files, req, result)
    return dict(nodes=data["nodes"], rows=data["rows"], imports=data["imports"], files=req["files"])


def _pair(source, selectors, pair):
    _selectors(source.record["plan"]["suite"], selectors)
    require(type(pair) in (tuple, list) and len(pair) == 2)
    try:
        a, b = (_native(source, selectors, trial, n) for n, trial in enumerate(pair))
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("malformed baseline") from exc
    p, q = (r["request"] for r in pair)
    require(p["nonce"] != q["nonce"] and (p["study"], p["producer"]) == (q["study"], q["producer"]))
    require(encode(a) == encode(b), "native inventory drift")
    return decode(encode(a))


def inventory(source, selectors, pair):
    """Return a private inventory after two separate, ordered, healthy native runs."""
    result = _pair(source, selectors, pair)
    require(pair[0]["data"]["code"] == 0, "baseline failed")
    return result


# Operator boundary. verify(role,purpose,bytes) must resolve the out-of-band pinned grant,
# authenticate its exact message, scope, parents and time, and return the distinct actor.
# It raises LookupError for missing evidence and ValueError for present contradictions.
# Neither these pure reducers nor their in-memory test callers can start a physical build.
def _actor(verify, actors, role, purpose, payload):
    if verify is None:
        raise LookupError("independent authority absent")
    actor = verify(role, purpose, encode(payload))
    require(type(actor) is str and actor and actor.strip() == actor, "unverified grant")
    require(actors.setdefault(role, actor) == actor, "changed actor")
    require(len(set(actors.values())) == len(actors), "roles require independent actors")


_PRIOR = {
    "pallets/click": "train",
    "psf/requests": "train",
    "pypa/packaging": "train",
    "pallets/markupsafe": "train",
    "python-babel/babel": "train",
    "pyparsing/pyparsing": "dev",
    "pallets/itsdangerous": "dev",
    "jmespath/jmespath.py": "dev",
}
_EXCLUDED = {"python-attrs/attrs", "python-semver/python-semver"} | {
    r[0].casefold() for r in REPOS.values()
}


def _contents(source):
    roots = source.record["plan"]["roots"]
    return key(
        "production",
        sorted(d for p, d in source.record["included"].items() if production(p, roots)),
    )


@lru_cache(maxsize=1)
def _exposed():
    """Only derived identifiers of pinned, public fixtures are cached. No private roster."""
    commits, content = set(), set()
    for row in rows():
        source = load(row)
        commits.update(source.ancestry)
        content.add(_contents(source))
    return frozenset(commits), frozenset(content)


def _approved(reg, verify, actors):
    _fields(
        reg,
        "study producer row selectors prior catalogue allowed support environment "
        "modes public workspace",
    )
    row, prior = reg["row"], reg["prior"]
    plan = _plan(row)
    _fields(prior, "role exposure evidence")
    _id(prior["evidence"])
    for field in (
        "study",
        "producer",
        "catalogue",
        "allowed",
        "environment",
        "modes",
        "public",
        "workspace",
    ):
        _id(reg[field])
    _selectors(plan["suite"], reg["selectors"])
    support = reg["support"]
    require(type(support) is list)
    if support:
        _paths(support)
        require(sorted(support) == support)
        require(
            all(not p.endswith(".py") and "tests" not in p.casefold().split("/") for p in support)
        )
    require(reg["environment"] == key("environment", [runtime.sandbox.BASE, WHEELS]))
    origin = plan["origin"].casefold()
    require(origin not in _EXCLUDED, "excluded prior origin")
    role = prior["role"]
    require(
        (role, prior["exposure"]) in ((None, "unexposed"), ("train", "exposed"), ("dev", "exposed"))
    )
    if origin in _PRIOR:
        require(role == _PRIOR[origin], "prior role drift")
    if role is None:
        require(origin not in {r["origin"].casefold() for r in rows()}, "exposed origin")
    _actor(verify, actors, "coordinator", "registration", reg)
    for who in ("curator", "reviewer"):
        _actor(verify, actors, who, "bootstrap", reg)
    source = _snapshot(row, ROOT, support)
    require(source.id == row["approval"] and source.record["plan"] == plan)
    require(reg["modes"] == key("modes", modes(source)))
    require(reg["public"] == starter(source, source.files))
    require(reg["workspace"] == workspace(source, source.files))
    if role is None:
        commits, content = _exposed()
        require(
            commits.isdisjoint(source.ancestry) and _contents(source) not in content, "exposed copy"
        )
    return source


def registry(registration, verify):
    """Intake operator only. Verify all prior approvals before any new bare read."""
    return _approved(registration, verify, {})


def _observe(source, reg, pair, seen):
    if pair is None:
        raise LookupError("missing pair")
    observed = _pair(source, reg["selectors"], pair)
    for trial in pair:
        q = trial["request"]
        require(q["study"] == reg["study"] and q["producer"] == reg["producer"])
        require(q["nonce"] not in seen, "reused physical attempt")
        seen.add(q["nonce"])
    return observed


def _bootstrap(reg, pair, verify, actors, seen):
    source = _approved(reg, verify, actors)
    observed = _observe(source, reg, pair, seen)
    proof = [key("registration", reg), key("receipts", pair), observed]
    for role in ("intake", "curator"):
        _actor(verify, actors, role, "inventory", proof)
    return source, observed, key("inventory", proof)


def bootstrap(registration, pair, verify):
    """Replay private operator evidence. The raw inventory never leaves this boundary."""
    proof = _bootstrap(registration, pair, verify, {}, set())[2]
    if pair[0]["data"]["code"]:
        raise LookupError("failed source")
    return proof


def _eligibility(record, verify, actors, seen):
    _fields(record, "registration bootstrap baseline")
    reg = record["registration"]
    source, original, parent = _bootstrap(reg, record["bootstrap"], verify, actors, seen)
    baseline = record["baseline"]
    if record["bootstrap"][0]["data"]["code"]:
        require(baseline is None, "no dispatch after failed bootstrap")
        return source, False
    observed = _observe(source, reg, baseline, seen)
    require(encode(observed) == encode(original), "stage 0 inventory drift")
    _actor(verify, actors, "intake", "baseline", [parent, key("receipts", baseline), observed])
    return source, True


def eligibility(record, verify):
    """Recheck stage 0 evidence. Ranking also requires the complete signed universe."""
    source, ok = _eligibility(record, verify, {}, set())
    if not ok:
        raise LookupError("failed source")
    return source.id


def _place(records, verify, actors):
    if not records:
        raise LookupError("no eligible sources")
    require(type(records) is list)
    seen = set()
    results = [_eligibility(r, verify, actors, seen) for r in records]
    sources = [s for s, _ in results]
    failed = {s.record["plan"]["origin"] for s, ok in results if not ok}
    groups = ancestry(sources)
    regs = [r["registration"] for r in records]
    require(len({(reg["study"], reg["producer"]) for reg in regs}) == 1)
    ids = {r["row"]["origin"]: r["row"]["approval"] for r in regs}
    prior = {r["row"]["origin"]: r["prior"]["role"] for r in regs}
    blocked = {groups[p] for p in groups if prior[p] != prior[groups[p]]}
    blocked.update(failed)
    ordered = sorted((p for p in groups if groups[p] == p and p not in blocked), key=_rank)
    eligible = {p: i for i, p in enumerate(ordered, 1)}
    fresh = [p for p in ordered if prior[p] is None]
    if len(fresh) < 3:
        raise LookupError("insufficient newcomer families")
    pair = fresh[:2]
    dev = [fresh[2]]
    dev.extend([p for p in ordered if p not in fresh[:3] and prior[p] in (None, "dev")][:2])
    train = [p for p in ordered if p not in pair + dev and prior[p] in (None, "train")][:5]
    if len(train) < 5 or len(dev) < 3:
        raise LookupError("insufficient role capacity")
    selected = train + dev + pair
    rank = {p: i for i, p in enumerate((p for p in fresh if p in selected), 1)}
    slots = [
        [ids[p], eligible[p], i, "train" if i <= 5 else "dev" if i <= 8 else "sealed", rank.get(p)]
        for i, p in enumerate(selected, 1)
    ]
    roles = dict(
        study=regs[0]["study"],
        baseline=key("baseline", records),
        slots=slots,
        pair=[ids[p] for p in pair],
    )
    dispositions = [
        [
            ids[p],
            "failed"
            if p in failed
            else "placed"
            if p in selected
            else "unplaced"
            if p in eligible
            else "ancestry",
        ]
        for p in ids
    ]
    return roles, [roles, [key("registration", r) for r in regs], dispositions]


def placement(records, verify):
    """Deterministic proposed private role map. Only verify_roles checks its signatures."""
    return _place(records, verify, {})[0]


def verify_roles(records, roles, verify):
    actors = {}
    expected, projection = _place(records, verify, actors)
    require(encode(roles) == encode(expected), "role map drift")
    for role in ("coordinator", "intake"):
        _actor(verify, actors, role, "placement", projection)


def history_binding(fix, parent, ticket, archive, body, *, read):
    """Recompute an H identity from retained bytes. No execution or issue approval.

    Only an independent issuer can attest the archived text and absence of solution
    hints. This pure check ties their digest to a real commit, test and overlay.
    """
    from ..history import _LINK, _edits, _objects
    from . import interventions

    _fields(ticket, "origin number created revision uri body archive review")
    _id(ticket["review"])
    require(type(ticket["number"]) is int and ticket["number"] > 0)
    require(type(body) is bytes and type(archive) is bytes)
    require(sha(body) == ticket["body"] and sha(archive) == ticket["archive"])
    require(fix.record["parents"] == [parent.record["oid"]])
    for sample in (fix, parent):
        require(sample.id == sample.approval)
        workspace(sample, sample.files)
        require(sample.record["graph"] == lg1.key("ancestry", sample.ancestry))
    plan = fix.record["plan"]
    origin = plan["origin"]
    require(origin == parent.record["plan"]["origin"] == ticket["origin"])
    oid = fix.record["oid"]
    require(parent.ancestry == {k: v for k, v in fix.ancestry.items() if k != oid})
    path, _ = _bare(lg1.ROOT if origin in {p["origin"] for p in rows()} else ROOT, origin, oid)
    header, _, message = _objects(path, [oid], "commit")[oid].partition(b"\n\n")
    require(
        [line[7:].decode() for line in header.splitlines() if line.startswith(b"parent ")]
        == fix.record["parents"]
    )
    times = {}
    for ident in ("author", "committer"):
        lines = [line for line in header.splitlines() if line.startswith((ident + " ").encode())]
        require(len(lines) == 1)
        times[ident] = int(lines[0].split()[-2])
    changes = _edits(path, [oid])[oid]
    tests = [e for e in changes if e["path"] in plan["suite"]]
    require(tests and all(e["status"] in ("M", "A") and e["new_mode"] == "100644" for e in tests))
    for test in tests:
        require(fix.files[test["path"]] == _objects(path, [test["after"]], "blob")[test["after"]])
    lead = dict(
        origin=origin,
        fix=oid,
        parent=parent.record["oid"],
        tests=tests,
        issues=sorted({int(i) for i in _LINK.findall(message)}),
        **times,
    )
    lg1.issue_key(ticket, archive, body, lead)
    overlay = interventions._verified_parent(fix, parent, read)
    changeset = interventions.hunks(fix.files, overlay)
    require(
        {e[0] for e in changeset}
        == {e["path"] for e in changes if production(e["path"], plan["roots"])}
    )
    require(interventions.variant(fix, "H", changeset, 0, parent=overlay) == overlay)
    return key(
        "history-suite", [lead, ticket, fix.id, parent.id, workspace(fix, overlay), changeset]
    )
