# 事件模型设计

版本：v0.1 · 2026-12-24

---

## 1. 事件类型注册表

### 1.1 任务与阶段事件

| 事件类型 | 触发时机 | severity | 关联实体 |
|----------|----------|----------|----------|
| `project.created` | 项目创建 | info | project |
| `workspace.initialized` | 受管项目工作区初始化完成（目录、AGENTS.md、git init） | info | project |
| `project.stage_advanced` | 阶段推进成功 | info | project |
| `project.stage_blocked` | 门禁检查失败，阶段阻塞 | warning | project |
| `project.cancelled` | 项目取消 | info | project |
| `project.completed` | 项目完成交付 | info | project |
| `task.created` | 任务创建 | info | task |
| `task.ready` | 任务所有依赖已完成，进入就绪队列 | info | task |
| `task.started` | 任务开始执行 | info | task |
| `task.completed` | 任务完成 | info | task |
| `task.failed` | 任务失败 | error | task |
| `task.circuit_broken` | 任务触发熔断，转人工介入 | error | task |
| `task.paused` | 任务暂停 | info | task |
| `task.resumed` | 任务恢复 | info | task |
| `task.cancelled` | 任务取消 | info | task |
| `task.review_required` | 任务执行完成，等待人工验收 | info | task |
| `task.accepted` | 任务验收通过 | info | task |
| `task.rejected` | 任务被打回重做（details.reason）| warning | task |
| `task.scope_violation` | 任务改动超出 files_scope（details.out_of_scope）| error | task |
| `task.merge_conflict` | 任务改动合并回主工作区失败 | error | task |
| `worktree.cleanup_deferred` | 任务已成功合并，但 Windows 下 Worktree 目录暂被占用、已延后清理 | warning | task |
| `workflow.error` | 后台自动编排执行出现未捕获异常 | error | project |
| `workflow.idle` | 后台自动编排已退出/暂停，等待下一步操作 | info | project |

### 1.2 Agent 执行事件

| 事件类型 | 触发时机 | severity | 关联实体 |
|----------|----------|----------|----------|
| `agent.started` | AgentRun 开始执行 | info | run |
| `agent.completed` | AgentRun 完成 | info | run |
| `agent.failed` | AgentRun 失败 | error | run |
| `agent.retrying` | AgentRun 触发重试 | warning | run |
| `agent.timeout` | AgentRun 超时 | warning | run |
| `agent.cancelled` | AgentRun 被人工取消 | warning | run |
| `tool.called` | Agent 调用工具（文件读写、命令执行等）| debug | run |
| `command.executed` | 执行 shell 命令 | debug | run |
| `file.changed` | 文件被创建/修改/删除 | debug | run |
| `quota.hit` | Plus 额度触达上限 | warning | run |

### 1.3 质量与测试事件

| 事件类型 | 触发时机 | severity | 关联实体 |
|----------|----------|----------|----------|
| `build.started` | 构建开始 | info | task |
| `build.passed` | 构建通过 | info | task |
| `build.failed` | 构建失败 | error | task |
| `test.started` | 测试开始 | info | task |
| `test.passed` | 全部测试通过 | info | task |
| `test.failed` | 有测试失败 | error | task |
| `lint.completed` | Lint 检查完成 | info | task |

### 1.4 GitHub 集成事件（FR-11）

| 事件类型 | 触发时机 | severity | 关联实体 |
|----------|----------|----------|----------|
| `repo.linked` | 仓库关联完成 | info | project |
| `branch.created` | 分支创建 | info | task/run |
| `repo.pushed` | 推送完成 | info | task/run |
| `pr.created` | PR 创建 | info | task/run |
| `pr.reviewed` | PR 被 Review | info | task/run |
| `pr.merged` | PR 合并 | info | task/run |

### 1.5 产物与文档事件

| 事件类型 | 触发时机 | severity | 关联实体 |
|----------|----------|----------|----------|
| `artifact.created` | 文档/截图/报告产物已登记 | info | task/run |
| `stage.report_updated` | stage-report 已更新 | info | project |
| `human_review.required` | 需要人工确认 | warning | project |
| `human_review.done` | 人工确认完成 | info | project |
| `recovery.resumed` | 进程重启中断恢复 / 人工恢复失败任务 | warning | project |
| `approval.required` | `codex app-server` 发起高风险操作审批请求 | warning | run |
| `approval.resolved` | 人工完成高风险操作审批（accept / acceptForSession / decline） | info | run |

---

## 2. 事件信封结构

每条 Event 记录遵循以下结构（对应 `events` 表）：

```json
{
  "id": 42,
  "project_id": 1,
  "task_id": 3,
  "agent_run_id": 7,
  "event_type": "file.changed",
  "severity": "debug",
  "message": "修改了 UserController.java",
  "details": {
    "file_path": "src/main/java/UserController.java",
    "change_type": "modified",
    "lines_added": 12,
    "lines_removed": 3
  },
  "context": {
    "agent_type": "dev_agent",
    "stage": "developing",
    "policy_version": "v1.2"
  },
  "created_at": "2026-12-24T08:00:00Z"
}
```

**字段规范**：

| 字段 | 规范 |
|------|------|
| `message` | 人类可读的一行描述，已脱敏 |
| `details` | 结构化数据，格式由事件类型定义，可为 `{}` |
| `context` | 执行上下文快照（agent_type、stage、policy_version 等），便于回放时还原现场 |
| `created_at` | UTC 时间，微秒精度 |

---

## 3. 脱敏规则

EventBus 在持久化前对以下内容做脱敏处理，**原始内容不得写入数据库或日志**：

| 类别 | 识别规则 | 处理方式 |
|------|----------|----------|
| OpenAI / Codex API Key | `sk-[A-Za-z0-9]{20,}` | 替换为 `[REDACTED_API_KEY]` |
| GitHub Token | `gh[pousr]_[A-Za-z0-9]{30,}` | 替换为 `[REDACTED_GH_TOKEN]` |
| AWS Key | `AKIA[0-9A-Z]{16}` | 替换为 `[REDACTED_AWS_KEY]` |
| 客户邮箱 | `[\w.+-]+@[\w-]+\.[a-z]{2,}` | 替换为 `[REDACTED_EMAIL]` |
| 密码字段 | JSON key 为 `password`/`passwd`/`secret` | value 替换为 `[REDACTED]` |

脱敏在 `EventBus.publish()` 内统一处理，Agent 和 QualityRunner 无需自己处理。

---

## 4. 回放查询语义（AC-09-1）

任意一次 AgentRun 的完整事件序列，通过以下查询获取：

```
GET /api/v1/events?agent_run_id=<id>&limit=1000
```

返回按 `created_at` 升序排列的事件列表，可完整还原该次执行的过程。

前端将其渲染为时间线（V0.4 实现）：每个事件对应一条时间轴条目，`tool.called`/`file.changed`/`command.executed` 展示操作详情，`test.failed` 展示失败原因，`agent.completed` 展示最终输出。

---

## 5. EventBus 演进路径

```
V0.1（当前）
└── 同步写入 SQLite
    └── API 轮询（GET /events?...）

V0.4
└── 异步 EventBus（asyncio Queue）
    ├── 持久化 → SQLite（不变）
    └── 推送 → WebSocket / SSE
        └── 前端实时展示事件流
```

V0.1 用 API 轮询满足开发和测试需求，V0.4 在不改变事件模型的情况下增加推送能力。
