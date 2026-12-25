# 阶段报告 — V0.5 修正设计第一批（需求输入 + 阶段验收/推进）

- 日期：2026-12-24
- 对应：GAP-05（主链路未打通）修正，设计见 `docs/02-architecture/closed-loop-correction.md`

## 执行内容

### 1. 需求输入（文本 + 文档）

- `services/requirement_input.py`：`save_requirement_text` / `save_requirement_file`
  - 写入工作区 `docs/requirements/raw/`，登记 requirements 产物，写 `requirement.submitted` 事件
- `api/requirement.py`：
  - `POST /projects/{id}/requirement`（JSON `{text}`）
  - `POST /projects/{id}/requirement/upload`（multipart 文件，上限 20MB）
- `POST /projects` 支持可选 `requirement_text`，创建项目时一并写入
- 前端详情页新增「需求输入」面板：文本框 + 「保存需求文本」+ 「上传需求文档」

### 2. 阶段验收清单 + 推进/通过/打回

- `WorkflowEngine.gate_checklist()`：逐项门禁清单 `{condition, passed, detail}`
- `GET /projects/{id}/stage-check`：返回当前状态、可进入的下一状态、默认 target、逐项清单、`can_advance`
  - 评审状态默认 target 为「通过」目标（requirement_review→design，design_review→prototyping）
- 前端阶段面板：
  - 显示「下一阶段验收条件（xxx）」逐项 ✓/✗
  - 按钮：普通阶段「推进到下一阶段：xxx」（不满足门禁时禁用）；评审状态「通过并进入下一阶段 / 打回重做」；
    testing 分叉给出「进入交付 / 进入修复」
- 事件词汇表新增 `requirement.submitted`（需求提交）

## 测试

- `tests/test_v05_closed_loop.py` 7 用例：需求文本/空文本/文档上传/创建项目附带需求；
  stage-check 初始化可推进、缺产物阻塞、评审状态需人工确认
- 全量 **159 passed**

## 截图

- `artifacts/screenshots/development/v04-dashboard.png` 已更新（阶段验收清单 + 推进按钮 + 需求输入面板）

## 下一步

- Skills 体系 + 工作流自动驱动（Mock 可跑通闭环）
- Agent 日志双层通道
- CodexAppServerExecutor（ADR-006：app-server 路线，含中途审批）

---

## 追加：任务级模型 + 并行策略（2026-12-24）

- `Task` 新字段：`stage` / `requires_review` / `files_scope` / `acceptance` / `reject_reason`
  （SQLite 轻量迁移 `core/database.py:_ensure_columns` 自动补列）
- 调度器：`requires_review` 任务完成后进入 `review`（待验收）；`_select_parallel_batch`
  按 files_scope 判定并行（默认串行，未声明范围单独执行）
- API：`POST /tasks/{id}/accept`、`POST /tasks/{id}/reject`（带 reason）
- 前端：任务状态「待验收」；任务抽屉显示阶段/文件范围/验收标准/打回原因 + 通过/打回重做按钮
- 事件：`task.review_required` / `task.accepted` / `task.rejected`
- 测试：`tests/test_v05_task_model.py` 8 用例；全量 167/167 通过
- 截图更新（任务抽屉）

### 追加：调度器真正并发执行（2026-12-24）

- `Scheduler.tick` 重构为三段：
  1. 顺序准备（共用 db session，不能并发写）：置 running、建 AgentRun、写事件、commit
  2. `asyncio.gather(*(executor.execute(ctx) ...))` 真正并发执行同批任务（`return_exceptions=True`，异常按失败处理）
  3. 顺序收尾：`_finish_task` 更新状态/事件/commit
- 测试：`ConcurrencyProbeExecutor` 探针验证——files_scope 不相交的两个任务 `max_active == 2`；
  范围重叠时 `max_active == 1`（`test_v05_task_model.py` 共 10 用例）
- 全量 169/169 通过

### 追加：Worktree 隔离 + files_scope 硬校验 + 验收合并（2026-12-24）

- 调度器 `_prepare_task`：为每个任务创建独立 Git Worktree（`task-<id>` 分支），`ExecutionContext.workspace_path` 指向 worktree
- `_finish_task`：任务完成后用 `git status --porcelain --untracked-files=all` 校验改动是否在 `files_scope` 内；
  越界 → `failed` + `reject_reason` + `task.scope_violation` 事件
- `finalize_task_worktree`：自动完成 / 验收通过（accept）后 commit → merge 回主工作区 → 删除 worktree；
  合并失败 → `task.merge_conflict` 事件
- WorktreeManager.merge 补提交身份（`-c user.name/email`）
- 测试：`tests/test_v05_scope_and_worktree.py` 4 用例（worktree 隔离、越界失败、范围内完成并合并、review 通过后合并）
- 全量 173/173 通过

### 追加：Skills 体系 + 平台组装提示词（2026-12-24）

- `assets/skills/`：7 个阶段 Skill（requirement-analysis / solution-design / ui-prototype /
  coding-workflow / test-and-fix / documentation / delivery-review）+ README；每个 SKILL.md 含目标、输入、输出路径、
  验收标准、约束（files_scope）；solution-design 含 `docs/plan/tasks.json` schema 与拆分规则（有歧义默认串行）
- `services/prompt_builder.py`：`build_task_prompt()` 组装提示词 =
  Skill 指令 + 任务信息（名称/类型/描述/验收标准/文件范围）+ 项目规则（AGENTS.md）
  + 已有产物列表 + 上次打回原因 + 输出要求
- 调度器 `_prepare_task` 用组装后的提示词作为 `ExecutionContext.prompt`
- 测试：`tests/test_v05_skills_prompt.py` 4 用例；全量 177/177 通过

### 追加：Codex 接入路线决策 —— 直接采用 app-server（2026-12-25）

用户决定 **V1 直接上 `codex app-server`**（协作分支同步采用）。已更新文档（本次只改文档，不改代码）：

- 新增 `docs/02-architecture/adr/ADR-006-codex-app-server.md`：
  - V1 主执行器 `CodexAppServerExecutor`（JSON-RPC 2.0 双向协议）：支持执行中途审批（批准/拒绝高风险命令）、
    回答 AI 追问后**同一次执行继续**（不重跑）
  - `CodexCLIExecutor` 降级备用；`CodexSDKExecutor` 不采用（TS 为主、无双向审批）
  - TBD-04 改为 app-server 协议核实项（启动/初始化/会话/事件/审批字段/会话恢复/额度报错）
- `requirements-spec.md` FR-03：改为「V1 采用 app-server」，新增 **AC-03-4**（中途确认后同一次执行继续）
- `ADR-002`、`module-interfaces.md`、`architecture-overview.md`、`closed-loop-correction.md`、
  `coverage-matrix.md`、`open-questions.md`（TBD-04）同步

