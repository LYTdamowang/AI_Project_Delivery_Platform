# 项目任务清单

状态：☐ 未开始　◐ 进行中　☑ 完成

## 阶段文档

- ☑ 00 项目初始化（Git、AGENTS.md、目录规范、任务清单）
- ☑ 01 需求分析（requirements-spec.md、open-questions.md）
- ☑ 02 技术方案（架构、模块接口、数据模型与 ER 图、状态机、事件模型、API、ADR）
- ☐ 03 UI 原型（V0.4 前完成）

## V0.1 Codex 调度、项目初始化、基础日志

| 编号 | 任务 | 关联需求 | 状态 |
|------|------|----------|------|
| V0.1-01 | 数据模型与数据库初始化（Project / TechnologyComponent / Stage / Task / AgentRun / Event / Artifact） | FR-01、FR-02、FR-03 | ☑ |
| V0.1-02 | 事件系统：EventBus + 持久化 + 日志脱敏 | FR-09 | ◐（事件 API 已完成；EventBus/SSE 在 V0.4）|
| V0.1-03 | 项目初始化服务：工作区目录、git init、AGENTS.md、阶段文档骨架、规则与模板加载占位 | FR-01、FR-04 | ☑（OPEN-01/02 注入点已预留）|
| V0.1-04 | AgentExecutor 抽象 + Codex CLI 执行器 + Mock 执行器（用于测试） | FR-03 | ◐（抽象 + Mock 已完成；CodexCLI 待 TBD-04 核实）|
| V0.1-05 | 项目 / 任务 / Agent Run / 事件 API | FR-01、FR-03、FR-09 | ☑ |
| V0.1-06 | 单元测试与集成测试，输出测试报告 | FR-07 | ◐（34/34 通过；测试报告待落档）|
| V0.1-07 | GitProvider 接口 + GitHub 实现（关联/创建仓库、推送）；本平台仓库关联 GitHub 远程 | FR-11 | ☑ |

## V0.2 多项目管理、任务调度、模板匹配

| 编号 | 任务 | 关联需求 | 状态 |
|------|------|----------|------|
| V0.2-01 | 阶段状态机 + 门禁检查 + advance/review/cancel API | FR-02 | ☑ |
| V0.2-02 | 任务 DAG 调度 + 并发控制 + 重试熔断 + QUOTA_HIT 等待 | FR-02、FR-03 | ☑ |
| V0.2-03 | 模板匹配（demo 模板库 + DbTemplateSource + /templates/match） | FR-04（OPEN-01 占位） | ☑ |
| V0.2-04 | Git Worktree 隔离 | FR-03 | ☑ |
| V0.2-05 | GitHub 分支 + PR 任务交付流程 | FR-11 | ☑ |

## V0.3 AI 技术栈适配、自动构建、自动测试

| 编号 | 任务 | 关联需求 | 状态 |
|------|------|----------|------|
| V0.3-01 | 执行环境检测（LocalEnvironmentVerifier + /environment/check） | FR-06 | ☑ |
| V0.3-02 | 质量执行器（SubprocessQualityRunner：build/test/lint 执行 + 计数解析 + 报告落盘） | FR-07 | ☑ |
| V0.3-03 | 技术栈识别 + Adapter 声明式规格 + 验证入库 + 未验证不可复用（AC-05-1/05-2） | FR-05 | ☑ |
| V0.3-04 | 自动构建/自动测试接入工作流（Adapter 与 QualityRunner 接到任务与阶段推进） | FR-07 | ☑ |
| V0.3-05 | TechnologyComponent 模型（一个 Project 多个技术组件） | FR-05 | ☑ |

## V0.4 可视化前端与实时事件

| 编号 | 任务 | 关联需求 | 状态 |
|------|------|----------|------|
| V0.4-01 | 后端仪表盘接口（GET /projects/{id}/status）+ 产物内容读取（GET /artifacts/{id}/content） | FR-09 | ☑ |
| V0.4-02 | React 前端：项目列表 + 项目仪表盘 + 文档产物浏览（Markdown 渲染） | FR-09 | ☑ |
| V0.4-03 | 实时事件（WebSocket / SSE） | FR-09 | ☑ |
| V0.4-04 | 暂停 / 恢复操作 | FR-09 | ☑ |
| V0.4-05 | 前端截图存档（artifacts/screenshots/development/v04-*.png） | AGENTS.md | ☑ |
| V0.4-06 | 项目详情页重设计（任务/文档产物为主操作区） | FR-09 | ☑ |
| V0.4-07 | Codex 设置页 + `/settings/codex` API | FR-03 | ☑ |

## 后续版本

- V0.2：多项目调度器、任务 DAG、并发控制、Git Worktree 隔离、模板匹配、基于 GitHub 分支 + PR 的任务交付流程
- V0.3：技术栈识别、Adapter 生成与验证、环境检测、自动构建与测试
- V0.4：React 前端（看板、工作流、监控、日志、Diff）、WebSocket/SSE、暂停/恢复
- V0.5：修复循环与熔断、Playwright 截图、Demo、文档与交付包
- V1.0：整体联调、效果评估指标、交付文档
