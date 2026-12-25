# ADR-002：AgentExecutor 抽象 — 与 Codex 解耦

- 状态：已采纳（含未核实项）
- 日期：2026-12-24

## 背景

平台以 Codex 为核心执行引擎，但需求明确要求"可替换模型或执行引擎"，且 Codex CLI/SDK 的程序化接口细节（TBD-04）尚未核实。

## 决策

业务代码（WorkflowEngine、AgentRuntime）只依赖 `AgentExecutor` Protocol 接口（见 module-interfaces.md），不直接调用 Codex。

实现矩阵：
- `MockExecutor`：V0.1 实现，用于测试和 CI，不依赖网络
- `CodexCLIExecutor`：✅ 已实现（2026-12-25），封装 `codex login status` 与 `codex exec --json --sandbox <mode> --cd <dir> --skip-git-repo-check -`（提示词走 stdin，解析 JSONL `item.completed` / `turn.completed` 事件，识别 `QUOTA_HIT`，支持超时与取消）
- `CodexSDKExecutor`：V0.2+ 评估（SDK 语言、无头登录方式待核实）

## 核实状态（2026-12-25）

1. **已核实并封装**：`codex exec --json --sandbox <mode> --cd <dir> --skip-git-repo-check -`、`item.completed`（`agent_message` / `file_change`）、`turn.completed`（`usage`）、`codex login status`。
2. **待本机实测**：免费版 / Plus 账号在 `codex login` 后的无头复用行为（需在安装 `@openai/codex` CLI 后通过设置页「测试连接 / Ping」验证）。
3. **仍待核实**：SDK 语言绑定方式与会话续跑 API 形态。

## 后果

- 正面：业务逻辑稳定，Codex 接口变化只影响一个实现类
- 负面：Mock 与真实执行器之间可能存在行为差异，需要在 V0.2 增加 Executor 层的契约测试

## 门禁影响

CodexCLIExecutor 实现属于 V0.1-04 的后续项，不阻塞当前门禁。
