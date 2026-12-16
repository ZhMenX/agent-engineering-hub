# Agent Engineering Hub — M0 阶段交接文档

| 项目 | 内容 |
| --- | --- |
| 生成日期 | 2026-12-16（GMT+8） |
| 工作区 | `D:\Work\CompanyGit\ai` |
| 当前分支 | `feature/m0-04-persistence` |
| 当前 HEAD | `6502dfc7cd39ec4017dbc532ebd00657499bbbfb` |
| 当前状态 | M0-04 已实现并提交；独立复核结论为 **“需修复后复验”**；`M0-04-FIX-01` 尚未执行 |
| 下一步 | 先完成 M0-04-FIX-01 并通过复验；未获授权不得进入 M0-05 |
| 文档说明 | `docs/` 当前未纳入 Git（未跟踪）；本文件为新增交接文件，未修改既有文档 |

> 本交接文档描述 6502dfc 时的工程状态。执行任何修复或后续任务前，请先阅读 `docs/implementation/` 下的任务合同和复核记录，并以最新指令为准。

## 1. M0 里程碑状态

| 任务 | 提交/产物 | 状态 |
| --- | --- | --- |
| M0-01 仓库与环境调查 | `docs/implementation/m0-environment-audit.md` | 已完成 |
| M0-02 官方 SDK 可行性验证 | `docs/implementation/m0-sdk-feasibility.md` | 已完成（仅文档/静态核对；真实安装、运行、权限、恢复、取消均 NOT_RUN） |
| M0-03 Python 基础工程 | `9248921`，复核见 `docs/implementation/M0-03-review.md` | 已完成并验收 |
| M0-03-FIX-01 测试隔离修复 | `6ece5ed` | 已完成并验收；M0-04 的基线提交 |
| M0-04 SQLite 数据模型 | `6502dfc`，复核见 `docs/implementation/M0-04-review.md` | 已实现并提交；**复核需修复后复验，尚未验收** |
| M0-04-FIX-01 | 尚未开始 | 待授权执行（见第 7 节） |
| M0-05 至 M0-12 | — | 未开始（NOT_RUN） |

`main` 仍停在 `3ea2041`（`Initial commit`）。所有 M0 工作都在 feature 分支上，且没有推送远程。后续分支必须从已验收的 M0 commit 创建，不能从 `main` 直接开工。

## 2. 必读文档

- 架构：`docs/architecture/agent-engineering-hub-architecture.md`（V1.1）
- 任务合同：`docs/implementation/M0-task-breakdown.md`
- M0-01/M0-02 复核与实施边界：`docs/implementation/M0-review.md`
- M0-03 验收与测试隔离要求：`docs/implementation/M0-03-review.md`
- **M0-04 复核（当前阻塞项来源）**：`docs/implementation/M0-04-review.md`
- 运行说明：根目录 `README.md`

## 3. Git 状态与提交链

```text
3ea2041  main, origin/main              Initial commit
9248921  feature/m0-03-bootstrap        M0-03 Python 基础工程
6ece5ed  feature/m0-03-bootstrap        M0-03-FIX-01 测试隔离修复
6502dfc  feature/m0-04-persistence      M0-04 SQLite 数据模型（当前 HEAD）
```

当前工作区除未跟踪的 `docs/` 外没有未提交改动；本地 `.venv/`、`data/`、`logs/` 均被 `.gitignore` 忽略，**不得提交**。本交接文档同样位于未跟踪的 `docs/` 目录。

## 4. 环境与快速启动

已确认环境：

- Windows 11 x64；Python **3.12.15**（项目独立 `.venv`）；uv **0.12.23**
- 关键依赖：FastAPI 0.168.1、Pydantic 2.14.4、pydantic-settings 2.16.4、SQLAlchemy 2.1.10、Alembic 1.20.1、uvicorn 0.57.0、pytest 9.2.0
- 当前会话中 `uv` 不在 PATH；使用环境变量定位，不要硬编码用户目录到代码或配置：

```powershell
$uv = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
& $uv --version
```

在仓库根目录安装、初始化、启动与测试：

```powershell
$uv = Join-Path $env:USERPROFILE '.local\bin\uv.exe'

& $uv venv --python 3.12
& $uv sync --locked
& $uv run python -m backend.db.init_db

# 启动后端
& $uv run uvicorn backend.main:app --host 127.0.0.1 --port 8000
# 另一个终端
Invoke-RestMethod http://127.0.0.1:8000/api/health

# 测试
& $uv run pytest
```

`README.md` 中也记录了等价命令。若 `uv` 已在 PATH 中，可直接使用 `uv ...`。

## 5. 配置

配置来自环境变量或仓库根目录本地 `.env`（不入库），前缀 `AEH_`：

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `AEH_APP_NAME` | `agent-engineering-hub` | 服务名称 |
| `AEH_ENVIRONMENT` | `development` | `development` / `test` / `production` |
| `AEH_HOST` | `127.0.0.1` | 监听地址 |
| `AEH_PORT` | `8000` | 监听端口 |
| `AEH_LOG_LEVEL` | `INFO` | 日志级别 |
| `AEH_LOG_DIR` | `logs` | JSON 日志目录（同时输出 stdout 和 `logs/app.jsonl`） |
| `AEH_DATABASE_URL` | `sqlite:///data/agent_engineering_hub.db` | SQLite 数据库 URL |

测试通过 `tests/conftest.py` 中的 autouse fixture 隔离外部 `AEH_*` 环境变量，并使用 `tmp_path` 下的临时文件数据库，不触碰默认数据库。应用模块导入和 FastAPI 启动不会自动创建/修改数据库；需要显式执行初始化或迁移命令。

## 6. 工程结构与约定

```text
backend/
├── main.py                 FastAPI 应用工厂、lifespan、启动入口
├── api/routes/health.py    GET /api/health
├── core/                   配置、JSON 日志、统一异常与错误响应
├── db/                     SQLAlchemy 基础、UTC 类型、引擎、Session、迁移、初始化
├── models/                 六张表 ORM 模型与状态枚举
├── repositories/           基础数据访问层
└── schemas/                Pydantic 响应模型
alembic.ini
alembic/
├── env.py
└── versions/0001_initial_schema.py
tests/
├── conftest.py             测试隔离与临时文件数据库 fixture
├── unit/                   配置、日志、异常处理
└── integration/            健康检查、迁移、持久化
```

关键约定：

- **同步 SQLAlchemy 2.x**：M0 阶段不引入异步数据库驱动。
- **UTC**：所有时间字段由 `backend/db/types.py` 的 `UTCDateTime` 归一化；写入必须带时区，读取返回带 UTC 时区的 `datetime`。
- **SQLite**：每个应用引擎连接执行 `PRAGMA foreign_keys=ON` 和 `PRAGMA journal_mode=WAL`；WAL 是文件级持久设置。原生 `sqlite3` 直连默认不启用外键，外部工具需自行开启。
- **迁移**：只使用 Alembic，不使用 `create_all`。修改模型后生成新迁移，检查并提交 `alembic/versions/`。初始化命令 `uv run python -m backend.db.init_db` 可重复执行。当前初始迁移为 `0001_initial_schema`。
- **Session 生命周期**：`backend/db/session.py` 的 `Database.session()` 成功提交、失败回滚、始终关闭；`Database.dispose()` 释放引擎。Repository 只执行 `flush`，事务由调用方 Session 上下文控制。
- **状态更新边界**：`TaskRepository.update_status()` 是任务状态更新的统一入口，在同一事务内写入任务状态和 `task.status_changed` 事件；后续 M0-07 状态机应通过该边界接入，而不是直接改 ORM 字段。
- **事件顺序**：`task_events.sequence_no` 按任务递增，并有 `(task_id, sequence_no)` 唯一约束。
- **枚举约束**：任务、Run、审批、工作区状态同时有 Python 枚举和数据库 CHECK 约束；新增状态值必须配套新迁移。

六张表要点：

| 表 | 关键字段与关系 |
| --- | --- |
| `tasks` | `id` 主键、`title`、`description`、`status`、`created_at`、`updated_at` |
| `agent_runs` | `run_id` 唯一；`task_id` → `tasks.id`（CASCADE）；`agent_type`、`sdk_session_id`、`dsh_home`、`workspace_path`、`status`、起止时间、`error_message`、`final_result`(JSON)；一个 Task 可对应多个 Run |
| `task_events` | `task_id` → `tasks.id`（CASCADE）；`run_id` → `agent_runs.run_id`（可空）；`event_type`、`payload`(JSON)、`sequence_no`；`(task_id, sequence_no)` 唯一 |
| `artifacts` | `task_id` → `tasks.id`（CASCADE）；`run_id` → `agent_runs.run_id`（可空）；`artifact_type`、`file_path`、`sha256` |
| `approvals` | `task_id` → `tasks.id`（CASCADE）；`request`、`status`、`decision_comment`、`requested_at`、`decided_at` |
| `workspaces` | `task_id` → `tasks.id`（CASCADE）；`workspace_path` 唯一；`git_branch`、`base_commit`、`status` |

`task_id`、`run_id`、`sdk_session_id` 语义严格分离：Task 是业务任务，Run 是一次执行，Session 是 Agent 侧会话。

## 7. 当前阻塞项：M0-04-FIX-01

独立复核（`docs/implementation/M0-04-review.md`）结论为 **“需修复后复验”**，必须在 `feature/m0-04-persistence` 上从 `6502dfc` 继续修复。复核确认了 30 项测试通过，但发现以下问题：

### 7.1 事件和产物允许跨任务引用 Run（阻断）

当前 `task_events.run_id` 和 `artifacts.run_id` 各自只有指向 `agent_runs.run_id` 的独立外键，没有约束非空 `run_id` 必须属于同一 `task_id`。结果是任务 B 的事件/产物可以引用任务 A 的 Run，且数据库层不会拒绝。

复核要求：

- 在**数据库层**约束非空 `run_id` 必须属于同一 `task_id`，同时允许仅关联任务（`run_id` 为空）的记录；覆盖直接 SQL 写入、更新和 Repository 路径，不能只做创建时的应用层检查。
- 保留 `run_id` 的全局唯一性。若使用复合外键，需避免 `ON DELETE SET NULL` 连带清空非空 `task_id`；明确并测试删除语义，确保事件和产物历史保留。
- 通过**后续 Alembic 迁移**兼容已有 `0001` 数据库；测试带已有合法记录的升级以及全新初始化；对已有错配数据必须明确报错，不能静默删除或错误重绑。
- 验证跨任务的事件、产物和状态变更全部被拒绝，失败后任务状态和事件数量不变；同任务引用及空 `run_id` 正常。

复核给出的复现要点：创建 A、B 两个任务，为 A 创建 Run `RA`；调用 `TaskRepository.update_status` 将 B 更新为 `READY_FOR_PLAN` 并传入 `run_id=RA`，再通过 `ArtifactRepository.create` 将 B 的产物关联 `RA`。当前提交和重连后两张表都会保留 `(B, RA)`，而 `PRAGMA foreign_key_check` 仍为空。

### 7.2 旧会话可写出不连续的状态历史（阻断）

复核复现：独立文件库中创建任务 C；会话 S1 读取 C 后持有该 ORM 对象；会话 S2 把 C 更新为 `READY_FOR_PLAN` 并提交；随后 S1 调用 `update_status` 把 C 改成 `PLANNING` 并提交。重连后事件链为 `DRAFT → READY_FOR_PLAN` 和 `DRAFT → PLANNING`，第二条的 `from_status` 已过期。

复核要求：

- 在**数据库写入时**检查版本或预期状态，冲突时明确报错并回滚；不能只刷新 ORM 缓存。冲突后重新读取再重试，确保事件链连续且不重复。
- 状态变更与事件写入仍在同一事务内。
- 用两个独立 Session 和临时文件数据库覆盖上述顺序：旧写入被拒绝、无虚假事件，重试后第二条事件为 `READY_FOR_PLAN → PLANNING`。
- 不需要实现完整状态机。

### 7.3 其他清理与约束

- 清理 `alembic/versions/0001_initial_schema.py` 第 4 行行尾空格（`Revises: `），不改变既有迁移逻辑；当前 `git diff --check 6ece5ed` 会报告该处。
- 复核允许修改：`backend/models`、`backend/db`、`backend/repositories`、`alembic/versions`、`tests` 及必要的 README 说明；保留未跟踪的 `docs`；禁止改动真实数据库、推送、合并或进入 M0-05。
- 修复完成后需运行全部测试、临时库升级（包含带已有合法记录从 `0001` 升级与全新初始化）、`alembic check`、`git diff --check 6ece5ed`，然后独立提交等待复验。
- 新增约束/迁移必须按第 7.1 节兼容现有数据库；不要把 `0001` 改成不兼容的破坏式迁移。

## 8. 6502dfc 基线验证结果

- `uv sync --locked`：成功（当前环境 30 个包与锁文件一致；全新环境安装 NOT_RUN）。
- `.venv\Scripts\python.exe -m pytest -v`：**30 passed, 1 warning**（1 条 FastAPI/Starlette 关于 `TestClient` 使用 `httpx` 的弃用警告）。
- 测试覆盖：M0-03 原有测试与回归（健康检查 3 项、配置 3 项、异常处理 3 项、日志 1 项，共 10 项），以及迁移（4 项）和持久化/事务/约束（16 项）测试；数据库测试全部使用临时文件数据库。
- 初始化命令连续执行两次：`uv run python -m backend.db.init_db`，两次 `exit_code=0`；`alembic current` 为 `0001_initial_schema (head)`；`alembic check` 输出 `No new upgrade operations detected.`。
- 服务启动后 `GET /api/health`：HTTP 200，`{"status":"ok","service":"agent-engineering-hub","version":"0.1.0"}`。
- 持久化验证：dispose 后新建 `Database` 重连，任务、Run（含 `sdk_session_id`）、事件均可读；WAL 模式重连后保持 `wal`；应用引擎新连接 `PRAGMA foreign_keys=1`；事务异常时回滚；状态与事件同事务提交/回滚。
- 导入副作用验证：全新进程导入 `backend.main`、`backend.db.init_db`、`backend.repositories` 后未创建数据库文件。
- 外部 `AEH_*` 环境变量隔离复核：设置 `AEH_APP_NAME=audit-example` 与 `AEH_DATABASE_URL` 指向不应使用的文件后，仍为 30 passed，且外部指定数据库文件未被创建。

注意：以上验证通过不代表 M0-04 已验收；第 7 节的两个复核问题仍待修复。

## 9. 已知问题与风险

1. **M0-04 复核的两个阻断问题尚未修复**（跨任务 Run 引用、旧 Session 状态覆盖），见第 7 节。
2. **测试警告**：Starlette/FastAPI `TestClient` 搭配 `httpx` 的弃用警告仍存在；属于第三方依赖提示，未升级依赖。
3. **SQLite 并发**：单写者模型；`sequence_no` 的当前分配方式及高并发下的事务竞争未压测（NOT_RUN）。M0-04-FIX-01 的乐观并发修复需一并考虑事件链连续性。
4. **外键 pragma**：`PRAGMA foreign_keys=ON` 按连接生效；只有应用 `create_db_engine` 创建的连接保证开启，原生 `sqlite3` 直连需自行开启。
5. **迁移不自动执行**：启动应用不会运行迁移；部署/运行前需显式执行初始化或 `alembic upgrade head`。
6. **迁移与业务类型耦合**：`0001_initial_schema.py` 导入了 `backend.db.types.UTCDateTime`；后续移动该类型路径时需保证历史迁移可执行。
7. **Windows 环境细节**：全局 `core.autocrlf=true` 导致 Git 出现 LF→CRLF 提示；目前没有 `.gitattributes`。另外，本机工作区曾出现 Windows 文件权限不足导致沙箱授权失败，已通过诊断脚本补足当前用户完全控制权限；备份和报告在 `D:\Work\CompanyGit\acl-recovery\`，不属于项目内容。
8. **uv 不在当前 PATH**：需使用用户级 uv 的完整路径或将其加入 PATH；代码中不得硬编码用户目录。
9. **M0-05 及以后未实现**：Agent 适配器、Harness SDK 接入、调度器、完整状态机、Git Worktree、业务 API、前端均为 NOT_RUN。M0-02 已静态确认官方 SDK 是同步 API、无公开 cancel 方法、`sdk-minimal` profile 固定 `danger-full-access` 等边界；M0-06 需真实 API Key，当前环境未确认可用且未执行真实调用。
10. **docs 未跟踪**：`docs/` 在 Git 中处于未跟踪状态，提交任何任务时都不要意外包含或破坏这些文档，除非任务方明确要求。

## 10. 下一步建议

1. 按 `docs/implementation/M0-04-review.md` 执行 **M0-04-FIX-01**：在 `feature/m0-04-persistence` 上基于 `6502dfc` 修复第 7 节两个阻断问题和行尾空格。
2. 修复后提交独立 commit，输出变更摘要、迁移兼容性、测试结果与未验证项，等待复验；**复核通过前不要开始 M0-05**。
3. M0-04 验收后，再按任务依赖从新的验收 commit 创建 M0-05 分支。后续任务分别授权，不要把多个任务混在一个提交中。
4. 继续遵守：不直接提交 `main`、不推送远程、不合并/删除已有分支、不修改 docs 合同、不提交 `.venv`/`data`/`logs`/数据库文件/密钥、不调用真实 Agent/模型 API（除非任务明确授权并完成 M0-06 的前置验证）。

## 11. 证据与文件索引

复核文档：

- `docs/implementation/M0-04-review.md` — 当前阻塞项与修复单
- `docs/implementation/M0-03-review.md` — M0-03 验收与测试隔离要求
- `docs/implementation/M0-review.md` — M0-01/M0-02 复核与边界

工程文件：

- `README.md` — 安装、启动、迁移、初始化和测试说明
- `pyproject.toml`、`uv.lock` — 依赖与锁定版本
- `alembic/versions/0001_initial_schema.py` — 初始迁移（含复核指出的第 4 行行尾空格）
- `backend/db/`、`backend/models/`、`backend/repositories/` — 持久化实现

本地验证证据（均被 Git 忽略，仅存在于当前工作区）：

- `logs/m0-04-evidence/pytest-final.txt` — 30 项测试完整输出
- `logs/m0-04-evidence/pytest-external-env.txt` — 外部 `AEH_*` 隔离测试
- `logs/m0-04-evidence/init-db-clean.txt` — 初始化与 Alembic current/check
- `logs/m0-04-evidence/alembic-upgrade-head.txt`
- `logs/m0-04-evidence/health-check.txt`
- `logs/m0-04-evidence/git-diff.patch` — M0-04 完整补丁
- `logs/m0-04-evidence/summary.txt`
- `logs/m0-04-evidence/uv-sync-locked.txt`

本地 M0-03 证据位于 `logs/m0-03-evidence/` 和 `logs/m0-03-fix-01-evidence/`，同样未纳入 Git。默认数据库文件位于 `data/agent_engineering_hub.db`（本地已初始化，未提交）。
