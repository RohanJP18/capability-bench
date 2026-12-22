"""Synthetic CPU update and read-only historical exposure audit. No LM or task fitting."""

import json
import math
import platform
import time
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import fmean

import torch

from .. import policy, replay
from ..core import ROOT, digest
from ..replay import require
from ..v9 import train
from . import objective

TEMPERATURE = 0.8
SUPPORT = torch.tensor([[True, True, False], [False, False, True]], device="cpu")
TASKS = ("left", "right")
SEED = 43


class Tiny(torch.nn.Module):
    """Two actions followed by mandatory EOS. Unmasked EOS would dominate."""

    def __init__(self):
        super().__init__()
        base = torch.tensor([0.0, 0.0, 10.0], device="cpu", dtype=torch.float64)
        self.base = torch.nn.Parameter(base, requires_grad=False)
        self.adapter = torch.nn.Parameter(torch.zeros_like(base[:2]))

    def forward(self):
        logits = self.base + torch.nn.functional.pad(self.adapter, (0, 1))
        return logits.expand(2, 3)

    def identity(self):
        return digest([self.base.tolist(), self.adapter.tolist(), TEMPERATURE, SUPPORT.tolist()])


@dataclass(frozen=True)
class Draw:
    task: str
    prompt: str
    slot: int
    policy: str
    action: objective.Action
    reward: int | None
    split: str = "train"
    reason: str = "submitted"


@torch.no_grad()
def collect(model, target=0):
    """Fresh, fixed-seed CPU categorical draws. The two contexts share one policy."""
    logits = model()
    probs = objective.log_policy(logits, SUPPORT, TEMPERATURE).exp()[0]
    choices = torch.multinomial(
        probs, 8, replacement=True, generator=torch.Generator(device="cpu").manual_seed(SEED)
    )
    rows = []
    for i, choice in enumerate(choices.tolist()):
        task = TASKS[i // 4]
        action = objective.record(
            logits, SUPPORT, (choice, 2), temperature=TEMPERATURE, eos=2, stop="eos"
        )
        rows.append(
            Draw(
                task, digest([task, target]), i % 4, model.identity(), action, int(choice == target)
            )
        )
    return rows


def _gate(model, rows, target):
    expected = [(task, i) for task in TASKS for i in range(4)]
    if [(r.task, r.slot) for r in rows] != expected:
        return "incomplete or duplicate slots"
    current = objective.log_policy(model().detach(), SUPPORT, TEMPERATURE)
    for r in rows:
        if (
            r.policy != model.identity()
            or r.prompt != digest([r.task, target])
            or r.split != "train"
            or r.reason != "submitted"
            or type(r.slot) is not int
            or r.action.temperature != TEMPERATURE
            or r.action.stop != "eos"
            or r.action.eos != 2
            or r.action.labels not in {(0, 2), (1, 2)}
            or not torch.equal(current, r.action.behavior)
        ):
            return "identity, status or behavior drift"
    groups = [objective.advantages([r.reward for r in rows[i : i + 4]]) for i in (0, 4)]
    if None in groups:
        return "need two complete mixed groups"
    if any(r.reward != int(r.action.labels[0] == target) for r in rows):
        return "reward drift"
    return [a for group in groups for a in group]


def _evaluate(model, rows, advantages, target):
    logits = model()
    scores = [
        objective.score((r.action,), logits, a) for r, a in zip(rows, advantages, strict=True)
    ]
    # Four trajectories in each of the two groups, so each trajectory weighs 1/8.
    loss = torch.stack([s.loss for s in scores]).mean()
    p = objective.log_policy(logits, SUPPORT, TEMPERATURE).exp()
    return loss, dict(
        loss=loss.item(),
        reward_probability=p[0, target].item(),
        ratios=[ratio for s in scores for ratio in s.ratios],
        entropy=fmean(s.entropy for s in scores),
        kl=fmean(s.kl for s in scores),
        clip_fraction=fmean(s.clip_fraction for s in scores),
    )


def step(model, rows, target=0):
    """A single on-policy SGD step, no replay. Post-step scoring is diagnostic."""
    advantages = _gate(model, rows, target)
    if isinstance(advantages, str):
        return dict(updated=False, reason=advantages)
    optimizer = torch.optim.SGD([model.adapter], lr=0.4)
    optimizer.zero_grad(set_to_none=True)
    base, adapter = model.base.detach().clone(), model.adapter.detach().clone()
    loss, before = _evaluate(model, rows, advantages, target)
    loss.backward()
    norm = torch.nn.utils.clip_grad_norm_([model.adapter], 1.0, error_if_nonfinite=True)
    optimizer.step()
    with torch.no_grad():
        _, after = _evaluate(model, rows, advantages, target)
    require(torch.equal(model.base, base) and model.base.grad is None, "base changed")
    require(after["reward_probability"] > before["reward_probability"], "wrong direction")
    return dict(
        updated=True,
        before=before,
        after=after,
        advantages=advantages,
        grad_norm=norm.item(),
        policy_before=rows[0].policy,
        policy_after=model.identity(),
        adapter_delta_norm=(model.adapter.detach() - adapter).norm().item(),
        base_delta_norm=(model.base.detach() - base).norm().item(),
    )


def proof():
    model = Tiny()
    rows = collect(model)
    negative = {
        "constant_zero": step(model, [replace(r, reward=0) for r in rows]),
        "constant_one": step(model, [replace(r, reward=1) for r in rows]),
        "missing": step(model, [replace(rows[0], reward=None), *rows[1:]]),
        "short": step(model, rows[:-1]),
        "deadline": step(model, [replace(rows[0], reason="agent_deadline"), *rows[1:]]),
    }
    require(model.identity() == rows[0].policy and model.adapter.grad is None, "early step")
    positive = step(model, rows)
    negative["stale"] = step(model, rows)
    require(positive["updated"] and not any(v["updated"] for v in negative.values()), "gate")
    return dict(
        seed=SEED,
        temperature=TEMPERATURE,
        support=SUPPORT.tolist(),
        target=0,
        draws=[
            dict(
                task=r.task,
                slot=r.slot,
                labels=r.action.labels,
                reward=r.reward,
                logp=r.action.behavior[0, r.action.labels[0]].item(),
            )
            for r in rows
        ],
        positive=positive,
        negative=negative,
    )


def _exposure(db, rows, arm, tok):
    lengths, bodies, payloads = Counter(), Counter(), Counter()
    commands = {}
    for r in rows:
        ids = tuple(r["label"][:-1])
        require(r["label"][-1] == tok.eos_token_id and tok.eos_token_id not in ids, "EOS")
        lengths[r["id"]] += len(ids) + 1
        if ids not in commands:
            text = tok.decode(ids, clean_up_tokenization_spaces=False)
            encoded = tok(text, add_special_tokens=False, return_offsets_mapping=True)
            require(tuple(encoded.input_ids) == ids, "target retokenization")
            payload = text.split(" ", 3)[3] if text.startswith("edit ") else ""
            # A token containing both the separator and code counts as payload.
            boundary = len(text) - len(payload)
            commands[ids] = payload, sum(end > boundary for _, end in encoded.offset_mapping)
        payload, count = commands[ids]
        if payload:
            bodies[r["id"]] += count
            payloads[payload] += 1
    require(len(lengths) == 96 and len(rows) == 960, "demonstration count")
    require(Counter(r["id"] for r in rows) == dict.fromkeys(lengths, 10), "command count")
    steps = 0
    for seed in (17, 29, 43):
        stats = db.get(f"{arm}-{seed}")["stats"]
        require(sorted(x["id"] for x in stats) == sorted(lengths), "trajectory multiplicity")
        for x in stats:
            require(x["tokens"] == lengths[x["id"]], "step weight")
            require(math.isfinite(x["loss"]) and math.isfinite(x["norm"]), "nonfinite SFT")
        steps += len(stats)
    return dict(
        steps=steps,
        labels=lengths.total(),
        eos=len(rows),
        min_labels=min(lengths.values()),
        max_labels=max(lengths.values()),
        prefix_tokens=sum(len(x["prefix"]) for x in rows),
        mean_eos_weight=fmean(10 / n for n in lengths.values()),
        edits=payloads.total(),
        distinct_payloads=len(payloads),
        payload_tokens=bodies.total(),
        mean_payload_weight=fmean(bodies[k] / n for k, n in lengths.items()),
    )


def _rollouts(db, eos):
    counts = Counter()
    mixed, lengths = [], []
    for decision in db.get("training-complete"):
        seed = decision["seed"]
        require(decision == db.get(f"decision-{seed}"), "decision drift")
        require(db.get(f"sft-{seed}")["sha"] == decision["sft"], "SFT identity")
        groups = [db.get(f"group-{seed}-{i}") for i in range(6)]
        require(train.eligible(groups) == decision["eligible"], "gate mismatch")
        useful = []
        for i, group in enumerate(groups):
            draws = group["group"]
            deadline = any(r["reason"] == "agent_deadline" for r in draws)
            rewards = [r["reward"] for r in draws]
            counts["deadline_groups"] += int(deadline)
            counts["rewarded"] += rewards.count(1)
            if not deadline and objective.advantages(rewards) is not None:
                useful.append(i)
                lengths.extend(r["tokens"] for r in draws)
            for r in draws:
                require(r["policy"] == decision["sft"], "behavior identity")
                require(sum(len(x["label"]) for x in r["log"]) == r["tokens"], "length")
                counts["tokens"] += r["tokens"]
                for x in r["log"]:
                    ids = x["label"]
                    require((ids[-1] == eos) == x["complete"] and eos not in ids[:-1], "EOS")
                    require(x["complete"] or len(ids) == policy.PER_TURN, "cap")
                    counts["actions"] += 1
                    counts["invalid"] += int(x["status"] == "invalid")
                    counts["reply_caps"] += int(not x["complete"])
        require(useful == decision["mixed"], "mixed groups")
        mixed.append(len(useful))
        counts["reinforcement_steps"] += int("relative" in decision)
    return dict(
        counts,
        mixed_by_seed=mixed,
        mixed_length_range=[min(lengths), max(lengths)] if lengths else [],
    )


def audit():
    """Cross-check target exports, fitted lengths and V9 eligibility against sealed results."""
    from .history import archive

    result = {}
    tok = replay.tokenizer()
    for version in ("v9", "v10"):
        folder = ROOT / version
        lock = json.loads((folder / "training-lock.json").read_bytes())
        with archive(folder) as db:
            stamp = db.get("training-lock" if version == "v9" else "train-lock")
            require(digest(lock["config"]) == stamp.get("lock", stamp.get("sha")), "lock")
            for name, expected in lock["config"]["files"].items():
                path = Path(name)
                if name.startswith("v9/"):
                    path = Path("experiments/full_application_rl") / name
                if name == "protocol":
                    path = train.SPEC
                require(policy.sha(path) == expected, "training source " + name)
            inputs = db.get("inputs")
            require(inputs == lock["config"]["data" if version == "v9" else "inputs"], "inputs")
            files = {"sft": inputs["labels"]} if version == "v9" else inputs["targets"]
            arms, labels = {}, []
            for arm, expected in files.items():
                path = folder / ("targets.jsonl" if arm == "sft" else f"{arm}.jsonl")
                rows = [json.loads(row) for row in path.read_bytes().splitlines()]
                require(digest(rows) == expected, "target drift")
                arms[arm] = _exposure(db, rows, arm, tok)
                labels.append([(x["id"], x["turn"], x["label"]) for x in rows])
            result[version] = dict(arms=arms, training_lock=digest(lock["config"]))
            if version == "v10":
                require(labels[0] == labels[1], "paired targets")
                continue
            result[version].update(_rollouts(db, tok.eos_token_id))
    return result


if __name__ == "__main__":
    torch.set_num_threads(1)
    start = time.perf_counter()
    output = dict(
        scope="synthetic CPU control",
        torch=str(torch.__version__),
        cpu=platform.processor(),
        python=platform.python_version(),
        synthetic=proof(),
    )
    output["control_seconds"] = time.perf_counter() - start
    output["frozen"] = audit()
    print(json.dumps(output, allow_nan=False, indent=2))
