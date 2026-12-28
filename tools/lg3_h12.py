"""Rank follow-up changes in pinned development projects without executing their code."""

import argparse
import ast
import difflib
import re
from collections import Counter
from datetime import datetime
from pathlib import PurePosixPath

from experiments.full_application_rl.v13.history import _git
from experiments.full_application_rl.v13.local_generation_v3 import h12_proof as proof
from experiments.full_application_rl.v13.local_generation_v3 import key, need, require
from experiments.full_application_rl.v13.local_generation_v3.h11_report import visible_prompt
from tools import lg3_h11_sources as src
from tools import lg3_h12_links as links

PUBLIC = {s["origin"]: s for s in src.sources.OPEN[:10]}
PRIORITY = ("reopened", "linked", "regression", "followup", "shared_behavior")
NOISE = set(
    """
also from implement implementation added adding recipe itertool about accept across after again
allow already also always another argument arguments avoid better before behavior behaviour
being breaking broken called cases change changed changes check clean cleanup code command
compatibility correct correctly create current default different does during empty ensure error
errors exception existing failure fails first fixes fixed follow function functions group
handling handle improve improved include incorrect instead issue issues keyword longer make
merge method methods missing more multiple name names nested only option options other parameter
parameters parse pass patch passing possible properly pull python raise regression remove
request respect return returns same should some specific string support test testing tests than
that their there these this type types update updated using value values version when where
which while with without work works wrong
""".split()
)
FIX = re.compile(
    r"\b(?:fix(?:e[sd])?|bugs?|broken|correct|repair|handle|avoid|prevent|"
    r"follow[ -]?up|restore|respect|ensure|edge case)\b",
    re.I,
)


def project(origin):
    if origin in PUBLIC:
        return PUBLIC[origin], src.sources.repo(origin)
    try:
        from tools import lg3_h10
    except ImportError as exc:
        raise ValueError("local development catalog unavailable") from exc

    pin = lg3_h10.src.catalog().get(origin)
    require(pin and pin["split"] == "development", "unknown development project")
    return pin, lg3_h10.h9.history.repo(pin)


def words(title):
    return set(re.findall(r"[a-z_][a-z0-9_]{3,}", title.lower())) - NOISE


def signal(a, b):
    if not set(a["package"]).intersection(b["package"]):
        return None
    if set(a["issues"]).intersection(b["issues"]):
        return "linked"
    if not words(a["title"]).intersection(words(b["title"])):
        return None
    if re.search(r"(?i)\bregress(?:ed|ions?)?\b", b["title"]):
        return "regression"
    return "followup" if FIX.search(b["title"]) else "shared_behavior"


def changes(spec, path):
    raw = _git(
        path,
        "log",
        "--first-parent",
        "--diff-merges=first-parent",
        "--format=%x00%ct %H %P%n%B%x00",
        "--no-renames",
        "--name-only",
        "-2500",
        spec["revision"],
    ).split(b"\0")
    require(len(raw) % 2 == 1, "malformed history")
    for pos in range(1, len(raw), 2):
        header, _, message = raw[pos].decode(errors="replace").partition("\n")
        stamp, *ids = header.split()
        if len(ids) < 2:
            continue
        require(all(src.sources.OID.fullmatch(x) for x in ids), "invalid parent")
        paths = raw[pos + 1].decode(errors="replace").splitlines()
        package = [p for p in paths if p.endswith(".py") and src.production(p, spec["roots"])]
        tests = [
            p
            for p in paths
            if p.endswith(".py")
            and (PurePosixPath(p).name.startswith("test") or p.endswith("_test.py"))
            and p not in package
        ]
        if not 1 <= len(package) <= 8 or not 1 <= len(tests) <= 8:
            continue
        lines = [
            s.strip() for s in message.splitlines() if s.strip() and not s.startswith("Merge ")
        ]
        if not lines or re.search(
            r"(?i)^(?:bump |revert |format |release |deprecate |drop support)", lines[0]
        ):
            continue
        yield dict(
            revision=ids[0],
            parent=ids[1],
            index=pos // 2,
            at=int(stamp),
            title=lines[0][:350],
            issues=sorted(set(map(int, re.findall(r"(?<![\w/])#([1-9]\d{0,9})\b", message)))),
            package=package,
            tests=tests,
        )


def scan(origin):
    spec, path = project(origin)
    commits = list(changes(spec, path))
    rows = []
    for i, b in enumerate(commits):
        for a in commits[i + 1 : i + 121]:
            gap = a["index"] - b["index"]
            if gap > 450:
                break
            kind = signal(a, b)
            if kind:
                shared = sorted(words(a["title"]) & words(b["title"]))
                score = (
                    4 * bool(set(a["tests"]) & set(b["tests"]))
                    + 2 * min(3, len(shared))
                    + 3 * any("_" in w for w in shared)
                    + 2 * bool(FIX.search(a["title"]))
                )
                rows.append(
                    dict(
                        origin=origin,
                        early=a,
                        late=b,
                        signal=kind,
                        gap=gap,
                        score=score,
                        shared=shared,
                    )
                )
    return rows


def rank(row):
    return (
        PRIORITY.index(row["signal"]),
        -row["score"],
        row["gap"],
        row["origin"],
        row["late"]["revision"],
        row["early"]["revision"],
    )


def enrich(rows, limit, fetch=links.fetch):
    """Resolve PRs or shared issues. Only retain metadata bound to both changes."""
    require(type(limit) is int and 0 <= limit <= 50, "invalid issue limit")
    if not limit:
        return rows
    cache = {}
    result = []
    for row in rows:
        sides = [set(row[k]["issues"]) for k in ("early", "late")]
        common = sides[0] & sides[1]
        origin = row["origin"]
        if all(sides):
            for number in sorted(common) + sorted((sides[0] | sides[1]) - common):
                if len(cache) >= limit:
                    break
                if (origin, number) not in cache:
                    cache[origin, number] = fetch(origin, number)

        def resolved(side, origin=origin):
            return {
                v["issue"]: v for n in sorted(side) if (v := cache.get((origin, n))) and v["issue"]
            }

        left, right = map(resolved, sides)
        events = []
        for issue in sorted(left.keys() & right.keys()):
            for pair in left[issue]["pairs"]:
                closed, opened = (
                    datetime.fromisoformat(pair[k]["created_at"]).timestamp()
                    for k in ("closed", "reopened")
                )
                if row["early"]["at"] <= closed < opened <= row["late"]["at"]:
                    events.append(dict(issue=issue, **pair))
        if events or left.keys() & right.keys():
            row = dict(
                row,
                signal="reopened" if events else "linked",
                events=events,
                resolved=sorted(left.keys() & right.keys()),
            )
        result.append(row)
    return result


def order(rows):
    """Round-robin projects within each evidence tier without changing local rank."""
    counts = Counter()
    ranked = []
    for row in sorted(rows, key=rank):
        group = (row["signal"], row["origin"])
        ranked.append((PRIORITY.index(row["signal"]), counts[group], row))
        counts[group] += 1
    return [row for _, _, row in sorted(ranked, key=lambda item: item[:2])]


def catalog(origin=None, issue_limit=0):
    rows = sorted(
        (row for name in ([origin] if origin else PUBLIC) for row in scan(name)), key=rank
    )
    return order(enrich(rows, issue_limit))


def undo(old, new, current):
    """Undo only unambiguous edits, retaining intervening unrelated changes."""
    if new == current:
        return old
    before, after = old.splitlines(True), new.splitlines(True)
    need(max(len(before), len(after)) <= 12000, "large reverse diff")
    matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
    result = []
    end = 0
    for group in matcher.get_grouped_opcodes(2):
        target = b"".join(after[group[0][3] : group[-1][4]])
        source = b"".join(before[group[0][1] : group[-1][2]])
        start = current.find(target)
        need(
            target
            and start >= end
            and current.find(target, start + 1) < 0
            and (not start or current[start - 1 : start] == b"\n"),
            "ambiguous intervening edits",
        )
        result.extend((current[end:start], source))
        end = start + len(target)
    return b"".join([*result, current[end:]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin")
    parser.add_argument("--issue-limit", type=int, default=0)
    parser.add_argument("--limit", type=int, default=25)
    args = parser.parse_args()
    rows = catalog(args.origin, args.issue_limit)
    print(len(rows), "candidate pairs")
    for index, r in enumerate(rows[: args.limit]):
        print(
            index,
            r["origin"],
            r["signal"],
            r["gap"],
            ascii(r["early"]["title"]),
            "=>",
            ascii(r["late"]["title"]),
        )


def request(path, change):
    """Extract user-facing release notes and a subject, without patch instructions."""
    title = re.sub(r"\s*\(?#\d+\)?", "", change["title"]).strip()
    title = re.sub(r"(?i)\s+(?:fixes|closes|resolves)\.?$", "", title)
    title = re.sub(r"(?<!\w)@(?=\w+)", "", title)
    title = re.sub(r"(?i)^fix(?:es)?\s*:\s*", "", title)
    need(
        title
        and not src.UNSAFE.search(title)
        and not re.search(r"https?://|@|[0-9a-f]{8,40}\b", title),
        "unsafe request",
    )
    raw = _git(
        path,
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "-U0",
        change["parent"],
        change["revision"],
        "--",
        "CHANGE*",
        "docs/changes*",
        "docs/changelog*",
    )
    added = " ".join(
        line[1:].strip()
        for line in raw.decode(errors="replace").splitlines()
        if line.startswith("+") and not line.startswith("+++")
    )
    extra = re.sub(r":(?:issue|pr):\x60\d+\x60|\bUnreleased\b|\bVersion [0-9.]+|-{3,}", "", added)
    extra = " ".join(extra.strip("- ").split())
    if (
        extra
        and len(extra) <= 550
        and not re.search(r"\d{7,}|https?://|@|#\d+|>>>", extra)
        and visible_prompt(extra)
        and not src.UNSAFE.search(extra)
    ):
        title += "\n" + extra
    return title


def messages(files):
    """Expose literal public exception formats only. Never render expression source."""
    result = set()
    for raw in files:
        for node in ast.walk(ast.parse(raw)):
            if not isinstance(node, ast.Raise) or not isinstance(node.exc, ast.Call):
                continue
            exc = node.exc
            if not isinstance(exc.func, ast.Name) or not exc.func.id[0].isupper() or not exc.args:
                continue
            arg = exc.args[0]
            parts = arg.values if isinstance(arg, ast.JoinedStr) else [arg]
            text = "".join(
                p.value
                if isinstance(p, ast.Constant) and type(p.value) is str
                else "{value!r}"
                if isinstance(p, ast.FormattedValue) and p.conversion == 114
                else "{value}"
                for p in parts
            )
            if (
                6 <= len(text) <= 190
                and any(x.isspace() for x in text)
                and text.isprintable()
                and visible_prompt(text)
                and not src.UNSAFE.search(text)
                and not re.search(r"[/\\@]|[a-f0-9]{8,}", text)
            ):
                result.add(exc.func.id + " - " + text)
    return result


def binding_changes(old, new):
    """Describe public field aliasing moved from construction to a getter."""

    def field(node):
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id == "self"
            and not node.attr.startswith("_")
        ):
            return node.attr

    def methods(raw):
        return {
            cls.name: {m.name: m for m in cls.body if isinstance(m, ast.FunctionDef)}
            for cls in ast.parse(raw).body
            if isinstance(cls, ast.ClassDef) and not cls.name.startswith("_")
        }

    def aliases(init):
        if not init:
            return
        for branch in ast.walk(init):
            if not isinstance(branch, ast.If):
                continue
            predicates = (
                branch.test.values
                if isinstance(branch.test, ast.BoolOp) and isinstance(branch.test.op, ast.And)
                else [branch.test]
            )
            for cond in predicates:
                if not (
                    isinstance(cond, ast.Compare)
                    and len(cond.ops) == 1
                    and isinstance(cond.ops[0], ast.Is)
                    and isinstance(cond.comparators[0], ast.Constant)
                ):
                    continue
                name = field(cond.left)
                literal = cond.comparators[0].value
                if not name or type(literal) not in (bool, type(None)):
                    continue
                for assign in branch.body:
                    if (
                        isinstance(assign, ast.Assign)
                        and len(assign.targets) == 1
                        and field(assign.targets[0]) == name
                        and field(assign.value)
                    ):
                        yield name, literal, field(assign.value)

    before = methods(old)
    after = methods(new)
    clauses = []
    for cls in sorted(before.keys() & after.keys()):
        removed = set(aliases(before[cls].get("__init__"))) - set(
            aliases(after[cls].get("__init__"))
        )
        for name, value, target in sorted(removed, key=str):
            getter = "get_" + name
            fn = after[cls].get(getter)
            if fn and getter not in before[cls] and any(field(n) == target for n in ast.walk(fn)):
                clauses.append(
                    f"For {cls}, when {name}={value} selects {target}, keep "
                    f"{cls}.{name} equal to {value}. Resolve {target} through {getter}()."
                )
    return clauses


def prompt(task, requests):
    """Keep both descriptions even when H11 would select only the first line."""
    _, _, rest = task["prompt"].partition("\n\nPublic behavior\n")
    docs = rest.partition("\n\nPreserve existing")[0] if rest else ""
    lines = ["Update the Python package to address both parts of this request.", ""]
    for i, item in enumerate(requests, 1):
        lines.append(f"{i}. {item}")
    changed = [p for p, b in task["reference"].items() if task["starter"][p] != b]
    for path in sorted(changed):
        lines.extend(binding_changes(task["starter"][path], task["reference"][path]))
    errors = messages(task["reference"][p] for p in changed) - messages(
        task["starter"][p] for p in changed
    )
    if errors and len(errors) <= 6:
        lines.extend(["", "Public error formats (substitute the relevant values)", *sorted(errors)])
    public = [
        line for line in docs.splitlines() if visible_prompt(line) and not src.UNSAFE.search(line)
    ]
    if public:
        lines.extend(["", "Public behavior", *public])
    text = (
        "\n".join(lines)
        + "\n\nPreserve existing behavior outside this change. Edit only package Python files."
    )
    need(
        len(text) <= 6500 and visible_prompt(text) and not src.UNSAFE.search(text), "unsafe request"
    )
    return text


def materialize(row):
    spec, path = project(row["origin"])
    a, b = row["early"], row["late"]
    roots = spec["roots"]

    def package(files):
        return {p: data for p, data in files.items() if src.production(p, roots)}

    def read(oid):
        return src.sources.read_tree(path, oid)[1]

    before = read(a["parent"])
    after = read(a["revision"])
    baseline = after if b["parent"] == a["revision"] else read(b["parent"])
    final = read(b["revision"])
    need(all(spec["license"] in fs for fs in (before, after, baseline, final)), "missing license")
    first = package(baseline)
    reference = package(final)
    starter = dict(first)
    need(
        package(before).keys() == package(after).keys() and first.keys() == reference.keys(),
        "production file inventory changed",
    )
    for p in a["package"]:
        need(p in before and p in after and p in first, "missing package file")
        starter[p] = undo(before[p], after[p], first[p])
    need(starter != first and reference != first and starter != reference, "no distinct changes")
    early = proof.test_scope(before, after, a["tests"])
    late = proof.test_scope(baseline, final, b["tests"])
    need(early and late, "no changed tests")
    changed = sorted(set(a["tests"] + b["tests"]))
    need(all(p in final for p in changed), "missing regression")
    registered = {
        p
        for p in final
        if (p in spec["suite"] or any(s.endswith("/") and p.startswith(s) for s in spec["suite"]))
        and p.endswith(".py")
        and (PurePosixPath(p).name.startswith("test") or p.endswith("_test.py"))
    }
    suite = {
        p: data
        for p, data in src.sources.subset(final, [], sorted(registered | set(changed))).items()
        if p not in reference
    }
    if row["origin"] == "tartley/colorama":
        suite["mock.py"] = b"from unittest.mock import *\n"
    requests = [request(path, a), request(path, b)]
    task = src.build(
        arm="preview" if row["origin"] in PUBLIC else "supported",
        origin=row["origin"],
        revision=b["revision"],
        roots=roots,
        message="\n".join(requests),
        starter=starter,
        reference=reference,
        suite=suite,
        changed=changed,
    )
    task["prompt"] = prompt(task, requests)
    task["chain"] = dict(
        pin=spec["revision"],
        start=a["parent"],
        early=a["revision"],
        partial=b["parent"],
        first_tree=src.fingerprint(first),
        early_tests=a["tests"],
        early_scope=early,
        early_nodes=sorted({x.rsplit("::", 1)[-1] for x in early}),
        late_tests=b["tests"],
        late_scope=late,
        late_nodes=sorted({x.rsplit("::", 1)[-1] for x in late}),
        signal=row["signal"],
        shared=row["shared"],
        gap=row["gap"],
        issues=sorted(set(a["issues"]) & set(b["issues"])),
        events=row.get("events", []),
        resolved=row.get("resolved", []),
    )
    task["id"] = key(
        "h11/task/v1",
        {k: v for k, v in task.items() if k not in ("starter", "reference", "suite", "id")},
    )
    return task, first


if __name__ == "__main__":
    main()
