# 阶段 02 技术方案设计 — 文档大纲

状态：待用户确认。确认后按此逐份产出，每份产出后更新进度。

## 产出目录：docs/02-architecture/

| # | 文档 | 文件名 | 核心内容 | 对应需求 |
|---|------|--------|----------|----------|
| 1 | 总体架构设计 | `architecture-overview.md` | 分层架构图（Mermaid）、六层职责、模块边界与服务接口清单、进程模型（API 进程 / 后台执行器进程）、与 Codex 的解耦点 | FR 全部 |
| 2 | 核心抽象与接口设计 | `module-interfaces.md` | AgentExecutor / TemplateSource / PolicySource / GitProvider / EnvironmentVerifier / QualityRunner 六个核心接口的方法签名、时序、异常契约、实现类矩阵（真实 / Mock / 待实现） | FR-03/04/05/06/07/11 |
| 3 | 数据模型与 ER 图 | `data-model.md` | 实体清单、Mermaid ER 图、字段规范、外键与级联策略、JSON 字段约定（depends_on / config / extra_data）、迁移策略 | FR-01~11 |
| 4 | 工作流状态机与调度设计 | `workflow-design.md` | 项目阶段状态机（含门禁条件表）、任务级 DAG 与依赖判定、并发与资源约束（Plus 额度模型）、重试/熔断/断点恢复语义 | FR-02 |
| 5 | 事件模型设计 | `event-model.md` | 事件类型注册表（含 FR-11 新增的 repo.*/pr.*）、事件信封结构、脱敏规则、回放查询语义（AC-09-1）、EventBus 到 WebSocket/SSE 的演进路径 | FR-09 |
| 6 | API 设计 | `api-design.md` | 现有 V0.1 路由清单 + V0.2~V0.5 规划路由、请求/响应规范、错误码约定、分页与过滤约定 | FR-01~11 |
| 7 | 架构决策记录 | `adr/` 目录 | ADR-001 SQLite 选型；ADR-002 AgentExecutor 抽象（含 TBD-04 核实状态标注）；ADR-003 ChatGPT Plus 账号驱动与额度调度；ADR-004 GitHub 为代码权威源；ADR-005 自研轻量状态机而非引入工作流引擎 | FR-03/11 等 |
| 8 | 受管项目工作区结构设计 | `workspace-structure.md` | 最小固定骨架、动态结构决策、AGENTS.md 三节结构、公司资料注入点（OPEN-01/02） | FR-01/08 |
| 9 | 阶段报告 | `stage-report.md` | 本阶段执行内容、产物清单、遗留问题 | — |

## 写作约束

- 所有图用 Mermaid，嵌入文档，同图存到 `artifacts/diagrams/`（`.mmd` 源文件）。
- 接口签名直接给出 Python 签名，与现有代码风格一致（完整类型标注）。
- ADR 模板：背景 / 决策 / 后果 / 状态（含 TBD-04 的核实状态，未核实的明确标"未核实"）。
- 文档中不出现公司内部信息，OPEN-01~03 相关处标注预留接口。

## 与当前代码的差距（文档需如实记录）

1. `ProjectStatus` 枚举缺少 FR-02 要求的 `requirement_review`、`design_review`、`fixing` 状态 → ADR 记录，阶段 02 完成后补代码。
2. `Task.depends_on` 用 JSON 存数组，无 DAG 合法性校验（环检测）→ 数据模型与工作流设计中定义约束。
3. 测试共享 `data/app.db`，无隔离 → 属于测试改造项，列入遗留问题清单。
