"""Injected Responses adapter. Exact provider settings require preflight verification."""

import asyncio
from typing import Literal, Protocol

from pydantic import Field

from ..randomness import canonical_json
from ..schemas import Record


class Model(Record):
    name: Literal["mock-empty", "mock-malformed", "gpt-6.1-sol", "gpt-6.2-sol"]
    effort: Literal["medium"] = "medium"
    output: Literal[4096] = 4096
    # Integer nanodollars per token. Nonzero prices in tests are synthetic.
    input_price: int = Field(default=0, ge=0, le=1000000)
    output_price: int = Field(default=0, ge=0, le=1000000)

    def reserve(self, tokens):
        return tokens * self.input_price + self.output * self.output_price


class Reply(Record):
    text: str = Field(max_length=200000)
    model: str
    inputs: int = Field(ge=0)
    outputs: int = Field(ge=0)
    finish: Literal["stop", "length", "refusal"] = "stop"
    request_id: str | None = None


class Client(Protocol):
    async def generate(self, prompt: str, model: Model) -> Reply: ...


DIAGNOSTICS = frozenset(
    {
        "connection_timeout",
        "request_timeout",
        "tls_failure",
        "connection_lost",
        "response_too_large",
        "malformed_provider_response",
        "provider_auth",
        "provider_rate_limit",
        "provider_server_error",
        "model_identity_mismatch",
        "usage_overrun",
        "unknown_transport_failure",
        "unsupported_request",
    }
)


class Failure(Exception):
    def __init__(self, kind="uncertain", delay=0.0, *, diagnostic=None):
        self.diagnostic = (
            diagnostic
            if diagnostic in DIAGNOSTICS
            else {
                "identity": "model_identity_mismatch",
                "auth": "provider_auth",
                "overrun": "usage_overrun",
                "unsupported": "unsupported_request",
            }.get(kind, "unknown_transport_failure")
        )
        self.kind = kind
        self.delay = delay
        super().__init__(kind)


class Mock:
    async def generate(self, prompt, model):
        if not model.name.startswith("mock-"):
            raise Failure("unsupported")
        await asyncio.sleep(0)
        return Reply(
            text="" if model.name == "mock-empty" else "{", model=model.name, inputs=0, outputs=0
        )


def request_body(prompt: str, model: Model) -> bytes:
    """Canonical Responses payload. Authentication belongs only to the HTTP layer."""
    return canonical_json(
        {
            "model": model.name,
            "input": prompt,
            "store": False,
            "reasoning": {"effort": model.effort},
            "max_output_tokens": model.output,
            "service_tier": "default",
        }
    )


class Responses:
    endpoint = "https://api.openai.com/v1/responses"

    def __init__(self, post):
        self.post = post

    async def generate(self, prompt, model):
        if model.name.startswith("mock-") or min(model.input_price, model.output_price) <= 0:
            raise Failure("unsupported")
        status, data = await self.post(self.endpoint, request_body(prompt, model))
        if status in (401, 403):
            raise Failure("auth")
        if status in (400, 404, 422):
            raise Failure("unsupported")
        if status != 200:
            # Even 429 isn't replayable without an explicit non-execution guarantee.
            detail = (
                "provider_rate_limit"
                if status == 429
                else "provider_server_error"
                if 500 <= status < 600
                else None
            )
            raise Failure(diagnostic=detail)
        try:
            if data["model"] != model.name:
                raise Failure("identity")
            finish = data["status"]
            truncated = finish == "incomplete" and data["incomplete_details"]["reason"] == (
                "max_output_tokens"
            )
            if finish != "completed" and not truncated:
                raise Failure(diagnostic="malformed_provider_response")
            if (
                not isinstance(data["output"], list)
                or not isinstance(data["id"], str)
                or not data["id"]
                or data.get("error") is not None
            ):
                raise Failure(diagnostic="malformed_provider_response")
            usage = data["usage"]
            if (
                not isinstance(usage, dict)
                or type(usage.get("input_tokens")) is not int
                or type(usage.get("output_tokens")) is not int
                or not 0 < usage["input_tokens"] <= 10**9
                or not 0 <= usage["output_tokens"] <= 10**9
                or usage.get("total_tokens", usage["input_tokens"] + usage["output_tokens"])
                != usage["input_tokens"] + usage["output_tokens"]
                or data.get("service_tier", "default") != "default"
            ):
                raise Failure(diagnostic="malformed_provider_response")
            refused = False
            messages = 0
            parts = []
            for item in data["output"]:
                if item["type"] == "reasoning":
                    continue
                if item["type"] != "message" or item["role"] != "assistant":
                    raise Failure(diagnostic="malformed_provider_response")
                messages += 1
                if messages > 1 or not isinstance(item["content"], list):
                    raise Failure(diagnostic="malformed_provider_response")
                for part in item["content"]:
                    if part["type"] == "refusal":
                        refused = True
                        parts.append(part["refusal"])
                    elif part["type"] == "output_text":
                        parts.append(part["text"])
                    else:
                        raise Failure(diagnostic="malformed_provider_response")
            if not parts and not truncated:
                raise Failure(diagnostic="malformed_provider_response")
            return Reply(
                text="".join(parts),
                model=model.name,
                inputs=data["usage"]["input_tokens"],
                outputs=data["usage"]["output_tokens"],
                finish="length" if truncated else "refusal" if refused else "stop",
                request_id=data["id"],
            )
        except (ValueError, KeyError, TypeError):
            raise Failure(diagnostic="malformed_provider_response") from None
