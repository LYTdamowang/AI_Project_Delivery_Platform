# 阶段报告 — V1.0 第一版完整闭环

- 日期：2026-12-25
- 目标：按 `docs/01-requirements/coverage-matrix.md` 与 `docs/02-architecture/closed-loop-correction.md` 补齐未实现的核心功能，形成可运行、可演练的 V1.0 第一版闭环。

## 本次完成内容

### 1. 日志双层通道与统一脱敏（FR-09 / GAP-05）
- `server/src/utils/redact.py`：实现 OpenAI/Codex Key、GitHub Token、AWS Key、邮箱及敏感字典键（`password`/`passwd`/`secret`/`api_key`/`token`）脱敏。
- `server/src/services/run_logger.py`：原始输出与事件脱敏后按 JSONL 落盘到 `<workspace>/runs/<run_id>.jsonl`，支持分页读取。
- `server/src/services/scheduler.py`：`_emit` 接入脱敏；`_prepare_task` 与 `_finish_task` 写入 `runs/<run_id>.jsonl`。
- `server/src/api/agent.py`：新增 `GET /api/v1/agents/{run_id}/logs`。

### 2. 工作流自动驱动 + `tasks.json` 计划导入 + Mock 闭环执行器（GAP-05 核心）
- `server/src/executors/mock.py` / `__init__.py`：新增 `ArtifactProducingMockExecutor`（工厂键 `mock-demo`，严格遵守 `files_scope` 产出各阶段规范文档与 `docs/plan/tasks.json`）；保留原有 `MockExecutor` 行为不变。
- `server/src/services/workflow_driver.py`：`parse_tasks_plan`（含引用与环检测）、`import_tasks_from_plan`（拓扑序幂等导入）、`WorkflowDriver.drive_step`（规划 → 调度 → 同步产物 → 门禁推进，评审节点停下等待人工确认）。
- `server/src/api/workflow.py`：新增 `POST /api/v1/projects/{project_id}/drive` 与 `POST /api/v1/projects/{project_id}/tasks/from-plan`。

### 3. 断点恢复与失败任务恢复（FR-02 AC-02-1 / FR-09）
- `server/src/services/recovery.py`：`recover_interrupted_runs`（启动时恢复中断 `running` 任务/Run 并写 `recovery.resumed` 事件）、`recover_failed_tasks`。
- `server/src/main.py`：`lifespan` 启动时调用 `recover_interrupted_runs`。
- `server/src/api/workflow.py`：新增 `POST /api/v1/projects/{project_id}/recover`。

### 4. 文档与交付包中心（FR-08 AC-08-1）
- `server/src/services/delivery.py`：`generate_stage_report` 与 `generate_delivery_package`（交付说明、需求覆盖矩阵、验收报告 + Zip 交付包），幂等登记产物并写事件。
- `server/src/api/delivery.py`：新增 `POST /api/v1/projects/{project_id}/stage-report` 与 `POST /api/v1/projects/{project_id}/delivery-package`。

### 5. 效果评估指标（FR-10）
- `server/src/services/metrics.py`：单项目与全局指标计算（交付耗时、任务完成率、人工介入、返工次数、首次通过率、文档完整率、模板复用率、Token 汇总）。
- `server/src/api/metrics.py`：新增 `GET /api/v1/projects/{project_id}/metrics` 与 `GET /api/v1/metrics/summary`。

### 6. 仪表盘扩展与前端 V1.0 视图补全
- `server/src/api/dashboard.py`：`task_list` 附带 `depends_on`，`tasks` 统计补 `review`/`paused`/`cancelled`，新增 `recent_runs`。
- 前端新增组件：`client/src/components/TaskDagView.tsx`（SVG 拓扑依赖图）、`client/src/components/RunLogDrawer.tsx`（JSONL 日志抽屉）。
- 前端更新：`client/src/pages/ProjectDashboard.tsx` 增加「自动执行当前阶段（Mock 闭环）」「恢复失败任务」「生成交付包」按钮、效果评估指标条、任务列表/DAG 图切换与高级字段表单、产物全部/按阶段分组切换、Agent 执行记录列表。

## 测试与构建验证

- 新增测试：
  - `server/tests/test_v10_driver_and_logs.py`（8 用例，含 `initializing → completed` 端到端 Mock 全闭环）
  - `server/tests/test_v10_recovery_delivery_metrics.py`（5 用例）
- 后端全量测试：`207 passed, 1 warning in 132.28s`（全部通过；Pydantic v1 `class Config` 警告已消除，仅余 Starlette `TestClient` 的 `anyio.abc.BlockingPortal` 提示）。
- 前端类型检查与构建：`npm run build` 通过（`tsc --noEmit && vite build`，1.61s）。

- **追加（2026-12-25 Bug 全量修复 + CodexCLIExecutor）**：
  - 安全加固（#1/#2/#10/#14）：产物路径遍历拦截（403）与重复 `router` 清理、图片 `?inline=true` 预览；`SubprocessQualityRunner` 禁用 `shell=True` 并拦截 Shell 操作符；Adapter `/detect` 与 `/verify` 限制 `workspaces/` 内；`cli_path` 白名单 + `runtime_settings.json` 0600 权限；`PATCH /projects/{id}` 禁止跳过状态机（409）；GitHub 敏感扫描增加私钥头与 `.env` 文件。
  - 数据底座（#3/#9/#12）：默认 SQLite 路径固定为仓库 `server/data/app.db` 绝对路径；Pydantic v2 `SettingsConfigDict`；SQLite 开启 `PRAGMA foreign_keys=ON`、`WAL`、`busy_timeout=5000`；`DELETE /projects/{id}` 级联清理并移入 `.deleted/` 防“复活”；`sync_workspaces` 根目录缺失时不误删；新增 `POST /workspaces/sync`；`GET /projects/overview` 批量聚合消除 N+1。
  - 并发与状态机（#4/#5/#6/#7/#8）：`files_scope` 目录包含重叠判定；`task.scope_violation` / `reject_task` 清理脏 worktree；并行 worktree 失败禁静默退回主目录；`WorktreeManager.merge` 冲突自动 `merge --abort` 且 `accept_task` 返回 409、自动完成失败不标 `completed`；活跃执行器注册表真取消 + `_finish_task` 防覆盖；跨项目 `depends_on` 拦截（422）；`QUOTA_HIT` 不消耗重试额度；SSE/WS 短会话释放连接池。
  - 真实 Codex 接入（#11）：新建 `CodexCLIExecutor`（`codex exec --json` + JSONL 解析 + `QUOTA_HIT` 识别 + 超时/取消），`POST /settings/codex/test` 连通性测试；设置页支持切换 `cli`/`mock-demo`/`mock` 与测试连接/Ping。
  - 前端修复（#5/#13）：图片产物直接 `<img>` 预览；操作自动清旧错误；SSE 仅依赖 `[projectId]` 并真实展示连接态；并列「用当前执行器执行一步」与「Mock 闭环演练」按钮。
  - 测试与文档：更新 `test_v01_api.py` / `test_v01_workspace.py` / `test_v03_adapters.py`，新增 `test_bugfix_security_concurrency_codex.py`（17 用例）；清理 `conftest.py` 临时库；统一 `README.md`。

## 待后续处理（依赖外部条件或已延期项）

- 真实 `CodexCLIExecutor`（待 TBD-04 按官方文档核实参数与事件格式）
- 公司内部模板库与五层规则（待 OPEN-01/02）
- 此前审计发现的安全与并发 bug（按用户要求排期在第一版之后集中修复）
- 前端新视图浏览器截图存档（本轮未执行 Playwright 截图脚本）

## 门禁检查

| 条件 | 状态 | 说明 |
|------|------|------|
| 本阶段必需产物齐全 | ✅ | 日志脱敏、工作流驱动、断点恢复、交付包、指标评估、DAG 图与前端按钮全部落地 |
| 测试已运行并有报告（无 UI 阶段标「不适用」） | ✅ | 后端 `207 passed, 1 warning`，前端 `npm run build` 通过 |
| 相关文档已同步更新 | ✅ | 已更新 `api-design.md`、`event-model.md`、`coverage-matrix.md`、`PROJECT_STATUS.md` |
| 无未解决的阻塞问题 | ✅ | 第一版 Mock 闭环已完整跑通；外部依赖项均标注 TODO/TBD |

**结论：✅ V1.0 第一版核心闭环完成，后续转入 Bug 修复与真实 Codex 执行器接入**
