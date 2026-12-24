# 阶段报告 — V0.2（第一批：状态机/门禁、DAG 调度、模板匹配）

- 日期：2026-12-24
- 对应需求：FR-02（工作流编排）、FR-04（模板匹配，OPEN-01 占位）、FR-03（QUOTA_HIT）

## 执行内容

1. **阶段状态机 + 门禁检查**（V0.2-01）
   - `workflow/state_machine.py`：12 状态迁移表（与 data-model.md 一致）、REVIEW_STATES、GATES 门禁表
   - `services/workflow_engine.py`：`WorkflowEngine.advance / review / cancel`
     - 门禁检查：工作区存在、产物类型已登记、人工确认
     - 门禁失败：写 `project.stage_blocked` 事件（含 missing 列表）并抛出 `GateCheckFailed`
     - 事件：`project.stage_advanced`、`human_review.required`、`human_review.done`、`project.completed`、`project.cancelled`
   - `api/project.py`：新增 `POST /projects/{id}/advance?target=`、`/review?approved=`、`/cancel`
     - 错误码：409 `GATE_CHECK_FAILED` / `INVALID_STATUS_TRANSITION`，404 项目不存在
2. **任务 DAG 调度器**（V0.2-02）
   - `services/scheduler.py`：`ready_tasks()`（依赖全部 completed 才就绪，按优先级+ID 排序）、`Scheduler.tick()`
     - 并发控制：`max_concurrent_tasks`（单项目）与 `codex_max_concurrency`（全局 AgentRun）双重上限
     - 执行：调用 AgentExecutor，记录 AgentRun 与事件（task.started / agent.started / agent.completed / task.completed / agent.failed / agent.retrying / task.circuit_broken / quota.hit）
     - 重试熔断：失败次数达到 `max_retry_count` → 任务 failed + `task.circuit_broken`
     - QUOTA_HIT：任务回到 pending，run 置 waiting，不计失败（ADR-003）
   - `api/scheduler.py`：`POST /scheduler/{project_id}/tick`（执行器未实现时返回 503）
   - `schemas`：`AgentRunStatus` 增加 `waiting`
3. **模板匹配（demo 模板库，OPEN-01 占位）**（V0.2-03）
   - `core/interfaces.py`：`TemplateCandidate`、`TemplateSource` Protocol
   - `services/template_source.py`：`seed_demo_templates()`（幂等 upsert）、`DbTemplateSource.search/get/copy_to`
     - 打分：technology_type 相同 +3；stack 键值相同每项 +2；tag 命中查询文本 +1
   - `assets/templates/projects/`：demo 模板 3 个（web-admin / api-service / mobile-app）
   - `api/template.py`：`POST /templates/seed-demo`、`GET /templates/match`
4. 文档同步：api-design.md（V0.2 路由）、task-list.md（V0.2 清单）、PROJECT_STATUS.md

## 产生的文件

- `server/src/workflow/state_machine.py`
- `server/src/services/workflow_engine.py`、`server/src/services/scheduler.py`、`server/src/services/template_source.py`
- `server/src/api/scheduler.py`
- `assets/templates/projects/{web-admin,api-service,mobile-app}/`
- `server/tests/test_v02_workflow.py`、`test_v02_scheduler.py`、`test_v02_templates.py`
- 修改：`server/src/api/project.py`、`server/src/api/template.py`、`server/src/api/__init__.py`、`server/src/schemas/__init__.py`、`server/src/core/interfaces.py`

## 测试结果

```
66 passed, 2 warnings in 8.42s
```

新增 19 个用例：
- 状态机：完整流程 happy path、门禁失败事件、评审打回、非法迁移、取消、事件留痕
- 调度器：依赖未完成不启动（AC-02-2）、并发上限、成功执行与事件、重试熔断（AC-02-3）、QUOTA_HIT 等待
- 模板：seed 幂等、web/backend 匹配与得分、无命中、limit、copy_to 排除 template.yaml

## 验收状态

V0.2-01 / V0.2-02 / V0.2-03 ✅ 完成。
V0.2-04（Git Worktree 隔离）、V0.2-05（GitHub 分支 + PR 任务交付流程）待下一批。

---

## 追加：V0.2-04 Git Worktree 隔离（2026-12-24）

### 执行内容

- `services/worktree.py`：`WorktreeManager`（真实 git 子进程）
  - `create(task_id)`：在 `<workspaces_root>/.worktrees/<repo>_task_<id>` 创建独立 Worktree + 分支 `task-<id>`（幂等）
  - `list()`：解析 `git worktree list --porcelain`
  - `merge(task_id)`：`--no-ff` 合并回主工作区当前分支
  - `remove(task_id, delete_branch)`：移除 Worktree，可选删除分支
  - 失败统一抛 `WorktreeError`
- 测试：`tests/test_v02_worktree.py`（7 个用例，使用真实 git + 临时目录）：隔离创建、幂等、列表、Worktree 内提交与合并、移除、删分支、非 git 目录报错

### 测试结果

```
73 passed, 2 warnings in 13.77s
```

### 验收状态

V0.2-04 ✅ 完成。V0.2-05（GitHub 分支 + PR 任务交付流程）待下一批。

---

## 追加：V0.2-05 GitHub 分支 + PR 任务交付流程（2026-12-24）

### 执行内容

- `services/pr_flow.py`：`TaskDeliveryFlow`
  - `deliver_task(task_id)`：任务 Worktree 分支 `task-<id>` → 提交本地改动 → 推送 → 创建 PR
  - `review_pr(task_id, approved)`：通过则 `merge_pr(approved=True)` 并记录合并；打回则不合并
  - 事件：`branch.created`、`repo.pushed`、`pr.created`、`pr.reviewed`、`pr.merged`，均关联 Task（AC-11-1）
  - PR 信息写入 `task.config["pr"]`（number / url / branch / state）
  - 修复：`task.config` 使用深拷贝后再赋值，否则嵌套 dict 原地修改时 SQLAlchemy 不检测 JSON 列变化
- `api/project.py`：
  - `POST /projects/{id}/repo?repo_url=`：关联仓库并写 `repo.linked` 事件
  - `POST /projects/{id}/tasks/{task_id}/deliver`：执行交付流程
  - `POST /projects/{id}/tasks/{task_id}/pr/review?approved=`：评审/合并
  - `get_git_provider()` FastAPI 依赖（测试可覆盖）
- `services/workspace_init.py`：git init 后增加初始提交（`chore: 初始化工作区骨架`），让工作区有 HEAD 供 Worktree/推送使用
- `core/interfaces.py`：GitProvider Protocol 的 `push` / `merge_pr` 增加 `approved` 参数（与 GitHubProvider 实现对齐）
- 测试：`tests/test_v02_pr_flow.py`（7 用例，FakeGitProvider 替换远端，真实 git 执行 Worktree/commit）

### 测试结果

```
80 passed, 2 warnings in 31.73s
```

### 验收状态

V0.2-05 ✅ 完成。**V0.2 全部完成。**

