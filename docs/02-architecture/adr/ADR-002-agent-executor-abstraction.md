# ADR-002：AgentExecutor 抽象 — 与 Codex 解耦

- 状态：已采纳（含未核实项）
- 日期：2026-12-24

## 背景

平台以 Codex 为核心执行引擎，但需求明确要求"可替换模型或执行引擎"，且 Codex CLI/SDK 的程序化接口细节（TBD-04）尚未核实。

## 决策

业务代码（WorkflowEngine、AgentRuntime）只依赖 `AgentExecutor` Protocol 接口（见 module-interfaces.md），不直接调用 Codex。

实现矩阵：
- `MockExecutor`：V0.1 实现，用于测试和 CI，不依赖网络
- `CodexAppServerExecutor`：**V1 主执行器**（见 ADR-006）——`codex app-server`（JSON-RPC 2.0 双向协议），支持执行中途审批/追问
- `CodexCLIExecutor`：降级备用（`codex exec --json`，无中途审批能力）
- `CodexSDKExecutor`：不采用（见 ADR-006）

## 未核实项（TBD-04）

以下内容在核实前**不得写死在代码中**：
1. `codex app-server` 的启动方式、传输协议、初始化与会话方法、事件格式、审批请求字段
2. ChatGPT Plus 登录态能否被 app-server 复用
3. 会话创建/恢复/续跑的 API 形态
4. `codex exec --json` 的参数与输出格式（仅降级备用执行器需要）

核实方式：以官方文档为准实现 CodexAppServerExecutor，实现前先写最小冒烟脚本验证协议。

## 后果

- 正面：业务逻辑稳定，Codex 接口变化只影响一个实现类
- 负面：Mock 与真实执行器之间可能存在行为差异，需要在 V0.2 增加 Executor 层的契约测试

## 门禁影响

CodexCLIExecutor 实现属于 V0.1-04 的后续项，不阻塞当前门禁。
