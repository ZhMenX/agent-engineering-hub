"""Tests for the unified async Agent adapter contract (M0-05)."""

import asyncio
from datetime import datetime, timezone

import pytest

from backend.agents import (
    AdapterNotImplementedError,
    AgentAdapter,
    AgentResult,
    AgentRole,
    AgentRunInfo,
    AgentTask,
    DeepSeekHarnessAdapter,
    ManualAgentAdapter,
    MockAgentAdapter,
    Provider,
    ResultUnavailableError,
    RunNotFoundError,
    RunNotReadyError,
)
from backend.models.enums import AgentRunStatus


def _task(task_id: str = "TASK-1", **kwargs) -> AgentTask:
    defaults = {
        "task_id": task_id,
        "title": f"Test task {task_id}",
        "role": AgentRole.IMPLEMENTER,
        "description": "simulated task",
        "workspace": f"D:/workspaces/{task_id}",
    }
    defaults.update(kwargs)
    return AgentTask(**defaults)


def _pending_background_tasks() -> list[asyncio.Task]:
    current = asyncio.current_task()
    return [
        task
        for task in asyncio.all_tasks()
        if task is not current and not task.done()
    ]


def test_mock_success_flow_and_types():
    async def scenario():
        adapter = MockAgentAdapter(model="mock-test-model")
        task = _task()
        try:
            info = await adapter.start(task)
            assert isinstance(info, AgentRunInfo)
            assert info.task_id == task.task_id
            assert info.run_id != task.task_id
            assert info.session_id is not None
            assert info.session_id != info.run_id
            assert info.provider == Provider.MOCK
            assert info.role == AgentRole.IMPLEMENTER
            assert info.model == "mock-test-model"
            assert info.workspace == task.workspace
            assert info.status == AgentRunStatus.RUNNING
            assert info.simulated is True
            assert info.created_at.tzinfo == timezone.utc
            assert info.started_at is not None
            assert info.finished_at is None

            assert await adapter.get_status(info.run_id) == AgentRunStatus.RUNNING
            with pytest.raises(RunNotReadyError):
                await adapter.get_result(info.run_id)
            assert adapter.active_worker_count == 1

            completed = await adapter.complete(info.run_id, output="mock answer")
            assert completed.status == AgentRunStatus.SUCCEEDED
            assert completed.finished_at is not None
            assert completed.finished_at.tzinfo == timezone.utc
            assert await adapter.get_status(info.run_id) == AgentRunStatus.SUCCEEDED

            result = await adapter.get_result(info.run_id)
            assert isinstance(result, AgentResult)
            assert result.run_id == info.run_id
            assert result.task_id == task.task_id
            assert result.provider == Provider.MOCK
            assert result.status == AgentRunStatus.SUCCEEDED
            assert result.output == "mock answer"
            assert result.error_message is None
            assert result.simulated is True

            logs = await adapter.get_logs(info.run_id)
            assert len(logs) == 3
            assert "started" in logs[0]
            assert "succeeded requested" in logs[1]
            assert "status=SUCCEEDED" in logs[2]
            assert "simulated" in logs[2]
            assert adapter.active_worker_count == 0
            assert _pending_background_tasks() == []
        finally:
            await adapter.close()

    asyncio.run(scenario())


def test_mock_failure_flow():
    async def scenario():
        adapter = MockAgentAdapter()
        try:
            info = await adapter.start(_task("TASK-FAIL"))
            assert await adapter.get_status(info.run_id) == AgentRunStatus.RUNNING
            with pytest.raises(RunNotReadyError):
                await adapter.get_result(info.run_id)

            failed = await adapter.fail(info.run_id, error_message="boom")
            assert failed.status == AgentRunStatus.FAILED
            assert failed.error_message == "boom"
            assert await adapter.get_status(info.run_id) == AgentRunStatus.FAILED

            result = await adapter.get_result(info.run_id)
            assert result.status == AgentRunStatus.FAILED
            assert result.output is None
            assert result.error_message == "boom"
            assert result.simulated is True
            assert adapter.active_worker_count == 0
            assert _pending_background_tasks() == []
        finally:
            await adapter.close()

    asyncio.run(scenario())


def test_mock_cancel_waits_for_worker_and_is_idempotent():
    async def scenario():
        adapter = MockAgentAdapter()
        try:
            info = await adapter.start(_task("TASK-CANCEL"))
            assert await adapter.get_status(info.run_id) == AgentRunStatus.RUNNING
            assert adapter.active_worker_count == 1
            assert len(_pending_background_tasks()) == 1

            cancelled = await adapter.cancel(info.run_id)
            assert cancelled.status == AgentRunStatus.CANCELLED
            assert cancelled.finished_at is not None
            # cancel() returned only after the simulated worker stopped.
            assert adapter.active_worker_count == 0
            assert _pending_background_tasks() == []

            with pytest.raises(ResultUnavailableError):
                await adapter.get_result(info.run_id)

            logs_after_first = await adapter.get_logs(info.run_id)
            again = await adapter.cancel(info.run_id)
            assert again.status == AgentRunStatus.CANCELLED
            assert again.finished_at == cancelled.finished_at
            assert await adapter.get_logs(info.run_id) == logs_after_first
            assert _pending_background_tasks() == []
        finally:
            await adapter.close()

    asyncio.run(scenario())


def test_mock_cancel_after_completion_keeps_succeeded_state():
    async def scenario():
        adapter = MockAgentAdapter()
        try:
            info = await adapter.start(_task("TASK-DONE"))
            completed = await adapter.complete(info.run_id, output="done")
            logs_before = await adapter.get_logs(info.run_id)

            after_cancel = await adapter.cancel(info.run_id)
            assert after_cancel.status == AgentRunStatus.SUCCEEDED
            assert after_cancel.finished_at == completed.finished_at
            assert await adapter.get_status(info.run_id) == AgentRunStatus.SUCCEEDED
            result = await adapter.get_result(info.run_id)
            assert result.output == "done"
            assert await adapter.get_logs(info.run_id) == logs_before
            assert _pending_background_tasks() == []
        finally:
            await adapter.close()

    asyncio.run(scenario())


def test_mock_unknown_run_operations_raise_not_found():
    async def scenario():
        adapter = MockAgentAdapter()
        calls = [
            adapter.get_status("missing"),
            adapter.get_result("missing"),
            adapter.cancel("missing"),
            adapter.get_run("missing"),
            adapter.get_logs("missing"),
            adapter.complete("missing"),
            adapter.fail("missing"),
        ]
        for call in calls:
            with pytest.raises(RunNotFoundError):
                await call
        assert _pending_background_tasks() == []

    asyncio.run(scenario())


def test_multiple_runs_of_same_task_are_isolated():
    async def scenario():
        adapter = MockAgentAdapter(model="mock-model")
        task = _task("TASK-MULTI")
        try:
            first = await adapter.start(task)
            second = await adapter.start(task)
            third = await adapter.start(task)

            assert len({first.run_id, second.run_id, third.run_id}) == 3
            assert len({first.session_id, second.session_id, third.session_id}) == 3
            assert all(
                info.task_id == "TASK-MULTI"
                for info in (first, second, third)
            )
            assert adapter.active_worker_count == 3

            await adapter.complete(first.run_id, output="first output")
            await adapter.fail(second.run_id, error_message="second failed")

            assert await adapter.get_status(first.run_id) == AgentRunStatus.SUCCEEDED
            assert await adapter.get_status(second.run_id) == AgentRunStatus.FAILED
            assert await adapter.get_status(third.run_id) == AgentRunStatus.RUNNING

            assert (await adapter.get_result(first.run_id)).output == "first output"
            assert (await adapter.get_result(second.run_id)).error_message == (
                "second failed"
            )
            with pytest.raises(RunNotReadyError):
                await adapter.get_result(third.run_id)

            third_logs_before_cancel = await adapter.get_logs(third.run_id)
            cancelled = await adapter.cancel(third.run_id)
            assert cancelled.status == AgentRunStatus.CANCELLED

            # Cancelling the third run did not disturb the earlier runs.
            assert await adapter.get_status(first.run_id) == AgentRunStatus.SUCCEEDED
            assert await adapter.get_status(second.run_id) == AgentRunStatus.FAILED
            assert (await adapter.get_result(first.run_id)).output == "first output"
            assert await adapter.get_logs(third.run_id) != await adapter.get_logs(
                first.run_id
            )
            assert len(await adapter.get_logs(third.run_id)) == len(
                third_logs_before_cancel
            ) + 2
            assert first.run_id in (await adapter.get_logs(first.run_id))[0]
            assert third.run_id in (await adapter.get_logs(third.run_id))[0]
            assert adapter.active_worker_count == 0
            assert _pending_background_tasks() == []
        finally:
            await adapter.close()

    asyncio.run(scenario())


def test_mock_cancel_and_natural_completion_race_is_consistent():
    async def scenario():
        adapter = MockAgentAdapter()
        try:
            for index in range(6):
                info = await adapter.start(_task(f"TASK-RACE-{index}"))
                complete_coro = adapter.complete(info.run_id, output=f"race {index}")
                cancel_coro = adapter.cancel(info.run_id)
                if index % 2 == 0:
                    await asyncio.gather(complete_coro, cancel_coro)
                else:
                    await asyncio.gather(cancel_coro, complete_coro)

                status = await adapter.get_status(info.run_id)
                assert status in (
                    AgentRunStatus.SUCCEEDED,
                    AgentRunStatus.CANCELLED,
                )
                run = await adapter.get_run(info.run_id)
                assert run.status == status
                assert run.finished_at is not None
                if status == AgentRunStatus.SUCCEEDED:
                    result = await adapter.get_result(info.run_id)
                    assert result.status == AgentRunStatus.SUCCEEDED
                    assert result.output == f"race {index}"
                else:
                    with pytest.raises(ResultUnavailableError):
                        await adapter.get_result(info.run_id)
                assert _pending_background_tasks() == []
            assert adapter.active_worker_count == 0
        finally:
            await adapter.close()

    asyncio.run(scenario())


def test_mock_close_stops_all_remaining_workers():
    async def scenario():
        adapter = MockAgentAdapter()
        first = await adapter.start(_task("TASK-CLOSE-1"))
        await adapter.start(_task("TASK-CLOSE-2"))
        assert adapter.active_worker_count == 2

        await adapter.close()

        assert adapter.active_worker_count == 0
        assert _pending_background_tasks() == []
        assert await adapter.get_status(first.run_id) == AgentRunStatus.CANCELLED
        # Still safe and idempotent after close.
        await adapter.close()
        assert _pending_background_tasks() == []

    asyncio.run(scenario())


def test_task_and_result_distinguish_all_identifiers():
    task = _task(
        "TASK-IDS",
        title="identifier separation",
        role=AgentRole.PLANNER,
        description="check ids",
        workspace="D:/workspaces/IDS",
    )

    async def scenario():
        adapter = MockAgentAdapter(model="mock-model-x")
        try:
            first = await adapter.start(task)
            second = await adapter.start(task)
            assert first.task_id == second.task_id == "TASK-IDS"
            assert first.run_id != second.run_id
            assert first.session_id != second.session_id
            assert first.run_id not in {first.task_id, first.session_id}
            assert first.session_id not in {first.task_id, first.run_id}
            assert first.provider == Provider.MOCK
            assert first.role == AgentRole.PLANNER
            assert first.model == "mock-model-x"
            assert first.workspace == "D:/workspaces/IDS"
        finally:
            await adapter.close()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "adapter_factory",
    [DeepSeekHarnessAdapter, ManualAgentAdapter],
)
def test_skeleton_adapters_raise_explicit_not_implemented(adapter_factory):
    async def scenario():
        adapter = adapter_factory()
        assert isinstance(adapter, AgentAdapter)
        operations = [
            adapter.start(_task("TASK-SKELETON")),
            adapter.get_status("run-missing"),
            adapter.get_result("run-missing"),
            adapter.cancel("run-missing"),
            adapter.get_run("run-missing"),
            adapter.get_logs("run-missing"),
        ]
        for call in operations:
            with pytest.raises(AdapterNotImplementedError) as exc_info:
                await call
            assert "not implemented" in str(exc_info.value).lower()
            assert isinstance(exc_info.value, NotImplementedError)
        # The skeleton must not start background work of any kind.
        assert _pending_background_tasks() == []

    asyncio.run(scenario())


def test_skeleton_adapters_have_distinct_providers_and_inert_config():
    deepseek = DeepSeekHarnessAdapter(
        model="configured-model", dsh_home="D:/dsh-home"
    )
    manual = ManualAgentAdapter()
    assert deepseek.provider == Provider.DEEPSEEK_HARNESS
    assert manual.provider == Provider.MANUAL
    assert deepseek.model == "configured-model"
    assert deepseek.dsh_home == "D:/dsh-home"


def test_agent_task_validation():
    with pytest.raises(ValueError):
        AgentTask(task_id="", title="t", role=AgentRole.PLANNER)
    with pytest.raises(ValueError):
        AgentTask(task_id="T", title="   ", role=AgentRole.PLANNER)
    with pytest.raises(ValueError):
        AgentTask(task_id="T", title="t", role=AgentRole.PLANNER, workspace="")
    with pytest.raises(ValueError):
        AgentTask(task_id="T", title="t", role="planner")  # type: ignore[arg-type]


def test_dates_are_timezone_aware():
    async def scenario():
        adapter = MockAgentAdapter()
        try:
            info = await adapter.start(_task("TASK-TZ"))
            assert isinstance(info.created_at, datetime)
            assert isinstance(info.started_at, datetime)
            assert info.created_at.tzinfo == timezone.utc
            assert info.started_at.tzinfo == timezone.utc
            await adapter.cancel(info.run_id)
            finished = await adapter.get_run(info.run_id)
            assert finished.finished_at is not None
            assert finished.finished_at.tzinfo == timezone.utc
        finally:
            await adapter.close()

    asyncio.run(scenario())