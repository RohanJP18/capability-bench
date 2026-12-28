"""H9 conservative overlap closure, followed by bounded deterministic quota search."""

import sqlite3
from collections import Counter
from contextlib import closing

from . import decode, h8_select, require
from .h9_controls import CATEGORIES
from .h9_history import BASE, EXAMPLES, identity


def prior():
    """H7 unresolved historical coordinates exclude the whole affected origin."""
    path = BASE.parent / "h-v7/panel-v1/calibration/panel.sqlite"
    require(path.is_file(), "missing historical exposures")
    with closing(sqlite3.connect(path.as_uri() + "?immutable=1", uri=True)) as db:
        [(raw,)] = db.execute("select body from study").fetchall()
        study = decode(raw)
    origins = {r["origin"] for arm in ("primary", "comparison") for r in study[arm]}
    symbols = set()
    studies = sorted(BASE.glob("*/study.sqlite3"))
    require(
        {"development-02", "screened-02"} <= {p.parent.name for p in studies},
        "incomplete H8 history",
    )
    for path in studies:
        require(not path.with_name(path.name + "-wal").exists(), "historical writer")
        with closing(sqlite3.connect(path.as_uri() + "?immutable=1", uri=True)) as db:
            for (raw,) in db.execute(
                "select result from jobs where kind='draft' and state='complete'"
            ):
                row = decode(raw)
                for span in row["spans"]:
                    symbols.add((row["origin"], span["path"], span["name"]))
    return dict(
        history=sorted(EXAMPLES),
        origins=sorted(origins),
        symbols=[list(s) for s in sorted(symbols)],
    )


def lineages(leads, seen):
    """Conservatively count a whole qualified operation as a span across revisions.

    Connect renamed definitions via normalized bodies. Keep rejected leads as bridges.
    """
    known = {tuple(s) for s in seen["symbols"]}
    proofs = []
    for row in leads:
        operations = row["operations"]
        tokens = [
            (row["origin"], p.partition("::")[0], p.partition("::")[2].replace("::", "."))
            for p in operations
        ]
        symbols = [identity("symbol", list(t)) for t in tokens]
        shapes = sorted({op["shape"] for op in operations.values()})
        predicates = sorted({v["shape"] for v in row["tests"].values()})
        family = row["family"]
        exposed = (
            row["origin"] in seen["origins"]
            or row["child"] in seen["history"]
            or bool(known.intersection(tokens))
        )
        history = [row["child"], *symbols, *(identity("body", [family, x]) for x in shapes)]
        # Use original function bodies for cross-family token similarity. Shapes
        # alone lose operators when the H8 tokenizer anonymizes literals.
        code = row["implementation"]
        proofs.append(
            dict(
                id=row["id"],
                family=family,
                exposed=exposed,
                history=history,
                contract=identity("requirements", predicates),
                behavior=identity("behavior", shapes),
                spans=[[s, 1, 1] for s in symbols],
                predicates=predicates,
                implementation=code,
            )
        )
    return h8_select.lineages(proofs)


def capacity(rows):
    grouped = {}
    for row in rows:
        grouped.setdefault(row["family"], set()).add(row["lineage"])
    return min(sum(min(2, len(x)) for x in grouped.values()), len({r["lineage"] for r in rows}))


def select(rows, *, max_states=1_000_000):
    """First satisfying subsequence of the frozen order, no outcome-dependent swaps."""
    require(type(max_states) is int and 0 <= max_states <= 1_000_000, "search bound")
    require(len({r["id"] for r in rows}) == len(rows), "duplicate task")
    pool = [r for r in rows if r.get("exposed") is False and r["primary"] in CATEGORIES]
    visited = 0
    capped = False

    def search(start, chosen):
        nonlocal visited, capped
        if visited >= max_states:
            capped = True
            return []
        visited += 1
        families = Counter(r["family"] for r in chosen)
        kinds = Counter(r["primary"] for r in chosen)
        repos = {r["repository"] for r in chosen}
        lineages = {r["lineage"] for r in chosen}
        left = 10 - len(chosen)
        if not left:
            return [r["id"] for r in chosen] if len(repos) >= 5 and len(kinds) >= 4 else []
        if len(kinds) + left < 4 or len(repos) + left < 5:
            return []
        for i in range(start, len(pool) - left + 1):
            row = pool[i]
            if (
                row["lineage"] in lineages
                or families[row["family"]] >= 2
                or kinds[row["primary"]] >= 3
            ):
                continue
            answer = search(i + 1, chosen + [row])
            if answer or capped:
                return answer
        return []

    enough = capacity(pool) >= 10 and len({r["primary"] for r in pool}) >= 4
    selected = search(0, []) if enough else []
    reason = "" if selected else "search cap" if capped else "insufficient supply"
    return dict(selected=selected, visited=visited, reason=reason)
