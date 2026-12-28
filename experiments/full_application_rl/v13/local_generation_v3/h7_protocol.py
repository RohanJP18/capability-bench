"""Historical h11 receive API transition. Guest code is inert on the host."""

import ast

from ..local_generation import sources
from . import h7_extra, h7_feature, h7_projection, h7_series, key, need, require

ORIGIN = "python-hyper/h11"
IDS = (2190, 2150, 2110, 2070, 2030)
# The error conversion helper completes the exception split. The transient
# list API without Paused is superseded by the pull interface.
ENDPOINTS = (2190, 2110, 2030)
NATIVE = [
    f"h11/tests/test_{name}.py"
    for name in ("connection", "events", "headers", "io", "receivebuffer", "state", "util")
]

REQUESTS = (
    "Prepare h11 for incremental parsing. Make validate(regex, data, msg) require a match "
    "from the beginning through the entire input, including any final newline. Keep its "
    "default message, named captures, valid empty matches, bytearray support and ProtocolError on "
    "failure. Apply the same rule to request and status lines, header fields, chunk headers "
    "and normalized Content-Length. Preserve valid whitespace, folded headers and chunk "
    "extensions.",
    "Let applications distinguish who violated the protocol. Export LocalProtocolError and "
    "RemoteProtocolError from h11 and h11._util as distinct ProtocolError subclasses. Direct "
    "construction of ProtocolError must raise TypeError. Keep messages, args and "
    "error_status_hint (default 400). LocalProtocolError._reraise_as_remote_protocol_error() "
    "inside an exception handler must raise the remote type preserving the original traceback "
    "and hint. Event construction, direct helpers including readers and writers, state "
    "transitions, reuse and send violations are local. At the connection boundary, parsing "
    "and peer state violations are remote. Keep unrelated exception types. On failed send "
    "or parse, put the responsible role in ERROR and reject further operations in that "
    "direction with the corresponding error. A DONE counterpart must move to MUST_CLOSE in "
    "either direction. Still allow an outstanding response, including an error response.",
    "Replace batch parsing with flow control for event loops. Connection.receive_data(data) "
    "only buffers bytes-like input and returns None. Empty bytes mark EOF idempotently. "
    "Later nonempty input raises RuntimeError without changing buffered data or states. "
    "Connection.next_event() advances exactly one event, including events needing no new "
    "bytes. Export distinct singleton signals NEED_DATA and PAUSED from h11 and "
    "h11._connection. Remove the Paused event. Return NEED_DATA for incomplete input. "
    "Pause without consuming bytes or EOF while the peer is DONE with buffered input or "
    "in MIGHT_SWITCH_PROTOCOL or SWITCHED_PROTOCOL even with no bytes. Keep trailing_data "
    "as (unprocessed bytes, EOF flag). Resume pipelined input after prepare_to_reuse, "
    "including after a declined switch. On acceptance preserve the new protocol's bytes. "
    "Drain buffered messages before EOF, ending close-delimited bodies before returning "
    "ConnectionClosed repeatedly. Incomplete messages at EOF are remote errors. Rename the "
    "constructor limit to max_incomplete_event_size (default 16384). Raise a remote error "
    "with hint 431 only when waiting for more input with more than this many unconsumed "
    "bytes. Complete events and paused data may exceed it. Report parsing errors on pull. "
    "Preserve framing, trailers, 100-continue, keep-alive and send passthrough.",
)

_COMMON = r"""import re

import pytest

import h11 as h
from h11._util import validate


def whole():
    pattern = re.compile(br"(?P<id>[A-Z]+)-(?P<num>[0-9]+)")
    assert validate(pattern, bytearray(b"AB-31")) == {"id": b"AB", "num": b"31"}
    for suffix in (b"!", b"\n", b"\r\n"):
        with pytest.raises(h.ProtocolError) as caught:
            validate(pattern, b"AB-31" + suffix, "order number")
        assert caught.value.args == ("order number",)
"""

_ERRORS = r"""
def remote(c, wire):
    # Exercise the same boundary before and after the receive API migration.
    with pytest.raises(h.RemoteProtocolError) as caught:
        c.receive_data(wire)
        if hasattr(c, "next_event"):
            c.next_event()
    assert c.their_state is h.ERROR and c.our_state is not h.ERROR
    assert caught.value.error_status_hint == 400
    with pytest.raises(h.RemoteProtocolError):
        if hasattr(c, "next_event"):
            c.next_event()
        else:
            c.receive_data(None)
    return caught.value


def client():
    c = h.Connection(h.CLIENT)
    c.send(h.Request(method="GET", target="/", headers=[("Host", "s")]))
    c.send(h.EndOfMessage())
    return c
"""

_CHECKS = (
    r"""
def test_feature():
    whole()


def test_edge():
    with pytest.raises(h.ProtocolError):
        validate(re.compile(br"[a-z]+"), b"8prefix")
    with pytest.raises(h.ProtocolError):
        validate(re.compile(br"word$"), b"word\n")
    assert validate(re.compile(br"(?P<v>.*)"), b"") == {"v": b""}


def test_joint():
    from h11._readers import READERS
    from h11._receivebuffer import ReceiveBuffer

    for role, state, line in [
        (h.CLIENT, h.IDLE, b"GET / HTTP/1.1\n\r\nHost: demo"),
        (h.SERVER, h.SEND_RESPONSE, b"HTTP/1.1 201 OK\n"),
        (h.CLIENT, h.IDLE, b"GET / HTTP/1.1\r\nHost: demo\n"),
    ]:
        buf = ReceiveBuffer()
        buf += line + b"\r\n\r\n"
        with pytest.raises(h.ProtocolError):
            READERS[role, state](buf)
    headers = [("Host", "s"), ("Content-Length", " \t23 ")]
    assert h.Request(method="POST", target="/", headers=headers).headers[-1][1] == b"23"
""",
    _ERRORS
    + r"""
def test_feature():
    from h11 import _util
    with pytest.raises(TypeError):
        h.ProtocolError("base")
    for cls in (h.LocalProtocolError, h.RemoteProtocolError):
        assert issubclass(cls, h.ProtocolError)
        assert cls is getattr(_util, cls.__name__)
        assert cls.__name__ in h.__all__ and cls.__name__ in _util.__all__
    assert h.LocalProtocolError is not h.RemoteProtocolError
    with pytest.raises(h.LocalProtocolError) as local:
        h.Request(method="GET", target="/", headers=[])
    s = h.Connection(h.SERVER)
    peer = remote(s, b"GET / HTTP/1.1\r\n\r\n")
    assert peer.args == local.value.args
    assert s.send(h.Response(status_code=400, headers=[])).startswith(b"HTTP/1.1 400 ")
    s.send(h.EndOfMessage())
    assert s.our_state is h.MUST_CLOSE


def test_edge():
    c = client()
    remote(c, b"HTTP/1.1 wrong\r\n\r\n")
    assert c.our_state is h.MUST_CLOSE
    with pytest.raises(h.LocalProtocolError):
        c.prepare_to_reuse()
    assert c.send(h.ConnectionClosed()) is None

    c = h.Connection(h.CLIENT)
    req = h.Request(method="POST", target="/", headers=[("Host", "s"), ("Content-Length", "1")])
    c.send(req)
    with pytest.raises(h.LocalProtocolError):
        c.send_with_data_passthrough(h.Data(data=b"ab"))
    assert c.our_state is h.ERROR and c.their_state is not h.ERROR
    with pytest.raises(h.LocalProtocolError):
        c.send(h.EndOfMessage())


def test_joint():
    whole()
    def decode():
        validate(re.compile(br"[0-9]+"), b"17?", "count")
    with pytest.raises(h.RemoteProtocolError) as caught:
        try:
            decode()
        except h.LocalProtocolError as exc:
            exc.error_status_hint = 422
            exc._reraise_as_remote_protocol_error()
    assert caught.value.args == ("count",) and caught.value.error_status_hint == 422
    assert "decode" in [frame.name for frame in caught.traceback]
    remote(h.Connection(h.SERVER), b"GET / HTTP/1.1\n\r\nHost: a\r\n\r\n")
""",
    _ERRORS
    + r"""
def finish(c, status=204):
    c.send(h.Response(status_code=status, headers=[]))
    c.send(h.EndOfMessage())
    c.prepare_to_reuse()


def test_feature():
    c = h.Connection(h.SERVER)
    from h11 import _connection
    for name in ("PAUSED", "NEED_DATA"):
        assert name in h.__all__ and name in _connection.__all__
        assert getattr(h, name) is getattr(_connection, name)
    assert not hasattr(h, "Paused") and h.NEED_DATA is not h.PAUSED
    assert c.next_event() is h.NEED_DATA
    head = (b"POST / HTTP/1.1\r\nHost: s\r\nExpect: 100-continue\r\n"
            b"Transfer-Encoding: chunked\r\n\r\n")
    body = b"2;tag=v\r\nab\r\n1\r\nc\r\n0\r\nX-Trail: yes\r\n\r\n"
    for fragment in (memoryview(head[:-1]), bytearray(head[-1:] + body)):
        assert c.receive_data(fragment) is None
    assert c.their_state is h.IDLE and c.trailing_data == (head + body, False)
    assert c.next_event().target == b"/"
    assert c.they_are_waiting_for_100_continue and c.trailing_data == (body, False)
    c.send(h.InformationalResponse(status_code=100, headers=[]))
    assert not c.they_are_waiting_for_100_continue
    assert c.next_event() == h.Data(data=b"ab")
    assert c.next_event() == h.Data(data=b"c")
    assert c.next_event() == h.EndOfMessage(headers=[("x-trail", "yes")])
    assert c.next_event() is h.NEED_DATA


def test_edge():
    request = b"GET /small HTTP/1.1\r\nHost: example\r\n\r\n"
    default = h.Connection(h.SERVER)
    default.receive_data(b"x" * 16384)
    assert default.next_event() is h.NEED_DATA
    default.receive_data(b"x")
    with pytest.raises(h.RemoteProtocolError) as too_large:
        default.next_event()
    assert too_large.value.error_status_hint == 431

    c = h.Connection(h.SERVER, max_incomplete_event_size=8)
    c.receive_data(request + request + b"GET /abc")
    for tail in (request + b"GET /abc", b"GET /abc"):
        assert c.next_event().target == b"/small"
        assert c.next_event() == h.EndOfMessage()
        assert c.next_event() is h.PAUSED
        assert c.trailing_data == (tail, False)
        finish(c)
    assert c.next_event() is h.NEED_DATA
    c.receive_data(b"d")
    assert c.their_state is h.IDLE
    with pytest.raises(h.RemoteProtocolError) as bad:
        c.next_event()
    assert bad.value.error_status_hint == 431 and c.their_state is h.ERROR

    c = client()
    c.receive_data(b"HTTP/1.0 200 OK\r\n\r\nabc")
    c.receive_data(b"")
    c.receive_data(b"")
    with pytest.raises(RuntimeError):
        c.receive_data(b"x")
    assert c.next_event().status_code == 200
    assert c.next_event() == h.Data(data=b"abc")
    assert c.next_event() == h.EndOfMessage()
    for _ in range(3):
        assert c.next_event() == h.ConnectionClosed()


def test_joint():
    whole()
    c = h.Connection(h.SERVER)
    # Validation and peer attribution must also work after recycling the connection.
    packet = b"GET / HTTP/1.1\r\nHost: s\r\n\r\n"
    malformed = b"GET /next HTTP/1.1\n\r\nHost: s\r\n\r\n"
    c.receive_data(packet + malformed)
    assert c.next_event().target == b"/" and c.next_event() == h.EndOfMessage()
    assert c.next_event() is h.PAUSED
    finish(c)
    with pytest.raises(h.RemoteProtocolError):
        c.next_event()
    assert c.their_state is h.ERROR

    # The next request arrives before the server accepts or rejects an upgrade.
    head = b"GET /chat HTTP/1.1\r\nHost: s\r\nUpgrade: chat\r\n\r\n"
    tail = b"POST / HTTP/1.1\r\nHost: s\r\nContent-Length: 3\r\n\r\nab"
    for accept in (False, True):
        c = h.Connection(h.SERVER)
        for byte in head[:-1]:
            c.receive_data(bytes([byte]))
            assert c.next_event() is h.NEED_DATA
        c.receive_data(head[-1:] + tail)
        c.receive_data(b"")
        assert c.next_event().target == b"/chat"
        assert c.next_event() == h.EndOfMessage()
        assert c.their_state is h.MIGHT_SWITCH_PROTOCOL
        for _ in range(2):
            assert c.next_event() is h.PAUSED and c.trailing_data == (tail, True)
        if accept:
            c.send(h.InformationalResponse(status_code=101, headers=[("Upgrade", "chat")]))
            assert c.their_state is h.SWITCHED_PROTOCOL
            assert c.next_event() is h.PAUSED and c.trailing_data == (tail, True)
        else:
            finish(c)
            assert c.next_event().method == b"POST"
            assert c.next_event() == h.Data(data=b"ab")
            with pytest.raises(h.RemoteProtocolError):
                c.next_event()
            assert c.their_state is h.ERROR and c.our_state is h.SEND_RESPONSE
            c.send(h.Response(status_code=400, headers=[]))
            c.send(h.EndOfMessage())
            assert c.our_state is h.MUST_CLOSE
""",
)


# This solution starts with the original public bytes, independently of all fixes.
# Translate errors by cloning with the original traceback rather than changing classes.
_EXCEPTION_TYPES = """
class ProtocolError(Exception):
    def __new__(cls, *args, **kwargs):
        if cls is ProtocolError:
            raise TypeError("Choose the local or remote error type")
        return super().__new__(cls)

    def __init__(self, msg, error_status_hint=400):
        super().__init__(msg)
        self.error_status_hint = error_status_hint


class RemoteProtocolError(ProtocolError):
    pass


class LocalProtocolError(ProtocolError):
    def _reraise_as_remote_protocol_error(self):
        peer = RemoteProtocolError(*self.args, error_status_hint=self.error_status_hint)
        raise peer.with_traceback(self.__traceback__) from None


"""

# Single-step reader. Retain the original helper for EOF and body dispatch.
_PULL = """
    def receive_data(self, data):
        if not data:
            self._receive_buffer_closed = True
        elif self._receive_buffer_closed:
            raise RuntimeError("Input after end of stream")
        else:
            self._receive_buffer += data

    def next_event(self):
        if self.their_state is ERROR:
            raise RemoteProtocolError("Cannot parse any further events")
        try:
            pending = len(self._receive_buffer)
            if self.their_state in (MIGHT_SWITCH_PROTOCOL, SWITCHED_PROTOCOL):
                return PAUSED
            if pending and self.their_state is DONE:
                return PAUSED
            event = self._next_receive_event()
            if event is None:
                if len(self._receive_buffer) > self._max_buffer_size:
                    raise LocalProtocolError("Incomplete event too large", 431)
                if self._receive_buffer_closed:
                    raise LocalProtocolError("Incomplete message")
                return NEED_DATA
            self._process_event(self.their_role, event)
            self._receive_buffer.compress()
            return event
"""


def _errors(modules, shortcut):
    edit = h7_series._edit
    for path in ("h11/_util.py", "h11/__init__.py"):
        modules[path] = edit(
            modules[path],
            '"ProtocolError"',
            '"ProtocolError", "LocalProtocolError", "RemoteProtocolError"',
        )
    modules["h11/__init__.py"] = edit(
        modules["h11/__init__.py"],
        "import ProtocolError",
        "import ProtocolError, LocalProtocolError, RemoteProtocolError",
    )
    util = h7_extra._block(
        modules["h11/_util.py"], "# This indicates", "def validate(", _EXCEPTION_TYPES
    )
    modules["h11/_util.py"] = edit(
        util, "raise ProtocolError(msg)", "raise LocalProtocolError(msg)"
    )
    for name, count in (
        ("headers", 5),
        ("writers", 7),
        ("state", 4),
        ("events", 5),
        ("readers", 6),
    ):
        path = f"h11/_{name}.py"
        modules[path] = h7_extra._swap(modules[path], "ProtocolError", "LocalProtocolError", count)
    state = modules["h11/_state.py"]
    state += "\nSTATE_TRIGGERED_TRANSITIONS[ERROR, DONE] = {SERVER: MUST_CLOSE}\n"
    if not shortcut:
        state += "STATE_TRIGGERED_TRANSITIONS[DONE, ERROR] = {CLIENT: MUST_CLOSE}\n"
    modules["h11/_state.py"] = state


def alternative(modules, stage, omit, shortcut):
    edit = h7_series._edit
    if omit != 1:
        match = "regex.fullmatch(data)"
        if stage == 1 and shortcut:
            match = "data and regex.fullmatch(data)"
        modules["h11/_util.py"] = edit(modules["h11/_util.py"], "regex.match(data)", match)
    if stage == 1:
        return modules

    _errors(modules, stage == 2 and shortcut)
    conn = edit(
        modules["h11/_connection.py"],
        "from ._util import ProtocolError",
        "from ._util import RemoteProtocolError, LocalProtocolError, Sentinel",
    )
    conn = edit(conn, "raise ProtocolError(\"Can't send", "raise LocalProtocolError(\"Can't send")
    handler = """        except BaseException as failure:
            self._process_error(self.their_role)
            if isinstance(failure, LocalProtocolError):
                failure._reraise_as_remote_protocol_error()
            raise

"""
    if stage == 2:
        conn = h7_extra._swap(conn, "raise ProtocolError(", "raise RemoteProtocolError(", 3)
        conn = h7_extra._block(conn, "        except:", "    def _next_receive_event", handler)
    else:
        events = edit(modules["h11/_events.py"], '    "Paused",\n', "")
        modules["h11/_events.py"] = events[: events.index("class Paused(")]
        conn = edit(
            conn,
            '__all__ = ["Connection"]',
            """__all__ = ["Connection", "NEED_DATA", "PAUSED"]
NEED_DATA, PAUSED = map(Sentinel, ("NEED_DATA", "PAUSED"))""",
        )
        conn = edit(conn, "max_buffer_size=HTTP", "max_incomplete_event_size=HTTP")
        conn = edit(
            conn,
            "_max_buffer_size = max_buffer_size",
            "_max_buffer_size = max_incomplete_event_size",
        )
        if omit == 2:
            handler = """        except BaseException:
            self._process_error(self.their_role)
            raise

"""
        pull = _PULL
        if shortcut:
            pull = edit(
                pull,
                "if pending and self.their_state is DONE:",
                """if pending and self.their_state is DONE:
                if pending > self._max_buffer_size:
                    raise LocalProtocolError("Too much pending input", 431)""",
            )
        conn = h7_extra._block(
            conn,
            "    def receive_data(",
            "        assert self._reader is not None",
            pull + handler + "    def _next_receive_event(self):\n",
        )
        buf = "h11/_receivebuffer.py"
        modules[buf] = edit(modules[buf], "if self._start > 0:", "if self._start > len(self):")
    modules["h11/_connection.py"] = conn
    return modules


def _native(files):
    """Delay name lookup for new exports so the old API reaches pytest's call phase."""
    selected = {
        path: files[path] for path in (*NATIVE, "h11/tests/helpers.py", "h11/tests/__init__.py")
    }
    for path in NATIVE:
        src = selected[path]
        if b"from .._util import LocalProtocolError" in src:
            names = b"LocalProtocolError"
            if path.endswith("/test_connection.py"):
                names += b", RemoteProtocolError"
            src = h7_series._edit(
                src, b"from .._util import " + names + b"\n", b"from .._util import *\n"
            )
        if b"Connection, NEED_DATA, PAUSED," in src:
            src = h7_series._edit(
                src,
                b"Connection, NEED_DATA, PAUSED,\n)",
                b"Connection,\n)\nfrom .._connection import *",
            )
        if path.endswith("/test_headers.py"):
            # The historical header module happened to re-export the exceptions.
            src += b"\nfrom .._util import *\n"
        selected[path] = src
    return selected


def _args(stage):
    # Avoid the unbounded native fill loop. Cover both sides of the limit with
    # bounded input. Activate tests of changed APIs only at their settled stage.
    exclude = ["connection.py::test_max_"]
    if stage < 3:
        exclude += [
            "events.py::test_events",
            "connection.py::test_protocol_switch",
            "connection.py::test_pipelining",
        ]
    if stage == 1:
        exclude.append("util.py::test_ProtocolError")
    return [*NATIVE, *(f"--deselect=h11/tests/test_{name}" for name in exclude)]


def prepare(rows, census):
    """Restore all five single-parent edits and expose only three durable API contracts."""
    item = next(r for r in h7_series.queue(rows, census) if r["indices"] == IDS)
    require(
        item["status"] == "unreviewed"
        and item["origin"] == ORIGIN
        and all(
            link["origin"] == ORIGIN and link["available"] and link["basis"]
            for link in item["links"]
        ),
        "unexpected nomination",
    )
    commits = [r["fix"] for r in item["rows"]]
    chain = h7_feature.materialize(ORIGIN, commits, native=NATIVE)
    spec = next(s for s in sources.H_SOURCE_POOL if s["origin"] == ORIGIN)
    base = h7_feature._snapshot(sources.repo(ORIGIN), chain["starter_commit"], spec, NATIVE)
    history = chain["stages"]
    for index, row, actual in zip(IDS, item["rows"], history, strict=True):
        require(
            row["candidate_index"] == index
            and row["source_id"] == chain["source_id"]
            and row["revision"] == chain["revision"]
            and row["origin"] == ORIGIN
            and row["parent"] == actual["parent"]
            and row["production_paths"] == actual["production_paths"]
            and row["test_paths"] == actual["native_changes"]
            and actual["license"] == base["license"],
            "h11 profile and pinned history disagree",
        )
    for path in history[0]["native_changes"]:
        before = base["native_files"][path]
        h7_projection.advance(before, before, history[0]["native_files"][path])
    for index, row in zip(IDS, history, strict=True):
        if index in ENDPOINTS:
            row["native_files"] = _native(row["native_files"])

    # assemble uses the first edit's paths for *all* alternatives. Supply the
    # full editable surface to that factory, then bind the exact Git paths to
    # the manifest before any execution. The public boundary is unchanged.
    first = dict(history[0], production_paths=sorted(chain["starter_files"]))
    plan = h7_series.assemble(
        item,
        dict(chain, stages=[first, *history[1:]]),
        NATIVE,
        {},
        _args,
        ORIGIN,
        "HTTP/1.1 incremental receive, error ownership and protocol handoff",
        ENDPOINTS,
        (REQUESTS, _COMMON, _CHECKS, alternative),
    )
    plan["manifest"]["history"][0]["production_paths"] = history[0]["production_paths"]
    plan["public"]["task_id"] = key("h7-feature", plan["manifest"])
    return plan


def _inventory(stage):
    """Pinned suites use only unparametrized top-level tests. No guest imports."""
    excluded = tuple(
        a.removeprefix("--deselect=") for a in stage["args"] if a.startswith("--deselect=")
    )
    nodes = (
        f"{path}::{fn.name}"
        for path in stage["args"]
        if path.endswith(".py")
        for fn in ast.parse(stage["suite"][path]).body
        if isinstance(fn, ast.FunctionDef) and fn.name.startswith("test_")
    )
    return sorted(node for node in nodes if not node.startswith(excluded))


def verify(plan, proofs):
    report = h7_series.verify(plan, proofs)
    for stage, runs in zip(plan["stages"], proofs[0], strict=True):
        require(runs["reference"]["collected"] == _inventory(stage), "incomplete h11 inventory")
    starts = set()
    for proof in proofs:
        for i, runs in enumerate(proof, 1):
            for run in runs.values():
                h7_extra.check_environment(run)
                require(
                    run["started_ns"] > 0 and run["started_ns"] not in starts,
                    "duplicated execution",
                )
                starts.add(run["started_ns"])
                need(
                    "h11/tests/test_receivebuffer.py::test_receivebuffer" in run["passed"],
                    "lost buffer behavior",
                )
            need(
                runs["shortcut"]["failed"] == [f"test_series_{i}.py::test_edge"],
                "shortcut isolation",
            )
        util = "h11/tests/test_util.py::test_"
        conn = "h11/tests/test_connection.py::test_"
        for stage, role, node in (
            (1, "starter", util + "validate"),
            (2, "previous", util + "ProtocolError"),
            (3, "previous", conn + "idle_receive_nothing"),
            (3, "omit_1", util + "validate"),
            (3, "omit_2", conn + "errors"),
        ):
            need(node in proof[stage - 1][role]["failed"], "missing API regression witness")
    return report
