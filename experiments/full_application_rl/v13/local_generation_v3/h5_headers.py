"""Private H5 controls for header spelling across h11 response framing and writing."""

from . import need
from .source_tasks import _tree_root

_CONNECTION = "h11/_connection.py"
_HEADERS = "h11/_headers.py"
_WRITERS = "h11/_writers.py"
_TASK = "7669ef78b983a2862711ab48b34a87bb044c240b7b76b52e6715af50ef697701"
_ROOTS = {
    "starter": "871336ebf18ac7b0331f46178abe2cc78489f72f748bf75c6d3181c30e495102",
    "reference": "0f46bb36dac7764faac2383f0c997f76a5bdee0032346161ebd1db48b750d553",
}

# Collected as test_h5_stage.py in V12. Only public events and wire bytes are observed.
_CHECKS = r"""import h11
import pytest


def _server(version):
    server = h11.Connection(h11.SERVER)
    server.receive_data(b"GET / HTTP/" + version + b"\r\nHost: local.test\r\n\r\n")
    assert isinstance(server.next_event(), h11.Request)
    assert isinstance(server.next_event(), h11.EndOfMessage)
    return server


def _fields(wire):
    assert wire.endswith(b"\r\n\r\n")
    fields = []
    for line in wire.split(b"\r\n")[1:-2]:
        name, value = line.split(b":", 1)
        fields.append((name, value.strip()))
    return fields


def test_generated_framing():
    for version, name, value in (
        (b"1.1", b"Transfer-Encoding", b"chunked"),
        (b"1.0", b"Connection", b"close"),
    ):
        server = _server(version)
        wire = server.send(h11.Response(status_code=200, headers=[]))
        assert _fields(wire) == [(name, value)]
        assert server.send(h11.EndOfMessage()) == (b"0\r\n\r\n" if version == b"1.1" else b"")


def test_forwarded_request_and_trailers():
    source = h11.Connection(h11.SERVER)
    source.receive_data(
        b"POST /save HTTP/1.1\r\nX-Tag: red\r\nhOsT: local.test\r\nx-tag: blue\r\n"
        b"TrAnSfEr-EnCoDiNg: chunked\r\nTrailer: X-Check\r\n\r\n"
        b"0\r\nx-CHECK: A\r\nX-Check: B\r\n\r\n"
    )
    request = source.next_event()
    assert dict(request.headers)[b"host"] == b"local.test"
    assert [v for k, v in request.headers if k == b"x-tag"] == [b"red", b"blue"]
    client = h11.Connection(h11.CLIENT)
    fields = _fields(client.send(request))
    assert fields[0] == (b"hOsT", b"local.test")
    assert [(k, v) for k, v in fields if k.lower() == b"x-tag"] == [
        (b"X-Tag", b"red"), (b"x-tag", b"blue")
    ]
    assert (b"TrAnSfEr-EnCoDiNg", b"chunked") in fields
    assert _fields(client.send(source.next_event())) == [(b"x-CHECK", b"A"), (b"X-Check", b"B")]
    with pytest.raises(h11.LocalProtocolError):
        h11.Request(method="GET", target="/", headers=[("Host", "one"), ("HOST", "two")])


def _client():
    client = h11.Connection(h11.CLIENT)
    client.send(h11.Request(method="GET", target="/", headers=[("Host", "local.test")]))
    client.send(h11.EndOfMessage())
    return client


def test_both():
    # A proxy forwards a close-delimited response over a persistent HTTP/1.1 hop.
    upstream = _client()
    upstream.receive_data(
        b"HTTP/1.1 200 OK\r\nSet-Cookie: id=A\r\nsET-cOOKIE: zone=B\r\n\r\nbody"
    )
    upstream.receive_data(b"")
    downstream = _server(b"1.1")
    head = downstream.send(upstream.next_event())
    # Allow framing anywhere while preserving order within each folded name.
    fields = sorted(_fields(head), key=lambda pair: pair[0].lower())
    assert fields == [
        (b"Set-Cookie", b"id=A"),
        (b"sET-cOOKIE", b"zone=B"),
        (b"Transfer-Encoding", b"chunked"),
    ], f"forwarded {fields!r}"

    # The peer must be able to finish the body without a connection close.
    peer = _client()
    peer.receive_data(head)
    peer.receive_data(downstream.send(upstream.next_event()))
    peer.receive_data(downstream.send(upstream.next_event()))
    assert dict(peer.next_event().headers)[b"transfer-encoding"] == b"chunked"
    assert peer.next_event().data == b"body"
    assert isinstance(peer.next_event(), h11.EndOfMessage)
"""


def design(task) -> dict:
    """Build two overlapping repair units for the exact historical h11 task."""
    source = task["source"]
    paths = [_CONNECTION, _HEADERS, _WRITERS]
    need(
        task["task_id"] == _TASK
        and source["origin"] == "python-hyper/h11"
        and source["production_paths"] == paths,
        "unsupported h11 history",
    )
    for tree, root in _ROOTS.items():
        files, modes = task[tree + "_files"], task[tree + "_modes"]
        need(
            files.keys() == modes.keys()
            and _tree_root(files, modes) == source[tree + "_root"] == root,
            f"unverified h11 {tree} tree",
        )

    fixed = {p: task["reference_files"][p] for p in paths}
    # The starter writer lowercases even correctly generated framing names.
    # Expose only those two names in the framing-only repair. The writer-only
    # repair emits every original name but still receives lowercase framing.
    writer = task["starter_files"][_WRITERS]
    framing_writer = writer.replace(
        b'        if name != b"host":\n',
        b'        if name != b"host":\n'
        b'            if name in (b"transfer-encoding", b"connection"):\n'
        b"                name = raw_name\n",
    )

    # A normalized rebuild preserves lookup but discards the original spelling
    # of unrelated fields whenever framing is changed.
    shortcut = fixed[_HEADERS].replace(
        b"new_headers.append((found_raw_name, found_raw_value))",
        b"new_headers.append((found_name, found_raw_value))",
    )
    return {
        "units": [paths, [_WRITERS]],
        "stages": [
            {
                "function": "h11._connection.Connection._clean_up_response_headers_for_sending",
                "path": _CONNECTION,
                "effect": "conventionally named framing fields for the peer HTTP version",
                "test": "test_generated_framing",
            },
            {
                "function": "h11._writers.write_headers",
                "path": _WRITERS,
                "effect": "wire spelling and order of the framed header list",
                "test": "test_forwarded_request_and_trailers",
            },
        ],
        "checks": _CHECKS,
        "partials": [{**fixed, _WRITERS: framing_writer}, {_WRITERS: fixed[_WRITERS]}],
        "shortcut": {**fixed, _HEADERS: shortcut},
        "effect_witness": "test_both",
    }
