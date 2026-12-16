# M0-05 统一 Agent 适配器

执行者为 DeepSeek Harness。仅读取架构文档第 5.3、5.4 节、M0-task-breakdown.md 的全局规则与 M0-05、M0-review.md 和 M0-04-review.md 中与本任务相关的约定即可。

## 基线与范围

在当前工作区核实 HEAD 为 7c01c6d，从该提交新建 feature/m0-05-adapters 分支。保留未跟踪的 docs 和其他本地文件。仅修改 backend/agents/、tests/ 和必要的 README.md。沿用现有 Python 3.12、uv、pytest 和 AgentRunStatus。可用 asyncio.run 测试异步接口，无需新依赖。

## 实现

1. 建立 AgentAdapter 异步契约，包含 start(task)、get_status(run_id)、get_result(run_id)、cancel(run_id)。明确类型、返回值和异常。区分 Provider、角色、模型、工作区、task_id、run_id、session_id。使用 Hub 侧生成的独立 run_id，不用 SDK 会话标识代替。
2. 实现 MockAgentAdapter，在内存独立维护每次模拟执行的状态、结果和日志。启动后能查询、完成或取消。支持可控成功、失败、取消路径。同一任务多次运行互不覆盖。取消须等待模拟工作停止，重复取消不改变既有终态。明确未知运行、结果未就绪的行为。
3. DeepSeekHarnessAdapter 和 ManualAgentAdapter 只实现接口骨架。未实现操作显式报错，不得伪造成功。不得启动真实 Agent、安装 SDK、读取密钥或发起模型调用。
4. 不改数据库和迁移，不实现调度器、业务 API、前端或完整任务状态机。Mock 结果明确标识为模拟。

## 验收与交付

使用可控同步信号测试运行中状态和取消，避免依靠固定延时判断。覆盖成功、失败、重复取消、完成后取消、未知 ID、未就绪结果、同任务多次运行互不干扰、骨架显式报错。检查无遗留异步任务。

运行全部 pytest 和 git diff --check 7c01c6d，保留原 45 项测试。独立提交，返回任务编号、提交号、变更清单与 Git Diff、接口示例、执行命令、实际结果、证据和遗留风险。未执行项标 NOT_RUN。不得合并或推送。完成后停止等待审核，不进入 M0-06。
