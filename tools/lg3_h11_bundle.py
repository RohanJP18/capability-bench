"""Downloads only for exposed, public development tasks after replay."""

import difflib
import json
import re
import tempfile
import zipfile
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import h11_report as report
from experiments.full_application_rl.v13.local_generation_v3 import h11_store as store
from experiments.full_application_rl.v13.local_generation_v3 import need, require
from tools import lg3_h11_sources as src


def _safe(raw):
    # The SPDX exception identifier contains the same three characters inside
    # "Asterisk". Ignore only this complete name while scanning, preserving bytes.
    scan = re.sub(
        rb"(?i)(?<![a-z0-9_-])asterisk-linking-protocols-exception(?![a-z0-9_-])", b" ", raw
    )
    need(
        not re.search(
            rb"(?:sk-[a-zA-Z0-9_-]{16,}|gh[pours]_[a-zA-Z0-9]{20,}|"
            rb"-----BEGIN [\w ]*PRIVATE KEY-----)",
            scan,
        ),
        "suspicious export",
    )
    return raw


def _patch(old, new):
    # Diff bytes only. No provider traces or grader-supplied text.
    lines = []
    for path, raw in sorted(old.items()):
        label = path.encode()
        for line in difflib.diff_bytes(
            difflib.unified_diff,
            raw.splitlines(True),
            new[path].splitlines(True),
            fromfile=b"a/" + label,
            tofile=b"b/" + label,
        ):
            lines.append(
                line if line.endswith(b"\n") else line + b"\n\\ No newline at end of file\n"
            )
    return b"".join(lines)


def add(archive, number, task, attempts, license_text):
    require(task["arm"] == "preview" and license_text, "public preview only")
    prefix = f"task-{number:02}/"
    starter = src.submission(task, task["starter"])
    require(report.visible_prompt(task["prompt"]), "unpublishable request")
    archive.writestr(prefix + "request.txt", _safe(task["prompt"].encode()))
    archive.writestr(prefix + "LICENSE", _safe(license_text))
    archive.writestr(prefix + "source.txt", task["origin"] + "\n" + task["id"] + "\n")
    for path, raw in sorted(starter.items()):
        archive.writestr(prefix + "starter/" + path, _safe(raw))
    for j, record in enumerate(attempts, 1):
        if record["terminal"] == "submitted":
            solution = src.submission(task, record["code"])
            require(starter.keys() == solution.keys(), "unexpected path")
            archive.writestr(prefix + f"attempt-{j:02}.patch", _safe(_patch(starter, solution)))


def publish(root, name, db, freeze, tasks, public, *, recover=False):
    require(
        freeze["config"]["source"] in ("preview", "history-chain")
        and all(t["arm"] == "preview" for t, _ in tasks),
        "private archives cannot be published",
    )
    folder = root / name
    if recover:
        folder = folder / "recovery"
    destination = folder / "public-tasks.zip"
    catalog = {s["origin"]: s for s in src.sources.OPEN[:10]}
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp) / destination.name
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("report.json", json.dumps(public, indent=2) + "\n")
            for i, (t, _) in enumerate(tasks, 1):
                spec = catalog[t["origin"]]
                _, files = src.sources.read_tree(src.sources.repo(t["origin"]), t["revision"])
                notice = files.get(spec["license"])
                need(notice, "missing historical license")
                for p, b in t["reference"].items():
                    require(b == files.get(p), "reference differs from public history")
                attempts = [
                    store.get(db, name, f"attempt/{a + 1}-{i}") for a in range(public["attempts"])
                ]
                add(archive, i, t, attempts, notice)
        path.replace(destination)
    return destination
