# Agent Engineering Hub

Agent Engineering Hub 是一个面向个人开发者的多 Agent 工程协作系统。当前仓库处于 M0 阶段，包含 Python 后端基础工程与 SQLite 任务持久化基础。

## 环境要求

- Windows 10/11 x64
- Python 3.12.x
- [uv](https://docs.astral.sh/uv/)（用户级安装即可，无需管理员权限）

确认工具可用：

```powershell
uv --version
uv python find 3.12
```

若 `uv` 不在 PATH 中，请使用其完整路径，或把用户级 uv 安装目录加入 PATH。

## 安装依赖

在仓库根目录执行：

```powershell
uv venv --python 3.12
uv sync --locked
```

上述命令会创建项目独立虚拟环境 `.venv` 并按照 `uv.lock` 安装锁定依赖。若本机尚无 Python 3.12，可先执行 `uv python install 3.12`。

## 启动后端

```powershell
uv run uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

也可以使用模块入口（host/port 由配置决定）：

```powershell
uv run python -m backend.main
```

## 健康检查

服务启动后在另一个终端执行：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
```

预期返回：

```json
{"status":"ok","service":"agent-engineering-hub","version":"0.1.0"}
```

## 运行测试

```powershell
uv run pytest
```

## 数据库（SQLite）

M0 阶段使用同步 SQLAlchemy 2.x 与 SQLite。默认数据库文件为 `data/agent_engineering_hub.db`，可通过 `AEH_DATABASE_URL` 配置；数据库文件与本地运行数据不入库。

首次初始化或升级到最新迁移（可重复执行）：

```powershell
uv run python -m backend.db.init_db
```

等价的 Alembic 命令：

```powershell
uv run alembic upgrade head
uv run alembic current
```

初始化命令会自动创建 SQLite 目录并启用 SQLite 文件的外键约束与 WAL 模式；测试使用独立的临时文件数据库，不会接触默认数据库。所有时间字段按 UTC 存储，读取为带 UTC 时区的 `datetime`。

主要表：

| 表 | 用途 |
| --- | --- |
| `tasks` | 任务基本信息、状态、创建及更新时间 |
| `agent_runs` | Agent 执行记录，`run_id` 唯一，一个任务可对应多个 Run，保存 `sdk_session_id`、`dsh_home`、`workspace_path`、状态与结果 |
| `task_events` | 任务事件，按任务内 `sequence_no` 保证顺序，可关联 `run_id` |
| `artifacts` | 任务产物/证据，记录类型、文件路径、哈希及关联 Run |
| `approvals` | 审批请求、审批状态、审批意见及时间 |
| `workspaces` | 任务工作区路径、Git 分支、基线 Commit 及状态 |

数据访问通过 `backend/repositories/` 中的 Repository 与 `backend/db/session.py` 的 `Database.session()` 事务上下文完成。任务状态必须通过 `TaskRepository.update_status()` 更新，该方法在同一事务内写入对应任务事件，并通过 `tasks.version` 做乐观并发校验：使用过期状态写入会抛出 `StatusConflictError` 并回滚，调用方需重新读取任务后重试。后续状态机应在该边界接入。

数据完整性约束：

- `task_events.run_id` 与 `artifacts.run_id` 为空时只关联任务；非空时通过复合外键 `(run_id, task_id)` 约束必须属于同一任务，跨任务引用在数据库层被拒绝（`alembic/versions/0002_run_task_consistency.py`）。
- 已被事件或产物引用的 Run 不能单独删除（避免历史丢失）；删除任务时相关事件、产物与 Run 级联删除。

## 配置

配置通过环境变量或仓库根目录下本地 `.env` 文件（不入库）提供，前缀为 `AEH_`。

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `AEH_APP_NAME` | `agent-engineering-hub` | 服务名称 |
| `AEH_ENVIRONMENT` | `development` | `development` / `test` / `production` |
| `AEH_HOST` | `127.0.0.1` | 监听地址 |
| `AEH_PORT` | `8000` | 监听端口（1-65535） |
| `AEH_LOG_LEVEL` | `INFO` | `DEBUG` / `INFO` / `WARNING` / `ERROR` / `CRITICAL` |
| `AEH_LOG_DIR` | `logs` | 日志目录 |
| `AEH_DATABASE_URL` | `sqlite:///data/agent_engineering_hub.db` | SQLite 数据库 URL |

日志同时输出到标准输出和 `logs/app.jsonl`（每行一条 JSON）。不要把密钥写入代码、`.env` 以外的文件或提交到 Git。

## 错误响应

统一错误格式：

```json
{"error":{"code":"ERROR_CODE","message":"...","details":null}}
```

## 项目结构

```text
backend/
├── api/routes/        API 路由（当前仅健康检查）
├── core/              配置、日志、异常处理
├── db/                引擎、Session、UTC 类型、迁移初始化
├── models/            SQLAlchemy 六张表模型
├── repositories/      基础数据访问层
├── schemas/           Pydantic 响应模型
└── main.py            FastAPI 应用工厂与启动入口
alembic/               Alembic 环境与迁移脚本
tests/
├── unit/              配置、日志、异常处理测试
└── integration/       健康检查、迁移与持久化测试
```

当前范围包含后端基础工程与 SQLite 任务持久化基础。不包含 Agent 适配器、Harness SDK 接入、调度器、完整任务状态机、业务 API 及前端。
