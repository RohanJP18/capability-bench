"""Strict contracts. All nested collections in domain records are immutable."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Seed = Annotated[int, Field(ge=0, lt=2**64)]
Pair = tuple[str, str]
Assignment = tuple[Pair, ...]
Status = Literal["completed", "failed_infra", "invalid_task"]


class Record(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")


class ExperimentConfig(Record):
    experiment_id: Literal["m1-mock-v1"]
    master_seed: Seed
    cycles: tuple[int, ...]
    anchor: Pair
    mode: Literal["offline"]
    scenarios: tuple[str, ...]
    attempts: int
    max_requests: int
    max_cost: int

    @model_validator(mode="after")
    def limit_fixture(self) -> Self:
        if (
            self.cycles,
            self.anchor,
            self.scenarios,
            self.attempts,
            self.max_requests,
            self.max_cost,
        ) != ((3, 3), ("P1", "B"), ("mock-valid", "mock-invalid"), 1, 2, 0):
            raise ValueError("Only the M1 offline fixture is supported")
        return self


class AllocationPayload(Record):
    projects: tuple[str, ...]
    resources: tuple[str, ...]
    eligibility: tuple[tuple[str, tuple[str, ...]], ...]
    fixed: Assignment = ()

    @model_validator(mode="after")
    def check_graph(self) -> Self:
        p, r = set(self.projects), set(self.resources)
        if (
            not p
            or len(p) != len(self.projects)
            or len(r) != len(self.resources)
            or len(p) != len(r)
        ):
            raise ValueError("Expected equal nonempty partitions with distinct IDs")
        edges = dict(self.eligibility)
        if len(edges) != len(self.eligibility) or edges.keys() != p:
            raise ValueError("Expected one eligibility row per project")
        for choices in edges.values():
            if len(set(choices)) != len(choices) or not set(choices) <= r:
                raise ValueError("Invalid resource list")
        if len(dict(self.fixed)) != len(self.fixed) or len({v for _, v in self.fixed}) != len(
            self.fixed
        ):
            raise ValueError("Conflicting anchors")
        if any(v not in edges.get(k, ()) for k, v in self.fixed):
            raise ValueError("Ineligible anchor")
        return self


class TaskSpec(Record):
    schema_version: int = 1
    family: Literal["allocation"] = "allocation"
    generator_version: str = "cycle-v1"
    task_id: str
    task_hash: str
    seed: Seed
    parameters: tuple[int, ...]
    lineage_id: str = "fixture-6"
    pair_id: str | None = None
    variant: str = "low"
    payload: AllocationPayload
    rules: str


class PublicTask(Record):
    instructions: str
    data: AllocationPayload
    output_schema: str


class OracleResult(Record):
    task_hash: str
    solver: str = "hopcroft-karp-v1"
    config_hash: str
    status: Literal["feasible", "infeasible", "unknown"]
    solution: Assignment | None
    elapsed_s: float
    reason: str


class ValidationReport(Record):
    task_hash: str
    version: str = "gates-v1"
    gates: tuple[tuple[str, bool], ...]
    status: Literal["accepted", "rejected", "quarantined"]
    reason: str


class ModelConfig(Record):
    provider: Literal["mock"] = "mock"
    model_id: Literal[
        "mock-valid", "mock-invalid", "mock-empty", "mock-malformed", "mock-infra-error"
    ]
    adapter_version: str = "script-v1"
    tools: Literal["none"] = "none"


class Protocol(Record):
    config: ExperimentConfig
    manifest_hash: str
    version: str = "m1-v1"
    stage: str = "development"
    parser: str = "strict-json-or-json-fence-v1"
    scoring: str = "all-constraints-v1"
    metric: str = "scored-fraction-v1"
    exclusions: str = "exclude infrastructure and invalid evaluation"
    execution: str = "static, one local call, no retries, no tools"


class ModelResponse(Record):
    text: str
    model_id: str
    finish_reason: str = "stop"
    elapsed_s: float
    usage: None = None
    request_id: None = None


class VerificationResult(Record):
    format_valid: bool
    violations: tuple[str, ...]
    counts: tuple[tuple[str, int], ...] = ()

    @property
    def reward(self) -> int:
        return int(self.format_valid and not self.violations)


class RolloutJob(Record):
    rollout_id: str
    experiment_id: str
    task_hash: str
    prompt_hash: str
    model: ModelConfig
    protocol_hash: str
    attempt_index: int = 0
    harness: str = "static-v1"
    verifier: str = "direct-v1"


class RequestAttempt(Record):
    started: str
    ended: str
    status: Literal["ok", "failed_infra"]
    turn: int = 0
    physical_index: int = 0


class RolloutRecord(Record):
    rollout_id: str
    status: Status
    request: RequestAttempt
    prompt: PublicTask
    response: ModelResponse | None
    verification: VerificationResult | None
    reason: str
    ended: str


class MetricSummary(Record):
    attempted: int
    scored: int
    successful: int
    excluded: int
    reasons: tuple[tuple[str, int], ...]
    fraction: float | None
