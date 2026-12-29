"""Offline H11 Responses diagnostic. All provider interactions are synthetic."""

import json

import pytest

from tools import lg3_h11_agent as agent

KEY = "dummy-credential-never-log"
PATH = "pkg/widget.py"
CODE = {PATH: b"def widget():\n    return 1\n", "pkg/other.py": b"# unrelated source\n"}
PROMPT = "Make widget return 2."
EDIT = dict(op="replace", path=PATH, old="return 1", new="return 2")
READ = dict(op="read", path=PATH, start=1, end=2)
SEARCH = dict(op="search", query="return 1")


def reply(*actions, submit=False, model=agent.ASTRA, number=1):
    return dict(
        model=model,
        id=f"resp_{number}",
        status="completed",
        service_tier="default",
        usage=dict(input_tokens=101, output_tokens=15, total_tokens=116),
        output=[
            dict(type="reasoning", summary=["unobserved reasoning"]),
            dict(
                type="message",
                status="completed",
                role="assistant",
                content=[
                    dict(type="output_text", text=json.dumps(dict(actions=actions, submit=submit)))
                ],
            ),
        ],
    )


def run(*responses, **options):
    sent = []

    def transport(payload, *, api_key, timeout):
        sent.append((payload, api_key, timeout))
        value = responses[len(sent) - 1]
        if isinstance(value, Exception):
            raise value
        return value

    params = dict(
        code=CODE.copy(),
        prompt=PROMPT,
        model=agent.ASTRA,
        seconds=30,
        budget_micros=4_000_000,
        api_key=KEY,
        transport=transport,
    )
    result = agent.solve(**(params | options))
    trace = json.dumps({k: v for k, v in result.items() if k != "code"})
    assert KEY not in trace and "unobserved reasoning" not in trace
    if "transport" not in options:
        assert len(sent) == len(result["calls"])
    return result, sent


def test_public_agent_round_trip():
    result, sent = run(
        reply(SEARCH),
        reply(READ, number=2),
        reply(EDIT, submit=True, number=3),
    )
    assert result["terminal"] == "submitted" and len(sent) == 3
    assert result["code"] == CODE | {PATH: b"def widget():\n    return 2\n"}
    assert CODE[PATH].endswith(b"return 1\n")
    assert result["tokens"] == 3 * 116
    assert result["cost_micros"] == 3 * (101 * 8 + 15 * 40)
    assert result["cost_uncertain"] is False and result["elapsed_ns"] > 0
    assert agent.MODELS == ("gpt-6.3-astra", "gpt-5.4-mini-2026-03-17")
    for payload, key, timeout in sent:
        assert key == KEY and 0 < timeout <= 30
        assert payload["model"] == agent.ASTRA and payload["store"] is False
        assert payload["service_tier"] == "default" and payload["reasoning"] == {"effort": "medium"}
        assert payload["max_output_tokens"] == 4096
        assert payload["text"]["format"]["type"] == "json_schema"
        assert payload["text"]["format"]["strict"] is True
        assert "tools" not in payload and "previous_response_id" not in payload
        assert KEY not in json.dumps(payload)
        assert PROMPT in payload["input"] and "pkg/other.py" in payload["input"]
        assert len(json.dumps(payload).encode()) < 64_000
    assert "def widget" in sent[0][0]["input"]
    assert "# unrelated source" not in sent[0][0]["input"]
    assert "return 1" in sent[1][0]["input"]
    assert "def widget" in sent[2][0]["input"]
    assert EDIT in result["calls"][-1]["actions"]


@pytest.mark.parametrize(
    ("model", "bound", "cost"),
    [
        (agent.ASTRA, 63_999 * 20 + 4096 * 60, 1408),
        (agent.MODEL, 48_000 + 18_432, 144),
    ],
)
def test_preflight_and_settle_per_call(model, bound, cost):
    assert agent.reserve_max(model) == bound
    first = reply(READ, model=model)
    second = reply(EDIT, model=model, submit=True, number=2)
    result, sent = run(first, model=model, budget_micros=bound - 1)
    assert result["terminal"] == "budget" and not sent and result["cost_micros"] == 0
    result, sent = run(first, model=model, budget_micros=bound + cost - 1)
    assert result["terminal"] == "budget" and len(sent) == 1
    assert result["cost_micros"] == cost
    result, sent = run(first, second, model=model, budget_micros=bound + cost)
    assert result["terminal"] == "submitted" and len(sent) == 2
    assert result["cost_micros"] == cost * 2
    assert all(row[0]["model"] == model for row in sent)


@pytest.mark.parametrize(
    "options",
    [
        dict(code={}),
        dict(code={"../bad.py": b""}),
        dict(code={"x//bad.py": b""}),
        dict(code={"x\\bad.py": b""}),
        dict(code={"/etc/config.py": b""}),
        dict(code={"x.txt": b""}),
        dict(code={"x.py": b"\xff"}),
        dict(code={"x.py": "text"}),
        dict(model="gpt-5.4-mini"),
        dict(prompt=" "),
        dict(prompt="z" * 64_000),
        dict(seconds=float("nan")),
        dict(budget_micros=True),
        dict(api_key="bad\r\nHeader"),
        dict(api_key=""),
    ],
)
def test_bad_inputs_never_launch(options):
    result, sent = run(**options)
    assert result["terminal"] == "invalid" and not sent
    assert result["cost_micros"] == result["tokens"] == 0


@pytest.mark.parametrize(
    "response",
    [
        TimeoutError(KEY),
        RuntimeError(KEY),
        None,
        {},
        reply(submit=True) | dict(status="incomplete"),
        reply(submit=True) | dict(status="queued"),
        reply(submit=True) | dict(error=dict(message=KEY)),
        reply(submit=True) | dict(model=agent.MODEL),
        reply(submit=True) | dict(service_tier="priority"),
        reply(submit=True) | dict(usage={}),
        reply(submit=True) | dict(usage=dict(input_tokens=64_000, output_tokens=1)),
        reply(submit=True) | dict(usage=dict(input_tokens=True, output_tokens=1)),
        reply(submit=True) | dict(usage=dict(input_tokens=1, output_tokens=4097)),
        reply(submit=True) | dict(usage=dict(input_tokens=1, output_tokens=5, total_tokens=4)),
        reply(submit=True) | dict(output=[]),
        reply(submit=True) | dict(output=[reply()["output"][1] | dict(status="incomplete")]),
    ],
)
def test_ambiguous_or_untrusted_receipt_never_retries(response, capsys):
    result, sent = run(reply(READ), response)
    assert result["terminal"] == "transport" and len(sent) == 2
    assert result["cost_uncertain"] is True
    assert result["cost_micros"] == 1408 + agent.reserve_max(agent.ASTRA)
    assert result["code"] == CODE
    assert capsys.readouterr() == ("", "")


def test_cache_write_is_never_reported_as_confirmed_price():
    response = reply(EDIT, submit=True)
    response["usage"]["input_tokens_details"] = dict(cache_write_tokens=10)
    result, sent = run(response)
    assert result["cost_uncertain"] is True
    assert result["cost_micros"] == agent.reserve_max(agent.ASTRA)
    assert len(sent) == 1


def test_late_reply_cannot_submit(monkeypatch):
    now = 10
    monkeypatch.setattr(agent, "monotonic_ns", lambda: now)

    def late(*args, **kwargs):
        nonlocal now
        now += 30_000_000_000
        return reply(EDIT, submit=True)

    result, _ = run(transport=late)
    assert result["terminal"] == "deadline"
    assert result["cost_micros"] == 1408 and result["elapsed_ns"] == 30_000_000_000
    assert result["code"] == CODE


def test_failed_batch_is_atomic_and_recoverable():
    code = {PATH: b"aaax"}
    fix = dict(EDIT, old="x", new="y")
    overlap = dict(EDIT, old="aa", new="z")
    result, sent = run(
        reply(fix, overlap, submit=True), reply(fix, submit=True, number=2), code=code
    )
    assert len(sent) == 2 and result["terminal"] == "submitted"
    assert "unique" in sent[1][0]["input"]
    assert result["code"] == {PATH: b"aaay"} and code == {PATH: b"aaax"}


@pytest.mark.parametrize(
    "action",
    [
        dict(op="exec", command="invalid"),
        dict(EDIT, path="../other.py"),
        dict(EDIT, old=""),
        dict(EDIT, new=KEY),
        dict(EDIT, new="\x00"),
        dict(EDIT, arbitrary=True),
        dict(READ, start=False),
        dict(READ, start=-1),
        dict(SEARCH, query=""),
    ],
)
def test_invalid_actions_never_apply_or_submit(action):
    result, sent = run(reply(action, submit=True))
    assert result["terminal"] == "invalid" and len(sent) == 1
    assert result["code"] == CODE


def test_no_generated_code_execution_and_explicit_submit_required():
    payload = b"raise AssertionError('must never run')"
    action = dict(EDIT, new=payload.decode())
    result, sent = run(reply(action), reply(submit=True, number=2))
    assert result["terminal"] == "submitted" and len(sent) == 2
    assert payload in result["code"][PATH]


def test_loop_and_request_size_bounded():
    steps = [reply(READ, number=n + 1) for n in range(agent.MAX_CALLS)]
    result, sent = run(*steps, code={PATH: b"x" * 120_000})
    assert result["terminal"] == "invalid" and len(sent) == agent.MAX_CALLS
    assert all(len(json.dumps(body).encode()) < 64_000 for body, _, _ in sent)


@pytest.mark.parametrize("status", [307, 400, 401, 429, 503])
def test_https_fixed_endpoint_refuses_redirects(monkeypatch, status):
    calls = []

    class Redirect:
        def __init__(self, host, *, timeout):
            calls.append((host, timeout))
            self.status = status

        def request(self, method, path, body, headers):
            calls.append((method, path, body, headers))

        def getresponse(self):
            return self

        def close(self):
            calls.append("closed")

    monkeypatch.setattr(agent.http.client, "HTTPSConnection", Redirect)
    result, _ = run(transport=None)
    assert result["terminal"] == "transport" and result["cost_uncertain"]
    assert result["http_status"] == result["calls"][0]["http_status"] == status
    assert len(calls) == 3 and calls[0][0] == "api.openai.com" and calls[2] == "closed"
    method, path, body, headers = calls[1]
    assert (method, path) == ("POST", "/v1/responses")
    assert headers["Authorization"] == f"Bearer {KEY}" and KEY.encode() not in body


@pytest.mark.parametrize(("model", "price"), [(agent.ASTRA, 1034), (agent.MODEL, 147)])
def test_cache_hits_settle_once_at_verified_short_rates(model, price):
    response = reply(EDIT, submit=True, model=model)
    response["usage"]["input_tokens_details"] = dict(cached_tokens=1024, cache_write_tokens=0)
    response["usage"].update(input_tokens=1027, total_tokens=1042)
    # 3 standard, 1024 cached and 15 output tokens.
    result, _ = run(response, model=model)
    assert result["cost_micros"] == price
    assert not result["cost_uncertain"] and result["calls"][0]["cached_tokens"] == 1024


@pytest.mark.parametrize(
    "details",
    [
        dict(cached_tokens=102),
        dict(cached_tokens=-1),
        dict(cached_tokens=True),
        dict(cache_write_tokens_details={"ttl_12h_tokens": 1}),
    ],
)
def test_unverified_cache_billing_reserves_full_amount(details):
    response = reply(EDIT, submit=True)
    response["usage"]["input_tokens_details"] = details
    result, sent = run(response)
    assert len(sent) == 1 and result["cost_uncertain"]
    assert result["cost_micros"] == agent.reserve_max(agent.ASTRA)


def test_large_batched_read_is_clipped_and_can_continue():
    line = "x = '" + "あ" * 190 + "'\n"
    read = dict(READ, end=30)
    result, sent = run(
        reply(*[read] * 8),
        reply(submit=True, number=2),
        code={PATH: line.encode() * 50},
    )
    assert result["terminal"] == "submitted" and len(sent) == 2
    assert len(json.dumps(sent[1][0]).encode()) < 64_000
    assert "clipped" in sent[1][0]["input"]


def test_replayed_receipt_is_not_a_second_attempt():
    result, sent = run(reply(READ), reply(EDIT, submit=True))
    assert len(sent) == 2 and result["terminal"] == "transport"
    assert result["cost_uncertain"] and result["code"] == CODE


def test_ambiguous_command_is_never_executed():
    response = reply(EDIT, submit=True)
    response["output"][1]["content"][0]["text"] = '{"submit":false,"actions":[],"submit":true}'
    result, sent = run(response)
    assert result["terminal"] == "invalid" and result["code"] == CODE
    assert result["cost_micros"] == 1408 and not result["cost_uncertain"]
    assert len(sent) == 1


def test_reads_use_current_tree_with_exact_line_endings():
    result, _ = run(
        reply(EDIT, dict(READ, start=2), SEARCH),
        reply(submit=True, number=2),
        code={PATH: b"def widget():\r\n    return 1\r\n"},
    )
    assert result["code"][PATH] == b"def widget():\r\n    return 2\r\n"
    _, read, hits = result["calls"][0]["results"]
    assert read["text"] == "    return 2\r\n" and hits == []


def test_deadline_before_first_call():
    result, sent = run(seconds=0)
    assert not sent and result["terminal"] == "deadline" and result["cost_micros"] == 0


@pytest.mark.parametrize("options", [dict(api_key=""), dict(prompt=""), dict(seconds=1801)])
def test_preflight_failure_preserves_valid_tree(options):
    result, sent = run(**options)
    assert not sent and result["terminal"] == "invalid"
    assert result["code"] == CODE


def test_search_is_bounded_even_when_files_are_empty():
    code = {f"pkg/empty{n}.py": b"" for n in range(200)}
    result, _ = run(reply(dict(SEARCH, query="empty"), submit=True), code=code)
    assert len(result["calls"][0]["results"][0]) == 25


def test_credentials_cannot_be_assembled_across_edit_boundaries():
    code = {PATH: b"dummy-credential-REPLACE"}
    edit = dict(EDIT, old="REPLACE", new="never-log")
    result, sent = run(reply(edit, READ, submit=True), code=code)
    assert len(sent) == 1 and result["terminal"] == "invalid" and result["code"] == code


@pytest.mark.parametrize("body", [b"{}", b"x" * 1_048_577, None])
def test_bounded_https_response_parsing(monkeypatch, body):
    from unittest.mock import Mock

    connection = Mock()
    response = connection.getresponse.return_value
    response.status = 200
    response.read.return_value = body or json.dumps(reply(EDIT, submit=True)).encode()
    monkeypatch.setattr(agent.http.client, "HTTPSConnection", lambda *a, **k: connection)
    result, _ = run(transport=None)
    response.read.assert_called_once_with(1_048_577)
    connection.close.assert_called_once()
    if body:
        assert result["terminal"] == "transport" and result["cost_uncertain"]
    else:
        assert result["terminal"] == "submitted" and result["cost_micros"] == 1408


def test_cache_ttls_match_standard_rates_without_double_billing():
    response = reply(EDIT, submit=True)
    response["usage"].update(
        input_tokens=110,
        total_tokens=125,
        input_tokens_details=dict(
            cached_tokens=50,
            cache_write_tokens=50,
            cache_write_tokens_details=dict(ttl_30m_tokens=40, ttl_12h_tokens=10),
        ),
    )
    result, _ = run(response)
    assert not result["cost_uncertain"]
    assert result["cost_micros"] == 10 * 8 + 20 + 40 * 10 + 10 * 20 + 15 * 40


def test_no_sensitive_error_content_or_unspecified_transport():
    for response, problem in [
        (TimeoutError("private"), "timeout"),
        (reply(READ) | {"status": "incomplete"}, "incomplete"),
        ({"error": "private"}, "invalid_receipt"),
    ]:
        result, _ = run(response)
        assert result["calls"][-1]["problem"] == problem
        assert "private" not in str(result["calls"])
        assert result["terminal"] == "transport" and result["cost_uncertain"]


def test_explicit_interim_text_is_never_an_action():
    response = reply(EDIT, submit=True)
    final = response["output"][1] | dict(phase="final_answer")
    interim = final | dict(phase="commentary", content=[dict(type="output_text", text=KEY)])
    response["output"] = [interim, *response["output"][:1], final]
    result, sent = run(response)
    assert result["terminal"] == "submitted" and len(sent) == 1
    assert KEY not in str(result)
    for malformed in [[final, final], [interim], [final, interim], [final | dict(phase="other")]]:
        r, _ = run(response | dict(output=malformed))
        assert r["terminal"] == "transport" and r["cost_uncertain"]
        assert r["calls"][-1]["receipt_stage"] == "messages"


@pytest.mark.parametrize("section", ["model", "usage", "cache", "messages"])
def test_invalid_receipt_diagnostic_is_only_a_stage(section):
    response = reply(EDIT, submit=True)
    if section == "model":
        response["model"] = KEY
    elif section == "usage":
        response["usage"]["total_tokens"] = KEY
    elif section == "cache":
        response["usage"]["input_tokens_details"] = dict(cached_tokens=KEY)
    else:
        response["output"] = []
    r, _ = run(response)
    assert r["terminal"] == "transport" and KEY not in str(r)
    assert r["calls"][0]["receipt_stage"] == section


def test_matched_call_budget_is_enforced():
    result, sent = run(reply(READ), reply(EDIT, submit=True, number=2), max_calls=1)
    assert result["terminal"] == "invalid" and len(sent) == 1
    assert json.loads(sent[0][0]["input"])["turns_left"] == 1
    result, sent = run(reply(EDIT, submit=True), max_calls=agent.MAX_MATCHED_CALLS)
    assert result["terminal"] == "submitted"
    assert json.loads(sent[0][0]["input"])["turns_left"] == agent.MAX_MATCHED_CALLS


def test_matched_output_limit_bounds_actual_reservation():
    limit = 8192
    ceiling = agent.reserve_max(agent.MODEL, limit)
    assert ceiling > agent.reserve_max(agent.MODEL)
    result, sent = run(
        reply(EDIT, submit=True, model=agent.MODEL),
        model=agent.MODEL,
        output_limit=limit,
        budget_micros=ceiling,
    )
    assert result["terminal"] == "submitted" and sent[0][0]["max_output_tokens"] == limit
    assert result["calls"][0]["reserved_micros"] == ceiling


def test_incomplete_response_publishes_only_known_reason():
    result, _ = run(dict(status="incomplete", incomplete_details={"reason": "max_output_tokens"}))
    assert result["terminal"] == "transport"
    assert result["calls"][0]["incomplete_reason"] == "max_output_tokens"
    result, _ = run(dict(status="incomplete", incomplete_details={"reason": "private snippet"}))
    assert "incomplete_reason" not in result["calls"][0]
