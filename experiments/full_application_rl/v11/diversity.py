"""Structural overlap and exposure audit. Canonical repair scripts are privileged, not draws."""

import ast
import io
import keyword
import re
import time
import tokenize
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations

from ..core import digest, raw
from ..generation import factory
from ..store import Ledger
from . import qualify, tasks


@lru_cache(maxsize=512)
def _module(text):
    tree = ast.parse(text)
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
        if isinstance(node, ast.Import):
            imports.update(a.name for a in node.names)
        # Deliberately aggressive clone screen. Preserve node/operator types,
        # abstract every identifier, module and literal payload.
        if isinstance(node, ast.Constant):
            node.value = type(node.value).__name__
        for field, value in ast.iter_fields(node):
            if field in {"id", "arg", "name", "asname", "module", "attr"} and isinstance(
                value, str
            ):
                setattr(node, field, "_")
    return digest(ast.dump(tree)), imports, _grams([type(n).__name__ for n in ast.walk(tree)], 4)


def module(text):
    return _module(text)[0]


def _grams(tokens, n):
    return {" ".join(tokens[i : i + n]) for i in range(max(1, len(tokens) - n + 1))}


def _line(text):
    # A line may span a continued expression or an incomplete if/else suite.
    out = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text.strip()).readline):
            if tok.type == tokenize.NAME and not keyword.iskeyword(tok.string):
                out.append("name")
            elif tok.type in (tokenize.NUMBER, tokenize.STRING):
                out.append(tokenize.tok_name[tok.type])
            elif tok.type in (tokenize.OP, tokenize.NAME):
                out.append(tok.string)
    except tokenize.TokenError:
        # The prefix up to EOF is available for continued expressions.
        out.append("continued")
    return out


def _patch(task):
    return [(_line(bad), _line(good)) for _, good, bad, _ in task["edits"]]


def signatures(task):
    return dict(
        repair=digest(_patch(task)),
        shape=digest(sorted(module(s) for s in factory.expose(task).files.values())),
    )


def _position(source, line):
    # Normalized path of the smallest statement covering the targeted line.
    def search(node, path):
        for key, value in ast.iter_fields(node):
            children = value if isinstance(value, list) else [value]
            for j, c in enumerate(children):
                if isinstance(c, ast.stmt) and c.lineno <= line <= c.end_lineno:
                    return search(c, [*path, (key, j, type(c).__name__)])
        return path

    return search(ast.parse(source), [])


def describe(task):
    starter = factory.expose(task).files
    names = {name[:-3] for name in starter}
    repo = set()
    dependencies = 0
    for name, text in starter.items():
        _, imports, grams = _module(text)
        dependencies += len(imports & names)
        if name != "worker.py":
            repo.update(grams)
    edited = []
    commands = ["read worker.py", "test"]
    for filename, good, bad, _ in task["edits"]:
        source = starter[filename]
        lines = source.splitlines()
        if lines.count(bad) != 1:
            raise ValueError("ambiguous repair location")
        n = lines.index(bad) + 1
        edited.append(digest(_position(source, n)))
        commands.extend([f"read {filename}", f"edit {filename} {n} {good.strip()}"])
    commands.extend(["test", "submit"])
    # Retain the domain context but remove common I/O instructions and worked answers.
    issue = re.split(r"\n(?:Input |Example |Run worker\.py )", task["ticket"], maxsplit=1)[0]
    words = re.findall(r"[a-z]+", issue.lower())
    patches = _patch(task)
    patch_features = set()
    for before, after in patches:
        patch_features.update(_grams([*before, "->", *after], 3))
    sig = signatures(task)
    return dict(
        id=task["id"],
        split=task["split"],
        family=task["family"],
        semantic=digest([task["family"], task["semantic"]]),
        files=len(starter),
        dependencies=dependencies,
        faults=len(edited),
        lines=sum(len(s.splitlines()) for s in starter.values()),
        source_bytes=sum(len(s.encode()) for s in starter.values()),
        reference=digest(sorted(module(s) for s in task["files"].values())),
        starter=sig["shape"],
        patch=sig["repair"],
        issue=digest(words),
        site=digest(edited),
        site_keys=edited,
        patch_keys=[digest(p) for p in patches],
        script=digest(commands),
        scripted_actions=len(commands),
        normalized_script=digest([after for _, after in patches]),
        shape=digest([x.split()[0] for x in commands]),
        features=dict(algorithm=repo, issue=_grams(words, 2), patch=patch_features),
    )


FIELDS = (
    "family",
    "semantic",
    "reference",
    "starter",
    "patch",
    "issue",
    "site",
    "script",
    "normalized_script",
    "shape",
)
SPLITS = ("train", "development", "structure", "family")


def _cluster(items, field):
    counts = Counter(row[field] for row in items)
    sizes = sorted(counts.values(), reverse=True)
    return dict(
        unique=len(sizes),
        largest=sizes[0],
        sizes=sizes,
        effective=len(items) ** 2 / sum(n * n for n in sizes),
    )


def _overlap(prior, current):
    cross = {}
    for field in FIELDS:
        seen = {r[field] for r in prior}
        cross[field] = sum(r[field] in seen for r in current)
    for field in ("patch_keys", "site_keys"):
        seen = {key for row in prior for key in row[field]}
        cross[field] = sum(key in seen for row in current for key in row[field])
    return cross


def _nearest(item, prior):
    def score(left, right):
        both = len(left & right)
        return both / max(1, len(left) + len(right) - both)

    out = {}
    for kind, values in item["features"].items():
        choices = [
            (score(values, r["features"][kind]), r["id"]) for r in prior if r["id"] != item["id"]
        ]
        if choices:
            similarity, identity = max(choices)
            out[kind] = dict(similarity=similarity, id=identity)
    return out


def analyze(rows):
    groups = defaultdict(list)
    for item in rows:
        groups[item["split"]].append(item)
    if len({r["id"] for r in rows}) != len(rows) or set(groups) - set(SPLITS):
        raise ValueError("invalid roster")
    by_split = {split: groups[split] for split in SPLITS if groups[split]}
    costs = {}
    for split, items in by_split.items():
        costs[split] = {}
        for key in ("lines", "files", "source_bytes", "scripted_actions", "dependencies", "faults"):
            values = [x[key] for x in items]
            costs[split][key] = dict(
                min=min(values), mean=sum(values) / len(values), max=max(values)
            )
    return dict(
        counts={split: len(group) for split, group in by_split.items()},
        costs=costs,
        clusters={s: {k: _cluster(v, k) for k in FIELDS} for s, v in by_split.items()},
        leakage={
            f"{s}->{t}": _overlap(a, b) for (s, a), (t, b) in combinations(by_split.items(), 2)
        },
        nearest={
            row["id"]: {
                s: _nearest(row, b)
                for s, b in by_split.items()
                if s in ("train", "development") or s == row["split"]
            }
            for row in rows
            if row["split"] != "train"
        },
    )


def corpus():
    # The full legacy training pool is a conservative superset of both SFT subsets.
    for family, split in factory.SPLITS.items():
        if split == "train":
            for index in range(factory.COUNT):
                yield describe(factory.get(family, index))
    for index in range(36):
        yield describe(tasks.build(index))


def run():
    t0 = time.monotonic()
    gate = {s: qualify.admitted(split=s) for s in qualify.ROSTERS}
    data = list(corpus())
    report = analyze(data)
    rows = [{k: v for k, v in row.items() if k != "features"} for row in data]
    payload = dict(rows=rows, report=report)
    path = qualify.ROOT / "overlap"
    with Ledger(path) as db:
        cfg = dict(gate=digest(gate), rows=digest(rows))
        if db.get("overlap") is None:
            db.start("overlap", cfg)
            db.finish("overlap", payload)
        if db.db.execute("SELECT config FROM runs WHERE name='overlap'").fetchone() != (
            raw(cfg),
        ) or raw(db.get("overlap")) != raw(payload):
            raise ValueError("overlap drift")
    (path / "report.json").write_text(raw(report) + "\n", encoding="utf8")
    (path / "rows.jsonl").write_text("".join(raw(x) + "\n" for x in rows), encoding="utf8")
    print(report["counts"], digest(report), round(time.monotonic() - t0, 3))


if __name__ == "__main__":
    run()
