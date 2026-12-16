# M0-01 仓库与环境调查报告

| 项目 | 内容 |
| --- | --- |
| task_id | M0-01 |
| 执行者 | WorkBuddy |
| 模式 | 只读调查（仅产出本报告文件，未修改任何业务代码或仓库配置） |
| 日期 | 2026-12-16（GMT+8） |
| status | COMPLETED |

> 说明：本报告所有结论均来自本机实际命令输出、文件读取或官方文档，不包含推测。
> 标注约定：`CONFIRMED` = 本机实际检查确认；`DOCUMENTED` = 官方文档说明；`UNVERIFIED` = 尚未实际验证。

---

## 1. 仓库调查

仓库路径：`D:\Work\CompanyGit\ai`（依据项目指令）。

| 调查项 | 结果 | 证据 |
| --- | --- | --- |
| 仓库是否存在 | 存在（含 `.git`、`README.md`、`backend/`、`frontend/`、`tests/`、`docs/`） | `ls -la D:/Work/CompanyGit/ai` |
| 默认分支 | `main`（`origin/HEAD -> origin/main`，本地 `main` 跟踪 `origin/main`） | `git branch -a`、`git status --short --branch` |
| 当前 HEAD | `3ea20411523f0dbd4582f50e6ad2cd73324e4b3e` — `Initial commit`（作者 ZhMenX，2026-12-16 11:36:22 +0800） | `git log -1` |
| 远端 | `origin https://github.com/ZhMenX/agent-engineering-hub.git` | `git remote -v` |
| 当前是否已有代码 | 无业务代码。Git 已跟踪文件仅 `README.md`；`backend/`、`frontend/`、`tests/` 均为空目录（Git 不跟踪空目录） | `git ls-files` 仅输出 `README.md`；`ls -la backend frontend tests` 均为空 |
| 是否已有 README | 有，`README.md`，23 字节，内容为 `# agent-engineering-hub` | 文件读取 |
| 是否存在 AGENTS.md | 不存在（全仓库未找到） | `find . -iname "AGENTS.md"` 无结果 |
| 是否存在 Python 工程 | 不存在。无 `pyproject.toml` / `requirements.txt` / `setup.py`，仓库内无 `.py` 文件 | `find` 结果仅 README 与 docs 文档 |
| 未提交内容 | `?? docs/`（`docs/architecture/agent-engineering-hub-architecture.md`、`docs/implementation/M0-task-breakdown.md` 为未跟踪文件） | `git status --short` |
| 工作区状态 | 干净（除上述未跟踪 `docs/`），无已修改的已跟踪文件 | `git status --short` |
| 远端连通性 | 本次检查中 `git ls-remote` 经代理失败（`CONNECT tunnel failed, response 502`），`https://github.com/...` 网页可达（HTTP 200）。属网络代理不稳定，非仓库问题 | 命令输出 |

### 1.1 仓库本地 Git 配置（实际值）

- `core.filemode=false`、`core.symlinks=false`、`core.ignorecase=true`（Windows 默认行为）
- `core.autocrlf=true`（全局配置，实际生效）
- `core.longpaths` 未设置（为空）
- `user.name=dreamer`，`user.email` 已配置
- 仓库级 config 未覆盖 autocrlf / longpaths

### 1.2 目录结构（当前实际）

```
D:\Work\CompanyGit\ai\
├── .git\
├── README.md                 # 已跟踪，23 字节
├── backend\                  # 空
├── frontend\                 # 空
├── tests\                    # 空
└── docs\                     # 未跟踪
    ├── architecture\agent-engineering-hub-architecture.md
    └── implementation\M0-task-breakdown.md
```

架构文档 §12 规划的 `scripts/`、`config/`、`data/`、`workspaces/`、`pyproject.toml`、`.env.example`、`.gitignore`、`AGENTS.md` 目前均不存在。

---

## 2. 本机开发环境

| 项目 | 实际结果 | 状态 |
| --- | --- | --- |
| 操作系统 | Windows 11，`platform.platform()` = `Windows-11-10.0.26300-SP0`，架构 `AMD64`（x64） | CONFIRMED |
| Python（当前 PATH 默认） | CPython **3.13.14**（`MSC v.1944 64bit AMD64`），可执行文件 `C:\Users\DELL\.workbuddy\binaries\python\versions\3.13.12\python.exe`（目录名 3.13.12 与运行时版本 3.13.14 不一致，为 WorkBuddy 托管运行时） | CONFIRMED |
| Python 3.11 | **本机未发现**任何 Python 3.11 安装；`py` 启动器不存在；无 conda / uv / poetry / pipx | CONFIRMED |
| pip | 26.1.2；`pip list` 仅显示 `pip` 本身（无 pytest、fastapi、pydantic、sqlalchemy、alembic、httpx 等） | CONFIRMED |
| venv 模块 | 可用（`import venv` 成功） | CONFIRMED |
| 测试环境 | **pytest 未安装**；尚未创建项目虚拟环境；需在 M0-03 安装依赖 | CONFIRMED |
| Git | `git version 2.55.0.windows.3`；已配置 user.name/user.email；`core.autocrlf=true`；`core.longpaths` 未开启 | CONFIRMED |
| Node.js / npm | Node `v22.23.4`，npm `10.9.9`（WorkBuddy 托管二进制） | CONFIRMED |
| SQLite | Python 内置 `sqlite3` 版本 `3.53.1`；无独立 `sqlite3` 命令行 | CONFIRMED |
| 系统自带脚本宿主 | 存在 `C:\Windows\System32\WindowsPowerShell\v1.0`（Windows PowerShell 5.1） | CONFIRMED |
| PowerShell 7（`pwsh`） | **未安装**：`pwsh` 不在 PATH，`C:\Program Files` 下无 `PowerShell` 目录 | CONFIRMED |
| 磁盘空间 | C: 199G 总量 / 约 31G 可用；D: 276G 总量 / 约 174G 可用 | CONFIRMED |
| 代理与网络 | 环境存在 `HTTP_PROXY` / `HTTPS_PROXY` / `NO_PROXY`；PyPI 经代理可访问但**间歇性 502 重试**；`api.github.com`、`raw.githubusercontent.com` 可达；`https://api.deepseek.com` 返回 HTTP 401（端点可达，未带凭据） | CONFIRMED |
| 包源可用性 | `pip index versions fastapi` 可查到 `0.168.1`；`deepseek-harness-sdk` 的 `0.3.0rc2` wheel 可下载到本地（详见 M0-02 报告） | CONFIRMED |
| 凭据相关环境变量 | 当前会话环境变量中**未发现** `DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL` | CONFIRMED |

### 2.1 本机已安装的 DeepSeek Harness（与 SDK 区分）

| 项目 | 实际结果 |
| --- | --- |
| 桌面端程序 | `D:\Users\DELL\AppData\Local\Programs\DeepSeek Harness\DeepSeek Harness.exe`（开始菜单快捷方式：`C:\Users\DELL\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\DeepSeek Harness.lnk`） |
| 运行状态 | 检查时存在多个 `DeepSeek Harness.exe` 进程 |
| 桌面端 userData | `C:\Users\DELL\AppData\Roaming\@deepseek-ai\dsh-desktop` |
| 共享 Harness home | `C:\Users\DELL\.dsh`（约 984 MB；`dsh-runtimes\dsh-primary-runtime\runtime.json` 记录 `desktopVersion: 0.2.1-rc.5`，内置 Python 3.12.14 / Node 24.21.0 / pnpm 11.28.5） |
| 凭据文件 | `C:\Users\DELL\.dsh\.credentials.yaml` 存在（**未读取内容**） |

> 注意：M0-02 已确认官方 Python SDK **要求显式传入 `dsh_home`，绝不会隐式读取 `~/.dsh`**；M0 接入必须为 Hub 使用独立 home，不得复用上述桌面端 home 及其凭据。

---

## 3. WorkBuddy 当前工作区与文件操作权限

| 项目 | 实际结果 | 状态 |
| --- | --- | --- |
| WorkBuddy 版本 | 5.13.1（安装目录 `C:\Users\DELL\AppData\Local\Programs\WorkBuddy\versions\5.13.1`） | CONFIRMED |
| 当前会话工作区 | `C:\Users\DELL\WorkBuddy\2026-12-16-13-59-42` | CONFIRMED |
| 项目仓库访问 | 通过 Bash/Read 可读取 `D:\Work\CompanyGit\ai` 全部文件 | CONFIRMED |
| 仓库写权限 | 已成功在本报告交付路径 `D:\Work\CompanyGit\ai\docs\implementation\` 写入文件（本报告即证据） | CONFIRMED |
| 沙箱限制 | 部分命令被 WorkBuddy 安全策略拦截（例如从 Bash 调用系统脚本宿主相关命令被拒绝）；需改用 Python、Read/Write 等专用工具 | CONFIRMED |
| 版本控制操作 | 本轮调查未执行任何 `git add/commit/push`，未修改 `.git` | CONFIRMED |

结论：WorkBuddy 当前具备对项目仓库 `docs/` 目录的读写能力，可在 M0 阶段以文件交接方式产出调查报告与审查报告；不得也不需要在调查阶段写入业务代码。

---

## 4. 关键差距与风险

| 编号 | 风险/差距 | 影响 | 建议处置 |
| --- | --- | --- | --- |
| RISK-01 | **Python 版本不一致**：M0-03 合同要求 Python 3.11；本机仅有 Python 3.13.14 | M0-03 验收可能因解释器版本不符而争议；若硬性要求 3.11 需先安装 | 由用户/ChatGPT 决策：安装 Python 3.11，或将合同统一改为 3.13（官方 SDK 要求 `>=3.10`，见 M0-02） |
| RISK-02 | pytest 及 Web/ORM 依赖全部未安装 | M0-03 起每项验收需先建 venv 并安装依赖 | M0-03 在项目 `.venv` 中安装；依赖经代理下载，需容忍 502 重试 |
| RISK-03 | 本机未安装 PowerShell 7（`pwsh`） | 官方文档说明 Windows 上 `sdk-minimal` profile 的持久 shell 工具为 `pwsh`；缺失可能导致工具不可用（尚未实测） | 列为 M0-06 前置检查项：安装 PowerShell 7 或在测试中确认运行时自带/可配置替代 shell |
| RISK-04 | 全局 `core.autocrlf=true`，`core.longpaths` 未开启 | Windows 换行转换可能污染 Git Diff 证据；长路径（`workspaces/<task-id>/...`）可能超 260 字符 | 由 DeepSeek 在 M0-03 增加 `.gitattributes`（如 `* text=auto` 之外的显式规则）并评估 `core.longpaths=true`；需在报告中披露 |
| RISK-05 | `docs/` 处于未跟踪状态，`AGENTS.md` 不存在，工程脚手架文件均未创建 | M0-03 起步无基线约定文件；若提交时误把未跟踪 docs 一起提交需注意 | 由任务合同明确 M0-03 是否创建 `AGENTS.md` 与 `.gitignore`；docs 文档是否纳入提交由用户决定 |
| RISK-06 | 代理网络间歇性 502 / 超时 | `git ls-remote`、`pip` 可能偶发失败 | 命令级重试；证据中如实记录失败与重试结果 |
| RISK-07 | 当前环境无 `DEEPSEEK_API_KEY` | M0-06 真实调用 DeepSeek Harness 无法认证 | 由用户通过环境变量提供（不写入代码/Git/报告）；M0-06 前必须就绪 |

---

## 5. M0-01 验收标准核对

| 验收项 | 完成情况 | 证据位置 |
| --- | --- | --- |
| 1. 仓库是否存在 | ✅ 已实际检查 | §1 |
| 2. 默认分支是什么 | ✅ `main` | §1 |
| 3. 当前是否已有代码 | ✅ 无业务代码，仅空目录 | §1 |
| 4. 是否已有 README | ✅ 有（23 字节） | §1 |
| 5. 是否存在 AGENTS.md | ✅ 不存在 | §1 |
| 6. 是否存在 Python 工程 | ✅ 不存在 | §1 |
| 7. 本机 Python 版本 | ✅ 3.13.14（仅此一个版本） | §2 |
| 8. Git 版本 | ✅ 2.55.0.windows.3 | §2 |
| 9. 可用的测试环境 | ✅ venv 可用；pytest 未装；Node 22 / sqlite3 3.53.1 可用 | §2 |
| 10. WorkBuddy 当前工作区和文件操作权限 | ✅ 已实际读写验证 | §3 |
| 验收标准：所有环境信息来自实际检查 | ✅ 无推测项 | 全文 |

---

## 6. 证据命令摘录（实际输出）

```text
$ git branch -a
* main
  remotes/origin/HEAD -> origin/main
  remotes/origin/main

$ git status --short --branch
## main...origin/main
?? docs/

$ git ls-files
README.md

$ git remote -v
origin  https://github.com/ZhMenX/agent-engineering-hub.git (fetch)
origin  https://github.com/ZhMenX/agent-engineering-hub.git (push)

$ git --version
git version 2.55.0.windows.3

$ python --version
Python 3.13.14
(sys.executable = C:\Users\DELL\.workbuddy\binaries\python\versions\3.13.12\python.exe)

$ python -m pip --version
pip 26.1.2 from ...\python\versions\3.13.12\Lib\site-packages\pip (python 3.13)

$ python -m pip list
Package Version
------- -------
pip     26.1.2

$ python -c "import sqlite3; print(sqlite3.sqlite_version)"
3.53.1

$ node --version / npm --version
v22.23.4 / 10.9.9

$ git config --get core.autocrlf
true
(core.longpaths: 未设置)
```

（环境变量仅检查变量名，未输出任何密钥/token 值；`.dsh/.credentials.yaml` 未读取内容。）
