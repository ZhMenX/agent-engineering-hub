# Agent Engineering Hub

Agent Engineering Hub 是一个面向个人开发者的多 Agent 工程协作系统。当前仓库处于 M0 阶段，仅包含 Python 后端基础工程。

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
├── schemas/           Pydantic 响应模型
└── main.py            FastAPI 应用工厂与启动入口
tests/
├── unit/              配置、日志、异常处理测试
└── integration/       健康检查接口测试
```

当前范围仅为基础工程，不包含数据库模型、Agent 适配器、Harness SDK 接入及前端。
