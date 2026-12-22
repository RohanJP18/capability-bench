"""Rebuild file states and public prompts without evaluating generated code on the host."""

import re
from collections import Counter

from . import pilot
from . import policy as p
from .core import reset


def require(value, message):
    if not value:
        raise ValueError(message)


def tokenizer():
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(p.V7 / "model", local_files_only=True, padding_side="left")


def normalize(action):
    fence = re.fullmatch(r"```(?:sh|bash|text|python)?[ \t]*\n(.*?)\n```", action.strip(), re.S)
    return (fence[1] if fence and "```" not in fence[1] else action).strip()


def advance(e, r):
    # The persisted output is the observation, not a second execution.
    def recorded(files, cmd, requests):
        require(
            r["status"] in {"deadline", "executed", "candidate_exit", "infrastructure"},
            "tool status",
        )
        output = r["output"]
        if cmd == "test":
            output = output.removeprefix("Public output:\n").partition(
                "\nExample output (other valid answers may exist):\n"
            )[0]
        return dict(status=r["status"], output=output)

    e.execute = recorded
    check = e.step(r["action"], r["generated"])
    require(all(r[k] == v for k, v in check.items()), "recorded transition")
    return check


def validate_decision(e, r, rng, slot, tok):
    ids = r["label"]
    require(r["rng"] == rng and r["slot"] == slot, "sample order")
    require(
        0 < len(ids) == r["generated"] <= p.PER_TURN and 0 < len(r["prefix"]) <= p.WIDTH,
        "token count",
    )
    require(r["action"] == (r["response"] if r["complete"] else ""), "command")
    if not r["complete"]:
        require(len(ids) == p.PER_TURN, "premature truncation")
    if tok is not None:
        require(
            r["complete"] == (ids[-1] == tok.eos_token_id) and tok.eos_token_id not in ids[:-1],
            "EOS",
        )
        require(tok.decode(ids, skip_special_tokens=True) == r["response"], "decoding")
        require(p.observe(tok, e) == r["prefix"], "observation tokens")


def verify_episode(task, record, rng, slots, tok=None):
    e = reset(task, rng)
    reads = set()
    edited = set()
    invalid = Counter()
    tested = ran = ok = 0
    for j, (r, slot) in enumerate(zip(record["log"], slots, strict=True)):
        require(not e.done, "early stop")
        validate_decision(e, r, rng + j, slot, tok)
        advance(e, r)
        text = normalize(r["action"])
        status = r["status"]
        if status == "read":
            reads.add(text.split()[1])
        if status == "edited":
            edited.add(text.split()[1])
        if status == "invalid" and r["complete"]:
            invalid[text] += 1
        if text.lower() == "test":
            tested += 1
            ok += status == "executed"
        if text.lower().startswith("run ") and status == "executed":
            ran += 1
    if record["reason"] == "agent_deadline" and not e.done:
        e.reason = "agent_deadline"
    require(e.done, "open episode")
    rebuilt = pilot.record(e, record["id"])
    require(all(v == record[k] for k, v in rebuilt.items() if k != "log"), "terminal state")
    info = dict(
        files_read=sorted(reads),
        files_edited=sorted(edited),
        invalid_repeats=sum(n - 1 for n in invalid.values()),
        public_tests=tested,
        public_executed=ok,
        shell_executed=ran,
    )
    return e, info


def slots(db, name, batch):
    logs = [r["log"] for r in batch["rows"]]
    require(len(logs) == 5, "draws")
    rounds = batch["metrics"]["timing"]
    require(len(rounds) == max(map(len, logs)), "rounds")
    if any(r["reason"] == "agent_deadline" for r in batch["rows"]):
        require(
            all(
                r["reason"] != "agent_deadline" or len(r["log"]) == len(rounds)
                for r in batch["rows"]
            ),
            "deadline alignment",
        )
        require(batch["metrics"]["elapsed"] >= p.core.TIME, "premature deadline")
    result = [[] for _ in logs]
    for j, stats in enumerate(rounds):
        active = [i for i, log in enumerate(logs) if len(log) > j]
        require(len(active) == stats["active"], "active batch")
        require(
            db.get(f"step-{name}-{j}") == [log[j] if len(log) > j else None for log in logs],
            "step checkpoint",
        )
        for rank, i in enumerate(active):
            result[i].append(rank)
    return result
