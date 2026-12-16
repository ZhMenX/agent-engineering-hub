# Agent Engineering Hub

## M0 实施任务拆解与 Agent 执行合同

> 当前修订：原 M0-06 已由双 CLI 实际执行链路替代。后续执行、测试及验收涉及 Harness 的条款按[当前决策](../decisions/README.md)调整，分工见 [AGENTS.md](../../AGENTS.md)。

版本：V1.1（2026-12-16 调查复核）
阶段：M0  
执行目标：完成双 Agent 工程协作最小闭环  
日期：2026-12-16

---

# 1. 执行规则

本文件是 M0 的正式实施合同。

所有 Agent 必须遵循。

## 1.1 角色分配

### WorkBuddy

负责：

- 项目环境调查。

- 架构可行性检查。

- 官方 SDK 文档核实。

- 独立代码审查。

- 输出审查报告。

默认采用只读方式调查和审查。

### DeepSeek Harness

负责：

- Python 后端实现。

- Agent Adapter 实现。

- SQLite 数据模型。

- 调度器。

- Git Worktree 管理。

- 自动化测试。

- 文档及启动脚本。

### ChatGPT

负责：

- 总体架构。

- 技术决策。

- 任务合同。

- 关键实现审查。

- 最终验收。

### 用户

负责：

- 手动向 WorkBuddy 和 DeepSeek Harness 分发任务。

- 提供本机必要的授权。

- 处理业务和高风险决策。

## 1.2 文件修改规则

1. 每个任务明确唯一代码实施负责人。

2. WorkBuddy 调查阶段不得修改业务代码。

3. DeepSeek 只能修改当前任务允许的文件。

4. 不允许两个 Agent 同时修改同一工作区。

5. 不允许直接提交 main。

6. 所有修改必须提供 Git Diff。

7. 不允许删除其他 Agent 的文件或证据。

8. 不允许为了测试而使用真实生产数据。

## 1.3 任务交付标准

每个任务完成后必须输出：

- task_id

- status

- 修改文件

- 修改说明

- 执行命令

- 测试结果

- 未解决问题

- Git Commit

- 证据路径

没有实际执行的测试必须明确标记 NOT_RUN。

---

# 2. M0 任务总览

| 编号    | 任务                  | 执行者       | 优先级 |
| ----- | ------------------- | --------- | --- |
| M0-01 | 仓库与环境调查             | WorkBuddy | P0  |
| M0-02 | 官方 SDK 可行性验证        | WorkBuddy | P0  |
| M0-03 | Python 项目基础工程       | DeepSeek  | P0  |
| M0-04 | SQLite 数据模型         | DeepSeek  | P0  |
| M0-05 | Agent 统一适配器         | DeepSeek  | P0  |
| M0-06 | 真实执行已由双 CLI 实现 | 已验证 | 原 SDK 任务取消 |
| M0-07 | 任务状态机与调度器           | DeepSeek  | P0  |
| M0-08 | Git Worktree 管理     | DeepSeek  | P0  |
| M0-09 | WorkBuddy 文件交接机制    | DeepSeek  | P1  |
| M0-10 | 自动测试和端到端验证          | DeepSeek  | P0  |
| M0-11 | 独立代码审查              | WorkBuddy | P0  |
| M0-12 | 最终验收                | ChatGPT   | P0  |

任务必须按照依赖关系执行。

M0-01 和 M0-02 完成后，才能开始正式编码。

---

# 3. 详细任务

## M0-01：仓库与环境调查

执行者：WorkBuddy

模式：只读调查。

### 目标

了解目标仓库当前状态和本机开发环境。

### 调查内容

1. 仓库是否存在。

2. 默认分支是什么。

3. 当前是否已有代码。

4. 是否已有 README。

5. 是否存在 AGENTS.md。

6. 是否存在 Python 工程。

7. 本机 Python 版本。

8. Git 版本。

9. 可用的测试环境。

10. WorkBuddy 当前工作区和文件操作权限。

### 禁止

- 不允许删除文件。

- 不允许修改已有项目结构。

- 不允许安装未经确认的系统级依赖。

- 不允许提交代码。

### 交付

docs/implementation/m0-environment-audit.md

### 验收标准

所有环境信息均来自实际检查，不允许猜测。

---

## M0-02：官方 SDK 可行性验证

执行者：WorkBuddy

模式：文档核对和最小环境调查。

### 目标

验证 DeepSeek Harness 和 WorkBuddy 的实际集成边界。

### DeepSeek Harness

检查：

- Python SDK 安装方式。

- Windows x64 兼容性。

- API Key 配置方式。

- Base URL 配置方式。

- 模型名称。

- Session 创建和恢复。

- 事件订阅。

- 执行结果获取。

- 工作区权限。

- 进程退出和异常处理。

重点核对官方文档，不得使用未经验证的旧版 API 示例。

### WorkBuddy

检查：

- Code Development 模式。

- 本地工作区授权。

- 项目文件读写能力。

- 多任务管理能力。

- 是否存在公开支持的外部任务调用接口。

- 是否能够导出执行结果和变更记录。

如果没有公开支持的接口，明确记录：

M0 使用文件交接，不开发 UI 自动化。

### 交付

docs/implementation/m0-sdk-feasibility.md

### 验收标准

明确哪些能力已经验证，哪些只是文档说明，哪些尚未验证。

---

## M0-03：Python 基础工程

执行者：DeepSeek Harness

依赖：M0-01、M0-02。

### 目标

建立可启动、可测试、可扩展的 Python 后端。

### 技术要求

- Python 3.12.x，使用项目 .venv，记录实际解释器及版本。M0-03 不安装 Harness，不依赖 API Key。

- FastAPI。

- Pydantic。

- SQLAlchemy。

- pytest。

- pyproject.toml。

### 实现

创建：

- backend 主包。

- 配置管理。

- 日志管理。

- 异常处理。

- 健康检查接口。

- 启动入口。

- 基础测试。

### 交付

一个可以在 Windows 环境启动的后端工程。

### 验收

- 安装依赖成功。

- FastAPI 启动成功。

- /api/health 返回正常。

- pytest 基础测试通过。

- 仅交付基础工程。交付前列出新增文件和差异，排除 .venv、缓存、密钥与本地数据。不得自动进入 M0-04。

---

## M0-04：SQLite 数据模型

执行者：DeepSeek Harness

依赖：M0-03。

### 目标

实现任务持久化。

### 必须包含

tasks：  
任务基本信息。

agent_runs：  
Agent 执行记录。

task_events：  
任务事件。

artifacts：  
文件和证据。

approvals：  
人工审批记录。

workspaces：  
工作区信息。

### 要求

- 使用 SQLAlchemy。

- SQLite WAL。

- 外键约束。

- 合理的索引。

- 时间统一使用 UTC 存储。

- 任务状态变更具有事务保护。

- 数据库迁移使用 Alembic。

### 验收

1. 数据库可以自动初始化。

2. 可以创建任务。

3. 可以查询任务。

4. 可以记录任务事件。

5. 可以保存 Agent 执行记录。

6. 重启服务后数据仍然存在。

---

## M0-05：Agent 统一适配器

执行者：DeepSeek Harness

依赖：M0-03。

### 目标

建立统一 Agent 调用接口。

接口至少包括：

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

### 要求

区分：

- Provider。

- Agent Role。

- Model。

- Session。

- Run。

- Task。

一个 Task 可以拥有多次 Agent Run。

不能将 Task ID 和 Session ID 混为一谈。

必须实现：

- MockAgentAdapter。

- DeepSeekHarnessAdapter 接口骨架。

- ManualAgentAdapter 接口骨架。

### 验收

使用 MockAgentAdapter 可以完整执行一个模拟任务。

---

## M0-06：原 DeepSeek Harness 方案（已取消，下文仅存档）

执行者：DeepSeek Harness

依赖：M0-02、M0-05。

### 目标

通过官方 Python SDK 真正启动 DeepSeek Agent。

### 要求

1. 使用官方 deepseek-harness-sdk，首轮锁定 0.3.0rc2 候选版。按 [调查复核](M0-review.md) 分步验收安装、权限、恢复和取消。

2. 显式指定工作目录。

3. 显式指定独立 Harness Home。

4. 模型名称配置化。

5. API Key 通过环境变量读取。

6. 不将 API Key 写入代码或 Git。

7. 保存 Session ID。

8. 收集最终结果。

9. 处理超时。

10. 处理异常退出。

11. 记录执行日志。

### 安全要求

使用临时测试仓库。

不得访问真实业务项目的生产凭证。

不得直接修改主分支。

不能将 cwd 当作唯一的安全边界。

需要实际验证运行权限，而不是只根据配置名称判断权限有效。

### 验收

Hub 能启动真实 DeepSeek Harness Session。

Agent 能够：

- 读取测试项目。

- 修改指定文件。

- 执行指定测试。

- 返回最终执行结果。

Hub 能够取得真实 Git Diff。

---

## M0-07：任务状态机与调度器

执行者：DeepSeek Harness

依赖：M0-04、M0-05。

### 目标

实现整个 Hub 的任务生命周期。

### 实现内容

- 创建任务。

- 加入任务队列。

- 检查任务状态。

- 启动 Agent。

- 收集 Agent 结果。

- 更新任务状态。

- 处理失败。

- 处理取消。

- 处理重试。

- 任务恢复。

### 状态流转

```
DRAFT
  |
READY_FOR_PLAN
  |
PLANNING
  |
PLAN_REVIEW
  |
READY_FOR_IMPLEMENTATION
  |
IMPLEMENTING
  |
VERIFYING
  |
READY_FOR_REVIEW
  |
ACCEPTED
```

失败和返工：

```
VERIFYING
   |
CHANGES_REQUESTED
   |
IMPLEMENTING
```

最多三轮自动返工，超出后进入 BLOCKED。

### 要求

- 状态变化必须持久化。

- 任务事件必须可追溯。

- Agent 异常不能导致整个服务退出。

- 不允许重复启动同一个未结束的 Run。

- Hub 重启后能恢复任务状态。

### 验收

使用 Mock Agent 完整运行一次任务。

---

## M0-08：Git Worktree 管理

执行者：DeepSeek Harness

依赖：M0-03、M0-07。

### 目标

每个任务自动获得独立 Git 工作区。

### 实现

- 检查项目 Git 状态。

- 创建任务分支。

- 创建 Worktree。

- 获取当前 HEAD。

- 收集 Git Status。

- 收集 Git Diff。

- 记录提交 SHA。

- 任务结束后保留工作区。

### 分支命名

agent/<task-id>

例如：

agent/DEPT-IND-001

### 禁止

- 自动修改 main。

- 自动强制覆盖已有分支。

- 自动删除用户未提交的文件。

- 自动合并主分支。

### 验收

两个测试任务可以分别拥有独立 Worktree，互不影响。

---

## M0-09：WorkBuddy 文件交接机制

执行者：DeepSeek Harness

依赖：M0-04、M0-07。

### 目标

允许独立运行的 WorkBuddy 与 Hub 通过标准文件进行交接。

### 输出目录

```
tasks/<task-id>/
    requirement.md
    decision.md
    implementation-report.md
    review-report.md
    artifacts/
```

### 功能

- 导出任务包。

- 导入决策文件。

- 校验决策文件完整性。

- 导出审查任务包。

- 导入审查报告。

- 校验报告所属任务 ID。

- 检查文档版本。

- 记录文件哈希。

### 注意

M0 不开发 WorkBuddy GUI 自动化。

ManualAgentAdapter 必须允许未来替换成真实 API Adapter。

### 验收

WorkBuddy 输出 decision.md 后，Hub 能够导入。

WorkBuddy 输出 review-report.md 后，Hub 能够保存并关联原始任务。

---

## M0-10：自动化测试与端到端验证

执行者：DeepSeek Harness

依赖：M0-03 至 M0-09。

### 目标

验证整个工程闭环。

### 测试一：基础任务

创建任务并持久化。

### 测试二：模拟 Agent

使用 MockAgent 执行任务。

### 测试三：真实 DeepSeek

通过 context_runner 派发真实 CLI 任务，修改临时项目文件。

### 测试四：Git 隔离

创建两个独立 Worktree。

### 测试五：失败恢复

模拟 Agent 异常，验证任务状态和恢复机制。

### 测试六：人工交接

导入 WorkBuddy 生成的决策文件和审查文件。

### 测试七：完整闭环

完成：

```
需求
  |
决策文件
  |
DeepSeek 执行
  |
Git Diff
  |
自动测试
  |
审查报告
  |
任务验收
```

### 交付

docs/implementation/m0-test-report.md

必须包含真实命令和真实输出。

---

## M0-11：WorkBuddy 独立代码审查

执行者：WorkBuddy

模式：只读。

### 目标

独立检查 DeepSeek 的实现质量。

### 审查内容

1. 架构是否符合设计。

2. 是否存在过度设计。

3. Adapter 是否真正解耦。

4. SQLite 是否存在并发问题。

5. 任务状态机是否存在非法转换。

6. Session 与 Run 是否正确区分。

7. Git Worktree 是否存在误操作风险。

8. 真实任务是否通过 context_runner 派发并正确回传结果。

9. 是否存在密钥泄露风险。

10. 测试是否真实执行。

11. 是否存在未处理异常。

12. Windows 环境是否兼容。

### 交付

docs/implementation/m0-independent-review.md

### 禁止

WorkBuddy 不得直接修改 DeepSeek 的代码。

发现问题时输出：

- 文件。

- 行号。

- 问题。

- 复现方式。

- 修改建议。

- 严重程度。

---

## M0-12：最终验收

执行者：ChatGPT。

### 验收内容

逐项检查：

- 工程目录。

- 实际代码。

- 依赖。

- 配置。

- 数据库。

- Agent Adapter。

- DeepSeek 实际执行记录。

- Git Diff。

- 测试报告。

- WorkBuddy 审查报告。

- 安全边界。

不接受只有 README 和演示截图的交付。

必须有实际执行证据。

最终输出：

docs/implementation/M0-acceptance-report.md

验收结论只能是：

PASS / PASS_WITH_ISSUES / FAIL。

---

# 4. DeepSeek 执行总提示词

将以下内容交给 DeepSeek Harness。

你是 Agent Engineering Hub 项目的主力实施工程师。

请严格阅读：

1. docs/architecture/agent-engineering-hub-architecture.md

2. docs/implementation/M0-task-breakdown.md

3. 项目 AGENTS.md（如果存在）

你的任务是按照 M0 任务合同实施项目。

执行要求：

1. 不得擅自修改整体架构。

2. 不得自行删除任务范围。

3. 不得虚报测试通过。

4. 不得将模拟测试描述为真实 Agent 执行。

5. 所有实际修改必须有 Git Diff。

6. 所有关键功能必须有自动化测试。

7. 发现技术阻碍时暂停相关任务并输出报告。

8. 不得修改生产环境。

9. 不得输出 API Key。

10. 每个任务完成后输出执行报告。

M0-03 至 M0-10 按任务单独授权。仅执行当前明确分发的任务，交付后停止。

允许在确认依赖独立后并行处理不冲突的任务，但不得让多个 Agent 修改相同文件。

不得一次性跳过所有任务直接生成最终代码。

每个任务完成后检查验收条件。

最终交付必须包含：

- 源码。

- 测试。

- Git Diff。

- 执行记录。

- M0 测试报告。

---

# 5. WorkBuddy 执行总提示词

你是 Agent Engineering Hub 项目的工程调查和独立审查负责人。

请阅读：

1. docs/architecture/agent-engineering-hub-architecture.md

2. docs/implementation/M0-task-breakdown.md

第一阶段负责 M0-01 和 M0-02。

要求：

- 实际检查仓库。

- 实际检查本机环境。

- 核对官方 SDK。

- 验证架构可行性。

- 不允许凭经验编造接口。

- 不允许在没有证据的情况下宣称 SDK 可用。

- 不修改业务源码。

第二阶段在 DeepSeek 完成 M0-10 后执行 M0-11。

重点检查：

- 架构实现。

- 代码质量。

- 安全。

- 测试真实性。

- Windows 兼容性。

- 是否符合任务合同。

输出独立审查报告。

不要直接修改 DeepSeek 的代码。

发现问题时给出文件、行号、证据和修复建议。

---

# 6. 执行顺序

第一步：

WorkBuddy 执行 M0-01、M0-02。

第二步：

将调查报告交给 ChatGPT 审核。

第三步：

DeepSeek 执行 M0-03 至 M0-10。

第四步：

WorkBuddy 执行 M0-11。

第五步：

将完整源码、Git Diff、测试报告和审查报告交给 ChatGPT。

第六步：

ChatGPT 执行 M0-12 最终验收。

---

# 7. M0 最终成功标准

必须同时满足：

1. Windows 环境能够正常启动。

2. SQLite 任务数据持久化正常。

3. AgentAdapter 可以切换不同 Provider。

4. 现有 CLI 链路能够真实执行任务。

5. Git Worktree 能够隔离任务。

6. Hub 能够采集真实代码修改。

7. Hub 能够运行自动化测试。

8. WorkBuddy 决策文件可以导入。

9. WorkBuddy 审查文件可以导入。

10. 任务失败可以恢复。

11. 执行记录完整。

12. 没有生产环境误操作风险。

全部通过，M0 才算完成。

**M0 的最终交付不是一个可以聊天的界面，而是一个真正能够组织 Agent 完成软件工程任务的最小协作引擎。**
