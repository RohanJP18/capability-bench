"""Offline transports only. The Responses contract is a mock-tested assumption."""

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
    finish: Literal["stop", "length"] = "stop"
    request_id: str | None = None


class Client(Protocol):
    async def generate(self, prompt: str, model: Model) -> Reply: ...


class Failure(Exception):
    def __init__(self, kind="uncertain", delay=0.0):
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


class Responses:
    endpoint = "https://api.openai.com/v1/responses"

    def __init__(self, post):
        self.post = post

    async def generate(self, prompt, model):
        if model.name.startswith("mock-") or min(model.input_price, model.output_price) <= 0:
            raise Failure("unsupported")
        body = {
            "model": model.name,
            "input": prompt,
            "store": False,
            "reasoning": {"effort": model.effort},
            "max_output_tokens": model.output,
            "service_tier": "default",
        }
        status, data = await self.post(self.endpoint, canonical_json(body))
        if status in (401, 403):
            raise Failure("auth")
        if status in (400, 404, 422):
            raise Failure("unsupported")
        if status != 200:
            # Even 429 isn't replayable without an explicit non-execution guarantee.
            raise Failure()
        try:
            if data["model"] != model.name:
                raise Failure("identity")
            finish = data["status"]
            truncated = finish == "incomplete" and data["incomplete_details"]["reason"] == (
                "max_output_tokens"
            )
            if finish != "completed" and not truncated:
                raise Failure()
            parts = []
            for item in data["output"]:
                if item["type"] == "reasoning":
                    continue
                if item["type"] != "message" or item["role"] != "assistant":
                    raise Failure()
                for part in item["content"]:
                    if part["type"] != "output_text":
                        raise Failure()
                    parts.append(part["text"])
            if not parts and not truncated:
                raise Failure()
            return Reply(
                text="".join(parts),
                model=model.name,
                inputs=data["usage"]["input_tokens"],
                outputs=data["usage"]["output_tokens"],
                finish="length" if truncated else "stop",
                request_id=data["id"],
            )
        except (ValueError, KeyError, TypeError):
            raise Failure() from None
