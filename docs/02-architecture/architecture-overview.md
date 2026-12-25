# 总体架构设计 — AI Project Delivery Platform

版本：v0.1 · 2026-12-24

---

## 1. 设计目标

以 Codex 为核心执行引擎，构建一套**通用、透明、可验证**的 AI 软件项目交付平台。

三个核心竞争力：
- **AI 自适应**：不写死技术栈，AI 识别项目并动态生成适配方案
- **自动化交付**：覆盖从需求到交付的完整流程，不只是写代码
- **透明可控**：全程可观察、可干预、可追溯，禁止黑箱

---

## 2. 分层架构

```mermaid
graph TB
    subgraph L1["① 可视化交互层（V0.4）"]
        UI["React 前端<br/>项目仪表盘 · 文档产物浏览 · 工作流视图<br/>Agent 监控 · 实时日志 · 代码变更"]
    end

    subgraph L2["② 平台核心管理层"]
        PM["Project Service<br/>项目/任务/AgentRun CRUD"]
        WF["Workflow Engine<br/>阶段状态机 · DAG 调度 · 熔断恢复"]
        EVT["Event Bus<br/>事件持久化 · 脱敏 · 推送"]
    end

    subgraph L3["③ AI Agent 执行层"]
        AE["AgentExecutor（抽象）<br/>CodexAppServerExecutor / CodexCLIExecutor / MockExecutor"]
        SK["Skills<br/>需求分析 · 方案设计 · 开发 · 测试 · 交付"]
    end

    subgraph L4["④ 知识资产层"]
        TS["TemplateSource（抽象）<br/>TODO OPEN-01"]
        PS["PolicySource（抽象）<br/>TODO OPEN-02"]
        HIST["历史项目经验库"]
    end

    subgraph L5["⑤ 技术栈适配层"]
        AC["Adapter Center<br/>AI 识别 → 生成 Adapter → 验证 → 入库"]
        EV["EnvironmentVerifier<br/>运行时环境检测"]
    end

    subgraph L6["⑥ 公共基础设施"]
        DB["SQLite<br/>（结构化元数据）"]
        FS["本地文件系统<br/>workspaces/ · artifacts/ · docs/"]
        GIT["GitProvider（抽象）<br/>GitHubProvider / LocalGitProvider"]
        LOG["结构化日志"]
    end

    UI <-->|"REST + WebSocket/SSE"| PM
    UI <-->|"REST + WebSocket/SSE"| WF
    UI <-->|"SSE"| EVT
    PM --> DB
    WF --> PM
    WF --> AE
    WF --> EVT
    AE --> SK
    AE --> EVT
    SK --> TS
    SK --> PS
    WF --> AC
    AC --> EV
    PM --> FS
    PM --> GIT
    AE --> FS
    EVT --> DB
    LOG --> FS
```

> 注：这是逻辑分层，不是物理部署图。V0.1 所有层在同一进程内运行。

---

## 3. 进程模型

```mermaid
graph LR
    subgraph "本地机器"
        FE["React Dev Server\n:3000"]
        API["FastAPI\n:8000\n（主进程）"]
        subgraph "API 进程内"
            BG["后台执行器\n（asyncio 任务）"]
        end
        CODEX["Codex CLI\n（子进程，每次 AgentRun 启动）"]
        DB2[("SQLite\ndata/app.db")]
        FS2["文件系统\nworkspaces/\nartifacts/"]
    end

    FE -->|HTTP/WS| API
    API --- BG
    BG -->|subprocess| CODEX
    API --- DB2
    API --- FS2
    CODEX --- FS2
```

**关键约束**：
- 前端关闭或刷新不影响 BG 执行器（AC-03-2）
- 每个受管项目有独立的工作目录（`workspaces/<project_id>/`），Codex 子进程限定在该目录内操作
- V0.1 只有一个并发 AgentRun（`codex_max_concurrency=1`），符合 Plus 额度约束

---

## 4. 模块边界与服务接口清单

| 模块 | 职责 | 对外接口 | 不跨越的边界 |
|------|------|----------|--------------|
| **ProjectService** | 项目/任务/AgentRun/产物的 CRUD 和状态流转 | `create_project` / `update_status` / `create_task` / `create_run` | 不直接操作文件系统；不调用 Codex |
| **WorkflowEngine** | 阶段状态机推进、任务 DAG 调度、门禁检查、熔断恢复 | `advance_stage` / `schedule_tasks` / `handle_failure` | 不写数据库（通过 ProjectService）；不执行 Agent |
| **AgentRuntime** | AgentExecutor 生命周期管理、日志收集、Token 统计 | `submit_run` / `cancel_run` / `get_run_log` | 不操作项目状态（通过 WorkflowEngine 回调）|
| **KnowledgeService** | 模板匹配、规则注入 | `match_template` / `get_policies` | 不写数据库；不调用 AI（TODO OPEN-01/02）|
| **AdapterCenter** | 技术栈识别、Adapter 生成/验证/复用 | `detect_stack` / `get_adapter` / `verify_adapter` | Adapter 只有 `is_verified=True` 才能被其他项目复用（AC-05-1）|
| **QualityCenter** | 构建、测试、Lint 执行与结果解析 | `run_build` / `run_tests` / `run_lint` | 不修改代码；只产出测试报告和事件 |
| **ArtifactService** | 文档、截图、Demo 的生成与索引 | `register_artifact` / `list_artifacts` / `get_artifact_url` | 不直接生成内容；由 Agent 和 Quality Center 调用 |
| **EventBus** | 事件发布、持久化、推送、脱敏 | `publish` / `subscribe` / `replay` | 不修改业务状态；脱敏后才持久化 |
| **GitProvider** | 仓库操作（clone/branch/push/PR） | `create_repo` / `create_branch` / `push` / `create_pr` | 不操作 `workspaces/` 外的路径；推送前校验目标 remote |

---

## 5. 与 Codex 的解耦点

```mermaid
graph LR
    WF["WorkflowEngine"] -->|"submit_run(task, prompt, context)"| AE
    subgraph "AgentExecutor 抽象"
        AE["AgentExecutor\n（接口）"]
    end
    AE -->|"V0.1 实现"| MOCK["MockExecutor\n（测试用）"]
    AE -->|"V1 主执行器（ADR-006）\n待 TBD-04 核实"| AS["CodexAppServerExecutor\ncodex app-server（JSON-RPC 2.0 双向）\n支持中途审批/追问"]
    AE -->|"降级备用\n（无中途审批）"| CLI["CodexCLIExecutor\ncodex exec --json ..."]
    AE -->|"不采用（ADR-006）"| SDK["CodexSDKExecutor"]

    CLI -->|"subprocess + stdout 解析"| CODEX["codex CLI\n（Plus 账号登录态）"]
```

**解耦原则**：WorkflowEngine 和 AgentRuntime 只依赖 `AgentExecutor` 接口，不知道底层是 app-server、CLI 还是 Mock。替换执行器不需要改业务代码。

---

## 6. 数据流：一次完整的 AgentRun

```mermaid
sequenceDiagram
    participant U as 用户/调度器
    participant WF as WorkflowEngine
    participant AR as AgentRuntime
    participant AE as AgentExecutor
    participant EB as EventBus
    participant DB as SQLite
    participant FS as 文件系统

    U->>WF: advance_stage(project_id)
    WF->>DB: 创建 Task 记录
    WF->>EB: publish(task.created)
    WF->>AR: submit_run(task)
    AR->>DB: 创建 AgentRun 记录（status=running）
    AR->>EB: publish(agent.started)
    AR->>AE: execute(prompt, workspace_path)

    loop 执行过程
        AE->>EB: publish(tool.called / command.executed / file.changed)
        AE->>FS: 读写 workspace 文件
    end

    AE-->>AR: ExecutionResult(status, output, tokens)
    AR->>DB: 更新 AgentRun（status=completed）
    AR->>EB: publish(agent.completed)
    AR->>WF: on_run_complete(result)
    WF->>WF: 门禁检查（产物是否齐全）
    WF->>DB: 更新 Project 阶段状态
    WF->>EB: publish(stage.advanced / stage.blocked)
```

---

## 7. 关键设计决策索引

| 决策 | ADR 编号 | 一句话结论 |
|------|----------|------------|
| 存储选型 | ADR-001 | SQLite 满足本地单用户需求，模块接口预留升级路径 |
| AgentExecutor 抽象 | ADR-002 | 解耦平台与 Codex，TBD-04 核实前用 Mock 开发 |
| ChatGPT Plus 账号驱动 | ADR-003 | 复用 `codex login` 登录态，默认并发数 1 |
| GitHub 为代码权威源 | ADR-004 | 本地只作工作副本，GitProvider 接口隔离实现 |
| 自研状态机 | ADR-005 | 阶段有明确依赖和门禁，不引入重型工作流引擎 |
