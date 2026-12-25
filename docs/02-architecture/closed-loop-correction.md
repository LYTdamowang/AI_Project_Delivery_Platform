# 闭环交互设计修正（GAP-05）

日期：2026-12-24 · 对应 GAP-05（主链路未打通）

## 背景

对照设计对话（D:\Desktop\Project\AI_Project_Delivery_Platform设计对话.markdown）复核后发现，
当前实现与设计的核心交互模型存在偏差：平台做了很多零件（状态机、调度器、产物、事件、前端），
但「输入需求 → 按阶段调用 Codex/Skill → 产出 → 门禁/验收 → 下一阶段」的主链路没有打通，
表现为：需求没有输入入口、任务靠手工建、阶段停在初始化（前端无推进/确认入口）、没有 Skills。

## 修正后的交互模型（控制面 / 执行面）

- **平台 = 控制面**：接收需求（文本/文档）、组装提示词（阶段 Skill + 任务描述 + 规则）、
  派工、收集结果、门禁检查、推进/验收
- **Codex = 执行面**：只负责在项目工作区里干活；任务下达和提示词输入都在平台内，不靠人在 Codex 里手打
- **用户只做三件事**：输入需求、在关键节点验收（通过/打回）、查看与干预

## 关键设计决定

### 1. 需求输入：文本 + 文档

- 需求材料存到项目工作区 `docs/requirements/raw/`（文本 → `requirement.md`；文档 → 原文件名）
- 自动登记为产物（document_type=requirements，stage=requirement_analysis）并写 `requirement.submitted` 事件
- 入口：`POST /projects/{id}/requirement`（文本）、`POST /projects/{id}/requirement/upload`（文档上传）、
  创建项目时可附带 `requirement_text`
- 需求分析阶段读 `docs/requirements/raw/` 作为输入材料

### 2. 自动推进 + 每阶段验收

- 阶段门禁拆成**逐项验收清单**（`GET /projects/{id}/stage-check`）：工作区已初始化 / 已登记产物 / 已人工确认
- 自动检查通过 → 才允许推进（`can_advance`）；未通过显示 ❌ 项
- 评审状态（需求评审 / 方案评审）必须人工「通过并进入下一阶段」或「打回重做」
- 分叉状态（testing）给出多个目标（进入交付 / 进入修复）
- 前端阶段面板显示验收清单 + 推进 / 通过 / 打回按钮

### 3. 事件分层（透明可视化 ≠ 全量日志）

- **结构化事件（平台定义）**：里程碑词汇表（task.*、agent.*、file.changed、test.*、requirement.submitted…），
  写 `events` 表、SSE 推前端时间线，量小、可过滤
- **原始日志**：Codex 的完整输出写文件 `runs/<run_id>.jsonl`，不进数据库；前端「运行日志」抽屉按需加载
- 覆盖策略：平台动作→固定事件；AI 动作→通用事件（tool.called / command.executed / file.changed + details 自由 JSON）；
  未知类型→开放命名空间 + 前端未映射原样显示；兜底→原始日志可回放

### 4. Skills（待实现）

- `assets/skills/<stage>/SKILL.md` + 输出模板；项目初始化时拷入工作区
- 提示词由平台组装：阶段 Skill 指令 + 任务描述 + 规则（AGENTS.md）+ 输入产物路径

### 5. 外部改动

- 平台只跟踪自己发起的 AgentRun；手动在 Codex 里操作不产生记录
- 文件变化由工作区同步发现（约定目录自动登记产物）；建议后续加「外部改动检测」（git 状态对比 → `workspace.external_change` 事件）

## 任务级模型与并行策略（2026-12-24 追加）

### 任务级验收（唯一验收单位）

- `Task` 新增字段：`stage`（所属阶段）、`requires_review`（完成后需人工验收）、
  `files_scope`（预计修改的文件/目录范围）、`acceptance`（验收标准）、`reject_reason`
- 执行完成时：`requires_review=true` → 任务进入 `review`（待验收），发 `task.review_required` 事件；
  否则自动 `completed`（发 `task.completed`）
- `POST /tasks/{id}/accept`：review → completed（发 `task.accepted`）
- `POST /tasks/{id}/reject`（带 reason）：review/completed/failed → pending，记 `reject_reason`（发 `task.rejected`）
- 待验收（review）不算 completed：依赖它的下游任务不会就绪

### 并行策略：默认串行，只有 files_scope 不相交才并行

- 调度器选并行批次（`_select_parallel_batch`）：候选任务两两 `files_scope` 必须都非空且不相交才可同批并行
- 未声明 `files_scope` 的任务视为「可能冲突」→ 只能单独执行
- 目的：避免并行任务写冲突，也让「文件契约」的低实时性影响可接受
- 测试：`tests/test_v05_task_model.py`（8 用例）

### 硬约束：怎么确保 Agent 按规矩干活（2026-12-24 追加）

「规定」不靠提示词让 agent 自愿遵守，靠「隔离 + 限制 + 检查」：

1. **Worktree 隔离**：调度器 `_prepare_task` 为每个任务在 `workspaces/.worktrees/` 创建独立 Git Worktree
   （分支 `task-<id>`），`ExecutionContext.workspace_path` 指向该 worktree；agent 改不到主工作区
2. **files_scope 硬校验**：任务完成后用 `git status --porcelain --untracked-files=all` 列出 worktree 改动，
   与 `files_scope` 比对——超出声明范围 → 任务 `failed` + `reject_reason` + `task.scope_violation` 事件（不靠提示词）
3. **合并权在平台**：验收通过（自动 completed 或人工 accept）后 `finalize_task_worktree`：
   commit → merge 回主工作区 → 删除 worktree 与分支；合并失败 → `task.merge_conflict` 事件
4. 待验收（review）期间不合并；打回的任务 worktree 保留，重跑时复用

## 实施顺序

1. ✅ 需求输入（文本 + 文档上传）
2. ✅ 阶段验收清单 + 前端推进/通过/打回
3. ⬜ Skills 体系 + 工作流自动驱动（Mock 可跑通闭环）
4. ⬜ Agent 日志双层通道（事件 + 日志文件 + SSE 增量）
5. ⬜ CodexAppServerExecutor（V1 主执行器，见 ADR-006；TBD-04 核实后接入；CLI 降级备用）
