# 协作交接文档：V1.0 现状、Bug 修复摘要与 Codex 接入路线分析

- 日期：2026-12-25
- 仓库路径：`D:\AIProjectDeliveryPlatform`
- 用途：同步给其他协作 Agent，对齐当前分支最新工作区状态、避免基于旧提交重复开发，并明确 Codex SDK vs CLI vs `app-server` 的技术选型结论与下一步任务。

---

> **重要更新（2026-12-25）**：用户已正式审批决策：**平台统一采用 `codex app-server`（双向 JSON-RPC 2.0 over stdio），不再使用 `cli`（`codex exec`）与 `sdk`**。原 `codex_cli.py` 已移除，已替换为 `server/src/executors/codex_app_server.py`，并配套落地高风险操作双向审批中心（`/approvals`）与额度/用量看板（`/settings/codex/quota`）。以下历史对比仅供决策追溯。

---

## 1. 当前仓库与分支现状对齐

| 项目 | 状态 |
|------|------|
| `origin/master`（上游） | `72776b5`（含 V0.5 闭环、任务级模型、并行调度、Worktree + `files_scope`、Skills + `prompt_builder`） |
| `fork/feat/v1.0-closed-loop`（远端 Fork） | `ece694f`（已完成 V1.0 第一版核心闭环，未合并 `master`） |
| **本地工作区（`feat/v1.0-closed-loop`）** | 基于 `ece694f` **已完成 14 项审计 Bug 全量修复 + 真实 `CodexCLIExecutor` 接入 + 连接测试 API/UI**（**尚未 commit / push**） |
| 后端全量测试 | `207 passed, 1 warning in 132.28s`（Pydantic v1 告警已消除，仅余 Starlette `TestClient` 的 `anyio.abc.BlockingPortal` 提示） |
| 前端构建 | `npm run build`（`tsc --noEmit && vite build`）通过，1.61s |

> **重要对齐说明**：如果其他 Agent 只看了远端 Fork 的 `ece694f`，会看到 `get_executor("cli")` 仍抛 `NotImplementedError`。事实上，本地工作区已经落地了 `CodexCLIExecutor`（`server/src/executors/codex_cli.py`）和设置页连接测试能力，但尚未提交推送。

---

## 2. 核心技术判断：Codex SDK 是否是刚需？

### 结论

**在 V1 阶段，Codex SDK 不是刚需。** 对本平台的架构与使用模式而言，**`codex exec --json`（CLI）+ 后续按需升级 `codex app-server`（JSON-RPC 2.0）** 比强接 SDK 更轻量、更契合。

### 三种接入方式对比

| 维度 | `codex exec --json`（CLI，现已实现） | Codex SDK | `codex app-server`（JSON-RPC） |
|------|--------------------------------------|-----------|--------------------------------|
| 底层依赖 | 本地 `codex` CLI | 底层仍调用本地 `codex` 二进制 | 本地 `codex` 常驻进程 |
| 复用免费版 / Plus 登录态 | ✅ 直接复用 `codex login` | ✅ 依赖同套本地凭据 | ✅ |
| 按 Task 派工 + Worktree 隔离 | ✅ `--cd <worktree>` 原生契合 | ✅ | ✅ |
| 沙箱边界限制 | ✅ `--sandbox workspace-write` | ✅ | ✅ |
| 结构化事件 / Token 统计 | ✅ 解析 `--json` JSONL 流 | ✅ 封装后的事件对象 | ✅ 全量实时事件流 |
| 实时边跑边推前端 | ✅ 改为逐行异步读 `stdout` 即可实现 | ✅ `runStreamed()` | ✅ 原生流式 |
| 多轮会话恢复 | ✅ 保存 `thread_id` + `exec resume` | ✅ `resumeThread()` 更顺手 | ✅ `thread/resume` |
| **执行中途弹前端批准/拒绝危险命令** | ❌ 只能事前设沙箱，不能中途挂起审批 | ❌ 通常不支持完整双向审批 | ✅ **唯一原生支持** |
| **对 Python 后端的接入成本** | **最低**（标准子进程，无额外运行时） | **中高**（官方以 TS SDK 为主，Python 生态或需 Node 桥接） | **高**（需维护常驻进程与双向状态机） |

### 三个关键架构理由

1. **平台的核心模型是「无状态任务派工」，不是「长对话聊天」**
   - 每个 `Task` 分配独立 Git Worktree，每次执行由平台重新组装提示词（`Skill + 任务描述 + AGENTS.md + 已有产物 + 打回原因`）。
   - 这种「单任务单次执行 → `files_scope` 硬校验 → 合并或打回」的模型，正是 `codex exec --json` 最擅长的场景，不依赖 SDK 的长会话对象模型。
2. **“实时看到 AI 在干嘛”不需要靠 SDK**
   - 目前 `CodexCLIExecutor` 使用 `communicate()` 等待结束后读取输出；只需将其改为**逐行异步读取 `proc.stdout`**，收到 `item.completed` / 工具调用 / 文件修改即刻写事件并经现有 SSE 推给前端，即可获得实时进度可视化。
3. **真正需要超越 CLI 时，目标不是 SDK，而是 `app-server`**
   - 当平台需要实现 FR-09 的「高风险命令执行中途挂起 → 前端弹窗批准/拒绝 → 继续执行」时，应直接对接官方 VS Code / 桌面端同款 **`codex app-server`（JSON-RPC 2.0 双向协议）**。

### 分阶段演进路线

- **V1（当前）**：完成本机 `@openai/codex` 实测（TBD-04）→ 将 `CodexCLIExecutor` 升级为逐行流式解析并实时映射 `tool.called / command.executed / file.changed` 事件。
- **V1.x（按需）**：将 `thread.started` 的 `thread_id` 写入 `AgentRun.codex_session_id`，打回重做时通过 `codex exec resume` 延续上下文（仍无需引入 Node 桥接）。
- **V2（如需中途交互审批）**：在 `AgentExecutor` Protocol 下新增 `CodexAppServerExecutor`，业务层零改动无缝切换。

---

## 3. 本地已落地的 `CodexCLIExecutor` 与连通性测试能力

| 文件 | 说明 |
|------|------|
| `server/src/executors/codex_cli.py` | 新增 `CodexCLIExecutor`（实现 `AgentExecutor` Protocol）与 `parse_codex_jsonl()` |
| `server/src/executors/__init__.py` | `get_executor("cli")` 返回 `CodexCLIExecutor()`；`get_executor("sdk")` 仍抛 `NotImplementedError` |
| `server/src/services/codex_settings.py` | `cli_path` 白名单校验、`runtime_settings.json` 收敛 `0600` 权限、支持切换 `executor`（`cli`/`mock-demo`/`mock`）、新增 `test_connection(run_ping)` |
| `server/src/api/codex_settings.py` | 新增 `POST /api/v1/settings/codex/test?run_ping=false|true` |
| `client/src/pages/SettingsPage.tsx` | 增加执行器下拉切换、「测试连接（检查登录）」、「发一条只读测试指令（Ping）」按钮及安装/登录引导 |
| `docs/02-architecture/adr/ADR-002-agent-executor-abstraction.md` | 更新核实状态（标记 CLI 参数已封装、待本机实测） |

当前封装细节：
- 登录检查：`codex login status`（退出码 `0` 判定为已登录，复用 ChatGPT 免费版/Plus 登录态，不读取凭据文件）。
- 任务执行：`codex exec --json --sandbox <mode> --cd <workspace> --skip-git-repo-check -`（提示词经 `stdin` 传入，规避 Windows 命令行长度与转义问题）。
- 事件与 Token 解析：提取 `item.completed`（`agent_message` / `file_change`）与 `turn.completed`（`usage.input_tokens` / `usage.output_tokens`），写入 `raw_events` 并经 `utils.redact` 脱敏。
- 额度/限流识别：匹配 `usage limit`、`rate limit`、`quota`、`too many requests`、`limit reached`、`429` → 返回 `ExecutionStatus.QUOTA_HIT`（不计失败、不消耗重试次数）。
- 取消与超时：维护 `_procs[run_id]` 支持 `cancel(run_id)` 终止子进程；超时返回 `ExecutionStatus.TIMEOUT`。
- 只读连通测试：`POST /api/v1/settings/codex/test?run_ping=true` 在临时目录以 `read-only` 沙箱执行 `"Reply with OK only."`（超时 60s）。

---

## 4. 本地已完成的 14 项 Bug 修复摘要（请勿重复返工）

全部修复已由新增回归测试 `server/tests/test_bugfix_security_concurrency_codex.py`（17 用例）及全量 `207/207` 测试覆盖：

### P0 安全边界与数据底座
1. **产物路径遍历防护**：`server/src/api/artifact.py` 强制校验产物路径位于所属项目工作区内（越界返回 `403`），删除重复定义的 `router`；下载接口新增 `?inline=true` 支持图片按真实 MIME 返回。
2. **命令注入与目录边界防护**：`server/src/services/quality.py` 禁用 `shell=True` 并拦截 Shell 操作符；`server/src/api/adapter.py` 限制 `/detect` 与 `/verify` 仅能在 `workspaces/` 内运行；`cli_path` 白名单校验。
3. **SQLite 外键/WAL 与级联删除防复活**：`server/src/core/database.py` 开启 `PRAGMA foreign_keys=ON`、`journal_mode=WAL`、`busy_timeout=5000`；`DELETE /projects/{id}` 级联清理关联数据并将工作区移至 `.deleted/` 隐藏目录避免首页同步时“复活”。
4. **固定默认路径 & 工作区同步保护**：`server/src/core/config.py` 默认 DB 路径固定为仓库 `server/data/app.db` 绝对路径并升级为 Pydantic v2 `SettingsConfigDict`；`sync_workspaces` 在根目录缺失时不误删项目；新增 `POST /api/v1/workspaces/sync`。
5. **禁止绕过状态机**：`PATCH /projects/{id}` 禁止直接修改 `status`（返回 `409`），统一走 `/advance`、`/review`、`/cancel`。

### P1 调度、并发、Worktree 与连接池
6. **`files_scope` 父子目录重叠判定 & 脏 Worktree 清理**：`server/src/services/scheduler.py` 归一化路径并检测目录包含关系；越界失败、打回重做及取消时自动清理脏 Worktree；并行批次创建 Worktree 失败不再静默退回主目录。
7. **合并冲突自动回滚**：`server/src/services/worktree.py` 冲突时自动 `git merge --abort` 并增加 `worktree prune`；`accept_task` 遇冲突返回 `409` 不标 `completed`，自动完成失败同样置 `failed`。
8. **暂停/取消防覆盖 & 跨项目依赖 & `QUOTA_HIT` 重试计数**：维护活跃执行器注册表 `_ACTIVE_RUNS` 真取消并在 `_finish_task` 前 `refresh` 防止覆盖 `paused`/`cancelled`；拦截跨项目 `depends_on`（`422`）；重试计数前先 `db.flush()` 且仅统计 `failed`/`timeout`。
9. **SSE / WebSocket 连接池修复**：`server/src/api/stream.py` 改为短生命周期会话 + `asyncio.to_thread` 轮询；前端 `ProjectDashboard.tsx` SSE 仅依赖 `[projectId]` 并真实显示连接/重连/断开状态。

### P2 性能、前端体验与工程卫生
10. **消除首页 N+1 查询**：`GET /projects/overview` 改为批量 `GROUP BY` / `func.max` 聚合查询。
11. **前端预览与交互修复**：`ArtifactViewer.tsx` 图片产物直接用 `<img>` 预览；各操作自动清空旧错误提示；并列「用当前执行器执行一步」与「Mock 闭环演练」按钮；KPI 栏展示 `review`/`paused` 数量。
12. **敏感扫描与工程卫生**：`server/src/providers/github.py` 敏感扫描增加私钥头与 `.env` 文件检测；`conftest.py` 增加 `atexit` 自动清理临时测试库；`README.md` 统一启动说明与 Codex CLI 安装引导。

---

## 5. TBD-04 本机实测核实清单

### 本机环境现状（已探测）
- 存在 Windows Store 版 Codex 桌面端（`OpenAI.Codex`）与配置目录 `C:\Users\86186\.codex`。
- **注意**：Windows Store 版 `WindowsApps` 目录下的 `codex.exe` 受系统权限限制，外部命令行调用返回 `Access is denied`。
- 全局 `PATH` 中**尚未安装**独立的 `@openai/codex` CLI。

### 实测步骤
1. 安装官方 CLI 并登录（支持免费版 / Plus 账号）：
   ```powershell
   npm install -g @openai/codex
   codex login status
   # 若未登录：
   codex login
   ```
2. 启动后端（`D:\AIProjectDeliveryPlatform\server\src` 下执行 `..\.venv\Scripts\uvicorn.exe main:app --reload`）与前端（`D:\AIProjectDeliveryPlatform\client` 下执行 `npm run dev -- --host 127.0.0.1`）。
3. 打开 **http://127.0.0.1:3000** → **「Codex 设置」** 页：
   - 点击 **「测试连接（检查登录）」**，核实 CLI 版本与登录态；
   - 点击 **「发一条只读测试指令（Ping）」**，记录实际返回与 `exec --json` 的真实输出。
4. 实测需重点核实的字段（用于回填 ADR-002 / ADR-003）：
   - `codex exec --json` 的真实 JSONL 事件类型与字段名（与 `parse_codex_jsonl()` 对比）；
   - 免费版 / Plus 账号触达限流或额度上限时的真实 `stderr` / JSON 错误文本（补充 `_QUOTA_PATTERNS`）；
   - `thread.started` 中 `thread_id` 格式，供后续 `codex exec resume` 使用。

---

## 6. 给协作 Agent 的下一步建议任务清单

1. **完成 TBD-04 真机实测与适配微调**
   - 在本机安装并登录 `@openai/codex` 后，按真实 JSONL 事件和限额报错校准 `server/src/executors/codex_cli.py` 中的 `parse_codex_jsonl()` 与 `_QUOTA_PATTERNS`，并将实测结论回填至 `ADR-002` 与 `ADR-003`。
2. **将 `CodexCLIExecutor` 升级为逐行流式输出**
   - 把 `proc.communicate()` 改为逐行异步读取 `proc.stdout`，将 CLI 事件实时写入 `runs/<run_id>.jsonl` 并实时映射为平台事件（`tool.called` / `command.executed` / `file.changed`），让前端 SSE 在任务执行中实时显示进度。
3. **补齐「Codex 用量与额度监控看板」（当前尚未实现）**
   - 注：官方 CLI 无稳定接口查询免费/Plus 账户剩余额度百分比，建议基于平台本地数据展示：当前并发占用（运行中 AgentRun / `codex_max_concurrency`）、今日 / 近 7 天 / 累计 Token 消耗（输入/输出）、按项目消耗排行、近期 `quota.hit` 触达记录与等待恢复任务数。
4. **评审并提交当前工作区改动**
   - 确认本地 `feat/v1.0-closed-loop` 工作区改动无误后，按 `AGENTS.md` 提交规范（`<type>(<scope>): <中文描述>`）commit 并推送到 `fork/feat/v1.0-closed-loop`（保持不直接合并 `master`；向 `origin` 提 PR 需有写权限或从 Fork 发起）。
   - 另：`server/tests/` 下仍有 6 个修复 `conftest.py` 之前遗留的 `.tmp_test_*.db` 文件（已在 `.gitignore` 中，可按需手动清理）。
