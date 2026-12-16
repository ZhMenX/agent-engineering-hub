# M0-02 官方 SDK 可行性验证报告

| 项目 | 内容 |
| --- | --- |
| task_id | M0-02 |
| 执行者 | WorkBuddy |
| 模式 | 官方文档核对 + 最小环境调查（只读；未安装系统级依赖、未写入业务代码） |
| 日期 | 2026-12-16（GMT+8） |
| status | COMPLETED（结论：**可行，但有条件**，见 §0、§4） |

> 标注约定：
> - `CONFIRMED`：本机实际检查确认，或从官方发布的 wheel 源码/元数据直接确认；
> - `DOCUMENTED`：仅官方文档写明，本机未运行验证；
> - `UNVERIFIED`：尚未验证，需在后续任务实测。

---

## 0. 结论摘要

1. **官方 Python SDK 存在且可获取**：PyPI 包名 `deepseek-harness-sdk`（Author: DeepSeek，Homepage: `github.com/deepseek-ai/deepseek-harness`），最新版本 `0.3.0rc2`（上传时间 2026-12-15 15:50 UTC），`Requires-Python >=3.10`，依赖 `deepseek-harness-runtime-bin==0.3.0rc2` 与 `pydantic>=2.12,<3`。runtime 提供 `win_amd64` wheel（约 91 MB）。**CONFIRMED**
2. **架构匹配度**：`DeepSeekHarness` 支持显式 `dsh_home`、显式 `cwd`、环境变量或参数配置 API Key / Base URL、可配置模型、Session 创建与恢复、通知订阅、`RunResult` 结果对象、stderr 日志与进程回收；**与任务合同 §5.4 / M0-06 的接口要求总体吻合**。**CONFIRMED（接口存在）/ UNVERIFIED（实际运行）**
3. **必须在 M0-03 前决策/修正的 5 个问题**：
   - 本机仅有 Python **3.13.14**，无 3.11（合同 M0-03 写的是 Python 3.11）。
   - SDK 在 PyPI 上**全部版本均为预发布版**（rc/a），安装时必须固定精确版本，且注意 PyPI 上另有一个**同名前缀的第三方包 `deepseek-harness`（非官方）不得安装**。
   - SDK 是**同步阻塞 API**（基于线程/子进程，无 async 方法），而合同 `AgentAdapter` 是 `async def`；Adapter 必须用 `asyncio.to_thread` 等卸载阻塞调用。
   - SDK **没有公开的 cancel/interrupt 方法**；取消只能通过 `close()` / 终止 runtime 子进程实现，M0-05/06/07 的"取消"需按此设计。
   - 本机未安装 PowerShell 7（`pwsh`），而官方文档说明 `sdk-minimal` profile 在 Windows 上使用持久 `pwsh` 工具；且 `sdk-minimal` **固定 `danger-full-access`**，`cwd` 不是安全边界。
4. **WorkBuddy**：Code Development 模式、本地工作区授权、项目文件读写、多任务管理均有官方文档支持；**未发现桌面端公开的"外部任务调用 API"**。官方另有 WorkBuddy Code CLI（`codebuddy`/`cbc`，含 `-p/--print` 无头输出）文档，但本机未安装、也未验证其能控制桌面端任务。**结论：M0 采用文件交接，不开发 UI 自动化**（符合任务合同 MD-09 注记）。

---

## 1. 证据来源与验证方式

| 证据 | 获取方式 | 结论 |
| --- | --- | --- |
| 官方仓库 `https://github.com/deepseek-ai/deepseek-harness` | GitHub REST API 查询（public 仓库，id `1333065091`） | 存在，CONFIRMED |
| 官方文档 `python/sdk/README.md`、`docs/user/guide/python-sdk.md` | 从 `raw.githubusercontent.com/deepseek-ai/deepseek-harness/master/...` 下载全文核对 | CONFIRMED |
| PyPI 元数据 `deepseek-harness-sdk` / `deepseek-harness-runtime-bin` | PyPI JSON API | CONFIRMED |
| SDK wheel `deepseek_harness_sdk-0.3.0rc2-py3-none-any.whl` | `pip download --no-deps` 下载后用 `zipfile` 静态检查 `__init__.py` / `api.py` / `client.py` / `models.py` / `errors.py` | CONFIRMED（仅静态检查，未安装、未 import、未运行） |
| 本地环境 | `pip list`、`ls`、进程列表 | CONFIRMED：本机**未安装** `deepseek-harness-sdk`；已安装桌面端 DeepSeek Harness（见 M0-01 §2.1） |
| 真实模型调用 | **未执行**（无 API Key，且本任务不要求安装/运行） | UNVERIFIED |

> 安全声明：验证过程未读取 `C:\Users\DELL\.dsh\.credentials.yaml` 内容，未输出任何密钥；测试用 wheel 临时文件已清理。

---

## 2. DeepSeek Harness 能力核对

### 2.1 核对总表

| 检查项 | 结论 | 状态 | 说明 / 证据 |
| --- | --- | --- | --- |
| Python SDK 安装方式 | `python -m pip install deepseek-harness-sdk`（官方文档原文），安装后同版本附带 `deepseek-harness-runtime-bin` 与 `dsh` 命令；普通 SDK 运行不需要系统 Node.js | CONFIRMED（元数据/文档） | 官方 README；PyPI `requires_dist`；wheel `METADATA` |
| Windows x64 兼容性 | 官方前置条件明确列出 "Windows x64"；runtime wheel 存在 `deepseek_harness_runtime_bin-0.3.0rc2-py3-none-win_amd64.whl`（91,234,085 bytes）；SDK wheel 为 `py3-none-any`，`Requires-Python >=3.10` | CONFIRMED（平台包存在）/ UNVERIFIED（实机运行） | PyPI JSON |
| API Key 配置 | 环境变量 `DEEPSEEK_API_KEY`（子进程默认继承调用方环境）；或在 `DeepSeekHarnessConfig` 传 `api_key` 显式覆盖子进程环境变量。**不落盘、不写入代码** | CONFIRMED（文档+wheel 代码） | `api.py` L110-145：`if self.config.api_key is not None: env["DEEPSEEK_API_KEY"] = ...` |
| Base URL 配置 | 环境变量 `DEEPSEEK_BASE_URL`；或 `base_url` 参数显式覆盖 `DEEPSEEK_BASE_URL` | CONFIRMED（文档+wheel 代码） | 同上，`env["DEEPSEEK_BASE_URL"]` |
| 模型名称 | `provider` 默认 `"deepseek-official"`；`model` 默认 `"deepseek-v4-flash"`；可选 `reasoning_effort`、`max_tokens`（正整数）。文档示例使用 `deepseek-v4-flash`。模型须为所选 provider 已注册且可用的 id，否则初始化阶段即拒绝 | CONFIRMED（接口默认值）/ UNVERIFIED（账号下模型实际可用性） | `api.py` L14-30；README |
| Session 创建 | `harness.run(input, session_id="...")` 创建/继续命名 Session；`harness.start_session(session_id=None)` 仅返回懒句柄（不恢复历史，未传 id 时生成 `session-<uuid4hex>`） | CONFIRMED（wheel 代码） | `api.py` `start_session` / `run` |
| Session 恢复 | `harness.resume_session(saved_session_id, options=None)`：恢复持久化历史、修复被中断的最后一轮、不发送新输入；缺失/不可读/不兼容/被占用会抛错，不会静默新建。`options` 仅支持 `{"permission_mode": "<preset>"}`；未知键或非 dict 抛 `TypeError` | CONFIRMED（文档+wheel） | README "Start a runtime"；`api.py` |
| 事件订阅 | 方法一：`session.run(input, on_notification=cb)` / `harness.run(..., on_notification=cb)`，回调按 wire 顺序接收本次输入的 Session 树通知（含子代理）。方法二：低层 `HarnessClient.subscribe_notifications()` / `subscribe_session_notifications(session_id)` 返回 `NotificationSubscription`，`next(timeout_seconds=...)` 阻塞取一条（超时抛 `TimeoutError`，不取消运行、不关闭订阅），`drain(on_notification)`，可作上下文管理器 | CONFIRMED（wheel 代码） | `client.py` L310-330、L691-733 |
| 执行结果获取 | `run()` 返回 `RunResult(session_id, final_response, finish_reason, events, notifications)`。`final_response` = 区间内最后一条已提交根会话 assistant 文本（无则空串）；`finish_reason` = 最后一条根会话 `turn/end` 的 `kind`（如 `completed`、`max-tokens`、`error`；无则 `None`）；`events` 仅根会话事件；`notifications` 含 Session 树通知 | CONFIRMED（文档+wheel） | `api.py` L45-54、L91-100 |
| 工作区权限 | `cwd` 是 agent 工作区（构造时转绝对路径）；`runtime_cwd` 可单独指定子进程工作目录。完整 `sdk` profile 提供 `read-only` / `workspace-write` / `danger-full-access` 三种权限预设，可经 `resume_session(id, {"permission_mode": ...})` 或 Session 命令 `/permission <preset>` 设置。**`sdk-minimal` profile 固定 `danger-full-access`**，不提供权限覆盖。官方文档明确：持久 shell / 文件系统工具**不会被限制在 cwd 内**，可修改 runtime 进程可见的任何路径。 | CONFIRMED（文档 + wheel 配置字段 `profile="sdk"` 默认） | README；guide "Understand the minimal profile" |
| 进程退出与异常处理 | 异常层次：`HarnessError` → `TransportClosedError`（runtime 子进程退出或关闭 stdout）、`SdkProtocolError`（协议违规/格式不合法）、`JsonRpcError(code, message, data)`。`close()`：发 `shutdown` 请求（受 `shutdown_timeout_seconds` 限制，默认 1.0s）→ 关 stdin → `wait` → 超时 `terminate()` → 再超时 `kill()`，并回收读线程。初始化握手默认 30s 超时（`initialize_timeout_seconds`）；`request_timeout_seconds` 限制协议响应等待（默认 None 不限制）；超时错误包含退出码与 stderr 尾部诊断。runtime stderr 逐行写入 logger `deepseek_harness.runtime`（INFO），并保留在内存供诊断。reader 线程在 stdout 关闭时唤醒所有等待者并抛 `TransportClosedError`。 | CONFIRMED（文档+wheel） | `errors.py`；`client.py` `close()` / `_reader_loop` / `_stderr_loop` / `_runtime_diagnostics` |
| 取消 / 中断 | **公开 API 无 `cancel()` / `interrupt()`**；`close()` 通过 shutdown→terminate→kill 终止 runtime 进程。`DeepSeekHarnessConfig` 无取消字段 | CONFIRMED（wheel 全量类与方法清单核查） | §3 |

### 2.2 官方 SDK 关键 API（来自 `deepseek_harness_sdk 0.3.0rc2` wheel 源码）

```python
# deepseek_harness.__init__ 导出
DeepSeekHarness, DeepSeekHarnessConfig, RunResult, Session,
HarnessClient, HarnessConfig, UserQuestionHandler,
UserQuestionRequest, UserQuestionAnswer, UserQuestionAnswerItem,
SdkProtocolError, ApprovalRequestParams, ApprovalRequestResult,
IncomingRequest, InitializeResponse, Notification, ResumeSessionOptions
# errors.py 另有: HarnessError, TransportClosedError, JsonRpcError（未在 __all__ 中，但可从 deepseek_harness.errors 导入）

@dataclass(slots=True)
class DeepSeekHarnessConfig:
    provider: str = "deepseek-official"
    model: str = "deepseek-v4-flash"
    reasoning_effort: str | None = None
    max_tokens: int | None = None
    cwd: str | None = None
    runtime_cwd: str | None = None
    dsh_bin: str | None = None
    profile: str = "sdk"
    patches: tuple[str, ...] = ()
    dsh_home: str | None = None
    env: dict[str, str] = field(default_factory=dict)
    initialize_timeout_seconds: float = 30.0
    request_timeout_seconds: float | None = None
    shutdown_timeout_seconds: float | None = 1.0
    base_url: str | None = None
    api_key: str | None = None
    on_user_question: UserQuestionHandler | None = None
    approval_requests: bool = False

@dataclass(slots=True)
class RunResult:
    session_id: str
    final_response: str
    finish_reason: str | None
    events: list[JsonObject]
    notifications: list[Notification]

class DeepSeekHarness:            # 同步 API；上下文管理器；懒启动，复用 runtime 直到 close()
    def __init__(self, config: DeepSeekHarnessConfig | None = None, **kwargs)
    def start(self) -> None
    def close(self) -> None
    def start_session(self, session_id: str | None = None) -> "Session"
    def resume_session(self, session_id: str, options: ResumeSessionOptions | None = None) -> "Session"
    def run(self, input, *, session_id=None, on_notification=None, time_zone=None) -> RunResult

class Session:
    def get_working_directory(self) -> str
    def set_working_directory(self, path: str) -> str
    def run(self, input, *, on_notification=None, time_zone=None) -> RunResult

class HarnessClient:              # 低层 JSON-RPC over stdio（newline-delimited）
    def initialize(self, *, cwd, provider, model, reasoning_effort=None, max_tokens=None, approval_requests=False)
    def session_prompt(self, session_id, content_blocks, *, on_notification=None, notification_subscription=None, time_zone=None)
    def resume_session(self, session_id, options=None)
    def request(self, method, params, *, response_model, timeout_seconds=None, on_notification=None, notification_filter=None, notification_subscription=None)
    def subscribe_notifications(self, notification_filter=None) -> NotificationSubscription
    def subscribe_session_notifications(self, session_id: str) -> NotificationSubscription
    def next_request(self) -> IncomingRequest
    def respond(self, request_id, result)
    def respond_error(self, request_id, *, code, message, data=None)
    def close(self)

class NotificationSubscription:
    def next(self, timeout_seconds: float | None = None) -> Notification
    def drain(self, on_notification) -> None
    def close(self) -> None
```

强制约束（来自官方 README + wheel 代码）：

- **每次启动必须显式提供 `dsh_home`**（或子环境非空 `DSH_HOME`），否则抛 `ValueError`；SDK 明确实现"绝不隐式使用 `~/.dsh`"。
- `provider`、`model` 在 JSON-RPC `initialize` 阶段发送；`provider` 必须对应已注册的 adapter，`model` 必须可用。
- `base_url` / `api_key` 参数只是写入子进程环境 `DEEPSEEK_BASE_URL` / `DEEPSEEK_API_KEY` 的快捷方式。

---

## 3. 与架构设计 / 任务合同的偏差与风险（GAP）

| 编号 | 发现 | 影响的任务 | 建议修正（供 ChatGPT/用户审核） |
| --- | --- | --- | --- |
| GAP-01 | **Python 版本**：M0-03 要求 Python 3.11；本机只有 3.13.14。官方 SDK `Requires-Python >=3.10`，`pydantic>=2.12,<3` 文档层面支持 3.13（未实装验证） | M0-03 | 方案 A：安装 Python 3.11 到 `D:\...`（符合现合同）；方案 B：将合同统一改为 Python 3.13（需同步修改 M0-03 技术要求与验收）。二选一由用户/ChatGPT 决定 |
| GAP-02 | **SDK 仅有预发布版本**：PyPI 所有版本均为 `rc`/`a`（最新 `0.3.0rc2`）；默认 `pip install deepseek-harness-sdk` 行为对预发布不稳定，且不同版本 API 可能变化。另有第三方同名包 `deepseek-harness`（Author: Henry Zhang，非官方），**禁止安装** | M0-03 / M0-06 | 在 `pyproject.toml` 中固定 `deepseek-harness-sdk==0.3.0rc2`（或 M0-06 实测后确定的版本），并在报告中记录校验信息 |
| GAP-03 | **SDK 是同步阻塞 API**（`run()` 阻塞至轮次结束；内部使用 `threading` + 子进程 + 队列），合同 `AgentAdapter` 接口是 `async def` | M0-05 / M0-06 | `DeepSeekHarnessAdapter` 内部用 `asyncio.to_thread(...)`（或专用线程 + 队列）封装 `run/close`；单个 harness 实例的并发安全性未验证，建议**每个 Hub Run 独立 harness 实例或对实例加锁** |
| GAP-04 | **公开 API 无 `cancel()`**：只有 `close()`（shutdown → terminate → kill）能中止 runtime；`RunResult` 不含 `run_id`（只有 `session_id`） | M0-05 / M0-07 | Adapter 的 `cancel(run_id)` 设计为：Hub 侧记录 `run_id → (harness 实例, session_id)`，调用 `close()`/`terminate` 并标记 run 为 CANCELLED；`run_id` 由 Hub 生成并持久化。取消后的状态判定（进程退出码、`finish_reason`）需在 M0-06 实测补证 |
| GAP-05 | **Windows shell 依赖 `pwsh`**：官方文档说明 `sdk-minimal` 在 Windows 上提供持久 `pwsh` 工具；本机**未安装 PowerShell 7**，PATH 无 `pwsh` | M0-06 | M0-06 前安装 PowerShell 7，或改用/验证可用的 profile 配置；在 M0-06 验收中要求实际执行一条 shell 命令作为证据 |
| GAP-06 | **权限边界**：`cwd` 不是安全隔离；`sdk-minimal` 固定 `danger-full-access`；默认 `profile="sdk"` 支持 `workspace-write`。官方提示持久 shell 可修改进程可见的任何路径 | M0-06 / M0-08 | 默认使用 `profile="sdk"` + `permission_mode="workspace-write"`（或经 patch 配置）；临时测试仓库与真实仓库隔离；硬隔离需容器/受限 Windows 账户（超出 M0 最小实现，但需在报告中如实说明残余风险） |
| GAP-07 | **无可用 API Key 环境**：当前会话 env 无 `DEEPSEEK_API_KEY`；本机 `~/.dsh/.credentials.yaml` 存在但 SDK 不得隐式使用 | M0-06 | 用户需为 M0-06 提供环境变量 `DEEPSEEK_API_KEY`（不写入代码/Git/报告）；`api_key` 参数仅内存传递，禁止打印日志 |
| GAP-08 | **密钥泄露面**：SDK 将 runtime stderr 写入 logger；`env` 为调用方提供的 dict；若日志打印配置对象可能泄露 `api_key` | M0-06 / M0-11 | 日志脱敏规则：任何配置 dump 必须屏蔽 `api_key` 与 `DEEPSEEK_API_KEY`；仓库 `.gitignore` 排除 `.env` |
| GAP-09 | **Session 与 Task/Run 关系**：SDK 的 `session_id` 属于 Harness home 的持久会话；一个 Hub Task 可对应多个 Run，每个 Run 可用新 `session_id` 或复用 | M0-04 / M0-05 | 数据模型 `agent_runs` 保存 `hub run_id`、`session_id`、`dsh_home`、`workspace_path`、状态；不要把 Task ID 与 Session ID 混用（与合同 M0-05 一致） |
| GAP-10 | 本机桌面端 DeepSeek Harness（0.2.1-rc.5）与 SDK runtime（0.3.0rc2）是两套版本；SDK 自带 `dsh` 运行时，不依赖桌面端 | M0-06 | Hub 使用独立 `dsh_home`（例如 `data/dsh-homes/<run-id>`），不复用 `C:\Users\DELL\.dsh` 的 profile/凭据/会话 |

---

## 4. WorkBuddy 能力核对

| 检查项 | 结论 | 状态 | 证据 |
| --- | --- | --- | --- |
| Code Development（代码开发）模式 | 官方文档：首页办公场景提供"代码开发"胶囊，用于"写代码、读项目、开发网站和应用"；创建任务页支持选择工作目录（分组）后基于该目录读写 | DOCUMENTED | WorkBuddy 官方文档《WorkBuddy 简介》《创建任务》 |
| 本地工作区授权 | 官方权限模型：默认权限只能操作工作空间内文件；"允许完全访问"为客户端全局开关；"设置 > 安全中心"可按路径配置读取/写入/删除规则。本机实际：会话工作区 `C:\Users\DELL\WorkBuddy\2026-12-16-13-59-42`，但项目指令指定 `D:\Work\CompanyGit\ai`，本会话已成功读取该仓库全部文档并写入 `docs/implementation/` 两份报告 | CONFIRMED（本会话实际读写）/ DOCUMENTED（权限模型） | M0-01 §3；本报告写入成功 |
| 项目文件读写能力 | 可读取仓库文件（Read/Bash），可写入仓库内文件（本报告） | CONFIRMED | 本报告文件落盘 |
| 多任务管理能力 | 官方文档：侧边栏任务列表按文件夹分组，支持搜索/状态筛选/继续任务；支持"多任务并行"；分组可关联电脑上的本地文件夹 | DOCUMENTED（本次会话未做并发验证） | 《WorkBuddy 简介》《任务管理》 |
| 是否存在公开支持的外部任务调用接口 | **未发现针对桌面端 WorkBuddy 的公开外部任务调用 API**（不能以编程方式向运行中的桌面客户端提交任务、查询任务或拉取结果）。官方另有 **WorkBuddy Code CLI / CodeBuddy CLI**（命令 `codebuddy` / `cbc`）文档，提供 `-p/--print`、`--output-format json|stream-json`、`--resume` 等无头用法；但：① 本机 PATH 未安装 `codebuddy`/`cbc`；② 属于独立 CLI 产品线，未验证与当前桌面端任务/工作区互通；③ 安装目录内存在 `cli` 运行时组件但不属于公开文档接口 | NOT FOUND / UNVERIFIED（CLI） | 官方文档核对；`command -v codebuddy cbc` 无结果；本机安装目录检查 |
| 是否能够导出执行结果和变更记录 | 文件产物可直接落盘于工作空间/仓库（本报告即证据）；桌面端结果区提供"产物 / 文件夹 / 变更"视图（DOCUMENTED），但无程序化导出 API。代码改动可由 Git 在仓库侧独立采集（`git status` / `git diff`） | CONFIRMED（文件落盘）/ DOCUMENTED（界面视图） | 本报告；官方《结果查看》 |
| 结论 | **M0 使用文件交接，不开发 UI 自动化**。交接文件（`requirement.md` / `decision.md` / `implementation-report.md` / `review-report.md` + `artifacts/`）放在任务约定目录，由 Hub 导入校验；`ManualAgentAdapter` 保留未来替换为真实 API Adapter 的位置 | 符合任务合同 M0-09 注记 | — |

---

## 5. 尚未验证项（UNVERIFIED，需在 M0-06/M0-10 实测）

1. `deepseek-harness-sdk==0.3.0rc2` 在本机 Python 3.13.14 / Windows x64 上实际安装成功（含 `deepseek-harness-runtime-bin` win_amd64 wheel）。
2. `DeepSeekHarness` 真实启动 `dsh` runtime、完成 `initialize` 握手。
3. 使用真实 `DEEPSEEK_API_KEY` 调用 `deepseek-v4-flash` 成功返回（以及账号下可用的模型清单）。
4. Windows 上 `sdk-minimal`（`pwsh`）与 `sdk` profile（`workspace-write`）的实际文件读写权限行为。
5. Agent 在临时仓库中读取、修改文件、执行测试并返回最终结果的完整路径。
6. 进程异常退出、超时、`close()` 终止后的状态与证据（stderr、退出码）可被 Hub 采集。
7. 同一 harness 实例并发调用 / 多实例并存的线程安全性。
8. Session 恢复（`resume_session`）在 Hub 重启后的行为。
9. WorkBuddy Code CLI 是否可作为未来自动化入口（不在 M0 范围）。

---

## 6. 对 M0-03 启动前置条件的建议（需用户/ChatGPT 确认）

1. **确认 Python 版本**（3.11 安装 vs 合同改为 3.13）。
2. **锁定 SDK 版本**：`deepseek-harness-sdk==0.3.0rc2`（并禁止安装 PyPI 上的 `deepseek-harness`）。
3. **M0-06 前准备**：安装 PowerShell 7（`pwsh`）、提供 `DEEPSEEK_API_KEY` 环境变量、准备一次性临时测试仓库。
4. **合同补充**：明确 `Hub Run` 与 SDK `Session` 的映射、`cancel` 通过终止 runtime 实现、权限统一采用 `sdk` profile + `workspace-write`（或记录 `sdk-minimal` 的 `danger-full-access` 风险）。
5. **WorkBuddy 侧**：继续使用"文件交接"合同，不尝试调用桌面端外部接口；Hub 审查任务包通过文件目录交换。

---

## 7. 证据命令摘录（实际输出）

```text
# PyPI 元数据（deepseek-harness-sdk）
version: 0.3.0rc2 | requires_python: >=3.10 | author: DeepSeek
requires_dist: ['deepseek-harness-runtime-bin==0.3.0rc2', 'pydantic<3,>=2.12']
deepseek_harness_sdk-0.3.0rc2-py3-none-any.whl  (25,985 bytes, uploaded 2026-12-15T15:50:33)

# PyPI 元数据（deepseek-harness-runtime-bin）
deepseek_harness_runtime_bin-0.3.0rc2-py3-none-win_amd64.whl (91,234,085 bytes, uploaded 2026-12-15T14:54:30)
releases: ['0.1.1rc1', '0.1.2a3', '0.1.2rc1', '0.1.5rc1', '0.2.1rc2', '0.2.2rc2', '0.2.3a3', '0.3.0rc2']

# PyPI 同名第三方包（非官方，禁止安装）
deepseek-harness 0.3.1 | author: Henry Zhang | homepage: github.com/HenryZ838978/deepseek-harness

# 官方仓库可达性
api.github.com/repos/deepseek-ai/deepseek-harness -> 200, public

# 本机
python -m pip list -> 仅 pip 26.1.2（未安装 SDK）
pwsh -> 不在 PATH；C:\Program Files 下无 PowerShell 目录
env 中无 DEEPSEEK_API_KEY / DEEPSEEK_BASE_URL
```

（本报告不包含任何密钥；`.dsh/.credentials.yaml` 未读取。）
