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
- 后端全量测试：`212 passed, 1 warning in 242.15s`（含 `test_codex_app_server.py` 6 个真实 stdio JSON-RPC 2.0 集成测试；Pydantic v1 `class Config` 警告已消除）。
- 前端类型检查与构建：`npm run build` 通过（`tsc --noEmit && vite build`，2.84s）。

- **追加（2026-12-25 Bug 全量修复 + CodexCLIExecutor）**：
  - 安全加固（#1/#2/#10/#14）：产物路径遍历拦截（403）与重复 `router` 清理、图片 `?inline=true` 预览；`SubprocessQualityRunner` 禁用 `shell=True` 并拦截 Shell 操作符；Adapter `/detect` 与 `/verify` 限制 `workspaces/` 内；`cli_path` 白名单 + `runtime_settings.json` 0600 权限；`PATCH /projects/{id}` 禁止跳过状态机（409）；GitHub 敏感扫描增加私钥头与 `.env` 文件。
  - 数据底座（#3/#9/#12）：默认 SQLite 路径固定为仓库 `server/data/app.db` 绝对路径；Pydantic v2 `SettingsConfigDict`；SQLite 开启 `PRAGMA foreign_keys=ON`、`WAL`、`busy_timeout=5000`；`DELETE /projects/{id}` 级联清理并移入 `.deleted/` 防“复活”；`sync_workspaces` 根目录缺失时不误删；新增 `POST /workspaces/sync`；`GET /projects/overview` 批量聚合消除 N+1。
  - 并发与状态机（#4/#5/#6/#7/#8）：`files_scope` 目录包含重叠判定；`task.scope_violation` / `reject_task` 清理脏 worktree；并行 worktree 失败禁静默退回主目录；`WorktreeManager.merge` 冲突自动 `merge --abort` 且 `accept_task` 返回 409、自动完成失败不标 `completed`；活跃执行器注册表真取消 + `_finish_task` 防覆盖；跨项目 `depends_on` 拦截（422）；`QUOTA_HIT` 不消耗重试额度；SSE/WS 短会话释放连接池。
  - 真实 Codex 接入（#11）：新建 `CodexCLIExecutor`（`codex exec --json` + JSONL 解析 + `QUOTA_HIT` 识别 + 超时/取消），`POST /settings/codex/test` 连通性测试；设置页支持切换 `cli`/`mock-demo`/`mock` 与测试连接/Ping。
  - 前端修复（#5/#13）：图片产物直接 `<img>` 预览；操作自动清旧错误；SSE 仅依赖 `[projectId]` 并真实展示连接态；并列「用当前执行器执行一步」与「Mock 闭环演练」按钮。
  - 测试与文档：更新 `test_v01_api.py` / `test_v01_workspace.py` / `test_v03_adapters.py`，新增 `test_bugfix_security_concurrency_codex.py`（17 用例）；清理 `conftest.py` 临时库；统一 `README.md`。
- **追加（2026-12-25 正式切换至 `codex app-server`）**：
  - 按用户正式审批决策（更新 [ADR-002](../02-architecture/adr/ADR-002-agent-executor-abstraction.md)），移除 `codex_cli.py`，停用 `cli`/`sdk`，默认执行器切换为 `app_server`。
  - 新增 `server/src/executors/codex_app_server.py`（`CodexAppServerClient` + `CodexAppServerExecutor`）：双向 JSON-RPC 2.0 over stdio、握手、会话创建/恢复、流式 delta/item 回调、`turn/interrupt` 取消、`QUOTA_HIT` 识别、`account/rateLimits/read` 实时额度查询。
  - 新增高风险操作双向审批中心：`server/src/services/approvals.py` + `server/src/api/approval.py`（`GET /approvals`、`POST /approvals/{id}/resolve`）+ 项目详情页审批面板（`approval.required` / `approval.resolved`）。
  - 新增 Codex 额度与用量看板：`GET /api/v1/settings/codex/quota` + 设置页看板面板（当前并发占用、今日/近 7 天/累计 Token、官方实时额度快照、按项目排行、`quota.hit` 记录）。
  - 新增真实子进程 stdio JSON-RPC 集成测试 `server/tests/test_codex_app_server.py`（6 用例）。
- **追加（2026-12-25 Windows `codex-cli 0.180.0` 实测与兼容性修复）**：
  - `CodexAppServerClient` 改为 `subprocess.Popen` + 后台 daemon 读线程 + `loop.call_soon_threadsafe` + `threading.Lock`，解决 Windows `uvicorn --reload`（`SelectorEventLoop`）下 `create_subprocess_exec` 抛出空消息 `NotImplementedError()` 的问题，并补齐异常非空格式化与 Windows 停止清理逻辑。
  - 适配 `codex app-server 0.180.0` 真实协议：支持嵌套 `thread/tokenUsage/updated`（`params.tokenUsage.total.inputTokens` / `outputTokens`），并缓存 `account/rateLimits/updated` 通知。
  - 修复 `test_connection` 临时目录清理顺序（先 `executor.shutdown()` 再 `shutil.rmtree`），避免 Windows `WinError 32`。
  - 前端 `SettingsPage.tsx` 升级官方实时额度可视化进度条（套餐类型、可用状态、Credits、主/次窗口剩余/已用百分比与重置时间，原始 JSON 默认折叠）。
  - 验证结果：目标后端测试 `test_codex_app_server.py` + `test_bugfix_security_concurrency_codex.py` → `22 passed, 1 warning in 19.99s`；前端 `npm run build` 通过（`2.20s`）；本机直连 `GET /api/v1/settings/codex/quota` 返回 `live_rate_limits.available: true`，`POST /api/v1/settings/codex/test?run_ping=true` 返回 `ok: true`、`reply: "OK"`。
- **追加（2026-12-25 需求可见性、Worktree 解耦与「小任务步步评审」硬性规则改造）**：
  - 需求材料自动提交与内联：`requirement_input.py` 新增 `commit_requirement_paths()`，在保存/上传需求及 `Scheduler._prepare_task()` 创建 Worktree 前自动提交 `docs/requirements/raw/`；`prompt_builder.py` 内联需求正文（≤8000 字符）并注入「步步评审硬性规则」与 `design` 阶段拆解 `tasks.json` 提示。
  - Worktree 合并与清理彻底解耦：`worktree.py` 删除增加只读属性处理与重试；`codex_app_server.py` 增加空闲进程句柄回收 `recycle_shared_app_server_if_idle_sync()`；`finalize_task_worktree()` 合并成功后即使删除报 `Permission denied` 也仅记 `worktree.cleanup_deferred` 警告，不再误判为 `task.merge_conflict`。
  - Codex 硬性小任务步步评审 + 后台自动编排：`Scheduler` 对 `CodexAppServerExecutor` 强制单步（`capacity <= 1`）、存在 `review` 任务时拦截新派发、完成后强制进入 `review`；`WorkflowDriver` 新增后台驱动 `start_background_drive` / `stop_background_drive`（API：`/drive/start`、`/drive/stop`）；`task.py` 新增 `GET /tasks/{id}/review-preview` 并扩展 `accept`/`reject` 支持 `?auto_continue=true`。
  - 前端改造：`ProjectDashboard.tsx` 需求输入区改为「发送给 Codex 并开始执行」主入口；顶部精简保留「导出压缩包」及动态运行/恢复/评审按钮；置顶「待评审小任务（步步评审）」预览与确认面板；SSE 关键事件自动防抖刷新。
- **追加（2026-12-25 缓存误报越界消除、打回重做优化、失败态实时刷新与验收提速）**：
  - 消除缓存误触发越界：`workspace_init.py` 默认生成 `.gitignore`（屏蔽 `__pycache__/`、`.pytest-tmp/` 等）；`codex_app_server.py` 注入 `PYTHONDONTWRITEBYTECODE=1`；`scheduler.py` 新增 `is_ignorable_cache_path()` 与 `_purge_untracked_cache_files()`，在校验范围与提交前过滤/清理缓存。
  - 优化打回重做：`task.py` 中 `review` 状态打回保留原 Worktree 让 Codex 原地修改（`failed`/`completed` 打回仍清理脏目录）；`prompt_builder.py` 强化打回要求与中文注释落实指令；`ProjectDashboard.tsx` 移除 `window.prompt()`，改为带常用快捷意见标签的美观「打回重做」弹窗。
  - 修复状态滞后与验收延迟：`workflow_driver.py` 退出循环时发出 `workflow.idle`；前端扩充 SSE 刷新事件列表并增加运行态 3s 兜底轮询；`finalize_task_worktree()` 支持 `async_cleanup=True` 后台异步清理 Worktree（`accept_task` 启用），配合前端 `busyTaskId` 即时反馈。

## 待后续处理（依赖外部条件或已延期项）

- 公司内部模板库与五层规则（待 OPEN-01/02）
- 前端新视图浏览器截图存档（本轮未执行 Playwright 截图脚本）

## 门禁检查

| 条件 | 状态 | 说明 |
|------|------|------|
| 本阶段必需产物齐全 | ✅ | 日志脱敏、工作流驱动、断点恢复、交付包、指标评估、DAG 图与前端按钮全部落地 |
| 测试已运行并有报告（无 UI 阶段标「不适用」） | ✅ | 切换前全量 `212 passed, 1 warning`；Windows 联调修复后目标测试 `22 passed, 1 warning`，前端 `npm run build` 通过；真实 `Ping` 与实时额度查询均已实测通过 |
| 相关文档已同步更新 | ✅ | 已更新 `ADR-002`、`api-design.md`、`event-model.md`、`coverage-matrix.md`、`PROJECT_STATUS.md` |
| 无未解决的阻塞问题 | ✅ | 第一版 Mock 闭环及真实 `codex app-server` 握手/实时额度均已跑通；外部依赖项均标注 TODO/OPEN |

**结论：✅ V1.0 第一版闭环、审计问题修复与 `codex app-server` 实测接入均已完成**
