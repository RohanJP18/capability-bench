from datetime import UTC, datetime
from typing import Protocol as Interface

from ..families.base import Family
from ..randomness import digest
from ..schemas import (
    ModelConfig,
    Protocol,
    PublicTask,
    RequestAttempt,
    RolloutJob,
    RolloutRecord,
    TaskSpec,
)
from .clients import ClientFailure, ModelClient


def now() -> str:
    return datetime.now(UTC).isoformat()


class ResultStore(Interface):
    def reserve_job(self, job: RolloutJob) -> bool: ...
    def finalize_result(self, record: RolloutRecord) -> None: ...


def make_job(
    task: TaskSpec, prompt: PublicTask, model: ModelConfig, protocol: Protocol
) -> RolloutJob:
    fields = dict(
        experiment_id=protocol.config.experiment_id,
        task_hash=task.task_hash,
        prompt_hash=digest(prompt),
        model=model,
        protocol_hash=digest(protocol),
    )
    identity = [
        fields["experiment_id"],
        task.task_hash,
        fields["prompt_hash"],
        digest(model),
        fields["protocol_hash"],
        "static-v1",
        "direct-v1",
        0,
    ]
    return RolloutJob(rollout_id=digest(identity), **fields)


class StaticRunner:
    def __init__(self, family: Family, client: ModelClient, store: ResultStore):
        self.family = family
        self.client = client
        self.store = store

    async def run(
        self, job: RolloutJob, task: TaskSpec, protocol: Protocol
    ) -> RolloutRecord | None:
        prompt = self.family.render(task)
        if job != make_job(task, prompt, job.model, protocol):
            raise ValueError("Job inputs changed")
        if not self.store.reserve_job(job):
            return None
        started = now()
        response = verification = None
        try:
            response = await self.client.generate((prompt,), job.model)
        except ClientFailure:
            status, reason = "failed_infra", "client_failure"
            request = RequestAttempt(started=started, ended=now(), status="failed_infra")
        else:
            request = RequestAttempt(started=started, ended=now(), status="ok")
            try:
                verification = self.family.verify(task, response.text)
            except Exception as exc:
                status, reason = "invalid_task", "verifier_error_" + type(exc).__name__
            else:
                status, reason = "completed", "response_complete"
        record = RolloutRecord(
            rollout_id=job.rollout_id,
            status=status,
            request=request,
            prompt=prompt,
            response=response,
            verification=verification,
            reason=reason,
            ended=now(),
        )
        self.store.finalize_result(record)
        return record
