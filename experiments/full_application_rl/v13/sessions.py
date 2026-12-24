"""P1 simulated C04 session. No files, commands or submitted code run on the host.

One trusted coordinator serializes calls for one active fixture episode. Only the
injected fixture functions are called. Digests here identify data, never live proof.
"""

import json
import re
import secrets
from collections.abc import Callable
from copy import deepcopy
from dataclasses import asdict, dataclass

from .records import blob_id, canonical, content_id, path_role, require_id, valid_path

_OUTPUT = 65536
_SOURCE = 256 * 1024
_MARKER = b"\n[... omitted ...]\n"
_HUNK = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: .*)?\n", re.ASCII)
_NO_LF = "\\ No newline at end of file\n"


class _Invalid(ValueError):
    """A policy error consumes one action but never commits a partial workspace."""


def _require(ok):
    if not ok:
        raise _Invalid("invalid fixture operation")


def _production(files):
    return {k: v for k, v in files.items() if k.startswith("src/") and path_role(k) == "production"}


def _validate(files, starter):
    """Validate the entire new inventory before publishing any staged change."""
    _require(starter.keys() <= files.keys())
    _require(all(valid_path(name) for name in files))
    seen = {}
    changed = 0
    size = 0
    production = _production(files)
    for path, value in files.items():
        _require(type(value) is str)
        _require("\x00" not in value and "\r" not in value)
        parts = path.split("/")
        for i, part in enumerate(parts):
            _require(part == part.rstrip(" .") and not re.search(r'[\x00-\x1f<>:"|?*]', part))
            name = "/".join(parts[: i + 1])
            entry = name, name == path
            _require(seen.setdefault(name.casefold(), entry) == entry)
        if starter.get(path) != value:
            _require(path in production or path.startswith("scratch/"))
            changed += 1
            _require(path in starter or value)
            try:
                size += len(value.encode("utf8"))
            except UnicodeError as exc:
                raise _Invalid("invalid source encoding") from exc
    _require(changed <= 20 and size <= _SOURCE)
    try:
        canonical(files)
    except ValueError as exc:
        raise _Invalid("invalid source") from exc


def _lines(text):
    """Keep exact LF delimiters and preserve a missing final newline."""
    parts = text.split("\n")
    return [part + "\n" for part in parts[:-1]] + ([parts[-1]] if parts[-1] else [])


def _hunks(lines, index, original):
    old = _lines(original)
    new = []
    cursor = 0
    while index < len(lines) and lines[index].startswith("@@"):
        header = _HUNK.fullmatch(lines[index])
        _require(header)
        a, b, c, d = header.groups(default="1")
        _require(max(map(len, (a, b, c, d))) <= 20)
        removed, added = int(b), int(d)
        start = int(a) - int(removed > 0)
        _require(cursor <= start <= len(old) and removed + added > 0)
        new.extend(old[cursor:start])
        _require(len(new) == int(c) - int(added > 0))
        cursor = start
        index += 1
        while removed or added:
            _require(index < len(lines) and lines[index][0] in " +-")
            kind, text = lines[index][0], lines[index][1:]
            index += 1
            if index < len(lines) and lines[index] == _NO_LF:
                text = text[:-1]
                index += 1
            if kind != "+":
                _require(removed > 0 and cursor < len(old) and old[cursor] == text)
                cursor += 1
                removed -= 1
            if kind != "-":
                _require(added > 0)
                new.append(text)
                added -= 1
    new.extend(old[cursor:])
    _require(all(line.endswith("\n") for line in new[:-1]))
    return index, "".join(new)


def _apply(diff, files):
    """Apply exact unified hunks to the unpublished copy. No fuzzy matching."""
    _require(type(diff) is str and diff.endswith("\n") and "\r" not in diff)
    _require(len(diff.encode()) <= 2 * _SOURCE + _OUTPUT)
    lines = _lines(diff)
    index = 0
    seen = set()
    while index < len(lines):
        _require(index + 2 < len(lines) and lines[index + 1].startswith("+++ b/"))
        path = lines[index + 1][6:-1]
        old = "a/" + path if path in files else "/dev/null"
        _require(valid_path(path) and path not in seen and lines[index] == f"--- {old}\n")
        seen.add(path)
        _require(lines[index + 2].startswith("@@"))
        index, files[path] = _hunks(lines, index + 2, files.get(path, ""))


def _delta(initial, final):
    """Emit one exact hunk per file, trimming equal lines from either end."""
    result = []
    for path, value in sorted(final.items()):
        if initial.get(path) == value:
            continue
        old = "a/" + path if path in initial else "/dev/null"
        before, after = _lines(initial.get(path, "")), _lines(value)
        first = 0
        while first < min(len(before), len(after)) and before[first] == after[first]:
            first += 1
        end, stop = len(before), len(after)
        while end > first and stop > first and before[end - 1] == after[stop - 1]:
            end -= 1
            stop -= 1
        before, after = before[first:end], after[first:stop]
        # An empty side of an insertion/deletion points at the preceding line.
        left = f"{first + int(bool(before))},{len(before)}"
        right = f"{first + int(bool(after))},{len(after)}"
        result.append(f"--- {old}\n+++ b/{path}\n@@ -{left} +{right} @@\n")
        for sign, group in (("-", before), ("+", after)):
            for line in group:
                result.append(sign + line)
                if not line.endswith("\n"):
                    result.append("\n" + _NO_LF)
    return "".join(result)


def _checked_delta(initial, final):
    """Reject an unrepresentable aggregate edit before exposing its workspace."""
    patch = _delta(initial, final)
    replay = initial.copy()
    if patch:
        _apply(patch, replay)
    _require(replay == final)
    return patch


def _bounded(text):
    raw = text.encode()
    if len(raw) <= _OUTPUT:
        return text, 0
    count = (_OUTPUT - len(_MARKER)) // 2
    head = raw[:count].decode(errors="ignore")
    tail = raw[-count:].decode(errors="ignore")
    return head + _MARKER.decode() + tail, len(raw) - len(head.encode()) - len(tail.encode())


def _within_tool_depth(value, remaining=4):
    """The deepest legal call is action → args → intervals → interval."""
    if type(value) not in (dict, list):
        return type(value) in (int, str, bool, float, type(None))
    if remaining == 0:
        return False
    if type(value) is dict:
        if not all(type(k) is str for k in value):
            return False
        value = value.values()
    return all(_within_tool_depth(child, remaining - 1) for child in value)


def _invalid_payload_id(action):
    """Identify malformed turns without recursive encoding or retaining their contents."""
    pending = [action]
    tokens = []
    seen = {}
    while pending:
        value = pending.pop()
        kind = type(value)
        if kind in (dict, list, tuple):
            # A cycle cannot originate in JSON. Bound such Python fixtures too.
            if id(value) in seen:
                tokens.append(["ref", seen[id(value)]])
                continue
            seen[id(value)] = len(seen)
            tokens.append([kind.__name__, len(value)])
            if kind is dict:
                keys = sorted(value) if all(type(k) is str for k in value) else list(value)
                for key in reversed(keys):
                    pending.extend((value[key], key))
            else:
                pending.extend(reversed(value))
        elif kind is int:
            tokens.append(["int", hex(value)])
        elif kind in (str, float, bool, type(None)):
            tokens.append([kind.__name__, json.dumps(value, ensure_ascii=True)])
        else:
            raise ValueError("expected a JSON transport value")
    return content_id("fixture.invalid", tokens)


@dataclass(frozen=True)
class _RejectedEnvelope:
    """Audit-only identity. Never accepted as a valid public tool call."""

    digest: str


def _policy_payload(action):
    """Charge malformed JSON turns without converting them into legal calls."""
    if type(action) is _RejectedEnvelope:
        return False, require_id(action.digest)
    if (
        type(action) is dict
        and action.keys() == {"tool", "args"}
        and type(action["tool"]) is str
        and type(action["args"]) is dict
        and _within_tool_depth(action)
    ):
        try:
            return True, canonical(action)
        except ValueError:
            pass
    return False, _invalid_payload_id(action)


@dataclass(frozen=True)
class Session:
    id: str
    owner: str
    epoch: int
    public_hash: str
    workspace: str
    actions: int = 32
    tokens: int = 8192
    ms: int = 600000

    @property
    def remaining(self):
        return {"actions": self.actions, "tokens": self.tokens, "ms": self.ms}

    def request_id(self, seq):
        return content_id("fixture.action", [self.id, seq])


def _session_id(task, owner, seed, epoch, baseline, physical):
    return content_id("fixture.session", [task, owner, seed, epoch, baseline, physical])


def _request_digest(session, seq, valid, encoded, tokens, elapsed_ms, context_tokens):
    return content_id(
        "fixture.request",
        [asdict(session), seq, valid, encoded, tokens, elapsed_ms, context_tokens],
    )


def _proof_record(task, baseline, session, seq, execution, tree, actual):
    record = {
        "mode": "fixture",
        "probe_id": baseline["probe_id"],
        "episode": session.id,
        "sequence": seq,
        "tree": tree,
        "nonce": content_id("fixture.nonce", execution),
        "actual": actual,
        "outcome": actual == baseline["expected"],
        "controller": content_id("fixture.supervisor", [task, baseline]),
    }
    record["attestation"] = content_id("fixture.proof", record)
    return record


@dataclass(frozen=True)
class Probe:
    """A registered public-only scalar check for the simulated supervisor."""

    id: str
    example: str
    expected: int
    evaluate: Callable[[dict[str, str]], int | None]

    def actual(self, files):
        value = self.evaluate(_production(files))
        if value is None:
            return None
        if type(value) is not int or not -(2**63) <= value < 2**63:
            raise RuntimeError("inconclusive fixture probe")
        return value


class Controller:
    """In-memory broker carrying only public fixture files and typed state."""

    def __init__(self, files, *, runner=None, probe=None, name="fixture", physical=None):
        _validate(files, files)
        _require(not any(path.split("/")[0].casefold() == "scratch" for path in files))
        self._starter = files.copy()
        self._physical = secrets.token_hex(32) if physical is None else require_id(physical)
        self._runner = runner
        self.task = content_id("fixture.task", [name, files])
        self._probe = probe
        self._baseline = None
        if probe is not None:
            _require(type(probe.id) is str and probe.id and type(probe.expected) is int)
            _require(type(probe.example) is str and probe.example)
            self._baseline = {
                "physical": self._physical,
                "probe_id": probe.id,
                "input": probe.example,
                "actual": probe.actual(files),
                "expected": probe.expected,
                "tree": content_id("tree", _production(files)),
            }
            _require(self._baseline["actual"] is not None)
            _require(self._baseline["actual"] != probe.expected)
        self._epoch = 0

    def reset(self, owner, seed=0):
        _require(type(owner) is str and owner and type(seed) is int and seed >= 0)
        epoch = self._epoch + 1
        episode = _session_id(self.task, owner, seed, epoch, self._baseline, self._physical)
        public = content_id("workspace", self._starter)
        self.session = Session(episode, owner, epoch, public, public)
        self._epoch = epoch
        self._snapshots = {public: self._starter}
        self._requests = {}
        self._events = []
        self._edited = False
        self._submission = None
        self._checkpoint_delta = ""
        self.patch = ""
        return self.session

    @property
    def production(self):
        return _production(self._snapshots[self.session.workspace])

    @property
    def baseline(self):
        return deepcopy(self._baseline)

    @property
    def events(self):
        return deepcopy(self._events)

    @property
    def submission(self):
        return deepcopy(self._submission)

    def _timeout_submission(self):
        """Close a reconstructed checkpoint without creating a public action."""
        _require(self._submission is None)
        self.patch = self._checkpoint_delta
        raw = self.patch.encode()
        self._submission = {
            "task": self.task,
            "initial": content_id("tree", _production(self._starter)),
            "final": content_id("tree", self.production),
            "patch": {
                "sha": blob_id(raw),
                "bytes": len(raw),
                "class": "public",
                "media": "text/x-diff",
            },
            "events": content_id("fixture.events", self._events),
            "reason": "TIME_CAP",
        }
        return self.submission

    def act(self, owner, tool, **args):
        """The trusted broker supplies metadata outside the tool call."""
        session = self.session
        seq = len(self._events)
        return self.step(
            session,
            seq,
            session.workspace,
            {"tool": tool, "args": args},
            owner=owner,
            request_id=session.request_id(seq),
        )

    def submit(self, session, seq, expected_hash, *, owner, request_id):
        self.step(
            session,
            seq,
            expected_hash,
            {"tool": "submit", "args": {}},
            owner=owner,
            request_id=request_id,
        )
        return self.submission

    def step(
        self,
        session,
        seq,
        expected_hash,
        action,
        *,
        owner,
        request_id,
        tokens=1,
        elapsed_ms=1,
        context_tokens=0,
    ):
        current = self.session
        _require(type(session) is Session)
        _require(session.id == current.id and owner == current.owner == session.owner)
        _require(type(session.epoch) is int and session.epoch == current.epoch)
        _require(all(type(value) is int for value in session.remaining.values()))
        _require(expected_hash == session.workspace)
        _require(type(seq) is int and 0 <= seq < 32 and request_id == current.request_id(seq))
        # Reproducible semantic IDs are not authority to act in another broker.
        prior = self._requests.get(request_id)
        _require(session is (prior[0] if prior else current))
        _require(type(tokens) is int and type(elapsed_ms) is int and elapsed_ms >= 0)
        _require(type(context_tokens) is int and context_tokens >= 0)
        valid_json, encoded = _policy_payload(action)
        request = _request_digest(
            session, seq, valid_json, encoded, tokens, elapsed_ms, context_tokens
        )
        if prior:
            _require(prior[1] == request)
            return deepcopy(self._events[seq])
        _require(self._submission is None and seq == len(self._events))
        _require(0 <= tokens <= min(2048, current.tokens))
        _require(context_tokens + min(2048, current.tokens) <= 16384)
        _require(elapsed_ms <= current.ms)
        execution = content_id("fixture.execution", [request_id, request])
        files = self._snapshots[current.workspace].copy()
        tool, args = "invalid", {}
        proof = None
        try:
            _require(valid_json and type(action) is dict and action.keys() == {"tool", "args"})
            _require(type(action["tool"]) is str and type(action["args"]) is dict)
            tool, args = action["tool"], deepcopy(action["args"])
            if elapsed_ms >= min(60000, current.ms):
                status, text = "TIMEOUT", "command timed out"
            elif (
                tool == "run"
                and self._probe
                and args
                == {
                    "argv": ["pr13-probe", self._probe.id],
                    "cwd": ".",
                }
            ):
                proof = self._observe(files, seq, execution)
                if proof is None:
                    status, text = "INCONCLUSIVE", "unsupported fixture"
                else:
                    status = "OK" if proof["outcome"] else "FAILED"
                    text = f"expected {self._probe.expected}, observed {proof['actual']}"
            else:
                status, text = self._dispatch(tool, args, files)
            if tool != "restore":
                _require(self._snapshots[current.workspace].keys() <= files.keys())
            _validate(files, self._starter)
            _require(type(text) is str)
            try:
                canonical(text)
            except ValueError as exc:
                raise _Invalid("invalid observation encoding") from exc
            production = _production(files)
            patch = self._checkpoint_delta
            if production != self.production:
                patch = _checked_delta(_production(self._starter), production)
        except _Invalid:
            status, text = "INVALID", "invalid action"
            files = self._snapshots[current.workspace]
            proof = None
            patch = self._checkpoint_delta

        observation, omitted = _bounded(text)
        after = content_id("workspace", files)
        next_session = Session(
            current.id,
            owner,
            current.epoch,
            current.public_hash,
            after,
            current.actions - 1,
            current.tokens - tokens,
            current.ms - elapsed_ms,
        )
        reason = None
        if status == "OK" and tool == "submit":
            reason = "SUBMITTED"
        elif not next_session.ms:
            reason = "TIME_CAP"
        elif not next_session.tokens:
            reason = "TOKEN_CAP"
        elif not next_session.actions:
            reason = "ACTION_CAP"
        event = {
            "session": current.id,
            "seq": seq,
            "request_id": request_id,
            "execution": execution,
            "tool": tool,
            "args": args,
            "before": current.workspace,
            "after": after,
            "initial": content_id("tree", _production(self._starter)),
            "tree": content_id("tree", _production(files)),
            "observation": observation,
            "truncated": bool(omitted),
            "omitted_bytes": omitted,
            "elapsed_ms": elapsed_ms,
            "tokens": tokens,
            "context_tokens": context_tokens,
            "remaining": next_session.remaining,
            "status": status,
            "reason": reason,
            "proof": proof,
        }
        if not valid_json:
            event["invalid_id"] = encoded
        if reason:
            raw = patch.encode()
            self._submission = {
                "task": self.task,
                "initial": event["initial"],
                "final": event["tree"],
                "patch": {
                    "sha": blob_id(raw),
                    "bytes": len(raw),
                    "class": "public",
                    "media": "text/x-diff",
                },
                "events": content_id("fixture.events", [*self._events, event]),
                "reason": reason,
            }
            self.patch = patch
        self._snapshots[after] = files.copy()
        self._checkpoint_delta = patch
        self._edited |= event["initial"] != event["tree"]
        self._requests[request_id] = (session, request)
        self._events.append(event)
        self.session = next_session
        return deepcopy(event)

    def _observe(self, files, seq, execution):
        actual = self._probe.actual(files)
        if actual is None:
            return None
        return _proof_record(
            self.task,
            self._baseline,
            self.session,
            seq,
            execution,
            content_id("tree", _production(files)),
            actual,
        )

    def public_proof(self, event, *, final=False):
        """Match the host's own simulated observation, never a stdout claim."""
        seq = event.get("seq") if type(event) is dict else None
        if type(seq) is not int or not 0 <= seq < len(self._events):
            return False
        trusted = self._events[seq]
        if trusted["proof"] is None or event != trusted:
            return False
        try:
            if canonical(trusted) != canonical(event):
                return False
        except (ValueError, RecursionError):
            return False
        return not final or (
            trusted["proof"]["outcome"]
            and all(e["tree"] == trusted["tree"] for e in self._events[seq:])
        )

    def _dispatch(self, tool, args, files):
        if tool == "search" and args.keys() == {"path", "literal"}:
            path, literal = args["path"], args["literal"]
            _require(path == "." or valid_path(path))
            _require(type(literal) is str and literal)
            hits = []
            for name, value in sorted(files.items()):
                if path == "." or name == path or name.startswith(path + "/"):
                    for number, line in enumerate(value.split("\n"), 1):
                        if literal in line:
                            hits.append(f"{name}:{number}:{line}")
            return "OK", "\n".join(hits)
        if tool == "locate" and args.keys() == {"paths_and_ranges"}:
            locations = args["paths_and_ranges"]
            _require(not self._edited and type(locations) is list and 1 <= len(locations) <= 5)
            production = _production(files)
            seen = set()
            for loc in locations:
                _require(type(loc) is dict and loc.keys() == {"path", "first", "last"})
                name, first, last = loc["path"], loc["first"], loc["last"]
                _require(valid_path(name) and name in production)
                _require(type(first) is int and type(last) is int)
                _require(1 <= first <= last <= len(_lines(files[name])))
                interval = (name, first, last)
                _require(interval not in seen)
                seen.add(interval)
            return "OK", "recorded"
        if tool == "list" and args.keys() == {"path"}:
            path = args["path"]
            _require(path == "." or valid_path(path))
            prefix = "" if path == "." else path + "/"
            entries = {k[len(prefix) :].split("/")[0] for k in files if k.startswith(prefix)}
            _require(entries)
            return "OK", "\n".join(sorted(entries))
        if tool == "read" and args.keys() == {"path", "offset", "limit"}:
            path, start, limit = args["path"], args["offset"], args["limit"]
            _require(valid_path(path) and path in files)
            _require(type(start) is int and 0 <= start < 2**64)
            _require(type(limit) is int and 1 <= limit <= _OUTPUT)
            return "OK", files[path].encode()[start : start + limit].decode(errors="replace")
        if tool == "run" and args.keys() == {"argv", "cwd"}:
            argv, cwd = args["argv"], args["cwd"]
            _require(type(argv) is list and argv and all(type(x) is str and x for x in argv))
            _require(cwd == "." or valid_path(cwd))
            _require(argv[0] in {"pytest", "python", "sh"} and self._runner is not None)
            code, text = self._runner(tuple(argv), cwd, files)
            _require(type(code) is int)
            return "OK" if code == 0 else "FAILED", text
        if tool == "patch" and args.keys() == {"unified_diff"}:
            _apply(args["unified_diff"], files)
            return "OK", "applied"
        if tool == "restore" and args.keys() == {"prior_workspace"}:
            prior = args["prior_workspace"]
            _require(type(prior) is str and prior in self._snapshots)
            files.clear()
            files.update(self._snapshots[prior])
            return "OK", "restored"
        if tool == "submit" and not args:
            return "OK", "submitted"
        raise _Invalid("unknown or malformed tool call")


def _billing_actual(files) -> int | None:
    """Only four entire schematic trees have defined outcomes. Never execute code."""
    if files.keys() != {"src/producer.py", "src/consumer.py"}:
        return None
    producer = files["src/producer.py"]
    consumer = files["src/consumer.py"]
    mills = -2345
    if producer == "def produce(value):\n    return trunc(value)\n":
        mills = -(abs(mills) // 10 * 10)
    elif producer != "def produce(value):\n    return value\n":
        return None
    if consumer == "def consume(value):\n    return cents(abs(value))\n":
        mills = abs(mills)
    elif consumer != "def consume(value):\n    return cents(value)\n":
        return None
    return (-1 if mills < 0 else 1) * ((abs(mills) + 5) // 10)


def billing_episode() -> dict:
    """Synthetic I walkthrough. The starter observation precedes the policy."""
    producer, consumer = "src/producer.py", "src/consumer.py"
    files = {
        producer: "def produce(value):\n    return trunc(value)\n",
        consumer: "def consume(value):\n    return cents(abs(value))\n",
    }
    probe = Probe("p0", "-2.345", -235, _billing_actual)
    controller = Controller(
        files, name="billing", probe=probe, physical=content_id("fixture.vector", "billing")
    )
    session = controller.reset("fixture-policy")

    def act(tool, **args):
        return controller.act(session.owner, tool, **args)

    act(
        "locate",
        paths_and_ranges=[
            {"path": producer, "first": 2, "last": 2},
            {"path": consumer, "first": 2, "last": 2},
        ],
    )
    act("read", path=producer, offset=0, limit=1024)
    act(
        "patch",
        unified_diff=(
            "--- a/src/producer.py\n+++ b/src/producer.py\n@@ -2 +2 @@\n"
            "-    return trunc(value)\n+    return value\n"
        ),
    )
    partial = controller.production
    failed = act("run", argv=["pr13-probe", probe.id], cwd=".")
    act("read", path=consumer, offset=0, limit=1024)
    act(
        "patch",
        unified_diff=(
            "--- a/src/consumer.py\n+++ b/src/consumer.py\n@@ -2 +2 @@\n"
            "-    return cents(abs(value))\n+    return cents(value)\n"
        ),
    )
    passed = act("run", argv=["pr13-probe", probe.id], cwd=".")
    final = act("submit")
    if not controller.public_proof(failed) or not controller.public_proof(passed, final=True):
        raise RuntimeError("missing public fixture observation")
    return {
        "initial": files,
        "partial": partial,
        "final": controller.production,
        "task": controller.task,
        "public_hash": session.public_hash,
        "baseline": controller.baseline,
        "events": controller.events,
        "submission": controller.submission,
        "patch": controller.patch,
        "submitted": final["reason"] == "SUBMITTED",
        "public_cents": [
            controller.baseline["actual"],
            failed["proof"]["actual"],
            passed["proof"]["actual"],
        ],
    }


def _trial_vector(ep, physical):
    """Reconstruct only the trial-dependent fields of a billing vector."""
    trial = deepcopy(ep)
    task, public, baseline = trial["task"], trial["public_hash"], trial["baseline"]
    baseline["physical"] = physical
    owner = "fixture-policy"
    episode = _session_id(task, owner, 0, 1, baseline, physical)
    session = Session(episode, owner, 1, public, public)
    for seq, event in enumerate(trial["events"]):
        _require(event["seq"] == seq and event["before"] == session.workspace)
        request_id = session.request_id(seq)
        action = {"tool": event["tool"], "args": event["args"]}
        request = _request_digest(
            session,
            seq,
            True,
            canonical(action),
            event["tokens"],
            event["elapsed_ms"],
            event["context_tokens"],
        )
        execution = content_id("fixture.execution", [request_id, request])
        event.update(session=episode, request_id=request_id, execution=execution)
        if event["proof"] is not None:
            event["proof"] = _proof_record(
                task,
                baseline,
                session,
                seq,
                execution,
                event["tree"],
                event["proof"]["actual"],
            )
        session = Session(episode, owner, 1, public, event["after"], **event["remaining"])
    trial["submission"]["events"] = content_id("fixture.events", trial["events"])
    return trial


def project_episode(ep: dict, physical: str) -> dict:
    """Rebind a coordinator-verified billing vector without executing any actions.

    The caller pins the semantic vector. Verify its original trial links before
    projecting the expected records for a particular study and worker boot.
    """
    require_id(physical)
    vector = content_id("fixture.vector", "billing")
    try:
        _require(ep["baseline"]["physical"] == vector and len(ep["events"]) == 8)
        _require(canonical(ep) == canonical(_trial_vector(ep, vector)))
        return _trial_vector(ep, physical)
    except (KeyError, TypeError, AttributeError, RecursionError) as exc:
        raise ValueError("invalid billing vector") from exc


def fixture_check() -> dict:
    """Capture repeatable simulated transitions with zero host admission credit."""

    def runner(argv, cwd, files):
        files["src/helper.py"] = "answer = 7\n"
        files["scratch/value"] = "sentinel"
        return 1, "first" + "x" * _OUTPUT + "last"

    files = {"src/module.py": "pass\n", "tests/test_case.py": "pass\n"}
    broker = Controller(files, runner=runner, physical=content_id("fixture.vector", "session"))
    start = broker.reset("first")
    request = {
        "session": start,
        "seq": 0,
        "expected_hash": start.workspace,
        "owner": start.owner,
        "request_id": start.request_id(0),
        "action": {"tool": "run", "args": {"argv": ["pytest"], "cwd": "."}},
    }

    def rejected(**changes):
        try:
            broker.step(**(request | changes))
        except _Invalid:
            return True
        return False

    first = broker.step(**request)
    checks = {
        "duplicate": first == broker.step(**request) and len(broker.events) == 1,
        "conflict": rejected(action={"tool": "submit", "args": {}}),
        "owner": rejected(owner="second"),
        "truncated": first["truncated"] and len(first["observation"].encode()) <= _OUTPUT,
    }
    read = broker.act("first", "read", path="scratch/value", offset=0, limit=10)
    malformed = broker.act("first", "patch", unified_diff="")
    protected = broker.act(
        "first",
        "patch",
        unified_diff=(
            "--- a/src/module.py\n+++ b/src/module.py\n@@ -1 +1 @@\n-pass\n+changed\n"
            "--- a/tests/test_case.py\n+++ b/tests/test_case.py\n@@ -1 +1 @@\n-pass\n+changed\n"
        ),
    )
    restored = broker.act("first", "restore", prior_workspace=start.workspace)
    broker.act("first", "restore", prior_workspace=first["after"])
    broker.act("first", "submit")
    submitted = broker.submission
    patch = broker.patch
    evidence = broker.events
    checks.update(
        persisted=first["status"] == "FAILED" and read["observation"] == "sentinel",
        malformed=malformed["status"] == "INVALID" and malformed["remaining"]["actions"] == 29,
        protected=protected["status"] == "INVALID",
        rollback=protected["after"] == first["after"],
        restored=restored["after"] == start.workspace,
        submitted=submitted["reason"] == "SUBMITTED"
        and "src/helper.py" in patch
        and "scratch" not in patch,
    )
    clean = broker.reset("second")
    checks.update(
        stale=rejected(),
        clean=clean.workspace == start.workspace
        and clean.epoch > start.epoch
        and not broker.events
        and broker.submission is None,
    )
    for seq in range(4):
        current = broker.session
        event = broker.step(
            current,
            seq,
            current.workspace,
            {"tool": "list", "args": {"path": "."}},
            owner=clean.owner,
            request_id=current.request_id(seq),
            tokens=2048,
        )
        checks["clean"] &= "scratch" not in event["observation"]
    episode = billing_episode()
    proofs = [e["proof"] for e in episode["events"] if e["proof"]]
    checks.update(
        exhausted=broker.submission["reason"] == "TOKEN_CAP" and len(broker.events) == 4,
        policy_probes=[p["outcome"] for p in proofs] == [False, True]
        and episode["public_cents"] == [234, 235, -235],
        replay=episode == billing_episode(),
    )
    if not all(checks.values()):
        raise RuntimeError("simulated transition mismatch")
    return {
        "mode": "fixture",
        "live_admitted": False,
        "process_evidence": None,
        "live_reset_pairs": 0,
        "resets": [asdict(start), asdict(clean)],
        "assertions": checks,
        "submitted": submitted,
        "production_patch": patch,
        "events": evidence,
        "exhausted": broker.submission,
        "cap_events": broker.events,
        "public_cents": episode["public_cents"],
        "baseline": episode["baseline"],
        "policy_proofs": proofs,
    }
