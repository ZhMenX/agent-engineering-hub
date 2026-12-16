# Agent Engineering Hub

## 整体技术架构设计

> 当前执行架构采用 Codex → context_runner → cli_transport → 豆包或 CodeBuddy。已取消独立 Harness SDK 接入。下文 V1.1 的 Harness 方案仅作历史参考，冲突处以[当前决策](../decisions/README.md)为准。

版本：V1.1（2026-12-16 调查复核）
阶段：M0  
项目：agent-engineering-hub  
仓库：ZhMenX/agent-engineering-hub  
目标环境：Windows x64  
设计日期：2026-12-16

---

# 1. 项目定位

Agent Engineering Hub 是一个面向个人开发者的多 Agent 工程协作系统。

目标不是重新开发一个 AI 编程软件，而是打通不同 Agent 软件之间的任务交接、工程执行、结果回传和质量验收。

核心目标：

用户提交业务需求后，系统能够组织不同 Agent 完成：

1. 项目调查。

2. 技术方案决策。

3. 任务拆解。

4. 代码实施。

5. 自动测试。

6. 代码审查。

7. 问题返工。

8. 最终交付。

最终实现：

用户负责业务，Agent 负责工程，Hub 负责协作和管理。

# 2. 核心设计原则

## 2.1 独立软件运行

不要求所有 Agent 使用同一个软件。

允许：

- WorkBuddy 独立运行。

- DeepSeek Harness 独立运行。

- 后续接入 Codex 或其他 Agent。

Hub 负责统一管理任务，而不是取代 Agent 自身的运行环境。

## 2.2 决策与执行分离

明确两种角色：

Planner Agent：

- 分析需求。

- 调查项目。

- 制定技术方案。

- 拆解任务。

- 确定验收标准。

Implementer Agent：

- 阅读决策合同。

- 修改代码。

- 编写 SQL。

- 执行测试。

- 提交执行报告。

实施 Agent 不得擅自修改已经确认的业务口径和技术决策。

## 2.3 任务合同优先

Agent 之间不依赖聊天记录传递上下文。

统一通过结构化文件交接：

- requirement.md

- decision.md

- implementation-report.md

- review-report.md

## 2.4 证据驱动

任何关键结论都必须有证据。

例如：

- 源码文件和方法。

- SQL 查询结果。

- Git Diff。

- 测试执行结果。

- 数据库结构。

- 实际运行日志。

不能只根据 Agent 自己的文字报告判定任务成功。

## 2.5 可替换性

Hub 不允许将业务逻辑绑定到某一个模型或 Agent 软件。

所有 Agent 必须经过统一 Adapter 接口接入。

未来可以增加：

- Codex

- Claude Code

- WorkBuddy

- DeepSeek Harness

- 其他兼容 Agent

# 3. Agent 角色体系

## 3.1 用户：业务负责人

负责：

- 提供业务需求。

- 确定指标口径。

- 提供业务事实。

- 确认重大架构决策。

- 批准高风险操作。

- 最终业务验收。

## 3.2 Planner Agent：技术负责人

负责：

- 调查现有项目。

- 分析业务流程。

- 分析数据库及中台元数据。

- 识别技术阻碍。

- 制定实现方案。

- 输出实施任务合同。

当前开发阶段使用 WorkBuddy 辅助调查、方案核对和独立审查。

长期通过统一 PlannerAdapter 接入可程序化控制的 Agent。

注意：在没有经过验证的官方 API、CLI 或其他稳定接口前，不允许通过脆弱的桌面 UI 自动化假装实现 WorkBuddy 自动调度。

## 3.3 Implementer Agent：实施工程师

当前使用 DeepSeek Harness。

负责：

- 数据库结构变更脚本。

- SQL 编写。

- Java 代码开发。

- Python 调度代码开发。

- 单元测试和集成测试。

- 修复审查反馈。

实施必须遵循决策合同。

## 3.4 Hub：协作调度中心

负责：

- 创建任务。

- 管理任务状态。

- 分配 Agent。

- 生成任务上下文。

- 管理工作区。

- 收集 Agent 执行结果。

- 运行测试。

- 保存证据。

- 控制返工。

- 记录完整执行历史。

# 4. 整体架构

采用分层架构。

## 4.1 系统结构

```
                 用户
                  |
             需求提交入口
                  |
          Agent Engineering Hub
                  |
       +----------+----------+
       |          |          |
    Task       Context     Policy
   Manager     Manager    Manager
       |          |          |
       +----------+----------+
                  |
            Orchestrator
                  |
       +----------+----------+
       |                     |
  Planner Adapter      Implementer Adapter
       |                     |
  WorkBuddy/manual       DeepSeek Harness
       |                     |
       +----------+----------+
                  |
             Workspace
                  |
             Git Worktree
                  |
          Test & Verification
                  |
           Review & Report
                  |
               用户
```

## 4.2 技术栈

| 模块           | 技术                          |
| ------------ | --------------------------- |
| 后端           | Python 3.12.x（项目独立虚拟环境） |
| API          | FastAPI                     |
| 数据校验         | Pydantic                    |
| ORM          | SQLAlchemy 2.x              |
| 数据库          | SQLite                      |
| 数据库迁移        | Alembic                     |
| Agent 接入     | Adapter 模式                  |
| DeepSeek 接入  | DeepSeek Harness Python SDK |
| WorkBuddy 接入 | 第一阶段文件交接                    |
| 项目隔离         | Git Worktree                |
| 日志           | Python logging + JSONL      |
| 前端           | Vue 3 + Element Plus        |
| 测试           | pytest                      |

第一阶段优先实现后端，前端不作为 M0 的阻塞项。

# 5. 核心模块设计

## 5.1 Task Manager

负责任务生命周期。

主要功能：

- 创建任务。

- 查询任务。

- 更新任务状态。

- 管理任务依赖。

- 管理返工次数。

- 取消任务。

- 恢复中断任务。

## 5.2 Orchestrator

系统核心。

负责：

1. 接收需求。

2. 判断需求是否完整。

3. 请求 Planner 生成决策。

4. 校验决策合同。

5. 创建独立工作区。

6. 启动 Implementer。

7. 收集执行结果。

8. 执行自动测试。

9. 请求 Review。

10. 不通过则生成返工任务。

11. 通过则生成待验收版本。

## 5.3 Agent Adapter

统一接口：

```
class AgentAdapter:

    async def start(self, task):
        ...

    async def get_status(self, run_id):
        ...

    async def get_result(self, run_id):
        ...

    async def cancel(self, run_id):
        ...
```

每个 Adapter 必须维护自己的：

- Provider。

- Model。

- Session ID。

- Workspace。

- Execution ID。

- 状态。

- 日志。

不能假设不同 Agent 的会话协议一致。

## 5.4 DeepSeek Harness Adapter

负责程序化调用 DeepSeek Harness。

要求：

- 使用官方 Python SDK。

- 显式指定 workspace。

- 显式指定 dsh_home。

- Hub 为每次执行生成独立 run_id。新会话隔离存储，恢复时校验并复用原 session_id、dsh_home 和工作区。不得读取个人桌面端凭据。

- 同步 SDK 调用移出事件循环。每次运行独占运行时，取消或超时后核实进程树退出，无法确认时阻止重试并保留诊断。详见 [M0 调查复核](../implementation/M0-review.md)。

- 模型名称通过配置管理。

- API Key 使用环境变量。

- 不在日志中打印密钥。

- 能够收集执行结果。

- 能够处理超时和异常。

- 能够恢复可恢复的 Session。

模型名称不得在业务代码中硬编码。

必须通过真实 API 调用验证目标模型可用性。

## 5.5 WorkBuddy Adapter

第一阶段采用 Manual Adapter。

交接方式：

Hub 输出任务包。

用户在 WorkBuddy 中选择对应工作区并执行任务。

WorkBuddy 输出标准文件。

Hub 导入并校验结果。

保留未来接入自动化接口的扩展位置。

禁止在未确认官方接口的情况下开发非稳定的 UI 自动化。

## 5.6 Workspace Manager

每个任务拥有独立工作区。

例如：

```
workspaces/
  DEPT-IND-001/
  DEPT-IND-002/
  NOVA-BUG-001/
```

使用 Git Worktree 创建独立分支。

要求：

- 任务之间相互隔离。

- 不直接修改 main。

- Agent 不得修改其他任务工作区。

- 每次执行记录 Git HEAD。

- 记录修改文件。

- 记录 Git Diff。

- 任务结束后可以保留或清理工作区。

## 5.7 Verification Manager

负责自动验收。

检查：

- 任务是否完整。

- 文件是否实际修改。

- Git Diff 是否符合范围。

- 测试是否通过。

- 是否存在未处理异常。

- 是否存在未解决阻碍项。

- 是否违反决策合同。

Agent 自报成功不等于系统验收通过。

# 6. 任务生命周期

统一状态：

| 状态                       | 含义          |
| ------------------------ | ----------- |
| DRAFT                    | 初始任务        |
| NEEDS_CLARIFICATION      | 等待补充信息      |
| READY_FOR_PLAN           | 可以开始分析      |
| PLANNING                 | Planner 分析中 |
| PLAN_REVIEW              | 决策方案待确认     |
| READY_FOR_IMPLEMENTATION | 可以实施        |
| IMPLEMENTING             | 实施中         |
| VERIFYING                | 自动测试中       |
| READY_FOR_REVIEW         | 等待代码审查      |
| CHANGES_REQUESTED        | 需要返工        |
| BLOCKED                  | 存在阻碍        |
| ACCEPTED                 | 验收通过        |
| FAILED                   | 执行失败        |
| CANCELLED                | 已取消         |

状态必须通过统一状态机变更，不允许 Agent 直接修改数据库状态。

# 7. 任务交接协议

## 7.1 Requirement Package

文件：

requirement.md

包含：

- 任务编号。

- 项目名称。

- 业务背景。

- 业务需求。

- 数据来源。

- 指标口径。

- 过滤条件。

- 计算方式。

- 预期结果。

- 业务约束。

- 已知问题。

## 7.2 Decision Package

文件：

decision.md

包含：

- 现状调查。

- 相关源码。

- 数据库结构。

- 现有业务流程。

- 技术阻碍。

- 实现方案。

- 修改文件范围。

- 任务拆解。

- 测试方案。

- 验收标准。

- 风险说明。

所有关键结论必须标记：

CONFIRMED / INFERRED / UNKNOWN。

## 7.3 Execution Package

文件：

implementation-report.md

包含：

- 执行任务。

- 实际修改文件。

- 修改内容。

- SQL 文件。

- Git Commit。

- 测试命令。

- 测试结果。

- 已知问题。

- 未完成内容。

## 7.4 Review Package

文件：

review-report.md

包含：

- 是否符合决策合同。

- 是否符合业务口径。

- 是否存在新增问题。

- 测试是否充分。

- 是否允许进入最终验收。

- 返工任务。

# 8. 数据库设计

M0 至少包含：

### tasks

任务基本信息。

### agent_runs

每次 Agent 执行记录。

### task_events

完整任务事件。

### artifacts

文件及证据索引。

### approvals

需要人工确认的事项。

### workspaces

任务工作区信息。

所有表使用稳定的任务 ID 和时间字段。

SQLite 启用 WAL。

任务状态更新必须具备事务保护。

禁止将完整聊天记录直接作为唯一任务存储。

# 9. API 设计

第一阶段至少提供：

POST /api/tasks

创建任务。

GET /api/tasks

查询任务列表。

GET /api/tasks/{task_id}

查询任务详情。

GET /api/tasks/{task_id}/events

查询任务事件。

POST /api/tasks/{task_id}/decision/import

导入决策文件。

POST /api/tasks/{task_id}/execute

启动实施。

POST /api/tasks/{task_id}/cancel

取消任务。

POST /api/tasks/{task_id}/review/import

导入审查结果。

GET /api/health

健康检查。

# 10. 安全和权限

默认原则：

1. 只允许访问已登记项目。

2. 每个 Agent 使用独立工作区。

3. 不允许直接修改生产数据库。

4. 不允许自动发布生产环境。

5. 不允许自动合并主分支。

6. 不允许日志输出 API Key。

7. 不允许执行未授权的危险命令。

8. 任务取消必须能够停止执行进程。

9. 执行失败必须保留证据。

10. 生产操作必须人工批准。

注意：DeepSeek Harness 的工作目录参数不能单独构成操作系统级安全隔离。应采用独立进程权限、受限账户或容器等额外措施。

# 11. 失败和重试机制

自动返工最多三轮。

每轮必须记录：

- 原始问题。

- Codex/Planner 审查意见。

- 修复要求。

- 修改文件。

- 新测试结果。

同一个任务不能无限重试。

发生以下情况时进入 BLOCKED：

- Agent 无法启动。

- API 认证失败。

- 工作区异常。

- 项目环境无法运行。

- 需求存在无法自动解决的冲突。

- 多次返工仍然失败。

任务失败不得自动删除工作区或证据。

# 12. 项目目录

```
agent-engineering-hub/
│
├── backend/
│   ├── api/
│   ├── core/
│   ├── models/
│   ├── schemas/
│   ├── orchestrator/
│   ├── adapters/
│   ├── workspace/
│   ├── verification/
│   └── services/
│
├── frontend/
│
├── docs/
│   ├── architecture/
│   ├── implementation/
│   └── protocols/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── e2e/
│
├── scripts/
│
├── config/
│
├── data/
│
├── workspaces/
│
├── pyproject.toml
├── .env.example
├── .gitignore
├── AGENTS.md
└── README.md
```

# 13. M0 实施范围

M0 只验证核心工程能力：

1. 项目能够启动。

2. 能够创建任务。

3. 能够持久化任务状态。

4. 能够生成标准任务合同。

5. 能够创建独立 Git 工作区。

6. 能够启动 DeepSeek Harness。

7. 能够获取执行结果。

8. 能够采集 Git Diff。

9. 能够执行测试。

10. 能够导入 WorkBuddy 生成的决策和审查文件。

11. 能够记录完整执行过程。

M0 不要求：

- 完整 Vue 管理界面。

- 多租户。

- 云端部署。

- 复杂消息中间件。

- 多 Agent 并行修改同一个任务。

- 不可靠的桌面 UI 自动化。

# 14. 最终设计目标

Agent Engineering Hub 最终必须做到：

用户提交业务需求。

Planner 分析并形成决策。

Implementer 执行代码修改。

Hub 自动收集证据和测试结果。

Planner 负责审查。

不通过自动返工。

通过后交给用户验收。

整个过程可追踪、可恢复、可审计、可复用。

**最终判断标准不是 Agent 能否互相聊天，而是能否稳定完成真实软件工程任务。**
