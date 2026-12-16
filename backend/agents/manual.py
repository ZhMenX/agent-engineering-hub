"""Manual agent adapter skeleton (interface only).

The manual handoff workflow is implemented later (M0-09). In M0-05 every
operation raises :class:`AdapterNotImplementedError` and never fabricates a
successful run.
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


class ManualAgentAdapter(AgentAdapter):
    """Skeleton for manual/human handoff integration (later milestone)."""

    provider = Provider.MANUAL

    def _not_implemented(self, operation: str) -> AdapterNotImplementedError:
        return AdapterNotImplementedError(
            f"ManualAgentAdapter.{operation} is not implemented in M0-05; "
            "manual handoff is deferred to a later milestone"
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