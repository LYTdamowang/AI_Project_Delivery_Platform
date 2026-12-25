# AI Project Delivery Platform — 项目状态总览

> 本文件是唯一的全局状态汇聚点，每个阶段文档写完、每次测试跑完后自动更新。
> 状态标记：✅ 完成　◐ 进行中　❌ 未通过门禁　⬜ 未开始

---

## 开发阶段状态

| 阶段 | 状态 | 门禁 | 关键结论摘要 | 产出文件 |
|------|------|------|--------------|----------|
| 00 项目初始化 | ✅ | ✅ | Git 仓库已建；AGENTS.md、目录结构、任务清单齐全 | [stage-report](docs/00-initialization/stage-report.md) |
| 01 需求分析 | ✅ | ✅ | FR-01~FR-11 含 AC 编号；OPEN-01~03 预留接口；OPEN-04 已确认 | [requirements-spec](docs/01-requirements/requirements-spec.md) · [open-questions](docs/01-requirements/open-questions.md) · [stage-report](docs/01-requirements/stage-report.md) |
| 02 技术方案 | ✅ | ✅ | 7 份设计文档 + 5 份 ADR 产出；接口层含 TBD-04 未核实项标注；GAP-01 补偿完成 | [architecture](docs/02-architecture/architecture-overview.md) · [interfaces](docs/02-architecture/module-interfaces.md) · [data-model](docs/02-architecture/data-model.md) · [workflow](docs/02-architecture/workflow-design.md) · [events](docs/02-architecture/event-model.md) · [api](docs/02-architecture/api-design.md) · [ADR×5](docs/02-architecture/adr/ADR-001-sqlite-storage.md) · [stage-report](docs/02-architecture/stage-report.md) |
| 03 UI 原型 | ⬜ | — | — | — |
| 04 开发 | ◐ | — | V0.1~V0.4 完成；V0.5、V1.0 闭环、14 项审计 Bug 修复及统一 `codex app-server`（含双向审批、实时额度进度条及 Windows `0.180.0` 实测）完成 | [stage-report-v0.1](docs/04-development/stage-report-v0.1.md) · [stage-report-v0.2](docs/04-development/stage-report-v0.2.md) · [stage-report-v0.3](docs/04-development/stage-report-v0.3.md) · [stage-report-v0.4](docs/04-development/stage-report-v0.4.md) · [stage-report-v0.5](docs/04-development/stage-report-v0.5.md) · [stage-report-v1.0](docs/04-development/stage-report-v1.0.md) |
| 05 测试 | ◐ | — | 切换前全量 212/212 通过；Windows 联调修复后目标测试 22/22 通过、前端构建通过、真实 `Ping`/`account/rateLimits/read` 实测通过；正式测试报告待落档 | 全部测试见 `server/tests/` |
| 06 交付 | ⬜ | — | — | — |

---

## V0.1 任务清单

| 编号 | 任务 | 状态 | 产出 |
|------|------|------|------|
| V0.1-01 | 数据模型与数据库初始化 | ✅ | [database.py](server/src/models/database.py) · [database.py(core)](server/src/core/database.py) |
| V0.1-02 | 事件 API（记录与查询） | ◐ | [event.py](server/src/api/event.py)（EventBus/SSE 在 V0.4）|
| V0.1-03 | 项目初始化服务（工作区 + git init + AGENTS.md 骨架） | ✅ | [workspace_init.py](server/src/services/workspace_init.py) |
| V0.1-04 | AgentExecutor 抽象 + Mock 执行器 | ◐ | [interfaces.py](server/src/core/interfaces.py) · [mock.py](server/src/executors/mock.py)（CodexCLI 待 TBD-04）|
| V0.1-05 | 全部路由模块 | ✅ | [project](server/src/api/project.py) · [task](server/src/api/task.py) · [agent](server/src/api/agent.py) · [event](server/src/api/event.py) · [artifact](server/src/api/artifact.py) · [template](server/src/api/template.py) |
| V0.1-06 | 单元/集成测试，输出测试报告 | ◐ | [test_v01_api.py](server/tests/test_v01_api.py) · [test_v01_workspace.py](server/tests/test_v01_workspace.py)（34/34 通过，报告待落档）|
| V0.1-07 | GitProvider 接口 + GitHub 实现 | ✅ | [github.py](server/src/providers/github.py) · [interfaces.py](server/src/core/interfaces.py) |

---

## V0.2 任务清单

| 编号 | 任务 | 状态 | 产出 |
|------|------|------|------|
| V0.2-01 | 阶段状态机 + 门禁检查 + advance/review/cancel API | ✅ | [state_machine.py](server/src/workflow/state_machine.py) · [workflow_engine.py](server/src/services/workflow_engine.py) · [project.py](server/src/api/project.py) |
| V0.2-02 | 任务 DAG 调度 + 并发控制 + 重试熔断 + QUOTA_HIT 等待 | ✅ | [scheduler.py](server/src/services/scheduler.py) · [api/scheduler.py](server/src/api/scheduler.py) |
| V0.2-03 | 模板匹配（demo 模板库，OPEN-01 占位） | ✅ | [template_source.py](server/src/services/template_source.py) · `assets/templates/projects/` |
| V0.2-04 | Git Worktree 隔离 | ✅ | [worktree.py](server/src/services/worktree.py) |
| V0.2-05 | GitHub 分支 + PR 任务交付流程 | ✅ | [pr_flow.py](server/src/services/pr_flow.py) · [project.py](server/src/api/project.py) |

---

## V0.3 任务清单

| 编号 | 任务 | 状态 | 产出 |
|------|------|------|------|
| V0.3-01 | 执行环境检测 | ✅ | [environment.py](server/src/services/environment.py) · [api/environment.py](server/src/api/environment.py) |
| V0.3-02 | 质量执行器（build/test/lint） | ✅ | [quality.py](server/src/services/quality.py) |
| V0.3-03 | 技术栈识别 + Adapter 声明式规格 + 验证入库 | ✅ | [adapters.py](server/src/services/adapters.py) · [api/adapter.py](server/src/api/adapter.py) |
| V0.3-04 | 自动构建/自动测试接入工作流 | ✅ | [quality_center.py](server/src/services/quality_center.py) · [api/quality.py](server/src/api/quality.py) |
| V0.3-05 | TechnologyComponent 模型 | ✅ | [database.py](server/src/models/database.py) · [api/component.py](server/src/api/component.py) |

---

## V0.4 任务清单

| 编号 | 任务 | 状态 | 产出 |
|------|------|------|------|
| V0.4-01 | 后端仪表盘接口 + 产物内容读取 | ✅ | [dashboard.py](server/src/api/dashboard.py) · [artifact.py](server/src/api/artifact.py) |
| V0.4-02 | React 前端：项目列表 + 仪表盘 + 文档产物浏览 | ✅ | [client/src](client/src/App.tsx) · [UI 原型说明](docs/03-ui-design/dashboard-prototype.md) |
| V0.4-03 | 实时事件（WebSocket / SSE） | ✅ | [stream.py](server/src/api/stream.py) · [ProjectDashboard.tsx](client/src/pages/ProjectDashboard.tsx) |
| V0.4-04 | 暂停 / 恢复操作 | ✅ | [task.py](server/src/api/task.py) · [agent.py](server/src/api/agent.py) |
| V0.4-05 | 前端截图存档 | ✅ | [v04-dashboard.png](artifacts/screenshots/development/v04-dashboard.png) · [v04-artifact-viewer.png](artifacts/screenshots/development/v04-artifact-viewer.png) |
| V0.4-06 | 项目详情页重设计（任务/产物主操作区） | ✅ | [ProjectDashboard.tsx](client/src/pages/ProjectDashboard.tsx) |
| V0.4-07 | Codex 设置页 + `/settings/codex` API | ✅ | [codex_settings.py](server/src/services/codex_settings.py) · [SettingsPage.tsx](client/src/pages/SettingsPage.tsx) |

---

## V1.0 任务清单（第一版核心闭环）

| 编号 | 任务 | 状态 | 产出 |
|------|------|------|------|
| V1.0-01 | 日志双层通道与统一脱敏（FR-09） | ✅ | [redact.py](server/src/utils/redact.py) · [run_logger.py](server/src/services/run_logger.py) · [agent.py](server/src/api/agent.py) |
| V1.0-02 | 工作流自动驱动 + `tasks.json` 导入 + Mock 闭环执行器 | ✅ | [workflow_driver.py](server/src/services/workflow_driver.py) · [workflow.py](server/src/api/workflow.py) · [mock.py](server/src/executors/mock.py) |
| V1.0-03 | 断点恢复与失败任务恢复（AC-02-1） | ✅ | [recovery.py](server/src/services/recovery.py) · [main.py](server/src/main.py) |
| V1.0-04 | 阶段报告与交付包中心（FR-08 AC-08-1） | ✅ | [delivery.py](server/src/services/delivery.py) · [api/delivery.py](server/src/api/delivery.py) |
| V1.0-05 | 效果评估指标中心（FR-10） | ✅ | [metrics.py](server/src/services/metrics.py) · [api/metrics.py](server/src/api/metrics.py) |
| V1.0-06 | 前端 DAG 依赖图、产物分组、运行日志抽屉与闭环操作按钮 | ✅ | [TaskDagView.tsx](client/src/components/TaskDagView.tsx) · [RunLogDrawer.tsx](client/src/components/RunLogDrawer.tsx) · [ProjectDashboard.tsx](client/src/pages/ProjectDashboard.tsx) |

---

## 已知差距与偏差记录

| 编号 | 描述 | 影响 | 状态 | 计划 |
|------|------|------|------|------|
| GAP-01 | 阶段 02 技术方案文档晚于 V0.1 代码产出，违反 AGENTS.md 阶段顺序 | 代码缺乏设计文档背书 | ✅ 已补偿 | 阶段 02 全部文档已产出（2026-12-24） |
| GAP-02 | `ProjectStatus` 枚举缺少 `requirement_review`、`design_review`、`fixing` 三个状态 | FR-02 阶段状态机不完整 | ✅ 已修复 | `0dfc9b2` |
| GAP-03 | `Task.depends_on` 无 DAG 环检测 | 创建循环依赖时不报错 | ✅ 已修复 | `0dfc9b2` |
| GAP-04 | 测试共享 `data/app.db`，无隔离 | 测试间存在状态污染 | ✅ 已修复 | `0dfc9b2` |
| GAP-05 | 主链路未打通：无需求输入、任务靠手工建、阶段停在初始化（前端无推进/验收入口）、无 Skills、未接 Codex | 与设计对话的核心交互模型不一致 | ◐ 修正中 | 见 `docs/02-architecture/closed-loop-correction.md`；已完成需求输入、阶段验收清单、任务级验收、并行 files_scope 策略、Worktree 隔离、Skills/prompt_builder、工作流自动驱动（Mock 全闭环）、DAG 图、产物按阶段分组、日志双层通道与脱敏，以及统一 `codex app-server`（含 Windows `0.180.0` 握手与实时额度实测通过） |
| GAP-06 | 验收标准未覆盖关键要求：FR 正文里的要求未逐条落成 AC（如 Worktree 隔离、Skills），把「组件写完」当「能力完成」，未做需求→实现覆盖对账 | 多条 FR 要求长期未实现而不自知 | ◐ 对账完成 | 已产出 `docs/01-requirements/coverage-matrix.md`（FR-01~11 逐条对账，✅约45 / ◐约20 / ❌约25），后续按矩阵补缺 |

---

## 最近提交

| Commit | 描述 |
|--------|------|
| `0abe94f` | feat(git): V0.1-07 GitProvider 接口 + GitHubProvider |
| `69260ae` | feat(workspace): V0.1-03 工作区初始化服务 + V0.1-04 AgentExecutor 抽象与 MockExecutor |
| `0dfc9b2` | fix(gaps): 修复 GAP-02/03/04；补充工作区结构设计文档 |
| `16fd0cc` | docs(arch): 阶段02 技术方案设计文档（架构、接口、数据模型、状态机、事件、API、ADR×5）；新增门禁机制与 PROJECT_STATUS |
| `0487e9e` | docs(readme): 修正配置说明为 Plus 账号驱动；统一换行符为 LF |
| `032517a` | feat(api): V0.1 核心 API 服务，19 个测试全部通过 |
| `654534d` | docs(requirements): 明确 AI 驱动技术栈适配；V0.x 优先支持 ChatGPT Plus |
| `9cf1ab5` | docs(requirements): 新增 FR-11 GitHub 仓库集成，确认 OPEN-04 |
| `3d4982e` | docs(init): 阶段00 项目初始化与阶段01 需求规格 |
