from time import perf_counter
from typing import Protocol

from ..schemas import ModelConfig, ModelResponse, PublicTask


class ClientFailure(Exception):
    """No scorable response was received."""


class ModelClient(Protocol):
    async def generate(
        self, messages: tuple[PublicTask, ...], config: ModelConfig, tools: None = None
    ) -> ModelResponse: ...


class MockModelClient:
    async def generate(
        self, messages: tuple[PublicTask, ...], config: ModelConfig, tools: None = None
    ) -> ModelResponse:
        start = perf_counter()
        if tools is not None or len(messages) != 1:
            raise ValueError("Static single-turn mock only")
        if config.model_id == "mock-infra-error":
            raise ClientFailure("scripted failure")
        scripts = {
            "mock-valid": '{"P1":"B","P2":"C","P3":"A","P4":"E","P5":"F","P6":"D"}',
            "mock-invalid": '{"P1":"B","P2":"C","P3":"A","P4":"D","P5":"E","P6":"D"}',
            "mock-empty": "",
            "mock-malformed": "{",
        }
        return ModelResponse(
            text=scripts[config.model_id],
            model_id=config.model_id,
            elapsed_s=perf_counter() - start,
        )
