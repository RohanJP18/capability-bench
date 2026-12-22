"""V2 discovery contracts, separate from the frozen M1 fixture."""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from .families.constraints import RULES, AllocationFamily, parse_object
from .randomness import digest
from .schemas import AllocationPayload, PublicTask, Record, Seed, VerificationResult

Size = Annotated[int, Field(ge=1, le=1000)]


class Cell(Record):
    id: str = Field(pattern=r"^[A-Za-z0-9_-]+$")


class Cycles(Cell):
    family: Literal["allocation"] = "allocation"
    cycles: tuple[Annotated[int, Field(ge=2, le=1000)], ...]
    # Zero-based project offsets forced to their successor resource.
    anchors: tuple[int, ...] = (0,)
    edges: int | None = None
    partitions: tuple[tuple[int, ...], ...] = ()

    @model_validator(mode="after")
    def limits(self) -> Self:
        n = sum(self.cycles)
        if not 2 <= n <= 1000 or self.edges not in (None, 2 * n):
            raise ValueError("Expected 2n edges and 2..1000 projects")
        if any(sum(row) != n or min(row) < 2 for row in self.partitions):
            raise ValueError("Alternative partitions must preserve size")
        if len(set(self.anchors)) != len(self.anchors) or not set(self.anchors) <= set(range(n)):
            raise ValueError("Invalid anchor indices")
        return self


class Horizon(Cell):
    family: Literal["commitment"] = "commitment"
    n: Size = Field(ge=2)
    distance: int | None = None
    reversible: bool = False

    @model_validator(mode="after")
    def limits(self) -> Self:
        if self.n < 2 or (self.distance is not None and not 1 <= self.distance < self.n):
            raise ValueError("Invalid horizon")
        return self


class Tracking(Cell):
    family: Literal["state"] = "state"
    entities: Size
    attributes: Size = 1
    steps: Size
    fraction: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def limits(self) -> Self:
        if self.entities * self.attributes > 1000 or (self.entities == 1 and self.fraction):
            raise ValueError("Invalid register dimensions")
        return self


class PlanningCell(Cell):
    family: Literal["planning"] = "planning"
    level: Literal["P1", "P2", "P3", "Q1", "Q2", "Q3"]


CALIBRATION_LEVELS = {
    "KLMNOP": ("Q1", "ABCDEF", 24, 13),
    "KLMNOPQR": ("Q2", "ABCDEFG", 32, 17),
    "KLMNOPQRST": ("Q3", "ABCDEFGH", 40, 20),
}


class Planning(Record):
    kind: Literal["planning"] = "planning"
    goals: str
    stock: str
    budget: int
    recipes: dict[str, tuple[str, str, str, str]]

    @model_validator(mode="after")
    def grammar(self) -> Self:
        from collections import Counter

        g = self.goals
        q = CALIBRATION_LEVELS.get(g)
        alphabet = self.stock
        if q:
            _, alphabet, n, budget = q
            if (
                (self.stock, len(self.recipes), self.budget) != ("ABC", n, budget)
                or len(set(self.recipes.values())) != n
                or set(self.recipes) != {f"r{i:02}" for i in range(1, n + 1)}
            ):
                raise ValueError("Invalid calibration configuration")
        elif (
            not g
            or len(set(g)) != len(g)
            or not set(g) <= set("XYZW")
            or self.stock != "ABCD"
            or not 0 < self.budget <= len(self.recipes) <= 20
            or len(set(self.recipes.values())) != len(self.recipes)
        ):
            raise ValueError("Invalid planning task")
        for key, (a, b, c, d) in self.recipes.items():
            if (
                not key
                or not 1 <= len(a) <= 2
                or not 1 <= len(b) <= 2
                or not set(a + b) <= set(alphabet)
                or (q and (len(a) != 2 or len(b) != 2))
                or a != "".join(sorted(a))
                or b != "".join(sorted(b))
                or c not in ("", *g)
                or d not in ("", *g)
                or (c and c == d)
                or (not d and Counter(b) <= Counter(a))
            ):
                raise ValueError("Invalid recipe")
        return self

    def public(self):
        return self.model_dump(exclude={"kind"})


Config = Annotated[Cycles | Horizon | Tracking | PlanningCell, Field(discriminator="family")]


class Plan(Record):
    master: Seed
    replicates: int = Field(ge=1, le=20000)
    cells: tuple[Config, ...] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len({c.id for c in self.cells}) != len(self.cells):
            raise ValueError("Duplicate cell")
        return self


class Operation(Record):
    op: Literal["ADD_CONST", "SET_CONST", "ADD_REF", "SET_REF"]
    target: str
    operand: int | str

    @model_validator(mode="after")
    def grammar(self) -> Self:
        if self.op.endswith("REF") != isinstance(self.operand, str) or self.target == self.operand:
            raise ValueError("Invalid operand")
        return self


class State(Record):
    kind: Literal["state"] = "state"
    initial: tuple[tuple[str, int], ...]
    operations: tuple[Operation, ...]

    @model_validator(mode="after")
    def grammar(self) -> Self:
        keys = dict(self.initial)
        if not keys or len(keys) != len(self.initial) or not self.operations:
            raise ValueError("Expected distinct registers and operations")
        for o in self.operations:
            if o.target not in keys or isinstance(o.operand, str) and o.operand not in keys:
                raise ValueError("Unknown register")
        return self


class Graph(Record):
    kind: Literal["allocation"] = "allocation"
    graph: AllocationPayload


class Ordered(Record):
    kind: Literal["commitment"] = "commitment"
    graph: AllocationPayload
    reversible: bool = False

    @model_validator(mode="after")
    def unanchored(self) -> Self:
        if self.graph.fixed:
            raise ValueError("Commitments use visible eligibility only")
        return self


Problem = Annotated[Graph | Ordered | State | Planning, Field(discriminator="kind")]
STATE_RULES = (
    "Start with the listed integer pairs. Apply operations in order. ADD adds to "
    "target, SET replaces it. CONST is literal, REF reads the named register immediately "
    "before this operation. Return a JSON object of all final register integers."
)
ORDER = " Return a JSON object in projects order. This is a full static plan."


class Probe(Record):
    schema_version: Literal[2] = 2
    generator: Literal["probes-v2"] = "probes-v2"
    config: Config
    seed: Seed
    lineage_id: str
    pair_id: str | None = None
    variant: str = "base"
    data: Problem

    @model_validator(mode="after")
    def family(self) -> Self:
        if self.data.kind != self.config.family:
            raise ValueError("Family mismatch")
        if isinstance(self.data, Planning):
            level = CALIBRATION_LEVELS.get(self.data.goals)
            if (level and self.config.level != level[0]) or (
                not level and self.config.level.startswith("Q")
            ):
                raise ValueError("Planning level mismatch")
        return self

    @property
    def task_hash(self):
        return digest([self.schema_version, self.generator, self.data.kind, self.semantic()])

    @property
    def task_id(self):
        return f"{self.data.kind}:{self.generator}:{self.task_hash}"

    def semantic(self):
        # Label-sensitive content. Discard presentation order except in sequential tasks.
        d = self.data
        if isinstance(d, Planning):
            return self.render()
        if isinstance(d, State):
            return [STATE_RULES, sorted(d.initial), d.operations]
        g = d.graph
        return [
            RULES,
            sorted(g.resources),
            sorted((k, sorted(v)) for k, v in g.eligibility),
            sorted(g.fixed),
            (ORDER, g.projects, d.reversible) if isinstance(d, Ordered) else None,
        ]

    def prompt_bytes(self):
        from .randomness import canonical_json

        value = self.render()
        return value.encode() if isinstance(self.data, Planning) else canonical_json(value)

    def render(self):
        d = self.data
        if isinstance(d, Planning):
            from .families.planning import prompt

            return prompt(d.public())
        if isinstance(d, State):
            return {"instructions": STATE_RULES, "initial": d.initial, "operations": d.operations}
        return PublicTask(
            instructions=RULES,
            data=d.graph,
            output_schema=ORDER
            if isinstance(d, Ordered)
            else "Return a JSON object mapping every project to a resource.",
        )


def verify(data: Problem, text: str) -> VerificationResult:
    if isinstance(data, Planning):
        from .families.planning import verify as grade

        return grade(data, text)
    if isinstance(data, Graph):
        return AllocationFamily().verify_payload(data.graph, text)
    try:
        answer = parse_object(text)
    except (ValueError, RecursionError):
        return VerificationResult(format_valid=False, violations=("format",))
    if isinstance(data, Ordered):
        result = AllocationFamily().verify_payload(data.graph, text)
        if tuple(answer) != data.graph.projects:
            return result.model_copy(
                update={"format_valid": False, "violations": result.violations + ("order",)}
            )
        return result
    from .oracles.state_interpreter import execute

    final = execute(data)
    correct = sum(type(answer.get(k)) is int and answer[k] == v for k, v in final.items())
    valid = answer.keys() == final.keys() and all(type(v) is int for v in answer.values())
    return VerificationResult(
        format_valid=valid,
        violations=(() if valid else ("format",)) + (() if correct == len(final) else ("value",)),
        counts=(("correct", correct), ("required", len(final))),
    )
