# 数据模型与 ER 图

版本：v0.1 · 2026-12-24

---

## 1. 实体清单

| 实体 | 表名 | 职责 |
|------|------|------|
| Project | projects | 一个客户交付项目 |
| TechnologyComponent | technology_components | 项目内的一个技术组件（一个项目可含多个）|
| Task | tasks | 项目中的具体工作任务，含 DAG 依赖 |
| AgentRun | agent_runs | 一次 AI 对任务的实际执行 |
| Event | events | 所有关键动作产生的事件（FR-09）|
| DocumentArtifact | document_artifacts | 阶段产出的文档、截图、报告 |
| Template | templates | 项目模板记录（TODO OPEN-01）|
| TechnologyAdapter | technology_adapters | AI 生成并验证的技术栈适配器 |

---

## 2. ER 图

```mermaid
erDiagram
    Project {
        int     id PK
        string  name
        string  customer
        string  status
        string  priority
        string  technology_type
        json    technology_stack
        string  project_path
        string  git_repository
        int     template_id FK
        bool    needs_human_review
        bool    human_reviewed
        json    extra_data
        datetime created_at
        datetime updated_at
        datetime completed_at
    }

    TechnologyComponent {
        int     id PK
        int     project_id FK
        string  name
        string  language
        string  framework
        string  build_tool
        string  test_tool
        string  work_dir
        int     adapter_id FK
        json    config
        datetime created_at
    }

    Task {
        int     id PK
        int     project_id FK
        string  name
        string  task_type
        string  status
        int     priority
        json    depends_on
        json    config
        datetime created_at
        datetime started_at
        datetime completed_at
        datetime updated_at
    }

    AgentRun {
        int     id PK
        int     task_id FK
        int     project_id FK
        string  agent_type
        string  run_type
        string  status
        string  error_message
        string  codex_task_id
        string  codex_session_id
        int     input_tokens
        int     output_tokens
        float   estimated_cost
        json    config
        datetime created_at
        datetime started_at
        datetime completed_at
        datetime updated_at
    }

    Event {
        int     id PK
        int     project_id FK
        int     task_id FK
        int     agent_run_id FK
        string  event_type
        string  severity
        text    message
        json    details
        json    context
        datetime created_at
    }

    DocumentArtifact {
        int     id PK
        int     project_id FK
        int     task_id FK
        int     agent_run_id FK
        string  document_type
        string  document_name
        string  file_path
        string  file_url
        string  stage
        string  version
        datetime created_at
        datetime updated_at
    }

    Template {
        int     id PK
        string  name
        string  template_type
        json    supported_technologies
        string  source_path
        bool    is_active
        json    config
        datetime created_at
        datetime updated_at
    }

    TechnologyAdapter {
        int     id PK
        string  name
        string  version
        json    languages
        json    frameworks
        json    build_tools
        json    test_tools
        json    config
        bool    is_verified
        datetime last_verified_at
        datetime created_at
        datetime updated_at
    }

    Project          ||--o{ TechnologyComponent : "包含"
    Project          ||--o{ Task               : "包含"
    Project          ||--o{ AgentRun           : "产生"
    Project          ||--o{ Event              : "产生"
    Project          ||--o{ DocumentArtifact   : "产生"
    Task             ||--o{ AgentRun           : "执行"
    Task             ||--o{ Event              : "产生"
    Task             ||--o{ DocumentArtifact   : "产生"
    AgentRun         ||--o{ Event              : "产生"
    AgentRun         ||--o{ DocumentArtifact   : "产生"
    Template         ||--o{ Project            : "模板来源"
    TechnologyAdapter||--o{ TechnologyComponent: "适配"
```

---

## 3. 关键字段规范

### 3.1 Project.status 枚举（完整版）

> GAP-02：当前代码缺少 `requirement_review`、`design_review`、`fixing` 三个状态，待阶段 02 文档完成后补齐代码。

| 值 | 含义 | 下一状态 | 门禁条件 |
|----|------|----------|----------|
| `initializing` | 刚创建，工作区初始化中 | `requirement_analysis` | 工作区目录和 git 初始化完成 |
| `requirement_analysis` | 需求分析 Agent 执行中 | `requirement_review` | 需求文档产物齐全 |
| `requirement_review` | 等待人工确认需求 | `design` | 人工标记 `human_reviewed=true` |
| `design` | 技术方案 Agent 执行中 | `design_review` | 技术方案文档产物齐全 |
| `design_review` | 等待人工确认技术方案 | `prototyping` | 人工标记 `human_reviewed=true` |
| `prototyping` | UI/Demo 生成中 | `developing` | 原型截图产物齐全 |
| `developing` | 开发 Agent 执行中 | `testing` | 源代码提交且构建通过 |
| `testing` | 测试执行中 | `delivering` / `fixing` | 全部测试通过 / 有失败 |
| `fixing` | 修复 Agent 执行中 | `testing` | 修复完成（循环上限见 FR-02 AC-02-3）|
| `delivering` | 交付文档整理中 | `completed` | 交付包和验收报告齐全 |
| `completed` | 已完成交付 | — | — |
| `cancelled` | 已取消 | — | — |

### 3.2 Task.depends_on — JSON 数组约定

```json
[1, 3, 5]   // 任务 ID 列表，整数
[]          // 无依赖
```

**约束**：
- 存储时必须做 DAG 合法性检查（无环）——GAP-03，待补实现
- 只引用同一 Project 下的 Task ID
- 被引用的 Task 必须存在（创建时校验）

### 3.3 AgentRun.run_type 枚举

| 值 | 含义 |
|----|------|
| `initial` | 首次执行 |
| `retry` | 执行失败后自动重试 |
| `fix` | 由修复 Agent 触发的修复执行 |
| `verification` | 修复后的复测执行 |

### 3.4 JSON 字段约定

| 字段 | 类型 | 空值约定 | 示例 |
|------|------|----------|------|
| `technology_stack` | `dict` | `null` 或 `{}` | `{"language": "java", "framework": "spring-boot", "build_tool": "maven"}` |
| `extra_data` | `dict` | `{}` | 自由扩展字段，不做结构要求 |
| `config` | `dict` | `{}` | 执行配置，格式由各 Agent/Runner 定义 |
| `depends_on` | `list[int]` | `[]` | 依赖的 Task ID 列表 |

---

## 4. 外键与级联策略

| 关系 | 级联删除 | 说明 |
|------|----------|------|
| Project → Task | ❌ 不级联 | 删除项目前必须先取消所有任务，防止误删执行中的 Agent |
| Project → AgentRun | ❌ 不级联 | 同上 |
| Project → Event | ✅ 级联（软删除） | 事件只做归档，不物理删除 |
| Task → AgentRun | ❌ 不级联 | AgentRun 是执行证据，不随任务删除 |
| AgentRun → Event | ✅ 级联 | 执行实例删除时一并清理事件 |

> V0.1 SQLite 外键约束需在连接时显式开启（`PRAGMA foreign_keys = ON`），已在 `core/database.py` 的 `connect_args` 中处理。

---

## 5. TechnologyComponent — 设计说明

这是当前代码里缺少的实体（GAP，待 V0.2 实现），设计在此预留。

一个 Project 可以包含多个技术组件（如：Java 后端 + Vue 前端 + Python AI 服务），每个组件有独立的：
- 工作目录（`workspaces/<project_id>/<component_name>/`）
- 技术栈配置（language / framework / build_tool / test_tool）
- 关联的 TechnologyAdapter（`adapter_id`，`is_verified=True` 才能复用）
- Git Worktree（并行开发时隔离）

---

## 6. 迁移策略

V0.1 使用 `Base.metadata.create_all()` 直接建表（适合初期快速迭代）。V0.2 引入 Alembic 做版本化迁移，支持字段增减而不丢失数据。
