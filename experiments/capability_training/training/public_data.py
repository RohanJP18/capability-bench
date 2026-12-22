"""One-line Django repairs for the public SFT control. Never import or run the corpus."""

import argparse
import ast
import hashlib
import json
import re
import warnings
from concurrent.futures import ThreadPoolExecutor
from email import policy
from email.parser import HeaderParser
from pathlib import Path
from urllib.request import urlopen

ROOT = Path("results/capability-training/public")
RAW = "https://raw.githubusercontent.com/django/django"
REPO = "https://github.com/django/django"
LICENSE_URL = f"{RAW}/3.2/LICENSE"
LICENSE_SHA = "b846415d1b514e9c1dff14a22deb906d794bc546ca6129f950a18cd091e2a669"
VERSIONS = "1.7 1.8 1.9 1.10 1.11 2.0 2.1 2.2 3.0 3.1 3.2".split()
MANIFEST_SHA = "e036107280841b3977a6c1880a2cacb1fb52bcfd930b3dd700e4f7410569f43a"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def download(url):
    with urlopen(url, timeout=30) as response:
        data = response.read(6_000_001)
        if len(data) > 6_000_000:
            raise ValueError("oversize download")
        return data


def statement(line):
    """Reject fragments. Supply only the surrounding block for compound headers."""
    source = line
    if line.startswith("elif "):
        source = "if " + line[5:]
    if source.endswith(":"):
        source += "\n    pass"
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    if len(tree.body) != 1 or isinstance(tree.body[0], (ast.Import, ast.ImportFrom)):
        return None
    if isinstance(tree.body[0], ast.Expr) and isinstance(tree.body[0].value, ast.Constant):
        return None
    return ast.dump(tree)


def candidates(patch):
    """Filter git-format-patch mail to bug fixes with one production Python edit."""
    messages = re.split(r"^From ([0-9a-f]{40}) Mon Sep 17 00:00:00 2001$", patch, flags=re.M)
    for sha, message in zip(messages[1::2], messages[2::2], strict=True):
        header = message.lstrip().partition("\n\n")[0]
        subject = str(HeaderParser(policy=policy.default).parsestr(header)["Subject"])
        ticket = re.search(r"Fixed #(\d+) -- (.+)", " ".join(subject.split()))
        sensitive = r"CVE-|security|password|vulnerab|XSS|CSRF|bcrypt|permission|view only"
        if not ticket or re.search(sensitive, subject, re.I):
            continue
        if ticket[2].endswith("serializ"):  # Upstream truncated title.
            continue
        diffs = [s for s in message.split("\ndiff --git a/")[1:] if s.startswith("django/")]
        if len(diffs) != 1:
            continue
        path = diffs[0].partition(" ")[0]
        if not re.fullmatch(r"django/[\w/]+\.py", path) or "/vendor/" in path:
            continue
        hunks = re.split(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@.*\n", diffs[0], flags=re.M)
        if len(hunks) != 3:
            continue
        lines = hunks[2].splitlines()
        changed = [i for i, line in enumerate(lines) if line.startswith(("+", "-"))]
        if len(changed) != 2 or changed[1] != changed[0] + 1:
            continue
        i, j = changed
        before, after = lines[i], lines[j]
        if not before.startswith("-") or not after.startswith("+"):
            continue
        old, new = before[1:].strip(), after[1:].strip()
        if before[1:].removesuffix(old) != after[1:].removesuffix(new):
            continue
        if not (old.isascii() and new.isascii()) or max(len(old), len(new)) > 110:
            continue
        previous, replacement = statement(old), statement(new)
        if not previous or not replacement or previous == replacement:
            continue
        if new in ticket[2] or len(ticket[2]) < 15:
            continue
        yield dict(
            commit=sha,
            path=path,
            line=int(hunks[1]) + i,
            issue=ticket[1],
            title=ticket[2],
            before=before[1:],
            after=after[1:],
        )


def excerpt(lines, index):
    left, right = max(0, index - 12), min(len(lines), index + 13)
    while right - left > 1 and sum(len(s) + 1 for s in lines[left:right]) > 1450:
        if index - left > right - index - 1:
            left += 1
        else:
            right -= 1
    return "\n".join(lines[left:right]).strip("\n") + "\n"


def materialize(edit, data):
    """Reconstruct a pre-fix excerpt from the pinned post-fix source and its diff."""
    source = data.decode("utf-8-sig").splitlines()
    index = edit["line"] - 1
    if source[index] != edit["after"]:
        raise ValueError("source line does not match upstream patch")
    old, new = edit["before"].strip(), edit["after"].strip()
    try:
        fixed = ast.parse("\n".join(source))
        source[index] = edit["before"]
        broken = ast.parse("\n".join(source))
    except SyntaxError:
        return None
    if ast.dump(fixed) == ast.dump(broken):
        return None
    for tree in (fixed, broken):
        if not any(isinstance(n, ast.stmt) and n.lineno == index + 1 for n in ast.walk(tree)):
            return None
    context = excerpt(source, index)
    statements = [s.strip() for s in context.splitlines()]
    if statements.count(old) != 1 or new in statements or len(statements) < 7:
        return None
    return training_row(edit, context)


def training_row(edit, context):
    target = edit["path"].split("/")[-1]
    return dict(
        id="django-" + edit["issue"],
        repo="django/django",
        family="public",
        split="train",
        ticket=f"Django #{edit['issue']}. {edit['title']}",
        files={target: context},
        target=target,
        old=edit["before"].strip(),
        new=edit["after"].strip(),
        source_url=f"{REPO}/commit/{edit['commit']}",
        license="BSD-3-Clause",
    )


def collect(version):
    end = "8" if version == "1.10" else "10"
    url = f"{REPO}/compare/{version}...{version}.{end}.patch"
    if digest(download(f"{RAW}/{version}/LICENSE")) != LICENSE_SHA:
        raise ValueError("unexpected license")
    data = download(url)
    edits = list(candidates(data.decode()))
    return dict(url=url, sha256=digest(data), bytes=len(data), eligible=len(edits)), edits


def fetch_row(edit):
    data = download(f"{RAW}/{edit['commit']}/{edit['path']}")
    return materialize(edit, data), dict(**edit, sha256=digest(data))


def encode(rows):
    return "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows).encode()


def build(root):
    notice = download(LICENSE_URL)
    if digest(notice) != LICENSE_SHA:
        raise ValueError("unexpected license")
    ranges, rows, evidence, issues, pairs = [], [], [], set(), set()
    with warnings.catch_warnings(), ThreadPoolExecutor(max_workers=4) as pool:
        # Legacy Python string literals in historical Django files.
        warnings.filterwarnings("ignore", "invalid escape sequence", SyntaxWarning)
        edits = []
        for record, batch in pool.map(collect, VERSIONS):
            print(record["url"], record["eligible"], flush=True)
            ranges.append(record)
            for edit in batch:
                if edit["issue"] not in issues:
                    issues.add(edit["issue"])
                    edits.append(edit)
        for row, proof in pool.map(fetch_row, edits):
            if row and (row["old"], row["new"]) not in pairs:
                pairs.add((row["old"], row["new"]))
                rows.append(row)
                evidence.append(proof)
    control = encode(rows)
    proof = encode(evidence)
    meta = dict(
        ranges=ranges,
        license_url=LICENSE_URL,
        license_sha256=LICENSE_SHA,
        distinct_issues=len(issues),
        accepted=len(rows),
        control_sha256=digest(control),
        evidence_sha256=digest(proof),
    )
    manifest = (json.dumps(meta, indent=2) + "\n").encode()
    if digest(manifest) != MANIFEST_SHA:
        raise ValueError("public training corpus or provenance drift")
    artifacts = {
        "LICENSE": notice,
        "control.jsonl": control,
        "evidence.jsonl": proof,
        "manifest.json": manifest,
    }
    root.mkdir(parents=True, exist_ok=True)
    for name, payload in artifacts.items():
        path = root / name
        if path.exists() and path.read_bytes() != payload:
            raise FileExistsError(f"will not replace {path}")
    for name, payload in artifacts.items():
        path = root / name
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(payload)


def validate(root=ROOT):
    """Offline read of the frozen snapshot with hash, label and projection checks."""
    manifest = (root / "manifest.json").read_bytes()
    if digest(manifest) != MANIFEST_SHA:
        raise ValueError("unexpected manifest")
    meta = json.loads(manifest)
    if digest((root / "LICENSE").read_bytes()) != LICENSE_SHA:
        raise ValueError("unexpected license")

    def checked_rows(name):
        data = (root / f"{name}.jsonl").read_bytes()
        if digest(data) != meta[f"{name}_sha256"]:
            raise ValueError(f"{name} hash mismatch")
        return [json.loads(line) for line in data.splitlines()]

    rows = checked_rows("control")
    proof = checked_rows("evidence")
    if len(rows) != meta["accepted"] or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("unexpected task count or duplicate issue")
    if len({(r["old"], r["new"]) for r in rows}) != len(rows):
        raise ValueError("duplicate edit")
    for row, edit in zip(rows, proof, strict=True):
        context = row["files"][row["target"]]
        lines = [s.strip() for s in context.splitlines()]
        if (
            row != training_row(edit, context)
            or lines.count(row["old"]) != 1
            or row["new"] in lines
            or len(context) > 1450
            or edit["before"] not in context.splitlines()
        ):
            raise ValueError(f"invalid projection: {row['id']}")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="download and replay from GitHub")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.build:
        build(args.root)
    print(f"Verified {len(validate(args.root))} Django training examples.")
