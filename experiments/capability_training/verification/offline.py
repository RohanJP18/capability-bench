"""Recompute estimates and audit exported records with standard-library Python only."""

import io
import json
import sqlite3
import tokenize
from pathlib import Path

from experiments.coding_rl_v2.package import digest

from ..evaluation.evidence import analyze, check_adv, passing, require, verify_join
from ..evaluation.run import POLICIES, split
from ..pilot import ROOT, apply, public
from ..training.experiment import require_controls, sha
from ..training.public_data import validate
from .audit import frozen
from .challenge import assess


def accept_path(path):
    allowed = {
        ".py",
        ".md",
        ".json",
        ".jsonl",
        ".txt",
        ".sqlite",
        ".safetensors",
        ".toml",
        ".sh",
        ".pdf",
        ".pptx",
    }
    if (
        path.is_absolute()
        or path.drive
        or ".." in path.parts
        or any(p.startswith(".") or ":" in p for p in path.parts)
        or (path.suffix not in allowed and path.name not in ["Dockerfile", "LICENSE"])
    ):
        raise ValueError("unsafe archive path")


def tokens(line):
    try:
        return tuple(
            t.string
            for t in tokenize.generate_tokens(io.StringIO(line.strip()).readline)
            if t.type not in {tokenize.COMMENT, tokenize.NEWLINE, tokenize.ENDMARKER, tokenize.NL}
        )
    except (tokenize.TokenError, IndentationError):
        return ()


def overlap(pool, test):
    source = set()
    for row in pool:
        for txt in [*row["files"].values(), row["old"], row["new"]]:
            source.update(tokens(s) for s in txt.splitlines())
    source.discard(())
    return {
        k: [t["id"] for t in test if tokens(t[k]) in source] for k in ("new", "old", "alternate")
    }


def roster(rows):
    ts = split(frozen())
    desired = {(a, s, t["id"], t["repo"], d) for a, s in POLICIES for t in ts for d in range(5)}
    actual = {(r["arm"], r["seed"], r["id"], r["repo"], r["draw"]) for r in rows}
    require(len(rows) == len(desired) == 2600 and desired == actual, "frozen task grid")


def loadjson(p):
    return json.loads(p.read_bytes())


def stream(p):
    return [json.loads(line) for line in p.read_bytes().splitlines()]


def verify_checksums(folder=Path(".")):
    checks = loadjson(folder / "CHECKSUMS.json")
    for p, h in checks.items():
        path = Path(p)
        accept_path(path)
        require(sha(folder / path) == h, "changed payload " + p)
    print(len(checks), "payload digests verified")


def validate_db(train, test):
    db = sqlite3.connect((ROOT / "study.sqlite").resolve().as_uri() + "?mode=ro", uri=True)
    traces = {r["trace_id"]: r for r in train + test}
    require(len(traces) == 3752, "trace IDs")
    rows = db.execute("SELECT name,config,result,hash FROM jobs")
    n = 0
    for name, config, result, h in rows:
        require(result and digest([name, config, result]) == h, "SQLite ledger mismatch")
        if name.endswith(("-actions", "-grade")):
            for r in json.loads(result)["rows"]:
                require(traces.pop(r["trace_id"]) == r, "trace export drift")
        n += 1
    require(n == 344 and not traces, "missing receipt")
    db.close()


def recheck(samples, replays):
    def identity(r):
        return tuple(r[k] for k in ("id", "line", "grade_key", "reward", "reason"))

    expected = {identity(r) for r in samples if r["reward"] is not None}
    require(
        len(replays) == len(expected)
        and {identity(r) for r in replays} == expected
        and all(not r["from_cache"] and r["match"] for r in replays),
        "grade replay drift",
    )


def verify():
    p = ROOT / "evidence"
    ts = frozen()
    lut = {t["id"]: t for t in ts}
    require_controls(loadjson(ROOT / "generation/docker-controls.json")["controls"], ts)
    challenge = loadjson(ROOT / "generation/challenge.json")
    result = assess()
    require(challenge["ok"] and all(v == challenge[k] for k, v in result.items()), "mutation audit")
    pool = validate()
    analysis = loadjson(p / "analysis.json")
    test = stream(p / "test.jsonl")
    roster(test)
    recheck(test, loadjson(p / "replay-grades.json")["rows"])
    require(analyze(test) == analysis, "statistics")
    train = stream(p / "training.jsonl")
    require(
        len(train) == 1152 and all(lut[r["id"]]["split"] == "train" for r in train), "train grid"
    )
    validate_db(train, test)
    for i in range(0, len(train), 32):
        check_adv(train[i : i + 32])
    for r in train + test:
        verify_join(r, r, lut[r["id"]])
    require(
        stream(p / "scored-failures.jsonl") == [r for r in test if r["reward"] == 0], "failure set"
    )
    require(
        stream(p / "unscored.jsonl") == [r for r in test if r["reward"] is None], "unscored set"
    )
    supplement = loadjson(p / "supplement.json")
    require(
        passing(test) == [(r["id"], r["line"]) for r in supplement["passing"]],
        "supplement coverage",
    )
    adapters = loadjson(ROOT / "freeze-test.json")["verified_adapters"]
    require(
        len(adapters) == 12
        and all(
            sha(ROOT / "adapters" / n / "adapter_model.safetensors") == h
            for n, h in adapters.items()
        ),
        "adapter digest",
    )
    for r in stream(p / "diagnostic-traces.jsonl"):
        prompt, files = public(r["task"])
        require(prompt == r["prompt"], "pilot ticket")
        if r["record"]["status"] == "graded":
            edits = apply(files, r["answer"]["output"])
            require(r["record"]["edits"] == digest(edits), "pilot patch")
    for name, rows in [
        ("synthetic train + dev", [r for r in ts if r["split"] != "test"]),
        ("Django pool", pool),
    ]:
        print("lexical matches", name, overlap(rows, split(ts)))
    print(
        "Verified 270 task controls, verifier mutations, 12 adapters, "
        "1152 training draws, 2600 held-out draws and paired statistics."
    )
    print(analysis["all"]["contrasts"]["ours-public"])


if __name__ == "__main__":
    if Path("CHECKSUMS.json").is_file():
        verify_checksums()
    verify()
