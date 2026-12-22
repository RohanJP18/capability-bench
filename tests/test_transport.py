import asyncio
import json
import ssl

import pytest

from capability_bench.evaluation import transport
from capability_bench.evaluation.adapters import Failure, Model, Responses

model = Model(name="gpt-6.1-sol", input_price=2, output_price=3)


class Wire:
    def __init__(self, status, body):
        self.status = status
        self.buf = body
        self.calls = 0
        self.length = None
        self.sock = self

    def __call__(self, host, timeout, context):
        assert host == "api.openai.com" and timeout == 10
        assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
        return self

    def connect(self):
        pass

    def settimeout(self, n):
        assert 0 < n <= 115

    def request(self, method, path, body, headers):
        assert path == "/v1/responses" and method == "POST"
        assert headers["Authorization"].startswith("Bearer ")
        self.calls += 1

    def getresponse(self):
        return self

    def read1(self, n):
        part = self.buf[:n]
        self.buf = self.buf[n:]
        return part

    def close(self):
        pass


@pytest.mark.parametrize(
    "status,body",
    [
        (302, b""),
        (307, b""),
        (200, b"[1]"),
        (200, b'{"x":1,"x":2}'),
        (200, b'{"x":"synthetic-no-network"}'),
        pytest.param(200, b"x" * (transport.MAX_BODY + 1), id="oversize"),
    ],
)
def test_wire(monkeypatch, status, body):
    wire = Wire(status, body)
    monkeypatch.setattr(transport.http.client, "HTTPSConnection", wire)
    monkeypatch.setenv("CAPABILITY_BENCH_OPENAI_API_KEY", "synthetic-no-network")
    with pytest.raises(Failure):
        transport.exchange("POST", "https://other.invalid")
    assert not wire.calls
    if status == 200:
        with pytest.raises(Failure):
            transport.exchange("POST", "/v1/responses", b"{}")
    else:
        assert transport.exchange("POST", "/v1/responses", b"{}") == (status, {})
    assert wire.calls == 1


def test_timeout(monkeypatch):
    wire = Wire(200, b"{}")

    def fail():
        raise TimeoutError("untrusted-details")

    monkeypatch.setattr(transport.http.client, "HTTPSConnection", wire)
    monkeypatch.setenv("CAPABILITY_BENCH_OPENAI_API_KEY", "synthetic-no-network")
    monkeypatch.setattr(wire, "getresponse", fail)
    with pytest.raises(Failure, match="uncertain"):
        transport.exchange("POST", "/v1/responses", b"{}")
    assert wire.calls == 1


def test_refusal():
    async def post(url, body):
        assert json.loads(body)["store"] is False
        return 200, {
            "id": "one",
            "status": "completed",
            "model": model.name,
            "usage": {"input_tokens": 3, "output_tokens": 5},
            "output": [
                {"type": "reasoning", "summary": "ignore"},
                {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "refusal", "refusal": "declined"}],
                },
            ],
        }

    result = asyncio.run(Responses(post).generate("prompt", model))
    assert result.finish == "refusal" and result.text == "declined"
    assert "ignore" not in result.model_dump_json()


@pytest.mark.parametrize(
    "change",
    [
        "input",
        "model",
        "effort",
        "cap",
        "tier",
        "store",
        "whitespace",
        "identity",
        "stage",
        "context_model",
        "unbound",
        "race",
        "valid",
    ],
)
def test_permit_binding(tmp_path, monkeypatch, change):
    import hashlib
    from contextlib import closing

    from capability_bench.design import IDS
    from capability_bench.evaluation.adapters import request_body
    from capability_bench.evaluation.campaign import Campaign, Pricing, authorization

    prices = Pricing(
        models=tuple(Model(name=m, input_price=2, output_price=3) for m in IDS),
        source="synthetic",
        verified=True,
        rpm=10,
        tpm=10000,
    )
    for k, v in dict(
        LIVE="1", BUDGET_USD="8", MAX_REQUESTS="162", OPENAI_API_KEY="synthetic-no-network"
    ).items():
        monkeypatch.setenv("CAPABILITY_BENCH_" + k, v)
    sent = []

    def fake(method, path, body):
        sent.append(body)
        return 200, {}

    monkeypatch.setattr(transport, "exchange", fake)
    expected = request_body("abc", model)
    assert b"Authorization" not in expected and b"synthetic-no-network" not in expected
    identity = ("job", 0, 0)
    with closing(Campaign(tmp_path / "db", authorization(prices), create=True)) as c:
        c.start("smoke", "s")
        binding = (model.name, hashlib.sha256(expected).digest())
        assert c.reserve(
            identity, 1027 + 4096, model.reserve(1027), None if change == "unbound" else binding
        )
        post = transport.AuthorizedPost(c, prices)
        if change == "race":
            from concurrent.futures import ThreadPoolExecutor

            def compete(_):
                with c.dispatch(identity, model.name):
                    try:
                        asyncio.run(post(Responses.endpoint, expected))
                    except Failure:
                        return False
                    return True

            with ThreadPoolExecutor(8) as pool:
                assert sum(pool.map(compete, range(20))) == 1
            assert sent == [expected]
            return
        data = json.loads(expected)
        if change == "input":
            data["input"] = "abd"
        elif change == "model":
            data["model"] = IDS[1]
        elif change == "effort":
            data["reasoning"]["effort"] = "high"
        elif change == "cap":
            data["max_output_tokens"] = 4095
        elif change == "tier":
            data["service_tier"] = "priority"
        elif change == "store":
            data["store"] = True
        elif change == "stage":
            c.stage = "screening"
        body = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
        if change == "whitespace":
            body += b" "
        with pytest.raises(Failure):
            asyncio.run(post(Responses.endpoint, expected))
        attempt = ("job", 0, 1) if change == "identity" else identity
        name = IDS[1] if change == "context_model" else model.name
        with c.dispatch(attempt, name):
            if change == "valid":
                assert asyncio.run(post(Responses.endpoint, body)) == (200, {})
            else:
                with pytest.raises(Failure):
                    asyncio.run(post(Responses.endpoint, body))
            with pytest.raises(Failure):
                asyncio.run(post(Responses.endpoint, expected))
        assert sent == ([expected] if change == "valid" else [])


@pytest.mark.parametrize(
    "phase,error,code",
    [
        ("connect", TimeoutError, "connection_timeout"),
        ("getresponse", TimeoutError, "request_timeout"),
        ("connect", ssl.SSLError, "tls_failure"),
        ("getresponse", ConnectionError, "connection_lost"),
    ],
)
def test_sanitized_failure(monkeypatch, phase, error, code):
    wire = Wire(200, b"{}")

    def fail():
        raise error("untrusted-details")

    monkeypatch.setattr(transport.http.client, "HTTPSConnection", wire)
    monkeypatch.setenv("CAPABILITY_BENCH_OPENAI_API_KEY", "synthetic-no-network")
    monkeypatch.setattr(wire, phase, fail)
    with pytest.raises(Failure) as exc:
        transport.exchange("POST", "/v1/responses", b"{}")
    assert exc.value.kind == "uncertain" and exc.value.diagnostic == code
    assert "untrusted" not in str(exc.value)
    assert wire.calls == int(phase == "getresponse")


@pytest.mark.parametrize(
    "phase,expected",
    [
        ("connect", "connection_timeout"),
        ("request", "send"),
        ("getresponse", "headers"),
        ("read1", "body"),
        ("ok", "ok"),
        ("redirect", "redirect"),
        ("size", "size"),
    ],
)
def test_adr026_deadline(monkeypatch, phase, expected):
    from discovery_d5 import continuation as ct

    wire = Wire(307 if phase == "redirect" else 200, b"{}")
    closed = []
    values = []
    wire.fileno = lambda: 5
    wire.settimeout = values.append
    wire.close = lambda: closed.append(True)
    if phase == "size":
        wire.length = ct.MAX_BODY + 1

    def fail(*args, **kwargs):
        raise TimeoutError

    if hasattr(wire, phase):
        monkeypatch.setattr(wire, phase, fail)
    monkeypatch.setenv("CAPABILITY_BENCH_OPENAI_API_KEY", "synthetic-no-network")
    monkeypatch.setattr(transport.http.client, "HTTPSConnection", wire)
    if expected in ("ok", "redirect"):
        assert ct.post_bytes(b"{}") == (wire.status, {})
        assert wire.calls == 1
    elif phase in ("connect", "size"):
        with pytest.raises(Failure) as exc:
            ct.post_bytes(b"{}")
        assert exc.value.diagnostic == (
            "connection_timeout" if phase == "connect" else "response_too_large"
        )
    else:
        with pytest.raises(ct.WorkerDeadline) as exc:
            ct.post_bytes(b"{}")
        assert exc.value.phase == expected
    assert closed == [True]
    if phase != "connect":
        assert all(290 < v <= 300 for v in values) and values == sorted(values, reverse=True)
