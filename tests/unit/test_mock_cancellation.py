"""Deterministic regressions for M0-05-FIX-01 (caller cancellation of waits).

These tests pin the public MockAgentAdapter contract: a caller that cancels
while waiting for a terminal control still observes ``CancelledError``, while
the terminal request already accepted by the adapter continues to completion
and remains the run's single, stable outcome.
"""

import asyncio

import pytest

from backend.agents import (
    AgentRole,
    AgentTask,
    MockAgentAdapter,
    ResultUnavailableError,
)
from backend.models.enums import AgentRunStatus


def _task(task_id: str) -> AgentTask:
    return AgentTask(
        task_id=task_id,
        title=f"Test task {task_id}",
        role=AgentRole.IMPLEMENTER,
        description="cancellation regression task",
        workspace=f"D:/workspaces/{task_id}",
    )


def _pending_background_tasks() -> list[asyncio.Task]:
    current = asyncio.current_task()
    return [
        task
        for task in asyncio.all_tasks()
        if task is not current and not task.done()
    ]


async def _drain_worker(
    adapter: MockAgentAdapter, *, remaining: int = 0, limit: int = 200
) -> None:
    for _ in range(limit):
        if adapter.active_worker_count <= remaining:
            return
        await asyncio.sleep(0)
    pytest.fail("mock worker did not stop within deterministic scheduling turns")


def _assert_no_residual_work(adapter: MockAgentAdapter) -> None:
    assert adapter.active_worker_count == 0
    assert _pending_background_tasks() == []


async def _interrupt_on_first_suspension(coro) -> None:
    """Start ``coro`` as a task and cancel its caller on the first loop turn."""

    task = asyncio.create_task(coro)
    asyncio.get_running_loop().call_soon(task.cancel)
    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.parametrize("control", ["cancel", "complete", "fail"])
def test_interrupted_settle_request_still_finishes_and_is_stable(control):
    async def scenario():
        adapter = MockAgentAdapter()
        try:
            info = await adapter.start(_task(f"TASK-INTERRUPT-{control}"))
            run_id = info.run_id

            if control == "cancel":
                operation = adapter.cancel(run_id)
                expected_status = AgentRunStatus.CANCELLED
                expected_log_marker = "cancelled requested"
                expected_stopped_marker = "status=CANCELLED"
            elif control == "complete":
                operation = adapter.complete(run_id, output="first output")
                expected_status = AgentRunStatus.SUCCEEDED
                expected_log_marker = "succeeded requested"
                expected_stopped_marker = "status=SUCCEEDED"
            else:
                operation = adapter.fail(run_id, error_message="first failure")
                expected_status = AgentRunStatus.FAILED
                expected_log_marker = "failed requested"
                expected_stopped_marker = "status=FAILED"

            # The adapter accepts the request, then the waiting caller is
            # cancelled before the shared worker has necessarily finished.
            await _interrupt_on_first_suspension(operation)
            await _drain_worker(adapter)

            assert await adapter.get_status(run_id) == expected_status
            settled = await adapter.get_run(run_id)
            assert settled.status == expected_status
            assert settled.finished_at is not None
            finished_at = settled.finished_at

            if control == "cancel":
                assert settled.error_message == "run cancelled"
                with pytest.raises(ResultUnavailableError):
                    await adapter.get_result(run_id)
            elif control == "complete":
                result = await adapter.get_result(run_id)
                assert result.status == AgentRunStatus.SUCCEEDED
                assert result.output == "first output"
                assert result.error_message is None
            else:
                result = await adapter.get_result(run_id)
                assert result.status == AgentRunStatus.FAILED
                assert result.output is None
                assert result.error_message == "first failure"

            logs_after_settle = await adapter.get_logs(run_id)
            assert len(logs_after_settle) == 3
            assert expected_log_marker in logs_after_settle[1]
            assert expected_stopped_marker in logs_after_settle[2]
            _assert_no_residual_work(adapter)

            # Repeating the same control and the competing controls must not
            # rewrite the first accepted outcome or append duplicate logs.
            if control == "cancel":
                again = await adapter.cancel(run_id)
                late_complete = await adapter.complete(run_id, output="late")
                late_fail = await adapter.fail(run_id, error_message="late")
                assert again.status == late_complete.status == late_fail.status == (
                    AgentRunStatus.CANCELLED
                )
                assert late_fail.finished_at == finished_at
            elif control == "complete":
                again = await adapter.complete(run_id, output="second output")
                late_cancel = await adapter.cancel(run_id)
                late_fail = await adapter.fail(run_id, error_message="late")
                assert again.status == late_cancel.status == late_fail.status == (
                    AgentRunStatus.SUCCEEDED
                )
                assert late_fail.finished_at == finished_at
                assert (await adapter.get_result(run_id)).output == "first output"
            else:
                again = await adapter.fail(run_id, error_message="second failure")
                late_cancel = await adapter.cancel(run_id)
                late_complete = await adapter.complete(run_id, output="late")
                assert again.status == late_cancel.status == late_complete.status == (
                    AgentRunStatus.FAILED
                )
                assert late_complete.finished_at == finished_at
                assert (await adapter.get_result(run_id)).error_message == (
                    "first failure"
                )

            assert await adapter.get_logs(run_id) == logs_after_settle
            _assert_no_residual_work(adapter)

            # Repeated close is a safe no-op once every worker has stopped.
            await adapter.close()
            await adapter.close()
            assert await adapter.get_status(run_id) == expected_status
            assert await adapter.get_logs(run_id) == logs_after_settle
            _assert_no_residual_work(adapter)
        finally:
            await adapter.close()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("first_control", "cancel_first"),
    [
        ("complete", True),
        ("complete", False),
        ("cancel", True),
        ("cancel", False),
    ],
)
def test_multiple_waiters_one_cancelled_keeps_first_outcome(
    first_control, cancel_first
):
    async def scenario():
        adapter = MockAgentAdapter()
        try:
            info = await adapter.start(
                _task(f"TASK-WAITERS-{first_control}-{cancel_first}")
            )
            run_id = info.run_id

            if first_control == "complete":
                first_coro = adapter.complete(run_id, output="first wins")
                second_coro = adapter.cancel(run_id)
                winner = "succeeded requested"
                expected_status = AgentRunStatus.SUCCEEDED
            else:
                first_coro = adapter.cancel(run_id)
                second_coro = adapter.complete(run_id, output="late output")
                winner = "cancelled requested"
                expected_status = AgentRunStatus.CANCELLED

            first = asyncio.create_task(first_coro)
            second = asyncio.create_task(second_coro)
            loop = asyncio.get_running_loop()

            if cancel_first:
                loop.call_soon(first.cancel)
                with pytest.raises(asyncio.CancelledError):
                    await first
                survivor_snapshot = await second
            else:
                # Cancel the second waiter before the first one's outcome is
                # consumed; the first request still wins and the survivor sees
                # the same terminal snapshot.
                loop.call_soon(second.cancel)
                first_snapshot = await first
                with pytest.raises(asyncio.CancelledError):
                    await second
                survivor_snapshot = first_snapshot

            await _drain_worker(adapter)
            assert survivor_snapshot.run_id == run_id
            assert survivor_snapshot.status == expected_status
            assert survivor_snapshot.finished_at is not None
            assert await adapter.get_status(run_id) == expected_status

            logs = await adapter.get_logs(run_id)
            assert len(logs) == 3
            assert winner in logs[1]
            # The losing request never added its own "requested" entry.
            loser = (
                "cancelled requested"
                if first_control == "complete"
                else "succeeded requested"
            )
            assert loser not in logs[1]

            if expected_status == AgentRunStatus.SUCCEEDED:
                result = await adapter.get_result(run_id)
                assert result.output == "first wins"
            else:
                with pytest.raises(ResultUnavailableError):
                    await adapter.get_result(run_id)

            await adapter.close()
            await adapter.close()
            assert await adapter.get_status(run_id) == expected_status
            assert await adapter.get_logs(run_id) == logs
            _assert_no_residual_work(adapter)
        finally:
            await adapter.close()

    asyncio.run(scenario())


def test_interrupted_close_preserves_existing_outcome_and_recloses():
    async def scenario():
        adapter = MockAgentAdapter()
        try:
            info = await adapter.start(_task("TASK-CLOSE-INTERRUPT"))
            run_id = info.run_id

            # Queue complete first, then close, then cancel close on its first
            # suspension. Both tasks start in deterministic creation order:
            # complete claims SUCCEEDED, and close begins waiting for that
            # worker before its caller is cancelled.
            complete_task = asyncio.create_task(
                adapter.complete(run_id, output="close must preserve this")
            )
            close_task = asyncio.create_task(adapter.close())
            asyncio.get_running_loop().call_soon(close_task.cancel)

            with pytest.raises(asyncio.CancelledError):
                await close_task
            await _drain_worker(adapter)

            completed = await complete_task
            assert completed.status == AgentRunStatus.SUCCEEDED
            assert completed.finished_at is not None
            finished_at = completed.finished_at

            assert await adapter.get_status(run_id) == AgentRunStatus.SUCCEEDED
            result = await adapter.get_result(run_id)
            assert result.status == AgentRunStatus.SUCCEEDED
            assert result.output == "close must preserve this"
            logs = await adapter.get_logs(run_id)
            assert len(logs) == 3
            assert "succeeded requested" in logs[1]
            _assert_no_residual_work(adapter)

            # Closing again, repeatedly, finishes cleanly without turning the
            # succeeded run into CANCELLED.
            await adapter.close()
            await adapter.close()
            assert await adapter.get_status(run_id) == AgentRunStatus.SUCCEEDED
            assert (await adapter.get_run(run_id)).finished_at == finished_at
            assert await adapter.get_logs(run_id) == logs
            assert (await adapter.get_result(run_id)).output == (
                "close must preserve this"
            )
            _assert_no_residual_work(adapter)
        finally:
            await adapter.close()

    asyncio.run(scenario())


def test_interrupted_wait_leaves_other_runs_isolated_and_no_residue():
    async def scenario():
        adapter = MockAgentAdapter()
        try:
            first = await adapter.start(_task("TASK-ISOLATED-A"))
            second = await adapter.start(_task("TASK-ISOLATED-B"))
            assert adapter.active_worker_count == 2

            # Cancel the caller waiting on run A while run B keeps working.
            await _interrupt_on_first_suspension(adapter.cancel(first.run_id))
            await _drain_worker(adapter, remaining=1)
            # A stopped, B is still alive and untouched.
            assert adapter.active_worker_count == 1
            assert await adapter.get_status(first.run_id) == AgentRunStatus.CANCELLED
            assert await adapter.get_status(second.run_id) == AgentRunStatus.RUNNING
            with pytest.raises(ResultUnavailableError):
                await adapter.get_result(first.run_id)

            # Run B can still be settled normally after A's cancelled waiter.
            completed = await adapter.complete(second.run_id, output="B output")
            assert completed.status == AgentRunStatus.SUCCEEDED
            assert (await adapter.get_result(second.run_id)).output == "B output"
            assert await adapter.get_status(first.run_id) == AgentRunStatus.CANCELLED

            first_logs = await adapter.get_logs(first.run_id)
            second_logs = await adapter.get_logs(second.run_id)
            assert len(first_logs) == 3
            assert len(second_logs) == 3
            assert "cancelled requested" in first_logs[1]
            assert "succeeded requested" in second_logs[1]
            assert first.run_id not in "".join(second_logs)
            assert second.run_id not in "".join(first_logs)
            _assert_no_residual_work(adapter)

            await adapter.close()
            await adapter.close()
            assert await adapter.get_status(first.run_id) == AgentRunStatus.CANCELLED
            assert await adapter.get_status(second.run_id) == AgentRunStatus.SUCCEEDED
            _assert_no_residual_work(adapter)
        finally:
            await adapter.close()

    asyncio.run(scenario())