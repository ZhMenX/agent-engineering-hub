"""DeepSeek Harness adapter skeleton (interface only; real SDK work is M0-06).

This module intentionally does not import any SDK, read environment variables or
API keys, touch the filesystem, or start a real agent. Every operation raises
:class:`AdapterNotImplementedError` until M0-06 implements it.
"""

from __future__ import annotations

from backend.agents.base import (
    AdapterNotImplementedError,
    AgentAdapter,
    AgentResult,
    AgentRunInfo,
    AgentTask,
    Provider,
)
from backend.models.enums import AgentRunStatus


class DeepSeekHarnessAdapter(AgentAdapter):
    """Skeleton for programmatic DeepSeek Harness integration (M0-06).

    Configuration fields are stored only as inert attributes; no validation
    against the environment or SDK takes place in M0-05.
    """

    provider = Provider.DEEPSEEK_HARNESS

    def __init__(
        self,
        *,
        model: str | None = None,
        dsh_home: str | None = None,
    ) -> None:
        self._model = model
        self._dsh_home = dsh_home

    @property
    def model(self) -> str | None:
        return self._model

    @property
    def dsh_home(self) -> str | None:
        return self._dsh_home

    def _not_implemented(self, operation: str) -> AdapterNotImplementedError:
        return AdapterNotImplementedError(
            f"DeepSeekHarnessAdapter.{operation} is not implemented in M0-05; "
            "real SDK integration is deferred to M0-06"
        )

    async def start(self, task: AgentTask) -> AgentRunInfo:
        raise self._not_implemented("start")

    async def get_status(self, run_id: str) -> AgentRunStatus:
        raise self._not_implemented("get_status")

    async def get_result(self, run_id: str) -> AgentResult:
        raise self._not_implemented("get_result")

    async def cancel(self, run_id: str) -> AgentRunInfo:
        raise self._not_implemented("cancel")

    async def get_run(self, run_id: str) -> AgentRunInfo:
        raise self._not_implemented("get_run")

    async def get_logs(self, run_id: str) -> list[str]:
        raise self._not_implemented("get_logs")