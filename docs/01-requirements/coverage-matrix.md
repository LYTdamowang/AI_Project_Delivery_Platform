# 需求覆盖矩阵（FR → AC → 实现 → 测试 → 状态）

日期：2026-12-24
说明：对 requirements-spec.md 的 FR-01 ~ FR-11 逐条对账。
状态：✅ 已实现并有测试　◐ 部分实现　❌ 未实现

## FR-01 项目管理中心

| 条目 | 状态 | 实现 | 测试 |
|------|------|------|------|
| 项目创建/分类/优先级/交付日期/状态 | ✅ | api/project.py、models | test_v01_api |
| 多项目全局看板 | ✅ | 首页卡片总览 /projects/overview | test_v04_dashboard |
| 人工审批标记 | ◐ | needs_human_review / human_reviewed 字段 + stage-check | test_v02_workflow |
| AC-01-1 至少 10 个进行中项目 | ✅ | /projects | test_ac_01_1_concurrent_projects |
| AC-01-2 项目创建后自动生成工作区 | ✅ | WorkspaceInitService | test_v01_workspace |

## FR-02 工作流编排引擎

| 条目 | 状态 | 实现 | 测试 |
|------|------|------|------|
| 阶段状态机 | ✅→待改 | workflow/state_machine.py、workflow_engine.py | test_v02_workflow |
| 阶段门禁（产物齐全才能推进） | ✅ | gate_checklist、stage-check | test_v05_closed_loop |
| 人工确认节点（需求/设计评审） | ✅ | review API + 前端通过/打回 | test_v02_workflow |
| 任务 DAG 依赖 | ✅ | Task.depends_on、ready_tasks | test_v02_scheduler |
| 并发控制（项目级 + 全局） | ✅ | Scheduler.tick 容量、asyncio.gather | test_v02_scheduler、test_v05_task_model |
| API 额度/速率限制 | ◐ | codex_max_concurrency（Plus 额度触达 QUOTA_HIT 处理）| test_v02_scheduler |
| CPU/内存资源约束 | ❌ | — | — |
| 文件冲突约束 | ✅ | files_scope 并行判定 | test_v05_task_model |
| 优先级 / 交付期限 | ◐ | 优先级排序 ✅；交付期限未参与调度 | test_v02_scheduler |
| 超时 | ◐ | ExecutionStatus.TIMEOUT 已定义；真实执行器未接 | — |
| 重试 / 最大重试熔断 | ✅ | scheduler _finish_task | test_v02_scheduler |
| 断点恢复 | ✅ | services/recovery.py（启动时恢复中断 running 任务/Run + `/projects/{id}/recover`）| test_v10_recovery_delivery_metrics |
| AC-02-1 后端重启后从最后完成阶段继续 | ✅ | main.py lifespan 调用 recover_interrupted_runs | test_v10_recovery_delivery_metrics |
| AC-02-2 无依赖并行、有依赖不启动 | ✅ | ready_tasks + files_scope 策略 | test_v02_scheduler |
| AC-02-3 修复循环达到上限转人工 | ✅ | 重试上限 → task.circuit_broken | test_v02_scheduler |

## FR-03 AI Agent 执行中心

| 条目 | 状态 | 实现 | 测试 |
|------|------|------|------|
| 通过程序化接口调用 Codex（app-server） | ◐ | 已按决策统一切换为 `CodexAppServerExecutor`（`codex app-server` 双向 JSON-RPC 2.0，停用 `cli`/`sdk`）；真实 stdio 协议测试已通过，待本机安装 CLI 实测 | test_codex_app_server |
| ChatGPT Plus 账号驱动 | ◐ | 设置页 + `check_cli_status` + `POST /settings/codex/test` + `GET /settings/codex/quota` 额度看板；待本机安装 CLI 登录实测 | test_v04_codex_settings、test_codex_app_server |
| 额度触达 QUOTA_HIT 等待 | ✅ | scheduler | test_v02_scheduler |
| AC-03-3 未登录明确提示 | ✅ | `CodexAppServerExecutor` 与设置页均明确提示安装/登录命令 | test_v04_codex_settings、test_bugfix_security_concurrency_codex |
| AgentExecutor 抽象 | ✅ | core/interfaces.py、executors/ | test_v01_workspace |
| Agent 角色 / Skills 形式复用 | ✅ | `assets/skills/` 7 个 SKILL.md + `services/workflow_driver.py`（工作流自动驱动，Mock 闭环已跑通）| test_v05_skills_prompt、test_v10_driver_and_logs |
| 提示词由平台组装（Skill + 任务信息 + AGENTS.md + 已有产物 + 打回原因）| ✅ | services/prompt_builder.py → 调度器传入 ExecutionContext.prompt | test_v05_skills_prompt |
| AgentRun 记录（状态/日志/会话/Token/耗时/失败原因）| ◐ | 记录状态/Token/时间 + `runs/<run_id>.jsonl` 原始日志；真实 Codex 会话待 TBD-04 | test_v01_api、test_v10_driver_and_logs |
| 多个写入型 Agent 并行：Worktree 隔离 | ✅ | scheduler._prepare_task + WorktreeManager | test_v05_scope_and_worktree |
| 合并后执行集成测试 | ❌ | 有合并（finalize_task_worktree），合并后无集成测试 | — |
| 沙箱与审批 | ✅ | codex_sandbox_mode 配置 + app-server 双向审批（ApprovalBroker / `/approvals`）| test_codex_app_server |
| AC-03-1 同一 Task 3 次执行 → 3 条 AgentRun | ✅ | /agents | test_ac_03_1 |
| AC-03-2 关闭前端不影响执行 | ◐ | 后端独立运行；无专项测试 | — |

## FR-04 企业知识资产中心（OPEN-01/02）

| 条目 | 状态 | 实现 | 测试 |
|------|------|------|------|
| 模板库接入 + 模板匹配 | ◐ | demo 模板库 + DbTemplateSource（OPEN-01 占位）| test_v02_templates |
| AI Policy Manager 五层规则注入 | ❌ | 未实现 | — |
| 规则程序化校验 | ❌ | 未实现（质量中心有测试执行）| — |
| 历史项目经验沉淀 | ❌ | 未实现 | — |
| AC-04-1 可追溯注入的规则及版本 | ❌ | 未实现 | — |

## FR-05 AI 技术栈适配中心

| 条目 | 状态 | 实现 | 测试 |
|------|------|------|------|
| 技术栈识别 | ✅ | detect_stack | test_v03_adapters |
| 一个 Project 多个 TechnologyComponent | ✅ | TechnologyComponent + /components | test_v03_components |
| AI 生成/选择 Adapter | ◐ | generate_adapter_spec（确定性占位，待接 Codex）| test_v03_adapters |
| 只有验证通过的 Adapter 可复用（AC-05-1） | ✅ | AdapterManager.verify_adapter + verified_only | test_v03_adapters |
| AC-05-2 未接入技术栈无需改代码接入 | ✅ | rust 示例流程 | test_v03_adapters |
| 适配过程透明留档（事件/文档） | ❌ | 未写事件 | — |

## FR-06 执行环境管理中心

| 条目 | 状态 | 实现 | 测试 |
|------|------|------|------|
| 检测 OS/JDK/Go/Node/Python/Android SDK/Xcode | ✅ | LocalEnvironmentVerifier、/environment/check | test_v03_environment |
| 缺失明确提示 | ✅ | note 字段 | test_v03_environment |
| iOS 需 macOS+Xcode 提示 | ✅ | — | test_v03_environment |
| 远程执行节点接口 | ❌ | 未实现 | — |

## FR-07 自动化质量中心

| 条目 | 状态 | 实现 | 测试 |
|------|------|------|------|
| 按 Adapter 执行构建/测试/Lint | ✅ | QualityCenter、SubprocessQualityRunner | test_v03_quality_center |
| E2E 测试（Playwright） | ❌ | 未实现（Playwright 仅用于平台自身截图）| — |
| 测试依据需求验收标准，禁止 AI 自测自宣 | ◐ | 测试由平台执行；未与 AC 关联 | — |
| 失败 → 反馈修复 → 复测闭环 | ❌ | 仅重试；无自动修复闭环 | — |
| 截图与功能测试分别留档 | ❌ | 未实现 | — |

## FR-08 文档与交付中心

| 条目 | 状态 | 实现 | 测试 |
|------|------|------|------|
| 每阶段 stage-report | ✅ | DeliveryService.generate_stage_report + `/projects/{id}/stage-report` | test_v10_recovery_delivery_metrics |
| Mermaid 架构图/ER 图自动生成 | ◐ | ArtifactProducingMockExecutor 生成 Mermaid 架构图；真实 AI 生成待 Codex | test_v10_driver_and_logs |
| Demo / 截图集 / 测试报告 / 用户手册 / 交付说明 / 验收报告 | ◐ | DeliveryService 生成交付说明/验收报告/覆盖矩阵；用户手册与截图集自动生成待补 | test_v10_recovery_delivery_metrics |
| 需求覆盖矩阵 + 交付包（AC-08-1）| ✅ | DeliveryService.generate_delivery_package + Zip 打包 + `/projects/{id}/delivery-package` | test_v10_recovery_delivery_metrics |

## FR-09 透明可视化与可控性

| 条目 | 状态 | 实现 | 测试 |
|------|------|------|------|
| 统一事件系统 | ✅ | events 表 + /events | test_v01_api |
| WebSocket / SSE 实时推送 | ✅ | api/stream.py | test_v04_realtime |
| 项目全局看板 | ✅ | 首页卡片 | 截图 |
| 项目工作流视图 | ◐ | 阶段 stepper + 验收清单；待改为派生显示 | 截图 |
| 任务执行视图（含依赖） | ✅ | 任务列表 + `TaskDagView` SVG 拓扑依赖图 + 抽屉 | — |
| AI 实时日志 | ◐ | `runs/<run_id>.jsonl` 双层日志 + `GET /agents/{id}/logs` + `RunLogDrawer`；流式增量待接真实执行器 | test_v10_driver_and_logs |
| 代码变更视图 | ❌ | 未实现 | — |
| 测试与质量视图 | ❌ | 未实现 | — |
| 文档与产物视图 | ✅ | 产物卡片 + 查看器 + 下载 + 按阶段分组视图 | test_v04_dashboard |
| 执行历史 | ◐ | 事件可回放；仪表盘右侧 Agent 执行记录面板 + 日志抽屉 | test_v10_driver_and_logs |
| 模板中心 / 规则中心 / Agent 监控 | ❌ | 未实现 | — |
| 暂停 / 恢复 / 终止 / 打回重跑 | ✅ | pause/resume/cancel/reject | test_v04_realtime、test_v05_task_model |
| 审批高风险操作 | ✅ | `ApprovalBroker` + `/approvals` + `/approvals/{id}/resolve` + 项目详情页审批面板（对接 `codex app-server`）| test_codex_app_server |
| 人工确认代码差异 | ◐ | PR review API；无 UI | test_v02_pr_flow |
| 从失败节点恢复工作流 | ✅ | `POST /projects/{id}/recover` + 前端「恢复失败任务」按钮 | test_v10_recovery_delivery_metrics |
| 日志脱敏 | ✅ | `utils/redact.py`（接入 Scheduler._emit 与 run_logger）| test_v10_driver_and_logs |
| AC-09-1 任意 AgentRun 可回放完整事件序列 | ✅ | /events?agent_run_id | test_ac_09_1 |

## FR-10 效果评估

| 条目 | 状态 | 实现 | 测试 |
|------|------|------|------|
| 交付时间/人工介入/首次测试通过率/返工/文档完整率/模板复用率/人工工时/Token | ◐ | `services/metrics.py` + `/projects/{id}/metrics` + `/metrics/summary` + 仪表盘指标条（人工工时字段未录入）| test_v10_recovery_delivery_metrics |

## FR-11 GitHub 仓库集成

| 条目 | 状态 | 实现 | 测试 |
|------|------|------|------|
| 仓库关联/创建/分支/推送/PR/合并 | ✅ | GitHubProvider、api/project.py repo/deliver/review | test_v01_git_provider、test_v02_pr_flow |
| 每任务一个分支一个 PR（AC-11-1）| ◐ | TaskDeliveryFlow 已有；未自动接入调度 | test_v02_pr_flow |
| 高风险操作审批 | ✅ | approved 参数 | test_v01_git_provider |
| Issues / Actions 预留 | ❌ | 未实现 | — |
| 凭据（gh CLI）| ✅ | — | — |
| 防外泄（默认私有、敏感扫描）| ✅ | — | test_v01_git_provider |
| 仓库分离约束 | ✅ | — | test_v01_git_provider |
| AC-11-2 明确报错不静默回退 | ✅ | — | test_v01_git_provider |

## 非功能需求

| 条目 | 状态 | 说明 |
|------|------|------|
| 本地单用户 | ✅ | — |
| 模块清晰接口 | ◐ | 部分模块直接操作 db |
| SQLite 结构化存储 | ✅ | — |
| 安全：权限边界与审批 | ✅ | 产物路径遍历拦截、Adapter 工作区限制、QualityRunner 禁 shell=True、cli_path 白名单、PATCH 禁跳状态机、敏感信息扫描增强 |
| 公司资料不外泄 | ◐ | 敏感扫描、私有仓库默认；无公司资产接入 |

## 汇总（2026-12-24）

- ✅ 已实现并测试：约 45 项
- ◐ 部分实现：约 20 项
- ❌ 未实现：约 25 项（重点：Codex 真实执行器、Skills、阶段自动驱动、自动修复/截图/交付、日志脱敏、DAG 图、效果评估）

## 处理计划

1. 当前修正批次（GAP-05）：任务级模型 ✅、需求输入 ✅、阶段验收 ✅、并行策略 ✅、Worktree 隔离 ✅、files_scope 硬校验 ✅
2. 下一批（不依赖 Codex）：**Skills 体系 + 工作流自动驱动（Mock）**、DAG 图、产物按阶段分组、日志双层通道、阶段派生显示
3. 依赖 Codex（TBD-04）：CodexCLIExecutor、沙箱/审批、真实日志
4. 依赖公司资料（OPEN-01/02）：模板库、Policy Manager
5. 收尾：自动修复闭环、Playwright 截图、交付包、需求覆盖矩阵（受管项目）、效果评估、断点恢复
