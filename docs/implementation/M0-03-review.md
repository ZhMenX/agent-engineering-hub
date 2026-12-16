# M0-03 基础工程验收

2026-12-16 · feature/m0-03-bootstrap · 3ea2041 → 9248921

**M0-03 通过。** 2026-12-16 复核修复提交 6ece5ed，仅修改 tests/conftest.py 和 tests/integration/test_health.py，保留原断言，新增自定义服务名用例。git diff --check 9248921 通过。默认配置与 AEH_APP_NAME=audit-example 分别运行 python -m pytest -q，均为 10 passed、1 条既有弃用警告。

额外边界检查发现，AEH_PORT=70000 会在 conftest 导入 backend.main 时触发全局应用配置校验，早于自动 fixture。该值超出配置合同范围，不阻塞 M0-04。后续可延迟测试模块的应用导入，保持生产启动校验不变。

## 初审记录（9248921，修复前）

已核对 20 个变更文件的范围。未跟踪的 docs 不在提交内，另建 worktree 时需注意文档可见性。

| 独立检查 | 结果 |
| --- | --- |
| git diff --check main HEAD | 通过 |
| uv sync --locked --offline --check | 当前 .venv 的 27 个包与锁文件一致。全新环境安装 NOT_RUN |
| Python 3.12.15，python -m pytest -q | 9 项通过。Starlette 对 TestClient 使用 httpx 发出 1 条弃用警告 |
| Uvicorn 加载 backend.main:app，127.0.0.1 临时端口 | GET /api/health 返回 200、ok、agent-engineering-hub、0.1.0。GET /api/no-route 返回 404 和 HTTP_404。服务正常退出 |
| 设置 AEH_APP_NAME=audit-example 后重复测试 | 7 项通过，2 项失败。服务名正确采用环境变量，默认值断言失败 |

## 修复单（已完成）

仅修复 M0-03 测试隔离问题。在 feature/m0-03-bootstrap 上以 9248921 为基线，只改 tests/，保留未跟踪的 docs。不要修改业务配置优先级，不要升级依赖，不要开始 M0-04。

在仓库根目录启动新的 PowerShell 会话复现，结束后关闭该会话。

```powershell
.\.venv\Scripts\python.exe -m pytest -q
$env:AEH_APP_NAME = 'audit-example'
.\.venv\Scripts\python.exe -m pytest -q
```

失败位置为 tests/unit/test_config.py 第 13 行和 tests/integration/test_health.py 第 13 行。Settings(_env_file=None) 仍会读取进程环境。用 pytest monkeypatch 隔离测试依赖的 AEH_* 环境变量，保留默认值断言和显式覆盖测试。新增一项通过自定义服务名验证健康接口的回归测试，不得通过跳过测试或放宽断言消除失败。

两轮测试均须通过，提交修复后返回提交号、Git Diff、测试输出和警告，停止等待复核。

## 后续维护

- README 的错误示例展示 details 为 null，实际无详情时省略该字段。补充 API 文档时统一说明。
- 在新增含敏感字段的请求接口前，检查 backend/core/exceptions.py 的 exc.errors() 是否包含原始输入，避免在响应中回传敏感值。
