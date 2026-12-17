# 项目背景

“agent协作”是 Agent Engineering Hub 的协作名称。项目面向个人开发者，目标是让多个 Agent 围绕明确的任务分工开发，并让人能检查修改、测试和验收依据。

后端使用 Python 3.12、FastAPI、SQLAlchemy、SQLite 和 Alembic。运行环境见 [README](../../README.md)。[整体架构](../architecture/agent-engineering-hub-architecture.md) 描述目标设计，[路线图](ROADMAP.md) 列出阶段规划。实际进度和排障记录属于本地记录，不随仓库发布。

| 关注点 | 代码入口 |
| --- | --- |
| API 与服务配置 | backend/main.py、backend/core/ |
| 任务、运行及证据的存储 | backend/models/、backend/repositories/、alembic/ |
| 异步适配器契约 | backend/agents/base.py |
| CLI 会话策略与进程调用 | backend/agents/context_runner.py、backend/agents/cli_transport.py |
