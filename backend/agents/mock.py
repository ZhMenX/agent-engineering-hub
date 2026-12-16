"""In-memory mock agent adapter for testing and orchestration development."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from uuid import uuid4

from backend.agents.base import (
    AdapterNotImplementedError,
    AgentAdapter,
    AgentResult,
    AgentRole,
    AgentRunInfo,
    AgentTask,
    Provider,
    ResultUnavailableError,
    RunNotFoundError,
    RunNotReadyError,
    utc_now,
)
from backend.models.enums import AgentRunStatus


@dataclass
class _MockRun:
    run_id: str
    task_id: str
    role: AgentRole
    model: str
    workspace: str | None
    session_id: str
    created_at: datetime
    started_at: datetime
    status: AgentRunStatus = AgentRunStatus.RUNNING
    finished_at: datetime | None = None
    error_message: str | None = None
    output: str | None = None
    outcome: str | None = None
    result: AgentResult | None = None
    logs: list[str] = field(default_factory=list)
    gate: asyncio.Event = field(default_factory=asyncio.Event)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    worker: asyncio.Task[None] | None = None

    def snapshot(self) -> AgentRunInfo:
        return AgentRunInfo(
            run_id=self.run_id,
            task_id=self.task_id,
            provider=Provider.MOCK,
            role=self.role,
            model=self.model,
            workspace=self.workspace,
            session_id=self.session_id,
            status=self.status,
            simulated=True,
            created_at=self.created_at,
            started_at=self.started_at,
            finished_at=self.finished_at,
            error_message=self.error_message,
        )


class MockAgentAdapter(AgentAdapter):
    """Fully in-memory simulated adapter.

    Every ``start`` call creates an isolated run whose worker waits on a
    per-run signal (:attr:`asyncio.Event`) until one of the explicit controls
    settles it:

    - :meth:`complete` -> ``SUCCEEDED`` with simulated output.
    - :meth:`fail` -> ``FAILED`` with a simulated error message.
    - :meth:`cancel` -> ``CANCELLED`` after the worker has stopped.

    The first control to claim a run determines its terminal state; later
    controls never change that state. No real agent, model or SDK is used.
    """

    provider = Provider.MOCK

    def __init__(self, *, model: str = "mock-model") -> None:
        if not isinstance(model, str) or not model.strip():
            raise ValueError("model must be a non-empty string")
        self._model = model
        self._runs: dict[str, _MockRun] = {}

    async def start(self, task: AgentTask) -> AgentRunInfo:
        if not isinstance(task, AgentTask):
            raise TypeError("task must be an AgentTask")
        now = utc_now()
        run_id = f"run-{uuid4().hex}"
        run = _MockRun(
            run_id=run_id,
            task_id=task.task_id,
            role=task.role,
            model=self._model,
            workspace=task.workspace,
            session_id=f"mock-session-{uuid4().hex}",
            created_at=now,
            started_at=now,
        )
        run.logs.append(
            f"{now.isoformat()} run started task_id={task.task_id} "
            f"run_id={run_id} role={task.role.value} model={self._model} "
            f"workspace={task.workspace!r} (simulated)"
        )
        self._runs[run_id] = run
        run.worker = asyncio.create_task(
            self._run_worker(run), name=f"mock-agent-{run_id}"
        )
        return run.snapshot()

    async def get_status(self, run_id: str) -> AgentRunStatus:
        return self._require_run(run_id).status

    async def get_result(self, run_id: str) -> AgentResult:
        run = self._require_run(run_id)
        if run.status in (AgentRunStatus.PENDING, AgentRunStatus.RUNNING):
            raise RunNotReadyError(
                f"run {run_id!r} is still {run.status.value}; no result yet"
            )
        if run.result is None:
            raise ResultUnavailableError(
                f"run {run_id!r} ended with {run.status.value} and has no result"
            )
        return run.result

    async def cancel(self, run_id: str) -> AgentRunInfo:
        run = self._require_run(run_id)
        await self._settle(run, "cancelled")
        return run.snapshot()

    async def get_run(self, run_id: str) -> AgentRunInfo:
        return self._require_run(run_id).snapshot()

    async def get_logs(self, run_id: str) -> list[str]:
        return list(self._require_run(run_id).logs)

    async def complete(
        self, run_id: str, *, output: str | None = None
    ) -> AgentRunInfo:
        """Settle a running run as ``SUCCEEDED`` with simulated output."""

        run = self._require_run(run_id)
        resolved_output = (
            output
            if output is not None
            else f"mock simulated output for task {run.task_id}"
        )
        await self._settle(run, "succeeded", output=resolved_output)
        return run.snapshot()

    async def fail(
        self, run_id: str, *, error_message: str = "mock simulated failure"
    ) -> AgentRunInfo:
        """Settle a running run as ``FAILED``."""

        run = self._require_run(run_id)
        await self._settle(run, "failed", error_message=error_message)
        return run.snapshot()

    @property
    def active_worker_count(self) -> int:
        """Number of simulated workers that have not stopped yet."""

        return sum(
            1
            for run in self._runs.values()
            if run.worker is not None and not run.worker.done()
        )

    async def close(self) -> None:
        """Cancel every non-terminal run and wait for all workers to stop."""

        for run in list(self._runs.values()):
            if run.outcome is None:
                await self._settle(run, "cancelled")
            elif run.worker is not None:
                # Shield shared worker: cancelling one waiter must not abort it.
                await asyncio.shield(run.worker)

    async def __aenter__(self) -> MockAgentAdapter:
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    def _require_run(self, run_id: str) -> _MockRun:
        try:
            return self._runs[run_id]
        except KeyError:
            raise RunNotFoundError(f"unknown run_id: {run_id!r}") from None

    async def _settle(
        self,
        run: _MockRun,
        outcome: str,
        *,
        output: str | None = None,
        error_message: str | None = None,
    ) -> None:
        async with run.lock:
            if run.outcome is None:
                run.outcome = outcome
                run.output = output
                run.error_message = error_message
                run.logs.append(
                    f"{utc_now().isoformat()} {outcome} requested (simulated)"
                )
                run.gate.set()
            worker = run.worker
        if worker is not None:
            # Shield shared worker: caller cancellation propagates, but the
            # worker keeps running to apply the already-claimed outcome.
            await asyncio.shield(worker)

    async def _run_worker(self, run: _MockRun) -> None:
        # Simulated work stays in flight until a control signals the gate.
        await run.gate.wait()
        async with run.lock:
            now = utc_now()
            if run.outcome == "succeeded":
                run.status = AgentRunStatus.SUCCEEDED
                run.finished_at = now
                run.result = AgentResult(
                    run_id=run.run_id,
                    task_id=run.task_id,
                    provider=Provider.MOCK,
                    status=AgentRunStatus.SUCCEEDED,
                    output=run.output,
                    error_message=None,
                    simulated=True,
                )
                run.logs.append(
                    f"{now.isoformat()} simulated work stopped; "
                    f"status=SUCCEEDED output={run.output!r}"
                )
            elif run.outcome == "failed":
                run.status = AgentRunStatus.FAILED
                run.finished_at = now
                run.error_message = run.error_message or "mock simulated failure"
                run.result = AgentResult(
                    run_id=run.run_id,
                    task_id=run.task_id,
                    provider=Provider.MOCK,
                    status=AgentRunStatus.FAILED,
                    output=None,
                    error_message=run.error_message,
                    simulated=True,
                )
                run.logs.append(
                    f"{now.isoformat()} simulated work stopped; "
                    f"status=FAILED error={run.error_message!r}"
                )
            elif run.outcome == "cancelled":
                run.status = AgentRunStatus.CANCELLED
                run.finished_at = now
                run.error_message = "run cancelled"
                run.result = None
                run.logs.append(
                    f"{now.isoformat()} simulated work stopped; status=CANCELLED"
                )
            else:  # pragma: no cover - defensive guard for corrupted state
                raise AdapterNotImplementedError(
                    f"unsupported mock outcome {run.outcome!r}"
                )