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
| 04 开发 | ◐ | — | V0.1 核心 API + 工作区初始化 + AgentExecutor 抽象/Mock + GitProvider：47/47 测试通过 | [stage-report-v0.1](docs/04-development/stage-report-v0.1.md) |
| 05 测试 | ◐ | — | 测试 47/47 通过（隔离已修复）；测试报告待落档 | [test_v01_api.py](server/tests/test_v01_api.py) · [test_v01_workspace.py](server/tests/test_v01_workspace.py) · [test_v01_git_provider.py](server/tests/test_v01_git_provider.py) |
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

## 已知差距与偏差记录

| 编号 | 描述 | 影响 | 状态 | 计划 |
|------|------|------|------|------|
| GAP-01 | 阶段 02 技术方案文档晚于 V0.1 代码产出，违反 AGENTS.md 阶段顺序 | 代码缺乏设计文档背书 | ✅ 已补偿 | 阶段 02 全部文档已产出（2026-12-24） |
| GAP-02 | `ProjectStatus` 枚举缺少 `requirement_review`、`design_review`、`fixing` 三个状态 | FR-02 阶段状态机不完整 | ✅ 已修复 | `0dfc9b2` |
| GAP-03 | `Task.depends_on` 无 DAG 环检测 | 创建循环依赖时不报错 | ✅ 已修复 | `0dfc9b2` |
| GAP-04 | 测试共享 `data/app.db`，无隔离 | 测试间存在状态污染 | ✅ 已修复 | `0dfc9b2` |

---

## 最近提交

| Commit | 描述 |
|--------|------|
| `0dfc9b2` | fix(gaps): 修复 GAP-02/03/04；补充工作区结构设计文档 |
| `16fd0cc` | docs(arch): 阶段02 技术方案设计文档（架构、接口、数据模型、状态机、事件、API、ADR×5）；新增门禁机制与 PROJECT_STATUS |
| `0487e9e` | docs(readme): 修正配置说明为 Plus 账号驱动；统一换行符为 LF |
| `032517a` | feat(api): V0.1 核心 API 服务，19 个测试全部通过 |
| `654534d` | docs(requirements): 明确 AI 驱动技术栈适配；V0.x 优先支持 ChatGPT Plus |
| `9cf1ab5` | docs(requirements): 新增 FR-11 GitHub 仓库集成，确认 OPEN-04 |
| `3d4982e` | docs(init): 阶段00 项目初始化与阶段01 需求规格 |
