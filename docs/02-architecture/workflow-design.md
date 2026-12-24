# 工作流状态机与调度设计

版本：v0.1 · 2026-12-24

---

## 1. 项目阶段状态机

```mermaid
stateDiagram-v2
    [*] --> initializing : create_project()

    initializing --> requirement_analysis : 工作区初始化完成
    requirement_analysis --> requirement_review : 需求文档产物齐全
    requirement_review --> design : 人工确认需求 ✅
    requirement_review --> requirement_analysis : 人工打回需求 ↩

    design --> design_review : 技术方案产物齐全
    design_review --> prototyping : 人工确认方案 ✅
    design_review --> design : 人工打回方案 ↩

    prototyping --> developing : 原型截图产物齐全
    developing --> testing : 构建通过 + 代码提交

    testing --> delivering : 全部测试通过
    testing --> fixing : 有测试失败

    fixing --> testing : 修复完成，重新测试
    fixing --> testing : 达到重试上限 → 人工介入后继续

    delivering --> completed : 交付包和验收报告齐全
    completed --> [*]

    initializing --> cancelled : cancel()
    requirement_analysis --> cancelled : cancel()
    design --> cancelled : cancel()
    prototyping --> cancelled : cancel()
    developing --> cancelled : cancel()
    testing --> cancelled : cancel()
    fixing --> cancelled : cancel()
    delivering --> cancelled : cancel()
```

---

## 2. 阶段门禁条件表

| 阶段 | 进入条件（前置门禁） | 自动/人工 |
|------|---------------------|-----------|
| `requirement_analysis` | 工作区目录已创建、git 初始化完成 | 自动 |
| `requirement_review` | `requirement-spec.md` 和 `open-questions.md` 存在于产物目录 | 自动验证 |
| `design` | AgentRun 记录中 `human_reviewed=true` | 人工 |
| `design_review` | 架构文档、ER 图、API 设计文件存在 | 自动验证 |
| `prototyping` | AgentRun 记录中 `human_reviewed=true` | 人工 |
| `developing` | 原型截图至少 1 张存在于 `artifacts/screenshots/prototype/` | 自动验证 |
| `testing` | 构建命令退出码为 0 且有提交记录 | 自动验证 |
| `fixing` | 测试报告中存在失败条目 | 自动验证 |
| `delivering` | 测试报告全部通过（无失败条目）| 自动验证 |
| `completed` | 交付包文件存在且需求覆盖矩阵齐全 | 自动验证 |

**注**：自动验证失败时，项目阻塞在当前阶段，发出 `stage.blocked` 事件并标记 `needs_human_review=true`。

---

## 3. 任务级 DAG 与依赖判定

### 3.1 DAG 结构

每个 Task 的 `depends_on` 字段存储前驱 Task ID 列表。WorkflowEngine 在调度时：

1. **拓扑排序**：对项目所有 `pending` 任务做 Kahn 算法拓扑排序
2. **就绪判定**：当且仅当所有前驱 Task `status=completed` 时，该 Task 才进入 `ready` 队列
3. **并行执行**：所有 `ready` 状态的 Task，在并发限制内同时分配给 AgentExecutor（AC-02-2）
4. **环检测**：创建 Task 时，新增 `depends_on` 若导致环，立即拒绝并返回 400

### 3.2 环检测算法（DFS）

```python
def has_cycle(tasks: dict[int, list[int]], new_task_id: int, depends_on: list[int]) -> bool:
    """
    检测新增依赖后是否产生环。
    tasks: {task_id: [depends_on_ids]}（已有任务）
    返回 True 表示有环，应拒绝创建。
    """
    graph = {**tasks, new_task_id: depends_on}
    visited, in_stack = set(), set()

    def dfs(node: int) -> bool:
        visited.add(node)
        in_stack.add(node)
        for neighbor in graph.get(node, []):
            if neighbor not in visited:
                if dfs(neighbor):
                    return True
            elif neighbor in in_stack:
                return True
        in_stack.remove(node)
        return False

    return any(dfs(n) for n in graph if n not in visited)
```

---

## 4. 并发控制与资源约束

### 4.1 三级并发限制

| 级别 | 配置项 | V0.1 默认值 | 说明 |
|------|--------|-------------|------|
| 全局 AgentRun | `codex_max_concurrency` | 1 | Plus 额度约束；同一时刻只有 1 个 Codex 子进程 |
| 单项目任务 | `max_concurrent_tasks` | 3 | 同一项目内最多 3 个任务并行（无依赖时）|
| 并行项目 | `max_concurrent_projects` | 5 | 同时处于 `developing`/`testing` 的项目数 |

### 4.2 Plus 额度触达处理

```
AgentExecutor 返回 status=QUOTA_HIT
    ↓
WorkflowEngine 将 AgentRun 置为 waiting
    ↓
EventBus 发出 quota.hit 事件（severity=warning）
    ↓
前端展示"额度触达，等待恢复"提示
    ↓
用户手动触发恢复 / 定时重试（间隔可配置）
    ↓
AgentRuntime 重新提交 Run（run_type=retry）
```

**不计为执行失败，不消耗重试次数。**

---

## 5. 重试、熔断与断点恢复

### 5.1 重试策略

| 触发条件 | 重试行为 | 重试次数上限 |
|----------|----------|-------------|
| `status=FAILED`（非 quota_hit） | 自动重试，`run_type=retry` | `max_retry_count`（默认 3）|
| `status=TIMEOUT` | 自动重试一次；再次超时转人工 | 1 |
| `status=QUOTA_HIT` | 等待后重试，不计入重试次数 | 无上限 |

### 5.2 熔断条件（AC-02-3）

```
连续失败次数 >= max_retry_count
    ↓
WorkflowEngine 将 Task 置为 failed
    ↓
项目阻塞，标记 needs_human_review=true
    ↓
EventBus 发出 task.circuit_broken 事件（severity=error）
    ↓
用户处理后手动触发恢复
```

### 5.3 断点恢复（AC-02-1）

每次状态变更都持久化到 SQLite。进程重启时：

```python
# WorkflowEngine.resume_all() 在应用启动时调用
async def resume_all():
    # 1. 找出所有 status=running 的 AgentRun（进程崩溃时未更新）
    stale_runs = db.query(AgentRun).filter(AgentRun.status == "running").all()
    for run in stale_runs:
        run.status = "failed"
        run.error_message = "进程重启，执行中断"
        db.commit()
        # 2. 重新入队
        workflow_engine.requeue(run.task_id)
    
    # 3. 恢复所有处于活跃阶段的项目
    active_projects = db.query(Project).filter(
        Project.status.notin_(["completed", "cancelled"])
    ).all()
    for project in active_projects:
        workflow_engine.resume(project.id)
```

---

## 6. 修复循环控制

```mermaid
flowchart TD
    T[testing] -->|有失败| F[fixing]
    F -->|修复完成| T
    F -->|连续失败 >= max_retry_count| B[task.circuit_broken\n需人工介入]
    B -->|用户处理后手动恢复| T
```

修复循环不会无限进行（AC-02-3）。每次 `testing→fixing→testing` 的循环记为一次重试，达到上限后强制转人工。
