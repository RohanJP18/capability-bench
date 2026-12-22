"""Conservative promotion of local evidence. No credentials or remote runners."""

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from . import engine as e
from . import pipeline as p
from . import protocol, quality
from .package import digest, export, manifest

TASKS = ("task-1", "task-2")


def sample(root, out, count):
    """Balanced dev-only export without replacement, excluding finalists and held-outs."""
    b = p.read(root / "build.json")
    with e.ledger(root / "jobs.sqlite", b["n"], b["cohort"]) as db:
        rows, _ = e.select(e.outcomes(db, b["evaluated"]))
    if p.key(rows) != b["manifest"] or not 0 < count <= len(rows):
        raise ValueError("cohort or draw size mismatch")
    queues = defaultdict(list)
    for row in rows:
        if row["decision"] == "reserve" and row["job"]["split"] == "dev":
            queues[row["job"]["family"]].append(row)
    plan = []
    for i in range(count):
        items = queues[e.FAMILIES[i % 2]]
        if len(items) <= i // 2:
            raise ValueError("insufficient distinct development tasks for balanced draw")
        plan.append(items[i // 2])
    out.mkdir(parents=True, exist_ok=False)
    sampled = []
    for row in plan:
        job = row["job"]
        task = e.module(job).make(*e.args(job))
        if digest(task) != row["result"]["version"]:
            raise ValueError("draft mismatch")
        name = f"{job['family']}-{job['id']:05d}"
        tree = export(out / name, job["family"], task)
        sampled.append(dict(name=name, job=job, tree=tree, status="development draft"))
    p.write(out / "index.json", sampled)
    return sampled


def sha(data):
    return hashlib.sha256(data).hexdigest()


def bundle(path, files):
    if {key.split("/", 1)[0] for key in files} != {"tasks", "workspace"} or {
        name.split("/")[1] for name in files if name.startswith("tasks/")
    } != set(TASKS):
        raise ValueError("incorrect package shape")
    for name in files:
        parts = PurePosixPath(name).parts
        if (
            len(parts) < 2
            or any(k.startswith(".") for k in parts)
            or "\\" in name
            or ":" in name
            or PurePosixPath(name).as_posix() != name
            or name == "workspace/SHA256SUMS"
        ):
            raise ValueError("invalid package path")
    checksums = "".join(f"{sha(files[k])}  {k}\n" for k in sorted(files))
    files = {**files, "workspace/SHA256SUMS": checksums.encode()}
    with ZipFile(path, "x") as archive:
        for name in sorted(files):
            entry = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            archive.writestr(entry, files[name], compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(path) as archive:
        if (
            archive.testzip()
            or set(archive.namelist()) != set(files)
            or any(archive.read(n) != v for n, v in files.items())
        ):
            raise ValueError("zip round-trip failed")
    return sha(path.read_bytes())


def confirm_local(root, name, run):
    """Recheck raw Harbor trial files, tasks and local-only overlay, then omit local paths."""
    report = p.read(run / "summary.json")
    if report["versions"]["harbor"] != "0.28.0":
        raise ValueError("incorrect Harbor")
    overlay = sha((root / "harbor-tools/offline.yaml").read_bytes())
    source = manifest(root / "release/tasks" / name)
    if report["source"] != source:
        raise ValueError("wrong task")
    for k, path in (
        ("staged", root / "release/tasks" / name),
        ("alternate", root / "controls" / name),
    ):
        if report[k] != {**manifest(path), "environment/docker-compose.yaml": overlay}:
            raise ValueError("staged inputs changed")
    if [t["case"] for t in report["trials"]] != ["oracle", "nop", "alternate"]:
        raise ValueError("need three controls")
    records = {}
    for t in report["trials"]:
        case = t["case"]
        folder = run / "jobs" / case
        [r] = protocol.read_job(folder)
        [receipt] = folder.glob("*/result.json")
        verifier = receipt.parent / "verifier"
        stdout = (verifier / "test-stdout.txt").read_text(encoding="utf8")
        expected = int(case != "nop")
        if (
            not t["passed"]
            or t["exit"]
            or t["exception"]
            or t["retries"]
            or not r["valid"]
            or r["reward"] != expected
            or t["reward"] != expected
            or r["name"] != ("nop" if case == "nop" else "oracle")
            or r["env"] != "docker"
            or r["checksum"] != t["checksum"]
            or (verifier / "reward.txt").read_text().strip() != str(expected)
            or ("stress passed" if expected else "semantic assertion") not in stdout
        ):
            raise ValueError("failed local control")
        records[case] = dict(**r, stdout=stdout)
    return records


def audit_files(base):
    """Only include human-readable reviewed sources from the scoped paths."""
    for directory in ("experiments/coding_rl_v2", "tests/coding_rl_v2", "specs/001-coding-rl-v2"):
        for f in (base / directory).rglob("*"):
            if f.is_file() and f.suffix in (".py", ".md"):
                yield f.relative_to(base).as_posix()


def assemble(root, runs, base, target):
    """Combine exactly two reviewed tasks with non-secret, inspectable local evidence."""
    rows = p.read(root / "frozen.json")
    quality.validate(root, rows)
    evidence = root / "release/workspace/evidence"
    evidence.mkdir(exist_ok=True, parents=True)
    qc = p.read(root / "qc.json")
    build = p.read(root / "build.json")
    archive = [json.loads(line) for line in (root / "archive.jsonl").read_bytes().splitlines()]
    with e.ledger(root / "jobs.sqlite", build["n"], build["cohort"]) as db:
        expected, _ = e.select(e.outcomes(db, build["evaluated"]))
    if (
        archive != expected
        or len(archive) != build["n"]
        or p.key(archive) != build["manifest"]
        or build["decisions"] != Counter(r["decision"] for r in archive)
    ):
        raise ValueError("untrusted export")
    paths = {}
    for i, (name, run) in enumerate(zip(TASKS, runs, strict=True)):
        record = qc[name]
        if (
            record["version"] != rows[i]["result"]["version"]
            or not record["mutants"]
            or not all(record["mutants"].values())
            or record["single_bad_response_grade"] != 0
            or not record["stress"]["requests"]
        ):
            raise ValueError("missing quality control")
        receipts = confirm_local(root, name, run)
        dest = evidence / "harbor" / name
        dest.mkdir(parents=True, exist_ok=True)
        p.write(dest / "receipts.json", receipts)
        p.write(dest / "summary.json", p.read(run / "summary.json"))
        for file in ("summary.json", "receipts.json"):
            paths[f"evidence/harbor/{name}/{file}"] = dest / file
    challenge = p.read(root / "challenge.json")
    if (
        challenge["versions"] != [r["result"]["version"] for r in rows]
        or challenge["discrepancies"]
        or not challenge["invalid_certificate_trials"]
    ):
        raise ValueError("independent check missing")
    for file in (
        "archive.jsonl",
        "bench.json",
        "build.json",
        "frozen.json",
        "qc.json",
        "memory.json",
        "challenge.json",
    ):
        paths["evidence/" + file] = root / file
    for ext in ("pdf", "pptx"):
        name = "Specific-Labs-Coding-RL-V2." + ext
        paths["presentation/" + name] = root / "deck/output" / name
    for file in ("run_checks.py", "offline.yaml", "requirements-windows.txt"):
        paths["harbor-tools/" + file] = root / "harbor-tools" / file
    for rel in audit_files(base):
        paths[rel] = base / rel
    paths["README.md"] = base / "experiments/coding_rl_v2/README.md"
    paths["specs/constitution.md"] = base / ".specify/memory/constitution.md"
    for name in ("rejections.md", "rubric.md", "process.md", "cost.json", "verification.md"):
        paths[name] = base / "specs/001-coding-rl-v2" / name
    if {f.name for f in (root / "release/tasks").iterdir()} != set(TASKS):
        raise ValueError("extra task")
    for rel, file in paths.items():
        if file.is_symlink() or not file.is_file():
            raise ValueError("unexpected source")
        dest = root / "release/workspace" / rel
        if dest != file:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(file.read_bytes())
    files = {"workspace/" + k: v.read_bytes() for k, v in paths.items()}
    for task in TASKS:
        path = root / "release/tasks" / task
        for rel in manifest(path):
            files[f"tasks/{task}/{rel}"] = (path / rel).read_bytes()
    checksum = bundle(target, files)
    with ZipFile(target) as z:
        (root / "release/workspace/SHA256SUMS").write_bytes(z.read("workspace/SHA256SUMS"))
    return checksum
