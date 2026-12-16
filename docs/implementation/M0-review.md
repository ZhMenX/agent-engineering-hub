# M0-01、M0-02 技术复核与实施边界

2026-12-16 · CONDITIONAL_GO · 仅建议下一步分发 M0-03，本记录不启动实施。

## 复核结论

| 调查 | 结论 | 证据与修正 |
| --- | --- | --- |
| [M0-01](m0-environment-audit.md) | 仓库调查通过，环境结论部分更正 | git branch -avv、git worktree list 和 git ls-files 确认 main 与本地 origin/main 同为 3ea2041，仅 README.md 已跟踪。不同客户端可见路径不同。 |
| [M0-02](m0-sdk-feasibility.md) | 通过静态可行性审查 | wheel 和文档只能证明接口或包存在。SDK 安装、真实执行、权限、恢复和取消均为 NOT_RUN。WorkBuddy 桌面 API 仍为 UNVERIFIED，报告未附对应官方原文链接。M0 继续文件交接。 |

复核发现 WorkBuddy 使用其托管 Python 3.13.14。Codex 会话用以下命令实测了其他可用工具。执行端需要独立检查路径，禁止硬编码用户目录或依赖 Codex 私有运行时。

```powershell
& "$HOME/.local/bin/uv.exe" --version
& "$HOME/AppData/Roaming/uv/python/cpython-3.12.15-windows-x86_64-none/python.exe" -I -B -c "import sys,venv,sqlite3;print(sys.version,sqlite3.sqlite_version)"
& "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/powershell/pwsh.exe" --version
```

结果为 uv 0.12.23、CPython 3.12.15、SQLite 3.53.1、PowerShell 7.6.9。PowerShell 仅验证了 Codex 随附程序可执行，Harness 的 PATH 仍待测。采用已有用户级 Python 3.12.x，避免依赖 WorkBuddy 托管解释器或额外安装 3.11。

## M0-04 至 M0-07 的验收补充

1. M0-04 保存 task_id、run_id、SDK session_id、dsh_home 和工作区映射。新 Run 不覆盖旧记录。恢复时核验归属、原目录与权限。目录失效时报告失败，不静默新建会话。
2. M0-05 让同步 SDK 在工作线程或独立进程执行。每个运行独占运行时，避免取消一个任务误伤其他任务。模拟测试覆盖取消与自然完成竞态。
3. M0-06 独立验证 [SDK 元数据](https://pypi.org/pypi/deepseek-harness-sdk/0.3.0rc2/json) 与 [Windows 运行包](https://pypi.org/pypi/deepseek-harness-runtime-bin/0.3.0rc2/json)。本次已查到同版 runtime、pydantic>=2.12,<3 和未撤回的 win_amd64 wheel（91,234,085 字节）。该版本为预发布候选，安装和握手通过后才能作为运行基线。
4. [SDK 使用说明](https://pypi.org/project/deepseek-harness-sdk/0.3.0rc2/) 中恢复选项不能直接当作构造参数。报告列出的配置类无 permission_mode 字段。先核对锁定版本的新会话权限设置方式，使用 sdk 配置，拒绝全权限回退。用隔离测试账户或等效边界、临时仓库和无敏感数据的外部测试目录验证仓内写入、仓外拒绝、shell 和恢复后的权限。无法确认边界时停止真实执行。
5. M0-06 在获得真实调用授权后验证文件修改、测试、事件、最终结果及重启恢复。密钥由执行环境提供，不写入仓库和日志。M0-07 验证取消、超时和异常退出。close() 仅作为候选停止手段，必须确认运行时及其子进程退出才可报告 CANCELLED。未确认停止前禁止自动重试。

## 可直接转发的 M0-03 任务单

> DeepSeek Harness，请仅执行 Agent Engineering Hub 的 M0-03。工作区 D:\Work\CompanyGit\ai。先读 docs/architecture/agent-engineering-hub-architecture.md、docs/implementation/M0-task-breakdown.md 和 docs/implementation/M0-review.md。保留未跟踪文档，在当前工作区创建独立任务分支，禁止提交 main、推送或改动 docs。若文档不可见或已有他人代码变更冲突，先报告。确认 Python 3.12.x 可执行后创建项目 .venv，仅在其中安装基础工程依赖。可修改 backend/、tests/、pyproject.toml、对应锁文件、.gitignore 和 README.md。实现合同要求的配置、日志、异常处理、启动入口和健康检查。实际启动并验证 GET /api/health，运行 pytest，报告解释器、命令、结果、含新增文件的 Git Diff、遗留问题、证据路径和提交状态。未执行项标记 NOT_RUN。不要集成 Harness SDK、调用模型 API 或实施 M0-04。完成后停止等待审核。
