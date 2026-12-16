# agent协作 · 仓库协作约定

从 [项目背景](docs/memory/PROJECT.md) 和 [当前状态](docs/memory/STATUS.md) 开始。已收到本轮注入的同版内容时无需重复读取。先核对当前任务、工作目录与已有修改，再按需查阅相关设计和代码。

- 当前优先完成项目。豆包主写代码，WorkBuddy 辅助测试验证，Codex 负责架构、验收和记忆维护。迭代时再细分职责。CodeBuddy CLI 与 WorkBuddy 的执行记录分别标注。
- 按 [开发约定](docs/memory/CONVENTIONS.md) 交付。保留其他人的修改。发现接口冲突或需要越过任务范围时，先报告影响。
- 查阅 [路线图](docs/memory/ROADMAP.md)、[决策记录](docs/decisions/README.md) 和 [排障记录](docs/memory/LESSONS.md)。历史计划和交接摘要都可能过期，遇到冲突以当前用户要求、代码和可复验结果为准。
- 每次验收后由 Codex 更新状态。影响后续任务的设计变更记入决策，能重复验证的故障记入排障记录。执行者在报告中提出更新建议，避免并发覆盖。
- 共享资料会随任务发给执行模型。只写可共享的工程事实，禁止写入凭据、账号信息、私人对话、原始日志和会话标识。

## 豆包与 CodeBuddy 会话调度

- 所有任务统一通过 `python -m backend.agents.context_runner <doubao|codebuddy> <task_id> "任务说明"` 派发，不直接调用厂商 CLI 发起对话。
- 同一任务固定工作目录、执行端和 task_id，自动续接该执行端的会话。继续开发、测试失败重试、审查返修和补漏都沿用原 ID。两端分别维护会话。
- 仅独立任务使用新 ID。达到阈值时由 context_runner 自动交接和轮换。续接异常时先用原参数将任务说明换成 `--status` 排查，不换 ID 重开。
