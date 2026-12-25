# ADR-006：Codex 接入方式 — V1 直接采用 app-server（JSON-RPC 2.0 双向协议）

- 状态：已采纳（待 TBD-04 按官方文档核实协议细节）
- 日期：2026-12-25

## 背景

早期设计对话倾向「V1 优先研究 Codex SDK」；交接分析（`handoff-codex-and-v1.0.md`）认为 V1 用
`codex exec --json`（CLI）即可，SDK 不是刚需。两种方案都**无法实现执行中途的人工确认**：
CLI 非交互，SDK 本质也是封装 `codex exec`；只有 `codex app-server`（JSON-RPC 2.0 双向协议，
官方桌面端 / VS Code 扩展同款）原生支持执行中途的审批与追问。

用户决定：**V1 直接上 app-server**（协作分支同步采用此路线）。

## 决策

- **主执行器**：新增 `CodexAppServerExecutor`（实现 `AgentExecutor` Protocol），通过
  `codex app-server` 常驻进程 + JSON-RPC 2.0 双向协议与 Codex 交互。
  - 支持**执行中途的人工确认**：高风险命令审批（批准/拒绝）、AI 追问（回答后继续执行）
  - 支持实时事件流（边跑边推前端）
  - 复用本机 `codex login` 登录态（ChatGPT Plus / 免费版），不读取凭据文件
- **降级备用**：`CodexCLIExecutor`（`codex exec --json`）仅作为无中途审批场景的降级选项（可选实现）
- **不采用**：`CodexSDKExecutor`（以 TypeScript 为主，Python 后端需 Node 桥接；且不具备双向审批）
- 业务代码仍只依赖 `AgentExecutor` 抽象（ADR-002），执行器可切换

## 交互设计（待实现）

- 平台 → 执行器：`execute(ctx)` 启动/复用 app-server 会话，发送任务提示词（Skill + 任务信息 +
  AGENTS.md + 已有产物 + 打回原因）
- 执行器 → 平台：收到 app-server 的审批请求 / 提问时，写事件（如 `approval.requested` /
  `agent.question`），AgentRun 进入**等待确认**状态，经 SSE 推前端
- 用户 → 平台 → 执行器：前端弹窗「批准 / 拒绝 / 回答」→ 平台 API 将决定回传执行器 →
  app-server 会话继续执行（同一次执行，不重跑）
- 未获批准的请求按拒绝处理；超时未响应可配置为自动拒绝

## 后果

- 正面：真正实现「遇到问题等你确认」的体验（批准危险命令、回答歧义问题后继续），无需重跑任务
- 负面：需要管理常驻子进程与双向 JSON-RPC 状态机（启动/初始化/会话/事件/审批请求/关闭/重连）；
  协议细节（方法名、事件格式、审批请求字段）属 TBD-04，须按官方文档核实后再实现
- `AgentExecutor` Protocol 可能需要扩展：审批回调（如 `resolve_approval(run_id, decision)` 或
  `ExecutionContext` 中的 `approval_handler`）——实现前在 module-interfaces.md 更新

## TBD-04（app-server 版，待核实）

1. `codex app-server` 的启动命令、传输方式（stdio / 其他）
2. 初始化、创建会话/线程、发送用户消息、接收事件的方法名与字段
3. 审批请求 / 用户输入请求的消息格式与应答方式
4. `codex login` 登录态能否被 app-server 复用；额度/限流错误的报错格式
5. 会话恢复（resume）方式

核实方式：安装 `@openai/codex` CLI 后，按官方文档与 `codex app-server` 实测，结论回填本 ADR。
