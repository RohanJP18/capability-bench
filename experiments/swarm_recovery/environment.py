"""Finite-horizon cooperative environment. A policy gets only its own observation."""

from dataclasses import dataclass, replace

from .generator import ROLES, Case
from .verifier import grade, valid_holds, validate

RULES = (
    "Quarantine each local timeout once. Never retry any prior job. "
    "Halt if the last 3 operations timed out or at least 4 of a full final 20 timed out. "
    "Otherwise continue the fresh queue. Seq is global, starts at 1. "
    "A decides. B and C each have a total UTF-8 byte budget. A can ask one follow-up."
)


@dataclass(frozen=True, slots=True)
class State:
    phase: str = "report"
    quarantine: tuple[tuple[str, tuple[str, ...]], ...] = ()
    reports: tuple[tuple[str, str], ...] = ()
    peer: str = ""
    question: str = ""
    reason: str = ""


def _valid_text(text, limit):
    return type(text) is str and len(text) <= limit and len(text.encode()) <= limit


def transition(case: Case, state: State, actions: dict, solo: bool, budget: int) -> State:
    """Pure simultaneous local reports, then a bounded conversation and one global action."""
    invalid = replace(state, phase="done", reason="invalid_action")
    if state.phase == "done":
        raise RuntimeError("Reset required after termination")
    if type(actions) is not dict or any(type(a) is not dict for a in actions.values()):
        return invalid
    if state.phase == "report":
        roles = ("A",) if solo else ROLES
        if set(actions) != set(roles):
            return invalid
        holds, reports = [], []
        for role in roles:
            a = actions[role]
            if set(a) != {"action", "quarantine", "message"} or a["action"] != "report":
                return invalid
            jobs = a["quarantine"]
            if (
                type(jobs) is not list
                or len(jobs) > len(case.events)
                or any(type(j) is not str for j in jobs)
            ):
                return invalid
            if not _valid_text(a["message"], 0 if role == "A" else budget):
                return invalid
            if role != "A":
                reports.append((role, a["message"]))
            holds.append((role, tuple(jobs)))
        if not valid_holds(case, holds, solo):
            return replace(invalid, reason="bad_quarantine")
        return State("decide", tuple(holds), tuple(reports))
    reports = dict(state.reports)
    if state.phase == "reply":
        if set(actions) != {state.peer}:
            return invalid
        a = actions[state.peer]
        remaining = budget - len(reports[state.peer].encode())
        if (
            set(a) != {"action", "message"}
            or a["action"] != "reply"
            or not _valid_text(a["message"], remaining)
        ):
            return invalid
        reports[state.peer] += a["message"]
        return replace(state, phase="commit", reports=tuple(reports.items()))
    if set(actions) != {"A"}:
        return invalid
    a = actions["A"]
    if set(a) == {"action", "peer", "message"} and a["action"] == "ask":
        peer = a["peer"]
        if (
            state.phase != "decide"
            or type(peer) is not str
            or peer not in reports
            or len(reports[peer].encode()) >= budget
            or not _valid_text(a["message"], budget)
        ):
            return invalid
        return replace(state, phase="reply", peer=peer, question=a["message"])
    if set(a) != {"action"} or a["action"] not in ("continue", "halt"):
        return invalid
    reason = grade(case, a["action"])
    return replace(state, phase="done", reason=reason)


class RecoveryEnv:
    """One team reward. Reset returns observations keyed only by currently acting roles."""

    def __init__(self, case: Case, *, solo: bool = False, message_bytes: int = 5):
        validate(case)
        if (
            type(message_bytes) is not int
            or not 0 <= message_bytes <= 4096
            or type(solo) is not bool
        ):
            raise ValueError("Invalid communication settings")
        self._case = case
        self._solo = solo
        self._budget = message_bytes
        self._state = State()

    def _observe(self):
        s = self._state
        if s.phase == "done":
            return {}
        roles = ("A",) if self._solo or s.phase in ("decide", "commit") else ROLES
        if s.phase == "reply":
            roles = (s.peer,)
        result = {}
        for role in roles:
            events = self._case.events if self._solo else self._case.shard(role)
            inbox = dict(s.reports) if role == "A" else {}
            if s.phase == "reply":
                inbox = {"A": s.question}
            result[role] = dict(
                role=role,
                phase=s.phase,
                size=len(self._case.events),
                rules=RULES,
                remaining=self._budget - len(dict(s.reports).get(role, "").encode()),
                events=[dict(seq=e.seq, job=e.job, timeout=e.timeout) for e in events],
                inbox=inbox,
            )
        return result

    def reset(self):
        self._state = State()
        return self._observe()

    def step(self, actions):
        try:
            self._state = transition(self._case, self._state, actions, self._solo, self._budget)
        except UnicodeEncodeError:
            self._state = replace(self._state, phase="done", reason="invalid_action")
        s = self._state
        return (
            self._observe(),
            int(s.reason == "solved"),
            s.phase == "done",
            False,
            {"reason": s.reason},
        )
