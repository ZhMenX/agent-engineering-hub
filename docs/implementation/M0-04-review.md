# M0-04 数据持久化复核

2026-12-16 · feature/m0-04-persistence · 6ece5ed → 6502dfc → 7c01c6d · 复验通过

## 修复复验（7c01c6d）

- python -m pytest -q 全套 45 项通过，1 条已有 Starlette TestClient 弃用警告。git diff --check 6ece5ed 通过。
- 独立建立 0001 临时文件库，写入 A、B、C 三个任务以及 A 的 RA、事件和产物。升级至 0002 后 Alembic check 无差异。重连后 A 的记录仍在，WAL、外键开启，foreign_key_check 无违规。
- B 的状态事件和产物分别引用 RA，两次均触发外键错误。B 保持 DRAFT、版本 0，无残留事件或产物。
- 两个会话交错写入 C，旧写入触发 StatusConflictError。重新读取后重试成功，版本为 2，事件依次为 DRAFT → READY_FOR_PLAN → PLANNING。该验证覆盖交错写入，未做并发压力测试。

以下为 6502dfc 初审记录，修复单已关闭。下一步见 [M0-05 任务单](M0-05-brief.md)。

## 独立验证

- uv sync --locked --offline --check 核对当前环境 30 个包，无需更改。未做全新安装。
- .venv 下 python -m pytest -q 共 30 项通过，1 条已有 Starlette TestClient 弃用警告。
- 在临时文件数据库连续迁移两次，Alembic check 未发现差异。关闭引擎后重新连接，外键为 1，日志模式为 wal，数据仍在。状态变更引用不存在的 Run 时抛出 IntegrityError，回滚后仍为 DRAFT。
- git diff --check 6ece5ed 报告 alembic/versions/0001_initial_schema.py 第 4 行行尾空格。

## 可直接转发给 DeepSeek 的 M0-04-FIX-01 修复单

在 feature/m0-04-persistence 的 6502dfc 上继续，仅修复以下问题。允许修改 backend/models、backend/db、backend/repositories、alembic/versions、tests 和必要的 README 说明。保留未跟踪的 docs。禁止改动真实数据库、推送、合并或进入 M0-05。

### 1. 事件和产物允许跨任务引用 Run

在同一数据库创建 A、B，给 A 创建运行 RA。调用 TaskRepository.update_status 将 B 从 DRAFT 更新为 READY_FOR_PLAN，传入 run_id=RA，再通过 ArtifactRepository.create 将 B 的产物关联 RA。提交并重连后，两张表都保留了 (B, RA)，PRAGMA foreign_key_check 仍为空。0001 第 98–99、114–115 行的两个独立外键仅验证各自存在。

- 在数据库层约束非空 run_id 必须属于同一 task_id，同时允许仅关联任务的记录。覆盖直接写入、更新和 Repository 路径。不能仅在创建时做应用层检查。
- 保留 run_id 全局唯一性。若采用复合外键，避免 ON DELETE SET NULL 连带清空非空 task_id。明确并测试删除语义，保留事件与产物历史。
- 通过后续 Alembic 迁移兼容已有 0001 库。测试带已有合法记录的升级和全新初始化。对已有错配明确报错，不能静默删除或错误重绑。
- 验证跨任务事件、产物及状态变更全部被拒绝，失败后状态和事件数量不变。同任务及空 run_id 正常。

### 2. 旧会话可以写出不连续的状态历史

在独立文件数据库创建 C。会话 S1 用 TaskRepository.get 读取 C 并持有该对象。会话 S2 将 C 更新为 READY_FOR_PLAN 并提交。S1 随后调用 update_status 将 C 改为 PLANNING 并提交。重连后两条事件分别为 DRAFT → READY_FOR_PLAN 和 DRAFT → PLANNING。第二条前置状态错误。

- 在数据库写入时检查版本或预期状态，冲突时明确报错并回滚，不能只刷新 ORM 缓存。冲突后重新读取再重试，确保事件链连续且不重复。状态变更与事件写入保持同一事务。
- 用两个独立 Session 和临时文件库覆盖上述顺序。验证旧写入被拒绝、无虚假事件，重试后第二条为 READY_FOR_PLAN → PLANNING。无需实现完整状态机。

### 交付

清理 0001 第 4 行行尾空格，不改其既有迁移逻辑。运行全部测试、临时库升级、Alembic check 和 git diff --check 6ece5ed。独立提交，返回提交号、变更摘要、迁移兼容性、测试结果和未验证项。完成后停止等待复核。
