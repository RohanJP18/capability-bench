"""Single decision episodic environment. Only generated, trusted edits run locally."""

from copy import deepcopy
from dataclasses import dataclass

from .contracts import Job, parse


@dataclass(frozen=True)
class Result:
    reward: int | None
    reason: str
    terminated: bool = True
    truncated: bool = False


def grade(job, task, outputs):
    try:
        correct = job.module.verify(task, outputs)
        if type(correct) is not bool:
            raise ValueError("invalid verifier result")
    except Exception:
        return Result(None, "verifier_error", False, True)
    return Result(int(correct), "pass" if correct else "incorrect")


class RepairEnv:
    """For a trusted orchestrator. Give agents only serialized observations."""

    _active = False

    def reset(self, job: Job):
        self._active = False
        self._job = job
        self._task = job.build()
        view = self._task["public"]
        if set(view) != {"instruction", "example", "starter", "edits"} or len(view["edits"]) != 4:
            raise ValueError("public schema")
        self._active = True
        return deepcopy(view)

    def _consume(self):
        if not self._active:
            raise RuntimeError("reset before each submission")
        self._active = False

    def step(self, action):
        self._consume()
        mask = parse(action)
        if mask is None:
            return Result(0, "malformed_action")
        try:
            answers = self._job.module.trusted(self._task, mask)
        except Exception:
            return Result(None, "execution_error", False, True)
        return grade(self._job, self._task, answers)

    def submit_source(self, source: str, *, image: str, timeout: float = 10.0):
        """Separate protocol. No fallback to host execution of policy source."""
        from .sandbox import CandidateError, InfrastructureError, run_worker

        self._consume()
        try:
            outputs = run_worker(source, self._task["cases"], image=image, timeout=timeout)
        except InfrastructureError:
            return Result(None, "infrastructure", False, True)
        except CandidateError:
            return Result(0, "candidate_failure")
        return grade(self._job, self._task, outputs)
