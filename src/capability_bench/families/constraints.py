import json
import random
import re

from ..randomness import digest
from ..schemas import AllocationPayload, ExperimentConfig, PublicTask, TaskSpec, VerificationResult

RULES = (
    "Assign each project one listed eligible resource. Never reuse a resource. Honor fixed pairs."
)


def parse_object(text: str) -> dict:
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate key")
        return result

    text = text.strip()
    fence = re.fullmatch(r"\x60{3}json[ \t]*\r?\n(.*?)\r?\n\x60{3}", text, re.S)
    data = json.loads(fence[1] if fence else text, object_pairs_hook=unique)
    if not isinstance(data, dict):
        raise ValueError("Expected object")
    return data


def parse_assignment(text: str) -> dict[str, str]:
    data = parse_object(text)
    if any(not isinstance(v, str) for v in data.values()):
        raise ValueError("expected a string map")
    return data


class AllocationFamily:
    def generate(self, config: ExperimentConfig, seed: int) -> TaskSpec:
        projects = [f"P{i + 1}" for i in range(sum(config.cycles))]
        resources = tuple("ABCDEF")
        edges = {}
        start = 0
        for size in config.cycles:
            for i in range(size):
                edges[projects[start + i]] = (
                    resources[start + i],
                    resources[start + (i + 1) % size],
                )
            start += size
        random.Random(seed).shuffle(projects)
        payload = AllocationPayload(
            projects=tuple(projects),
            resources=resources,
            eligibility=tuple((p, edges[p]) for p in projects),
            fixed=(config.anchor,),
        )
        key = digest([1, "allocation", "cycle-v1", config.cycles, payload, RULES])
        return TaskSpec(
            task_hash=key,
            task_id=f"allocation:cycle-v1:{key}",
            seed=seed,
            parameters=config.cycles,
            payload=payload,
            rules=RULES,
        )

    def render(self, task: TaskSpec) -> PublicTask:
        return PublicTask(
            instructions=task.rules,
            data=task.payload,
            output_schema="Return one JSON object mapping every project ID to a resource ID.",
        )

    def verify(self, task: TaskSpec, outcome: str) -> VerificationResult:
        return self.verify_payload(task.payload, outcome)

    @staticmethod
    def verify_payload(graph: AllocationPayload, outcome: str) -> VerificationResult:
        try:
            answer = parse_assignment(outcome)
        except (ValueError, RecursionError):
            return VerificationResult(format_valid=False, violations=("format",))
        projects = set(graph.projects)
        resources = set(graph.resources)
        eligible = sum(answer.get(p) in set(choices) for p, choices in graph.eligibility)
        known = sum(answer.get(p) in resources for p in projects)
        fixed = sum(answer.get(p) == v for p, v in graph.fixed)
        missing = len(projects - answer.keys())
        extra = len(answer.keys() - projects)
        duplicates = len(answer) - len(set(answer.values()))
        n = len(projects)
        checks = {
            "missing": missing,
            "extra": extra,
            "unknown": n - known,
            "ineligible": n - eligible,
            "reuse": duplicates,
            "fixed": len(graph.fixed) - fixed,
        }
        return VerificationResult(
            format_valid=not (missing or extra),
            violations=tuple(k for k, v in checks.items() if v),
            counts=(
                ("projects", n),
                ("eligible", eligible),
                ("known", known),
                ("fixed", fixed),
                ("required_fixed", len(graph.fixed)),
                ("duplicates", duplicates),
                ("missing", missing),
                ("extra", extra),
            ),
        )


def cycles(config, seed):
    """Canonical names. Relabel only in presentation transforms."""
    from ..probes import Graph

    n = sum(config.cycles)
    projects = tuple(f"P{i + 1}" for i in range(n))
    resources = tuple(f"R{i + 1}" for i in range(n))
    rows = []
    start = 0
    partition = random.Random(seed).choice((config.cycles, *config.partitions))
    for size in partition:
        for j in range(size):
            i = start + j
            rows.append((projects[i], (resources[i], resources[start + (j + 1) % size])))
        start += size
    return Graph(
        graph=AllocationPayload(
            projects=projects,
            resources=resources,
            eligibility=tuple(rows),
            fixed=tuple((projects[i], rows[i][1][1]) for i in config.anchors),
        )
    )
