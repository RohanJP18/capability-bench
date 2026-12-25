"""Local V12 training view. Validate candidate, split, response, grade, replay and mask."""

import ast
import json
import sqlite3
from collections import Counter
from functools import lru_cache

from . import calibration as cal
from . import coupled as co
from . import experts as ex
from . import quality as q
from .audit import audit_control
from .generation import CONTRACTS, checks, tree
from .partition import assignment
from .provision import database, persist
from .sources import REPOS, ROOT, dump, sha, snapshot_id
from .verification import expected, read

BLOCKED = ex.PROTECTED | {"boltons.pairwise", "more.ilen", "more.sliced"}
# A family of variants counts once. Pairing never adds a new mechanism.
LABELS = {
    "boltons.a10n": "minimum abbreviation length",
    "boltons.chunked": "chunk quota",
    "boltons.first": "predicate filtering",
    "boltons.same": "equality test polarity",
    "boltons.split_iter": "zero-split group materialization",
    "humanize.apnumber": "numeric word domain",
    "more.difference": "adjacent operand order",
    "more.interleave_evenly": "empty input iterator guard",
    "more.mark_ends": "first-item flag initialization",
    "more.ncycles": "repeat entire input",
    "more.repeat_each": "repeat individual elements",
    "more.polynomial_derivative": "coefficient and exponent alignment",
    "more.polynomial_eval": "coefficient and exponent alignment",
    "more.powerset": "subset cardinality coverage",
    "more.sliced": "slice stride or origin",
    "inflection.ordinal": "ordinal suffix exceptions",
    "inflection.ordinalize": "suffix argument forwarding",
    "inflection.dasherize": "word delimiter substitution",
    "inflection.humanize": "word delimiter substitution",
    "inflection.underscore": "word delimiter substitution",
    "toolz.cons": "prepend sequence order or multiplicity",
    "toolz.count": "sized fast-path cardinality",
    "toolz.drop": "skip cursor",
    "toolz.nth": "direct positional indexing",
    "toolz.sliding_window": "parallel iterator width",
    "toolz.tail": "suffix slicing",
    "toolz.take": "prefix truncation",
    "toolz.take_nth": "slice stride or origin",
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def check_split(rows):
    marks = {}
    for r in rows:
        keys = [("repo", r["repo"]), ("task", r["id"])]
        keys.extend(("task", v) for v in r.get("parents", []))
        keys.extend(("component", v) for v in r["prints"])
        keys.extend(("name", v.split(".")[-1]) for v in r["functions"])
        keys.extend(
            ("mechanism", m)
            for m in (
                [r["mechanism"]]
                if r["origin"] == "dependency"
                else {LABELS[x] for x in r["functions"]}
            )
        )
        for k in keys:
            require(marks.setdefault(k, r["split"]) == r["split"], "split collision")
        require(assignment(r["repo"]) == r["split"], "assignment")
    return len(marks)


def quarantine(rows):
    held = {
        k: sorted(BLOCKED.intersection(r["functions"]))
        for k, r in rows.items()
        if BLOCKED.intersection(r["functions"])
    }
    clean = {k: r for k, r in rows.items() if k not in held}
    check_split(clean.values())
    return clean, held


def verify_grade(g):
    require(
        len(g["repeat_hashes"]) == 2 and g["repeat_hashes"][0] == g["repeat_hashes"][1], "repeat"
    )
    require(snapshot_id(g["observations"]) == g["repeat_hashes"][0], "observation mismatch")


def verify_messages(row):
    require(
        row["loss_mask"] == [0, 1]
        and [x["role"] for x in row["messages"]] == ["user", "assistant"],
        "bad loss mask",
    )
    require(not ex.SENSITIVE.search(dump(row)), "sensitive")
    require(bool(json.loads(row["messages"][1]["content"])), "missing action")


@lru_cache(maxsize=200)
def grams(text, name):
    src = ex.section(text, name)[3]
    f = ast.parse(src).body[0]
    if ast.get_docstring(f) is not None:
        f.body.pop(0)
    f.name = "F"
    for node in ast.walk(f):
        if isinstance(node, ast.Name):
            node.id = "v"
        if isinstance(node, ast.arg):
            node.arg = "v"
    tokens = (
        ast.dump(f, annotate_fields=False)
        .replace("(", " ")
        .replace(")", " ")
        .replace(",", " ")
        .split()
    )
    return {tuple(tokens[i : i + 5]) for i in range(max(1, len(tokens) - 4))}


def near(rows):
    signatures = {}
    for r in rows:
        if r["origin"] == "dependency":
            items = zip(r["functions"], r["files"], strict=True)
        else:
            items = [(CONTRACTS[k].function, CONTRACTS[k].path) for k in r["functions"]]
        for name, path in items:
            label = r["repo"] + "." + name
            if label not in signatures:
                signatures[label] = (r["split"], grams(tree(r["repo"])[path], name))
    ratios = [
        (len(a & b) / len(a | b), k, j)
        for k, (s, a) in signatures.items()
        for j, (t, b) in signatures.items()
        if k < j and s != t
    ]
    return sorted(ratios, reverse=True)


def verify_original():
    db = sqlite3.connect(
        (ROOT / "discovery.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1", uri=True
    )
    controls = read(db, "observations")
    candidates = read(db, "candidates")
    rows = read(db, "partition")
    meta = read(db, "qualification")["run"]
    require(db.execute("PRAGMA integrity_check").fetchone() == ("ok",), "integrity")
    require(
        snapshot_id(candidates) == meta["manifest"]
        and snapshot_id(rows) == json.loads((ROOT / "protocol.json").read_text())["partition"],
        "drift",
    )
    require(meta["checks"] == snapshot_id({repo: checks(repo) for repo in REPOS}), "case drift")
    for k, r in rows.items():
        require(candidates[k].items() <= r.items() and r["status"] == "qualified", "task drift")
        audit_control(r, controls, expected(r["repo"]))
    db.close()
    return rows, len(candidates)


def records(db):
    raw, original = verify_original()
    clean, held = quarantine(raw)
    edge_refs = read(db, "edge_native")
    edges = read(db, "edges")
    rejected = read(db, "edge_rejected")
    candidates = co.generate() + (
        [co.chain()] if read(db, "feedback")["generator"]["functions"] == 3 else []
    )
    frozen = json.loads((ex.OUT / "edge_protocol.json").read_text())
    require(snapshot_id(candidates) == frozen["candidates"], "edge candidate drift")
    require(
        set(frozen["ids"]) == set(edges) | set(rejected) and not set(edges) & set(rejected),
        "incomplete edges",
    )
    for task in candidates:
        record = (edges | rejected)[task["id"]]
        require(snapshot_id(record["task"]) == snapshot_id(task), "edge content drift")
        if task["id"] in rejected:
            try:
                co.validate({k: v[2] for k, v in task["cases"].items()}, *record["observations"])
            except ValueError as error:
                require(str(error) == record["reason"], "rejection drift")
            else:
                raise ValueError("incorrect rejection")
    for k, r in edges.items():
        s = r["task"]
        gold = {name: v[2] for name, v in s["cases"].items()}
        require(co.validate(gold, *r["observations"]) == r["miss"], "edge controls")
        for variant in ("reference", "alternate"):
            g = edge_refs[k + "/" + variant]
            verify_grade(g)
            require(
                g["reward"] == 1 and g["submission"] == snapshot_id(s["states"][variant]),
                "edge positive",
            )
        clean[k] = {**s, "prints": [snapshot_id([p, t]) for p, t in s["states"]["broken"].items()]}
    total = check_split(clean.values())
    ratios = near(clean.values())
    require(ratios[0][0] < 0.85, "review near clones")
    labels = Counter()
    rows = {}
    for k, r in clean.items():
        mechs = (
            [r["mechanism"]]
            if r["origin"] == "dependency"
            else sorted({LABELS[x] for x in r["functions"]})
        )
        labels.update(mechs)
        rows[k] = dict(
            id=k,
            repository=r["repo"],
            revision=r["revision"],
            origin=r["origin"],
            files=r["files"],
            functions=r["functions"],
            mechanisms=mechs,
            split=r["split"],
            evidence="edge" if k in edges else "discovery",
            hash=snapshot_id(r),
        )
    require(len(labels) >= 30, "insufficient mechanisms")
    summary = dict(
        candidates=original + len(json.loads((ex.OUT / "edge_protocol.json").read_text())["ids"]),
        original_retained=len(raw),
        quarantined=len(held),
        eligible=len(clean),
        labels=labels,
        mechanisms=len(labels),
        origins=Counter(v["origin"] for v in rows.values()),
        splits=Counter(v["split"] for v in rows.values()),
        repositories=Counter(v["repository"] for v in rows.values()),
        multifile=sum(len(v["files"]) > 1 for v in rows.values()),
        coupled=len(edges),
        membership_keys=total,
        closest_cross_split=ratios[:5],
        cross_split_pairs=len(ratios),
        near_threshold=0.85,
    )
    return rows, held, summary


def verify_native(g, repo, cases, baseline):
    verify_grade(g)
    base = baseline[repo + ("-fixed" if REPOS[repo][2] else "")]
    gold = {k: v[2] for k, v in {**checks(repo), **cases}.items()}
    decision = q.compare(gold, g["observations"]["obs"], g["observations"]["native"], base)
    require(decision.items() <= g.items(), "grade drift")


def expert_rows(db, eligible):
    baseline = json.loads((ROOT / "baseline.json").read_text())
    raw = read(db, "expert_v1")
    edges = read(db, "edges")
    jobs = list(q.demonstrations()) + list(q.edge_demos(db))
    require(
        len(raw) == len(jobs) and set(raw) == {x["task"] for x in jobs}, "incomplete expert batch"
    )
    keep = []
    removed = {}
    for x in jobs:
        k = x["task"]
        files = x.pop("edits")
        data = raw[k]
        require(snapshot_id(x) == snapshot_id({field: data[field] for field in x}), "expert replay")
        require(data["submission"] == snapshot_id(files), "wrong final workspace")
        extra = edges[k]["task"]["cases"] if k in edges else {}
        verify_native(data, x["repo"], extra, baseline)
        if not data["reward"]:
            removed[k] = "unsolved"
            continue
        if k not in eligible:
            removed[k] = "holdout similarity"
            continue
        row = eligible[k]
        require(row["split"] == "train" and x["expert"].startswith("v12e"), "ineligible expert")
        cluster = snapshot_id([x["repo"], sorted(x["functions"])])
        upstream_match = all(v == tree(x["repo"])[p] for p, v in files.items())
        # Scores are auditable checks, never a surrogate for the terminal reward.
        checks_passed = dict(
            source_replay=True,
            stable_twice=True,
            hidden_behavior=not data["failed"],
            native_clean=not data["native_failed"],
            all_functions_addressed={e[0] for e in x["action"]}
            == {name.split(".")[-1] for name in x["functions"]},
        )
        score = sum(checks_passed.values()) / len(checks_passed)
        if score != 1:
            removed[k] = "partial edit coverage"
            continue
        messages = [
            dict(role="user", content=ex.RULES + "\n" + dump(x["prompt"])),
            dict(role="assistant", content=dump(x["action"])),
        ]
        example = dict(
            task_id=k,
            cluster=cluster,
            repository=x["repo"],
            revision=row["revision"],
            origin=x["origin"],
            functions=x["functions"],
            mechanisms=row["mechanisms"],
            files=row["files"],
            messages=messages,
            loss_mask=[0, 1],
            quality=score,
            quality_checks=checks_passed,
            author=x["expert"],
            source="Codex expert",
            protocol=x["protocol"],
            verdict=snapshot_id(data),
            reward=1,
            exact_upstream_bytes=upstream_match,
            submission=data["submission"],
        )
        verify_messages(example)
        keep.append(example)
    selected = []
    seen = set()
    distribution = Counter()
    for example in sorted(keep, key=lambda x: (x["origin"] != "historical", x["task_id"])):
        k = example["task_id"]
        if example["cluster"] in seen:
            removed[k] = "same function set"
            continue
        if any(distribution[name] >= 14 for name in example["functions"]):
            removed[k] = "function quota"
            continue
        selected.append(example)
        seen.add(example["cluster"])
        distribution.update(example["functions"])
    n = Counter(e["repository"] for e in selected)
    for row in selected:
        # The optional weight makes each repository contribute equally in expectation.
        row["repository_weight"] = len(selected) / (len(n) * n[row["repository"]])
    require(
        len({snapshot_id(t["messages"]) for t in selected}) == len(selected),
        "duplicate supervision",
    )
    require(len(selected) >= 50, "insufficient distinct expert responses")
    stats = dict(
        graded=len(raw),
        verified=sum(g["reward"] for g in raw.values()),
        selected=len(selected),
        excluded=Counter(removed.values()),
        repository=n,
        by_origin=Counter(e["origin"] for e in selected),
        distinct_submissions=len({e["submission"] for e in selected}),
        exact_upstream_bytes=sum(e["exact_upstream_bytes"] for e in selected),
        multi_file=sum(len(e["files"]) > 1 for e in selected),
        independent_contexts=len({e["author"] for e in selected}),
        distinct_clusters=len(seen),
        function_count=len(distribution),
        unique_response_texts=len({m["messages"][1]["content"] for m in selected}),
    )
    return selected, removed, stats


def check_pair(db):
    baseline = json.loads((ROOT / "baseline.json").read_text())
    pinned = cal.inspected(db)
    natives = read(db, "paired_native")
    grades = read(db, "paired_grade")
    require(cal.spent(db) <= cal.LIMIT, "paid cap")
    require(
        snapshot_id(cal.protocol()) == snapshot_id(read(db, "protocol")["paired"]), "paired drift"
    )
    for h, r in natives.items():
        verify_native(r, "inflection", {}, baseline)
        require(h == r["submission"], "grade key")
    for k, x in pinned.items():
        gid = snapshot_id(x["edits"])
        g = grades[k]
        require(
            g["submission"] == gid
            and g["reward"] == natives[gid]["reward"]
            and g["diagnosis"] == x["diagnosis"]
            and g["localization"] == x["localization"],
            "model grade",
        )
    report = cal.summarize(db)
    require(
        report == read(db, "profiles")["paired"]
        and co.target(report) == read(db, "feedback")["generator"],
        "profile drift",
    )
    return report


def write_artifacts(db, version, selected, rows, card):
    import pyarrow as pa
    import pyarrow.parquet as pq

    folder = ex.OUT / "releases" / version
    folder.mkdir(parents=True, exist_ok=True)
    for row in selected:
        persist(db, "training/" + version, row["task_id"], row)
    for k, v in rows.items():
        persist(db, "tasks/" + version, k, v)
    ordered = list(read(db, "training/" + version).values())
    require(ordered == sorted(selected, key=lambda x: x["task_id"]), "missing canonical rows")

    def write(path, content):
        if not path.exists():
            with path.open("xb") as f:
                f.write(content)
        require(path.read_bytes() == content, "immutable export drift")

    write(folder / "train.jsonl", ("".join(dump(x) + "\n" for x in ordered)).encode())
    buf = pa.BufferOutputStream()
    pq.write_table(pa.Table.from_pylist(ordered), buf, compression="zstd")
    write(folder / "train.parquet", buf.getvalue().to_pybytes())
    require(
        pq.read_table(folder / "train.parquet").to_pylist()
        == ordered
        == list(map(json.loads, (folder / "train.jsonl").read_text().splitlines())),
        "export roundtrip",
    )
    for row in ordered:
        verify_messages(row)
    write(
        folder / "tasks.jsonl",
        "".join(dump(v) + "\n" for v in read(db, "tasks/" + version).values()).encode(),
    )
    ex.immutable(folder / "card.json", card)
    e = card["experts"]
    t = card["tasks"]
    md = f"""# V12 · {version[:12]} · local development data

## Intended use

Study Python function-edit supervision from pinned upstream library projections. Each row is
one Codex-authored answer conditioned on public code and examples. The assistant action is a
JSON array of exact substitutions. Weights are at message level. Mask the user and train on the
assistant, with optional inverse repository sampling. Check token boundaries before training.

## Coverage

{t["eligible"]} eligible tasks across {len(t["repositories"])} repositories and
{t["mechanisms"]} manually grouped behavioral mechanisms. The {t["coupled"]} dependency tasks
require a caller to agree with helpers in other files. Source revisions and files are listed in
tasks.jsonl.

{e["selected"]} training examples from {e["independent_contexts"]} expert sessions.
{e["multi_file"]} span multiple files. There are {e["distinct_submissions"]} exact final file
sets. Reconstructed source often matches the original upstream version. Each selected answer
passed two fresh behavior and upstream runs with the full selected test inventory. Exclusions
and source counts appear in card.json.

## Limits

The experts saw function excerpts and worked on disjoint functions within each batch. Their
contexts shared an underlying model family. Access restrictions for expert sessions were
procedural. These examples provide single-turn patch supervision. They provide no evidence of
autonomous repository navigation, tool-use recovery, hidden reasoning or transfer to a trained
model.

The ten paired development tasks come from one repository. Both models saturated this subset.
New dependency tasks were selected for structural difficulty and remain outside the paid
comparison. Similarity checks do not exclude public pretraining contamination. Grouped
weighting can amplify a small repository.

Original licenses and their digests are retained in the local catalog. Local analysis only.
Independent rights review is pending before redistribution.
"""
    write(folder / "DATASET_CARD.md", md.encode())
    manifest = {
        f.name: sha(f.read_bytes()) for f in sorted(folder.iterdir()) if f.name != "manifest.json"
    }
    persist(db, "release", version, manifest)
    ex.immutable(folder / "manifest.json", manifest)
    return folder


def build():
    db = database()
    require(db.execute("PRAGMA integrity_check").fetchone() == ("ok",), "database")
    isolation = read(db, "isolation")
    require(
        len(isolation["buildkit"]) == 2
        and all(
            probe["uid"] == 65534
            and all(
                probe[flag]
                for flag in ("no_route", "fresh", "landlock", "persisted", "symlink_rejected")
            )
            for probe in isolation["buildkit"]
        ),
        "smoke drift",
    )
    require(
        isolation["fresh_grader"] == [dict(reward=0, original=True), dict(reward=1, original=True)],
        "tamper",
    )
    models = check_pair(db)
    rows, held, tasks = records(db)
    selected, removed, stats = expert_rows(db, rows)
    baseline = json.loads((ROOT / "baseline.json").read_text())
    edges = read(db, "edges")
    for tag, g in read(db, "edge_native").items():
        item = edges[tag.split("/")[0]]["task"]
        cases = {
            k: v
            for e in edges.values()
            if e["task"]["repo"] == item["repo"]
            for k, v in e["task"]["cases"].items()
            if k in g["observations"]["obs"]
        }
        require(set(item["cases"]) <= set(cases), "missing boundary")
        verify_native(g, item["repo"], cases, baseline)
    card = dict(
        schema="v12-expert-1",
        tasks=tasks,
        experts=stats,
        calibration=models["by_model"],
        split_exclusions=held,
        expert_exclusions=removed,
        images=read(db, "images"),
        catalog=read(db, "catalog"),
        calibration_hash=snapshot_id(models),
        licenses="local review only",
        release_scope="single-step supervised repair",
    )
    version = snapshot_id([card, selected, rows])
    folder = write_artifacts(db, version, selected, rows, card)
    print(folder, flush=True)
    print(dump(stats), flush=True)
    print(dump(tasks))
    db.close()


if __name__ == "__main__":
    build()
