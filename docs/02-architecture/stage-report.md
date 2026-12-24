# 阶段报告 — 02 技术方案设计

- 阶段目标：产出指导后续开发的技术方案文档集。
- 输入材料：requirements-spec.md（v0.1）、open-questions.md、现有 server 代码。

## 执行内容

1. 先产出大纲（outline.md）供确认。
2. 按 大纲产出 7 份文档 + 本报告：
   - architecture-overview.md：六层逻辑架构、进程模型、模块边界表、与 Codex 解耦点、AgentRun 时序图、ADR 索引
   - module-interfaces.md：AgentExecutor / TemplateSource / PolicySource / GitProvider / EnvironmentVerifier / QualityRunner 六个核心接口的 Python Protocol 签名、数据类、异常语义、实现矩阵（Mock ✅ / CodexCLI 待 TBD-04）
   - data-model.md：8 个实体、Mermaid ER 图、完整 Project.status 枚举表（12 态）、depends_on JSON 约定、外键级联策略、TechnologyComponent 预留设计、迁移策略
   - workflow-design.md：阶段状态机图、门禁条件表、任务 DAG（Kahn 拓扑排序 + DFS 环检测算法）、三级并发限制、QUOTA_HIT 处理流、重试/熔断/断点恢复语义与伪代码
   - event-model.md：5 组共 33 个事件类型注册表、事件信封结构、脱敏规则表、AC-09-1 回放语义、EventBus 到 WebSocket/SSE 的演进路径
   - api-design.md：V0.1 现有 22 条路由清单（含请求体示例）、V0.2~V0.5 规划路由、HTTP 状态码与错误码约定
   - adr/：ADR-001 SQLite、ADR-002 AgentExecutor 抽象（标注 TBD-04 未核实项）、ADR-003 Plus 账号驱动、ADR-004 GitHub 权威源、ADR-005 自研状态机
3. 过程性修正（应用户要求）：
   - AGENTS.md 新增第 7 节"阶段门禁检查（强制）"和第 8 节"产出可见性要求"
   - requirements-spec.md 记录 V0.4 前端"文档与产物浏览"提前为第一优先级
   - 新增 PROJECT_STATUS.md 作为全局状态汇聚点（过渡方案，前端做好后由仪表盘取代）

## 产生的文件

docs/02-architecture/ 下：outline.md、architecture-overview.md、module-interfaces.md、data-model.md、workflow-design.md、event-model.md、api-design.md、adr/ADR-001~005、本报告。
根目录：PROJECT_STATUS.md（首次建立）。

## 遇到的问题与修改记录

1. **流程偏差（GAP-01）**：本阶段文档晚于 V0.1 核心 API 代码产出，违反 AGENTS.md 阶段顺序。原因为当时优先打通可运行后端。本阶段文档如实按现状编写，并把代码与设计的差距全部登记为 GAP-02~04，纳入 PROJECT_STATUS.md 跟踪。
2. 大纲确认阶段，用户指出"产出藏在文件层级下无法直观查看"。已采纳两段式方案：PROJECT_STATUS.md 过渡 + V0.4 前端仪表盘优先（已写入需求规格与 AGENTS.md）。

## 测试结果

本阶段为纯文档产出，无可执行测试（不适用）。文档中的环检测算法与状态机将在 GAP 修复轮次以单元测试验证（对应测试已列入计划：test_dag_cycle.py、test_state_machine.py）。

## 截图位置

不适用。

## 验收状态

见下方门禁检查。

## 门禁检查

| 条件 | 状态 | 说明 |
|------|------|------|
| 本阶段必需产物齐全 | ✅ | 大纲所列 7 份文档 + 5 份 ADR + 本报告全部产出 |
| 测试已运行并有报告 | 不适用 | 纯文档阶段；文档内算法的测试列入 GAP 修复轮次 |
| 相关文档已同步更新 | ✅ | requirements-spec（V0.4 优先级）、AGENTS.md（门禁与可见性）、PROJECT_STATUS.md 已同步 |
| 无未解决的阻塞问题 | ✅ | OPEN-01~03、TBD-04 均为预留接口，不阻塞文档结论 |

**结论：✅ 可进入下一阶段**（下一项工作：按 GAP-02/03/04 修复代码并补测试，然后继续 V0.1-03/04/07 编码）。
