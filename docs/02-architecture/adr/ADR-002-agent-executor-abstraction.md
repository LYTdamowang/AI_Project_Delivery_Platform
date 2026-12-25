# ADR-002：AgentExecutor 抽象 — 正式采用 `codex app-server`

- 状态：已采纳（2026-12-25 用户审批确认）
- 日期：2026-12-24（2026-12-25 更新）

## 背景

平台以 Codex 为核心执行引擎，业务层通过 `AgentExecutor` Protocol 与具体执行方式解耦。
在评估 `codex exec`（一次性 CLI）、Codex SDK 与 `codex app-server`（常驻 JSON-RPC 2.0 双向服务）后，用户于 **2026-12-25** 正式决策：**直接采用 `codex app-server` 作为唯一正式 Codex 执行引擎，不再使用 `cli`（`codex exec`）与 `sdk`**。

## 决策

1. 业务代码（`WorkflowEngine`、`Scheduler`、`AgentRuntime`）只依赖 `AgentExecutor` Protocol 接口。
2. 正式执行器矩阵：
   - `CodexAppServerExecutor`（`app_server`，默认）：通过 `codex app-server` 双向 JSON-RPC 2.0 over stdio 驱动，原生支持流式事件、会话创建/恢复（`thread/start` / `thread/resume`）、中途中断（`turn/interrupt`）、高风险操作双向审批（`item/*/requestApproval`）与官方额度查询（`account/rateLimits/read`）。
   - `MockExecutor`（`mock`）：单元测试与 CI 替身，不访问网络、不写文件。
   - `ArtifactProducingMockExecutor`（`mock-demo`）：离线全闭环演示执行器，严格遵循 `files_scope` 产出各阶段规范文档与 `tasks.json`。
3. 废弃项：`cli`（原 `codex_cli.py` 已移除）与 `sdk` 不再实现，工厂函数 `get_executor("cli" | "sdk")` 明确抛出 `ValueError` 并提示已统一为 `app_server`。

## 核实状态（TBD-04）

1. **已在本机实测核实（2026-12-25，Windows `codex-cli 0.180.0`，ChatGPT Free 账号）**：
   - 握手：`initialize` → 返回 `userAgent` / `codexHome` / `platformFamily` / `platformOs`，随后发送 `initialized` 通知。
   - 会话：`thread/start` → 返回 `result.thread.id`（`thread/resume` 沿用同一 `threadId` 协议）。
   - 回合：`turn/start` → 实时推送 `item/agentMessage/delta`（`params.delta`）、`item/completed`（`item.type: "agentMessage"` / `"fileChange"` / `"commandExecution"` 等）、`turn/completed`。
   - Token 用量：`thread/tokenUsage/updated` 实测为嵌套结构 `params.tokenUsage.total.inputTokens` / `outputTokens`（代码同时兼容扁平字段与 `turn.usage`）。
   - 双向审批：`item/commandExecution/requestApproval`、`item/fileChange/requestApproval`（回复 `decision: accept | acceptForSession | decline`）。
   - 实时额度：`account/rateLimits/read` → 返回 `ordinaryUsageAllowed` 与 `rateLimits`（`planType`、`primary.{usedPercent, windowDurationMins, resetsAt}`、`secondary`、`credits`、`spendControlReached`）；回合中亦推送 `account/rateLimits/updated` 通知。
2. **Windows 事件循环兼容性核实**：
   - `uvicorn --reload` 在 Windows 默认使用 `SelectorEventLoop`，不支持 `asyncio.create_subprocess_exec`（会抛出空消息 `NotImplementedError()`）。
   - `CodexAppServerClient` 已改为 `subprocess.Popen` + daemon 读线程 + `loop.call_soon_threadsafe` 投递，并使用 `threading.Lock` 保护 stdin 写入，同时在 `test_connection` 中先 `executor.shutdown()` 再清理临时目录（避免 Windows `WinError 32`）。

## 后果

- 正面：一套协议同时打通实时流式日志、会话续跑、双向高风险审批与官方额度读取，不再受制于单向 CLI 限制或 TS SDK 桥接成本。
- 负面：需维护长生命周期子进程与异步请求/审批状态机（已通过 `asyncio.Lock`、生命周期优雅退出、超时自动 `decline` 与集成测试保障）。
