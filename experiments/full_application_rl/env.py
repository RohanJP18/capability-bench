"""Trusted host-side API. Give a policy only the returned observation strings."""

import time

from . import catalog, checks, core, policy, runtime, sandbox
from .core import digest
from .generation import factory as f
from .replay import require


def roster():
    rows = catalog.read()
    report = checks.read("admission")
    require(
        report["count"] == len(rows) == 1008
        and report["controls"] == 3024
        and report["lock"] == digest([runtime.SUPERVISOR, digest(rows)])
        and not report["failures"],
        "unadmitted catalog",
    )
    return {row["id"]: row["private"] for row in rows}


class ApplicationEnv:
    """Gym-style text API without a Gym dependency. Infrastructure produces a null reward."""

    def __init__(self, split="train"):
        if split not in set(f.SPLITS.values()):
            raise ValueError("split")
        self._split = split
        self._versions = roster()
        self._episode = None
        self._task = None

    def reset(self, family, index, *, seed=0):
        require(f.SPLITS.get(family) == self._split, "split leakage")
        task = f.get(family, index)
        require(self._versions.get(task["id"]) == digest(task), "task drift")
        self.close()
        self._task = task
        self._episode = core.reset(f.expose(task), seed, sandbox.execute)
        self._until = time.monotonic() + core.TIME
        return self._episode.observation(), dict(id=task["id"], split=self._split, seed=seed)

    def step(self, command, *, generated=0):
        e = self._episode
        if e is None or e.done:
            raise RuntimeError("reset required")
        require(
            isinstance(command, str)
            and type(generated) is int
            and 0 <= generated <= policy.PER_TURN,
            "invalid input",
        )
        if time.monotonic() >= self._until:
            e.reason = "agent_deadline"
            return "", 0, False, True, dict(reason=e.reason, turn=len(e.log))
        event = e.step(command, generated)
        if not e.done and time.monotonic() >= self._until:
            e.reason = "agent_deadline"
        info = dict(
            status=event["status"], turn=event["turn"], reason=e.reason, snapshot=event["after"]
        )
        text = event["status"] + ": " + event["output"]
        if e.reason == "submitted":
            ev = runtime.grade(e.submit(), self._task["cases"], self._task["expected"])
            reward = ev["reward"]
            if reward is None:
                info["reason"] = "infrastructure"
            return text, reward, reward is not None, reward is None, info
        if e.done:
            return text, None if e.reason == "infrastructure" else 0, False, True, info
        return text + "\nNext command only.", 0, False, False, info

    def close(self):
        if self._episode is not None:
            self._episode.close()
        self._episode = self._task = None
