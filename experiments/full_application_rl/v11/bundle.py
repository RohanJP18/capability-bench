"""Private evidence package. Run --verify inside a new extraction with Python 3.12."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from ..core import digest, raw
from ..replay import require
from ..v9 import bundle as guard

ROOT = guard.ROOT.parent / "v11"
OUT = ROOT / "Repair-Evidence-V11.zip"
CHECK = Path("CHECKSUMS.json")
SPEC = Path("specs/006-critique-remediation")
CODE = guard.CODE / "v11"
LOAD = ROOT / "load/run-3a0iikrw"
SMOKE = ROOT / "release-smoke-q20dnw2y"
DIRS = """history quality/development quality/reserve quality/overlap quality/challenge
screen screen/grades reference control revision2 probe budgets replication legend loss""".split()


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def quiescent(path):
    if path.suffix == ".sqlite":
        for suffix in ("-wal", "-journal"):
            sibling = path.with_name(path.name + suffix)
            require(not sibling.exists() or not sibling.stat().st_size, "unflushed database")


def sources():
    for folder, patterns in guard.FILES.items():
        if folder.parts[0] == "experiments" or folder == Path("results/capability-training"):
            for pat in patterns:
                paths = sorted(folder.glob(pat))
                require(bool(paths), "missing source")
                yield from paths
    for folder in (
        guard.CODE / "v10",
        CODE,
        Path("tests/full_application_rl/v11"),
        Path("tests/full_application_rl/v9"),
    ):
        yield from sorted(folder.glob("*.py"))
    yield from sorted(SPEC.glob("*.md"))
    for version in ["v9", "v10"]:
        for name in ("jobs.sqlite", "analysis.json", "evaluation-lock.json"):
            yield ROOT.parent / version / name
    old = ROOT.parent / "v10"
    yield old / "clean.jsonl"
    for name in ("adapter_config.json", "adapter_model.safetensors"):
        yield old / "adapters/clean-17" / name
    for folder in [*(ROOT / k for k in DIRS), LOAD, SMOKE]:
        for p in sorted(folder.iterdir()):
            if p.suffix in (".sqlite", ".json", ".jsonl", ".txt") and guard.publishable(p):
                yield p
    for name in ["report.md", "checks.txt", "regression.txt", "review.html"]:
        yield ROOT / name


def members():
    result = {
        "README.md": SPEC / "README.md",
        "RESULTS.md": ROOT / "report.md",
        "REVIEW.html": ROOT / "review.html",
    }
    for p in sources():
        guard.check_name(p.as_posix())
        guard.check_file(p)
        quiescent(p)
        result[p.as_posix()] = p
    return result


def payload(name, path):
    data = path.read_bytes()
    if name not in ("README.md", "RESULTS.md"):
        return data
    import posixpath
    import re

    def rebase(match):
        target = posixpath.normpath(posixpath.join(path.parent.as_posix(), match[1]))
        require(not target.startswith("../"), "documentation outside package")
        return "](" + target + ")"

    return re.sub(r"\]\(([\w./-]+)\)", rebase, data.decode("utf8")).encode("utf8")


def inventory(files):
    seals = read(CHECK)
    require(bool(files) and set(files) == set(seals), "manifest coverage")
    for name in files:
        p = Path(name)
        guard.check_name(name)
        guard.check_file(p)
        require(sha(p) == seals[name], "changed " + name)
        if files[name] != p:
            require(payload(name, files[name]) == p.read_bytes(), "alias mismatch")


def history_check():
    from . import history, history_metrics

    for version in ("v9", "v10"):
        src = ROOT.parent / version
        with history.archive(src) as db:
            seals = dict(db.db.execute("select name,seal from runs"))
            require(digest(seals) == read(src / "analysis.json")["ledger"], version + " digest")
            for name in seals:
                db.get(name)
    records = history.ROOT

    def rows(filename):
        with (records / filename).open(encoding="utf8") as f:
            return [json.loads(s) for s in f]

    episodes = rows("episodes.jsonl")
    grades = {x["id"]: x["result"] for x in rows("grades.jsonl")}
    require(len(grades) == 1975 and len(episodes) == 529, "diagnostic counts")
    with history.archive(records) as db:
        require(history_metrics.load(db) == grades, "diagnostic grades")
    require(
        digest([episodes, grades, read(records / "masks.json")])
        == read(records / "analysis.json")["diagnostic_seal"],
        "diagnostic seal",
    )
    print("Verified both source ledgers, 529 histories and 1,975 grades", flush=True)


def validate_pins(pins, files):
    matches = {k: 0 for k in pins}
    for f in files:
        if f.name in pins and sha(f) == pins[f.name]:
            matches[f.name] += 1
    require(bool(pins) and set(matches.values()) == {1}, "missing or ambiguous frozen source")


def provenance():
    from . import gateway, history

    screen, budget, legend, rep = [
        read(ROOT / p / "lock.json") for p in ["screen", "budgets", "legend", "replication"]
    ]
    validate_pins(screen["source"] | budget["protocol"] | rep["files"], sources())
    require(
        rep["previous"] == budget["parent"] == digest(screen)
        and legend["parent"] == digest(budget),
        "study chain",
    )
    require(rep["qualification"] == digest(read(ROOT / "revision2/report.json")), "grade gate")
    require(
        screen["base"] == read(Path("results/capability-training/weights.json"))
        and digest(screen["base"]) == rep["base"]
        and rep["adapter"] == screen["policies"]["clean-17"],
        "model identity",
    )
    public = [
        json.loads(x) for x in (SMOKE / "public.jsonl").read_text(encoding="utf8").splitlines()
    ]
    require(public == gateway.public_release(), "public release")
    with history.archive(SMOKE) as db:
        db.get("trust")
        require(
            digest([db.get(str(i)) for i in range(2)]) == read(SMOKE / "receipt.json")["hashes"],
            "smoke replay",
        )


def diagnostics():
    from . import (
        analysis,
        history,
        interpret,
        legend,
        loss,
        qualify,
        reference,
        replicate,
        revision,
    )

    provenance()
    history_check()
    require(not qualify.promotion_safe(), "original challenge should block promotion")
    with history.archive(revision.ROOT) as db:
        require(revision.audit(db) == read(revision.ROOT / "report.json"), "V2 grade drift")
    with history.archive(loss.OUT) as db:
        z = db.get("loss")
        require(
            z["report"] == read(loss.OUT / "report.json")
            and loss.report(z["rows"]) == z["report"]["cells"],
            "loss diagnostics",
        )
        require(z["report"]["plan"] == digest(loss.SPEC.read_text(encoding="utf8")), "loss plan")
        drift = max(
            abs(a - b)
            for x, y in zip(z["rows"][120:122], z["repeat"], strict=True)
            for a, b in zip(x["lp"], y, strict=True)
        )
        require(drift == z["report"]["max_abs_lp_change"], "reload")
        require(
            sha(ROOT.parent / "v10/adapters/clean-17/adapter_model.safetensors")
            == z["report"]["adapter"],
            "adapter",
        )
    for name, h in read(LOAD / "report.json")["sha256"].items():
        require(sha((CODE if name.endswith(".py") else LOAD) / name) == h, "load digest")
    analysis.run()
    replicate.audit()
    interpret.analyze()
    interpret.probes()
    reference.run(True)
    legend.audit()
    print("Verified original rejection, revised controls, study reports, scores and load digests")


def build():
    if OUT.exists():
        raise FileExistsError("Refusing to overwrite evidence")
    files = members()
    with TemporaryDirectory(dir=ROOT) as tmp:
        out = Path(tmp) / OUT.name
        seals = {}
        with ZipFile(out, "x", ZIP_DEFLATED, compresslevel=5) as z:
            for name, p in files.items():
                data = payload(name, p)
                guard.scan(p, data)
                seals[name] = hashlib.sha256(data).hexdigest()
                z.writestr(name, data)
                quiescent(p)
                if name == p.as_posix():
                    require(sha(p) == seals[name], "file changed during packaging")
                else:
                    require(payload(name, p) == data, "alias changed")
            z.writestr(CHECK.name, raw(seals) + "\n")
        os.link(out, OUT)
    print(len(files), OUT.stat().st_size, sha(OUT))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    actions = parser.add_mutually_exclusive_group(required=True)
    for action in ("build", "verify", "audit"):
        actions.add_argument("--" + action, action="store_true")
    args = parser.parse_args()
    if args.build:
        build()
    else:
        if args.verify:
            inventory(members())
        diagnostics()
