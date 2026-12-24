# AGENTS.md — AI Project Delivery Platform 开发规范

本文件约束所有参与本仓库开发的 AI Agent（Codex、Claude 等）。
本平台自身必须按照它要实现的交付流程来开发：用平台的方式开发平台。

## 1. 阶段流程（不得跳过）

| 阶段 | 目录 | 必需产物 |
|------|------|----------|
| 00 项目初始化 | docs/00-initialization | 项目说明、AGENTS.md、任务清单、stage-report.md |
| 01 需求分析 | docs/01-requirements | requirements-spec.md、open-questions.md、stage-report.md |
| 02 技术方案 | docs/02-architecture | 总体架构、模块设计、数据模型/ER 图、状态机、事件模型、API 设计、ADR、stage-report.md |
| 03 UI 原型 | docs/03-ui-design | 页面原型说明、原型截图（artifacts/screenshots/prototype） |
| 04 开发 | docs/04-development | 按版本的开发记录、模块说明、变更记录 |
| 05 测试 | docs/05-testing | 测试用例、测试报告、失败截图、修复记录 |
| 06 交付 | docs/06-delivery | 交付说明、用户手册、需求覆盖矩阵、验收报告 |

- 上一阶段产物齐全并更新 stage-report.md 后，才能进入下一阶段。
- 开发按版本迭代（V0.1 → V1.0），每个版本在 04、05 目录下分别留档。

## 2. 硬性规则

1. 不得虚构测试结果、执行结果或截图；未运行的测试必须标注「未执行」。
2. 修改代码必须同步更新相关文档（模块说明、API、数据模型）。
3. 每个功能必须有验收标准（需求规格中的 AC 编号），测试用例需引用对应编号。
4. 开发完成必须运行测试；失败必须记录原因与修复过程。
5. 涉及 UI 的功能完成后必须截图存档到 artifacts/screenshots/。
6. 不得擅自更换技术栈或修改核心目录结构；如需调整，先在 docs/02-architecture/adr/ 记录决策。
7. 未经核实的第三方接口（尤其 Codex SDK / CLI / app-server 的参数和事件格式）不得写死，必须封装在执行器接口之后，并在 ADR 中标注核实状态。
8. 尚未确认的公司内部信息一律以 TODO(OPEN-01/02/03) 标注并预留接口，不得臆测其结构（见 docs/01-requirements/open-questions.md）。
9. 日志与事件不得输出密钥、令牌或客户敏感信息。
10. 不得为追求全自动而默认开放不受限的文件或网络权限。

## 3. 架构约束

- 模块边界：Project Service / Workflow Engine / Agent Runtime / Knowledge Service / Adapter Center / Environment Manager / Quality Center / Artifact Service。模块间通过服务接口调用，不跨模块直接操作对方的数据表。
- 平台与 Codex 解耦：业务代码只依赖 AgentExecutor 抽象。
- 所有关键动作必须产生事件（Event），以满足全程透明可视化。
- Project / Task / AgentRun 三者分开建模；一个 Project 可包含多个 TechnologyComponent。
- 后台执行进程与前端解耦，前端关闭或刷新不影响任务；支持断点恢复。
- V1 为本地单用户，不实现账号与权限体系，但不得把单用户假设硬编码进业务逻辑。

## 4. 技术栈

后端 Python 3.11+ / FastAPI / SQLAlchemy 2.x / SQLite；前端 React + TypeScript；Git + Worktree；Playwright；Mermaid；Markdown。

## 5. 代码规范

- Python：完整类型标注，docstring 使用中文，注释密度与现有代码保持一致。
- 后端代码位于 server/src，测试位于 server/tests。
- 提交信息格式：`<type>(<scope>): <中文描述>`，type 取 feat / fix / docs / test / chore / refactor。

## 6. 完成定义（DoD）

功能视为完成，需同时满足：代码已提交、测试已运行并有报告、相关文档已更新、需要时已截图、对应阶段的 stage-report 已更新。

## 7. 阶段门禁检查（强制）

每个阶段的 stage-report 必须包含 `## 门禁检查` 小节，格式如下：

```markdown
## 门禁检查

| 条件 | 状态 | 说明 |
|------|------|------|
| 本阶段必需产物齐全 | ✅/❌ | ... |
| 测试已运行并有报告（无 UI 阶段标「不适用」） | ✅/❌/不适用 | ... |
| 相关文档已同步更新 | ✅/❌ | ... |
| 无未解决的阻塞问题 | ✅/❌ | ... |

**结论：✅ 可进入下一阶段 / ❌ 不可进入，原因：...**
```

- 有任何 ❌ 而仍继续推进，必须在 stage-report 里写明原因和补偿计划，不能静默跳过。
- 这条规则适用于所有 AI Agent（包括 Claude），不因赶进度而豁免。

## 8. 产出可见性要求

- 每个阶段文档写完、每次测试跑完，必须更新项目根目录的 `PROJECT_STATUS.md`。
- `PROJECT_STATUS.md` 是唯一的全局状态汇聚点，格式：阶段 → 状态 → 产出文件链接 → 关键结论摘要。
- V0.4 前端：文档与产物浏览是第一优先级功能，早于监控和实时事件实现。前端第一屏为项目仪表盘，能渲染每个阶段的 Markdown 文档、截图和测试报告摘要，不需要跳转文件目录。

