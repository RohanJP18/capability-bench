"""Public episode adapter. Grading is a separate trusted operation."""

import copy
import difflib
import json
import re
import threading
import time
from dataclasses import dataclass

from experiments.coding_rl_v2.harness import strict

from .. import core, sandbox
from ..core import digest
from . import submission

VERSION = "repair.v1"
HELP = """One command per reply. Repair the application. Commands:
read FILE [START], find TEXT, edit FILE N CODE (preserve indentation),
write FILE followed by newline and body, test, diff, undo, run COMMAND (disposable), submit.
patch [{"file":"a.py","old":"exact unique text","new":"replacement"}] applies atomically.
Preserve indentation explicitly. Use null old to add or null new to remove a new
test_ or helper_ file.
Submit explicitly after fixing the task."""
LIMIT = 3200


@dataclass(frozen=True)
class Snapshot:
    items: tuple[tuple[str, str], ...]

    def files(self):
        return dict(self.items)

    @property
    def identity(self):
        return digest(self.files())


def snapshot(files):
    return Snapshot(tuple(sorted(files.items())))


def auxiliary(name):
    return bool(re.fullmatch(r"(?:helper|test)_[a-zA-Z0-9_]{1,48}\.py", name))


def patch(files, request, protected):
    changes = json.loads(request, object_pairs_hook=strict)
    if type(changes) is not list or not 1 <= len(changes) <= 8:
        raise ValueError("patch size")
    tmp = files.copy()
    for c in changes:
        if type(c) is not dict or c.keys() != {"file", "old", "new"} or type(c["file"]) is not str:
            raise ValueError("patch schema")
        name, before, after = c["file"], c["old"], c["new"]
        if before is None:
            if (
                name in tmp
                or not auxiliary(name)
                or not isinstance(after, str)
                or not after.strip()
            ):
                raise ValueError("invalid addition")
            tmp[name] = after
        elif not isinstance(before, str) or not before or name not in tmp:
            raise ValueError("invalid target")
        elif after is None:
            if name in protected or not auxiliary(name) or tmp[name] != before:
                raise ValueError("invalid deletion")
            del tmp[name]
        else:
            start = tmp[name].find(before)
            if not isinstance(after, str) or start < 0 or tmp[name].find(before, start + 1) >= 0:
                raise ValueError("expected one exact match")
            tmp[name] = tmp[name].replace(before, after, 1)
    core.validate(tmp)
    if tmp == files:
        raise ValueError("no change")
    return tmp


def diff(starter, files):
    return (
        "".join(
            line
            for f in sorted(starter.keys() | files.keys())
            for line in difflib.unified_diff(
                starter.get(f, "").splitlines(True),
                files.get(f, "").splitlines(True),
                fromfile=f,
                tofile=f,
                n=1,
            )
        )
        or "No changes."
    )


def configure_worker():
    """Call once on a fresh V11 worker before any sandbox work."""
    sandbox.ROOT = submission.ROOT


def isolated(files, cmd, requests):
    # Preserve the shared runtime policy while directing scratch work to V11.
    if sandbox.ROOT != submission.ROOT:
        raise RuntimeError("configure a V11 worker before tool execution")
    return sandbox.execute(files, cmd, requests)


def reset(public, *, seed, version, turns=24, tokens=2040, execute=isolated):
    if version != VERSION or not isinstance(public, core.Public):
        raise ValueError("expected repair.v1 public input")
    if (
        type(seed) is not int
        or type(turns) is not int
        or type(tokens) is not int
        or not 1 <= turns <= 64
        or not 1 <= tokens <= 8192
    ):
        raise ValueError("budget")
    return Session(copy.deepcopy(public), seed, turns, tokens, execute)


class Session:
    legend = HELP

    def __init__(self, public, seed, turns, tokens, execute):
        self._seed = seed
        self._starter = public
        self._snapshot = snapshot(public.files)
        core.validate(public.files)
        self._execute = execute
        self._turns = turns
        self._tokens = tokens
        self._receipts = {}
        self._history = []
        self._undo = []
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._reason = None

    @property
    def reason(self):
        return self._reason or ("cancelled" if self._cancel.is_set() else None)

    def cancel(self):
        self._cancel.set()

    def snapshot(self):
        return self._snapshot

    @property
    def history(self):
        return copy.deepcopy(self._history)

    def _transition(self, cmd):
        if len(cmd) > 16384 or "\0" in cmd:
            raise ValueError("invalid command")
        files = self.snapshot().files()
        if cmd.startswith("patch "):
            return "edited", "Patch applied.", snapshot(patch(files, cmd[6:], self._starter.files))
        if cmd == "undo":
            if not self._undo:
                raise ValueError("nothing to undo")
            return "edited", "Last edit undone.", self._undo[-1]
        if cmd == "diff":
            return "diff", diff(self._starter.files, files), self.snapshot()
        public = core.Public(
            self._starter.ticket, files, self._starter.inputs, self._starter.outputs
        )
        episode = core.reset(public, self._seed, self._execute)
        event = episode.step(cmd)
        return event["status"], event["output"], snapshot(episode.files)

    def step(self, request_id, action, generated):
        if not self._lock.acquire(blocking=False):
            raise RuntimeError("busy")
        try:
            if (
                not isinstance(request_id, str)
                or not 0 < len(request_id) <= 100
                or not isinstance(action, str)
                or type(generated) is not int
                or generated < 1
            ):
                raise ValueError("request")
            if request_id in self._receipts:
                last = self._receipts[request_id]
                if (action, generated) != (last["action"], last["generated"]):
                    raise ValueError("idempotency conflict")
                return last.copy()
            if self.reason:
                raise RuntimeError("closed")
            if generated > self._tokens or len(action) > 16384:
                raise ValueError("request budget")
            action.encode("utf8")
            before = self.snapshot()
            clock = time.monotonic()
            try:
                status, out, after = self._transition(action.strip())
            except (UnicodeError, ValueError, RecursionError):
                status, out, after = "invalid", "Invalid patch or command.", before
            except (OSError, RuntimeError, TimeoutError):
                status, out, after = "infrastructure", "Tool unavailable.", before
            if self._cancel.is_set():
                status, out, after = "cancelled", "Cancelled.", before
            if status == "edited":
                if action.strip() == "undo":
                    self._undo.pop()
                else:
                    self._undo.append(before)
            self._snapshot = after
            self._turns -= 1
            self._tokens -= generated
            if status in ("submitted", "infrastructure", "cancelled"):
                self._reason = status
            elif not self._tokens:
                self._reason = "token_limit"
            elif not self._turns:
                self._reason = "turn_limit"
            clipped = len(out) > LIMIT
            rec = dict(
                request_id=request_id,
                turn=len(self._history) + 1,
                action=action,
                generated=generated,
                status=status,
                output=out[:LIMIT],
                output_clipped=clipped or "[output truncated]" in out,
                seconds=time.monotonic() - clock,
                remaining_tokens=self._tokens,
                remaining_turns=self._turns,
                before=before.identity,
                after=after.identity,
                reason=self._reason,
                terminated=self._reason == "submitted",
                truncated=self._reason in ("turn_limit", "token_limit", "cancelled"),
            )
            self._history.append(rec)
            self._receipts[request_id] = rec
            return rec.copy()
        finally:
            self._lock.release()

    def observe(self, measure, limit=4096):
        """Measure the entire formatted chat including generation marker via callback."""
        prefix = (
            f"{self.legend}\n{self._starter.ticket}\nFiles: {', '.join(self.snapshot().files())}\n"
            f"Commands remaining: {self._turns}. Generated tokens remaining: {self._tokens}.\n"
            f"Current state {self.snapshot().identity[:16]}\n"
        )
        history = self._history
        failure = next(
            (
                i
                for i in reversed(range(len(history)))
                if history[i]["status"] in {"invalid", "candidate_exit", "deadline"}
            ),
            None,
        )
        priority = list(
            dict.fromkeys(
                ([failure] if failure is not None else []) + list(reversed(range(len(history))))
            )
        )
        selected = {}
        clipped = []

        def render():
            return prefix + "".join(selected[i] for i in sorted(selected))

        if measure(prefix) > limit:
            raise ValueError("task exceeds context")
        for i in priority:
            e = history[i]
            card = f"Turn {e['turn']} ({e['status']}) {e['action']}\n{e['output']}\n"
            selected[i] = card
            if measure(render()) <= limit:
                continue
            selected[i] = (
                f"Turn {e['turn']} {e['status']} [excerpt] "
                f"{e['output'][:80]} ... {e['output'][-120:]}\n"
            )
            if measure(render()) > limit:
                del selected[i]
                if i == failure:
                    raise ValueError("cannot retain latest error")
            else:
                clipped.append(i + 1)
        text = render()
        meta = dict(
            size=measure(text),
            dropped=len(history) - len(selected),
            clipped=clipped,
            retained=[i + 1 for i in sorted(selected)],
            latest_error=None if failure is None else failure + 1,
            prompt=digest(text),
        )
        return text, meta


def provision(index, version=VERSION):
    from . import tasks

    if version != VERSION or type(index) is not int or not 0 <= index < 24:
        raise ValueError("task outside release")
    task = tasks.build(index)
    view = tasks.public(task)
    identity = digest([VERSION, view.ticket, view.files, view.inputs, view.outputs])
    return identity, view


def enumerate_tasks():
    return tuple(provision(i)[0] for i in range(24))


def final_grade(index, episode):
    """Trusted caller, invoked only after the policy is done."""
    from . import tasks

    _, view = provision(index)
    if view != episode._starter or not episode.reason:
        raise ValueError("wrong assignment or still running")
    if sandbox.ROOT != submission.ROOT:
        raise RuntimeError("grading worker not initialized")
    return submission.grade(
        tasks.build(index), submission.SEEDS[0], episode.snapshot().files(), episode.reason
    )
