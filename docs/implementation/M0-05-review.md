# M0-05 验收记录

2026-12-16 · feature/m0-05-adapters · 初验 7c01c6d → 9747b48 · FIX-01 已复验通过

## FIX-01 复验结果

在 e89f115 的隔离副本加入 tests/unit/test_mock_cancellation.py，9 项均失败。修复在 _settle 和 close 两处使用 asyncio.shield 等待共享 worker，调用方仍可被取消，已接收的请求继续收尾。新测试覆盖三种终态、多等待者、关闭重试、其他运行隔离和协程清理。修复后全套 110 项通过，保留已有 Starlette 弃用警告。

CodeBuddy CLI 完成修复，豆包编写回归测试，Codex 独立运行前后对照和全套测试。CodeBuddy 报告未获得 pytest 执行权限，未计作独立测试通过。

变更限于 README、backend/agents 和测试。git diff --check 7c01c6d HEAD 通过。项目虚拟环境执行 python -m pytest -q，59 项通过，1 条已有 Starlette TestClient 弃用警告。两个真实适配器仅保留接口骨架，本次未调用 SDK 或真实模型。

独立测试同一任务的 90 次模拟运行，运行 ID 和会话 ID 各有 90 个不同值。并发请求成功、失败、取消各 30 次，结果符合预期，活动工作协程归零。

## M0-05-FIX-01 调用方取消导致运行状态无法收尾

在 Python 3.12 的异步函数中按以下顺序复现。

```python
import asyncio
from backend.agents import AgentRole, AgentTask, MockAgentAdapter

async def reproduce():
    adapter = MockAgentAdapter()
    run = await adapter.start(AgentTask("T", "demo", AgentRole.IMPLEMENTER))
    caller = asyncio.create_task(adapter.cancel(run.run_id))
    asyncio.get_running_loop().call_soon(caller.cancel)
    try:
        await caller
    except asyncio.CancelledError:
        pass
    print(await adapter.get_status(run.run_id), adapter.active_worker_count)
    await adapter.close()

asyncio.run(reproduce())
```

实测 RUNNING、0，重试 cancel 和 close 都抛出 CancelledError。mock.py 的 _settle 在第 213 行直接等待共享 worker，调用方被取消时取消信号传播到 worker，导致终态未写入。close 第 180 行也直接等待共享 worker。

修复应保留调用方正常的取消语义，同时保护已接收的终态请求。可考虑用 asyncio.shield 隔离共享 worker。覆盖 cancel、complete、fail 等待者中途被取消、多个等待者之一被取消，以及关闭中断后再次关闭。断言首次已接收的结果保持一致，重复取消和关闭可完成，其他运行不受影响，最终无残留工作协程。使用确定的调度顺序，避免依赖固定延时。
