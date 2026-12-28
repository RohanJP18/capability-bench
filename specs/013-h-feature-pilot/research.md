# H9 | Evidence behind the pilot

[Plan](plan.md) · [Previous research rationale](../012-h-feature-discovery/research.md)

## What changed

[H7 results](../011-h-multistage/results.md) record 96 solves in 96 scorable primary attempts. The median solve took about two minutes. The linked-history experiment retained zero of 287 windows automatically. A long chain alone is a poor reason to expect difficulty.

[H8 results](../012-h-feature-discovery/results.md) demonstrate that real projects and independent controls can work. The narrow construction route constrained supply. The six most recent screened drafts overlapped earlier cases. Reusing that batch would answer the wrong question. The upstream evidence includes real histories, cumulative regression checks and separate performance testing. H9 isolates the feature question. It does not test staged delivery or efficiency tasks.

**Hypothesis** A feature with a documented public goal and multiple interacting operations will yield harder tasks than a missing function. A small correct solution, a contract that discloses the implementation, or strong model familiarity could defeat the hypothesis. The proposed experiment measures absolute difficulty on a fixed profile. Without a matched comparison it cannot establish a causal improvement over H7 or H8.

## Read-only supply check

Reproduced December 27, 2026 against local H8 `coverage-01` and its pinned development mirrors. Count projects at this step by registered origin. Family independence is a later check. These are descriptive screens. The two rows with 42 changes use different predicates.

| Predicate | Changes | Origins |
|---|---:|---:|
| At most 200 first-parent entries per healthy origin, excluding roots | 2,991 | 17 |
| At least one production Python file touched and Python test lines added | 559 | 17 |
| At least two production Python files touched and Python test lines added | 153 | 15 |
| Of the 153, documentation lines also added | 42 | 12 |
| Of the 153, at least two newly named assertion-bearing tests | 42 | 12 |
| Of those 42 with new test names, documentation lines also added | 13 | 7 |

JMESPath supplied 15 of the 42 with new names, boltons 6 and toolz 5. Capping each of the 12 origins at two would leave at most **19** slots in that screen, even before checking ancestry, exposure, validity and interactions. Failing to find ten is a realistic possibility. Report exactly which filter loses supply. The single-file stream has its own denominator.

This screen counts paths and syntax only. It uses Python production roots, Git first-parent diffs without rename detection and the test paths with additions. A moved, renamed or redundant test can look new. A modified old test can be missed. Warnings about escape sequences in historical source are recorded during parsing. The scan did not execute upstream code, qualify tasks or call agents.

Two inspected JMESPath examples are `40127ac6de73750b573c7a93224c0c88cf232f7b` and `365c9b886858bcdb6da2bc29a6bd60331dab705c`. Include these changes, any other inspected cases and overlapping lineages in the exposure ledger before selection.

## Why these choices

| Choice | Reason | Risk to report |
|---|---|---|
| One parent and one real change | Preserves a natural starting state and developer-provided solution. A first-parent merge may represent a whole request. | Mixed changes must have one coherent public goal. Reject unrelated bundles. |
| Existing assertions plus a public specification | Allows a feature without executable documentation to enter. | Reject uncovered expectations. Private examples cannot leak into prompts. |
| Interacting partial solutions | Distinguishes a combined behavior from an unrelated list of requirements. | Some real but indivisible features will be lost. |
| Independent blind solution | Establishes that the public task permits another correct implementation. | Selects for solvability by this builder. Report attrition and cost. |
| Three attempts per task and one absolute target | Measures the generator early with a fixed budget. | Three draws give weak task-level estimates. Treat the result as a pilot. Avoid claims about unseen families, training contamination or large-scale yield. |

## Reproduce the descriptive screen

Run the following Python from the repository root with the existing development environment and the original quiescent H8 database and mirrors. Do not point immutable mode at a live writer. This diagnostic uses H8 internals and must stay independent of the future eligibility algorithm. Require all 17 origins and no read or parse exclusions before comparing these counts.

```python
import sqlite3, ast
from collections import Counter
from pathlib import Path
from tools.lg3_h8 import h8_sources as s, decode
from experiments.full_application_rl.v13.local_generation_v3 import h8_contract as cc

u = (
    Path("results/full-application-rl/v13/local-generation-v3/h-v8/coverage-01/study.sqlite3")
    .resolve()
    .as_uri()
    + "?mode=ro&immutable=1"
)
db = sqlite3.connect(u, uri=True)
c = s.catalog()
healthy = [
    n
    for n, r in db.execute(
        "select slot,result from jobs where kind='source' and state='complete' order by slot"
    )
    if "tests" in decode(r)
]
db.close()


def is_test(p):
    a = p.split("/")
    return p.endswith(".py") and (
        set(a[:-1]) & {"test", "tests", "testing"}
        or a[-1].startswith("test_")
        or a[-1].endswith("_test.py")
    )


def is_doc(p):
    return (
        p.startswith(("docs/", "doc/")) or p.lower().startswith("readme")
    ) and p.lower().endswith((".md", ".rst", ".txt"))


def log(n):
    p = c[n]
    repo = s.mirror(s._pin(p)) if p.get("ancestors") else s.sources.repo(n)
    hist = s._git(
        repo,
        "log",
        "--first-parent",
        "--diff-merges=first-parent",
        "--no-renames",
        "--format=__H8__%H %P",
        "--numstat",
        "-200",
        p["revision"],
    ).decode(errors="replace")
    for z in hist.split("__H8__")[1:]:
        line, *rows = z.splitlines()
        ids = line.split()
        if len(ids) < 2:
            continue
        files = {}
        for row in rows:
            if row.count("\t") < 2:
                continue
            a, b, k = row.split("\t", 2)
            if a.isdigit():
                files[k] = int(a), int(b)
        prod = [
            k
            for k in files
            if not is_test(k)
            and k.endswith(".py")
            and k.startswith(tuple(v + "/" for v in p["roots"]))
        ]
        test = [k for k, (a, b) in files.items() if is_test(k) and a > 0]
        docs = [k for k, (a, b) in files.items() if is_doc(k) and a > 0]
        yield repo, ids[0], ids[1], prod, test, docs


data = []
for n in healthy:
    data.extend((n, *parts) for parts in log(n))

print(len(healthy), len(data), len(set(x[0] for x in data)))


def show(data, cond):
    q = [x for x in data if cond(*x[4:])]
    print(len(q), len(set(x[0] for x in q)))
    return q


both = show(data, lambda p, t, d: p and t)
multi = show(data, lambda p, t, d: len(p) >= 2 and t)
withdoc = show(data, lambda p, t, d: p and t and d)
all3 = show(data, lambda p, t, d: len(p) >= 2 and t and d)


def named(data):
    tree = ast.parse(data)
    return {
        k
        for k, fn in cc._definitions(tree)
        if k.split(".")[-1].startswith("test_")
        and any(
            isinstance(z, ast.Assert)
            or (
                isinstance(z, ast.Call)
                and isinstance(z.func, ast.Attribute)
                and z.func.attr.startswith("assert")
            )
            for z in ast.walk(fn)
        )
    }


usable = []
reasons = Counter()
for item in multi:
    n, repo, r, b, p, t, d = item
    try:

        def read(rev):
            mapping = {}
            items = s._git(repo, "ls-tree", "-r", "-z", rev, "--", *t).split(b"\0")
            for row in items:
                if not row:
                    continue
                meta, k = row.split(b"\t", 1)
                if meta.split()[1] == b"blob":
                    mapping[k.decode()] = meta.split()[2].decode()
            return mapping

        old, new = read(b), read(r)
        if len(t) > 24 or any(k not in new for k in t):
            reasons["size or path"] += 1
            continue
        from experiments.full_application_rl.v13.history import _objects

        obj = _objects(repo, sorted(set(old.values()) | set(new.values())), "blob")

        def extract_ids(paths):
            return set.union(set(), *(named(obj[oid]) for oid in paths.values()))

        ids = extract_ids(new) - extract_ids(old)
        if len(ids) >= 2:
            usable.append((item, ids))
        else:
            reasons["few"] += 1
    except Exception as exc:
        reasons[type(exc).__name__] += 1
print(len(usable), len(set(k[0] for k, x in usable)), reasons)
print("docs", sum(bool(k[-1]) for k, x in usable), len(set(k[0] for k, x in usable if k[-1])))
print(Counter(k[0] for k, ids in usable))
```
