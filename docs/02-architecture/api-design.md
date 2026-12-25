# API 设计

版本：v0.1 · 2026-12-24

---

## 1. 通用约定

| 项目 | 约定 |
|------|------|
| 基础路径 | `/api/v1` |
| 认证 | V0.1 无认证（本地单用户）；V3 加 JWT |
| 内容类型 | `application/json`，UTF-8 |
| 时间格式 | ISO 8601，UTC，示例：`2026-12-24T08:00:00Z` |
| 分页 | `?page=1&page_size=20`（默认不分页，返回全量）|
| 错误响应 | `{"detail": "错误描述"}` |
| 成功响应 | 直接返回资源对象或列表 |

**HTTP 状态码约定**

| 状态码 | 含义 |
|--------|------|
| 200 | 查询/更新成功 |
| 201 | 创建成功 |
| 400 | 请求参数错误（含 DAG 环检测失败）|
| 404 | 资源不存在 |
| 409 | 状态冲突（如非法的阶段跳转）|
| 422 | 请求体验证失败（FastAPI 默认）|
| 500 | 服务器内部错误 |

---

## 2. 现有路由（V0.1）

### 2.1 项目管理 `/projects`

| 方法 | 路径 | 描述 | AC |
|------|------|------|----|
| GET | `/projects` | 列出所有项目 | AC-01-1 |
| POST | `/projects` | 创建项目 | AC-01-2 |
| GET | `/projects/{id}` | 获取单个项目 | — |
| PATCH | `/projects/{id}` | 更新项目（名称/描述/优先级等；禁止直接改 `status` 绕过门禁，需走 `/advance`/`/review`/`/cancel`）| — |
| DELETE | `/projects/{id}` | 删除项目 | — |

**POST /projects 请求体**
```json
{
  "name": "企业管理系统",
  "customer": "客户A",
  "priority": "high",
  "description": "...",
  "due_date": "2027-03-01T00:00:00Z",
  "technology_type": "web",
  "technology_stack": {"language": "java", "framework": "spring-boot"},
  "template_id": null
}
```

### 2.2 任务管理 `/tasks`

| 方法 | 路径 | 描述 | AC |
|------|------|------|----|
| GET | `/tasks` | 列出任务（`?project_id=`）| — |
| POST | `/tasks` | 创建任务 | — |
| GET | `/tasks/{id}` | 获取单个任务 | — |
| DELETE | `/tasks/{id}` | 删除任务 | — |

### 2.3 Agent Run `/agents`

| 方法 | 路径 | 描述 | AC |
|------|------|------|----|
| GET | `/agents` | 列出执行记录（`?task_id=`/`?project_id=`）| AC-03-1 |
| POST | `/agents` | 创建 AgentRun 记录 | — |
| GET | `/agents/{id}` | 获取单条执行记录 | — |

### 2.4 事件 `/events`

| 方法 | 路径 | 描述 | AC |
|------|------|------|----|
| GET | `/events` | 查询事件（`?project_id=`/`?agent_run_id=`/`?event_type=`）| AC-09-1 |
| POST | `/events` | 记录事件（调度器/测试写入用）| — |

### 2.5 产物 `/artifacts`

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | `/artifacts` | 列出产物（`?project_id=`/`?document_type=`）|
| POST | `/artifacts` | 登记产物记录 |
| DELETE | `/artifacts/{id}` | 删除产物记录 |

### 2.6 模板 `/templates`

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | `/templates` | 列出模板（`?active_only=true`）|
| POST | `/templates` | 新增模板记录 |
| GET | `/templates/{id}` | 获取模板详情 |
| DELETE | `/templates/{id}` | 删除模板 |

### 2.7 系统

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | `/health` | 健康检查 |
| GET | `/` | 服务信息 |

---

## 3. 规划路由（V0.2 ～ V0.5）

### V0.2 — 工作流与调度

| 方法 | 路径 | 描述 |
|------|------|------|
| POST | `/projects/{id}/advance` | 推进阶段（触发门禁检查，`?target=` 可选）|
| GET | `/projects/{id}/stage-check` | 阶段验收检查（逐项门禁清单 + can_advance + 默认 target）✅ V0.5 |
| POST | `/projects/{id}/requirement` | 提交需求文本（写入 docs/requirements/raw/requirement.md 并登记产物）✅ V0.5 |
| POST | `/projects/{id}/requirement/upload` | 上传需求文档（multipart，上限 20MB）✅ V0.5 |
| POST | `/projects/{id}/cancel` | 取消项目 |
| POST | `/projects/{id}/review` | 人工确认（`?approved=true/false`）|
| POST | `/scheduler/{project_id}/tick` | 执行一轮任务调度（DAG 就绪 + 并发控制）|
| POST | `/projects/{id}/repo` | 关联 GitHub 仓库（`?repo_url=`，写 `repo.linked` 事件）|
| POST | `/projects/{id}/tasks/{task_id}/deliver` | 任务交付：Worktree 分支 → 提交 → 推送 → 建 PR |
| POST | `/projects/{id}/tasks/{task_id}/pr/review` | 评审任务 PR（`?approved=true/false`，通过则合并）|
| POST | `/templates/seed-demo` | 导入 demo 模板（OPEN-01 前占位，幂等）|
| GET | `/templates/match` | 模板匹配（`?technology_type=&language=&framework=`）|
| POST | `/tasks/{id}/cancel` | 取消任务（V0.4-04 已实现）|
| POST | `/tasks/{id}/pause` | 暂停任务（V0.4-04 已实现）|
| POST | `/tasks/{id}/accept` | 任务级验收通过（合并 Worktree、同步产物、review → completed；`?auto_continue=true` 自动推进并启动下一步）✅ V1.0 |
| POST | `/tasks/{id}/reject` | 任务级打回重做（body `{reason}`，清理脏 Worktree → pending；`?auto_continue=true` 自动按意见重做）✅ V1.0 |
| GET | `/tasks/{id}/review-preview` | 待评审小任务变更文件预览与最新执行汇报 ✅ V1.0 |
| POST | `/tasks/{id}/resume` | 恢复暂停的任务（V0.4-04 已实现）|
| POST | `/agents/{id}/cancel` | 取消 AgentRun（V0.4-04 已实现）|
| GET | `/agents/{id}/logs` | 分页读取 AgentRun 原始 JSONL 日志（`?offset=0&limit=200`，已脱敏）✅ V1.0 |
| POST | `/agents/{id}/resume` | 恢复暂停的 AgentRun（待实现）|
| GET | `/projects/{id}/dag` | 获取任务 DAG 结构（仪表盘 `/status` 的 `task_list` 已附带 `depends_on`）|

### V0.3 — 技术栈适配

| 方法 | 路径 | 描述 |
|------|------|------|
| POST | `/adapters/detect` | 识别技术栈并生成建议 Adapter 规格（`?workspace_path=`，不落库）|
| GET | `/adapters` | 列出所有 Adapter（`?verified_only=true`，AC-05-1 可复用范围）|
| POST | `/adapters` | 创建 Adapter 规格（初始 is_verified=false）|
| GET | `/adapters/{id}` | 获取 Adapter 详情 |
| POST | `/adapters/{id}/verify` | 实际验证（环境检测 + build/test 命令），通过才 is_verified=true |
| GET | `/environment/check` | 检测本机执行环境（系统 + 工具链）|
| GET | `/components` | 列出 TechnologyComponent（`?project_id=`）|
| POST | `/components` | 创建 TechnologyComponent（可关联 adapter_id）|
| POST | `/projects/{id}/quality/run` | 按已验证 Adapter 执行 build/test/lint，写事件与 test_report 产物 |

### V0.4 — 可视化与实时

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | `/projects/overview` | 项目总览（首页卡片用，分页 `?page=1&page_size=4`；返回 `{total,page,page_size,total_pages,items}`）✅ 已实现 |
| GET | `/projects/{id}/status` | 项目仪表盘数据（项目信息 + 统计 + 产物 + 最近事件）✅ 已实现 |
| GET | `/artifacts/{id}/content` | 获取产物文件内容（Markdown 渲染用）✅ 已实现 |
| GET | `/artifacts/{id}/download` | 下载产物源文件（`?inline=true` 按真实 MIME 内联返回，供图片预览；强制校验位于工作区内）✅ 已实现 |
| WS | `/ws/events` | WebSocket 事件流（`?project_id=&after_id=`）✅ 已实现 |
| GET | `/stream/events` | SSE 事件流（`?project_id=&after_id=&once=`）✅ 已实现 |
| GET | `/workspaces/unregistered` | 列出 workspaces/ 下未登记为项目的文件夹（诊断用）✅ 已实现 |
| POST | `/workspaces/import` | 手动把文件夹导入为项目（自动同步已覆盖常规场景）✅ 已实现 |
| POST | `/workspaces/sync` | 显式触发 `workspaces/` 与数据库的双向同步 ✅ 已实现 |
| GET | `/settings/codex` | 获取 Codex App Server 配置 + 安装/登录状态/版本（不含 api_key 原文）✅ 已实现 |
| PATCH | `/settings/codex` | 更新认证方式 / 执行器（`app_server`/`mock-demo`/`mock`）/ 审批策略 / 路径白名单 / 并发上限 / API Key ✅ 已实现 |
| POST | `/settings/codex/test` | 测试 Codex 登录状态（`?run_ping=true` 发送 `codex app-server` 只读测试回合）✅ 已实现 |
| GET | `/settings/codex/quota` | 额度与用量看板（官方 `account/rateLimits/read` 快照 + 本地今日/7天/总 Token + 项目排行 + `quota.hit`）✅ 已实现 |
| GET | `/approvals` | 列出待人工审批的高风险操作请求（`?project_id=`）✅ 已实现 |
| POST | `/approvals/{id}/resolve` | 提交人工审批决定（`accept` / `acceptForSession` / `decline`）✅ 已实现 |

### V0.5 / V1.0 — 闭环驱动、恢复、交付与指标

| 方法 | 路径 | 描述 |
|------|------|------|
| POST | `/projects/{id}/drive` | 驱动工作流执行一步（`?use_mock=true` 可用 Mock 闭环执行器跑通全阶段；遇待评审小任务强制暂停）✅ V1.0 |
| POST | `/projects/{id}/drive/start` | 后台非阻塞启动自动编排（每个小任务完成后强制暂停推送评审）✅ V1.0 |
| POST | `/projects/{id}/drive/stop` | 停止后台自动编排并尝试中断活跃执行 ✅ V1.0 |
| POST | `/projects/{id}/tasks/from-plan` | 从工作区 `docs/plan/tasks.json` 校验并幂等导入任务 DAG ✅ V1.0 |
| POST | `/projects/{id}/recover` | 恢复项目下所有 `failed` 任务为 `pending` ✅ V1.0 |
| POST | `/projects/{id}/stage-report` | 生成标准化阶段报告 `docs/delivery/stage-report-<stage>.md` ✅ V1.0 |
| POST | `/projects/{id}/delivery-package` | 生成交付三件套与 Zip 交付包并登记产物 ✅ V1.0 |
| GET | `/projects/{id}/metrics` | 获取单项目效果评估指标（FR-10）✅ V1.0 |
| GET | `/metrics/summary` | 获取平台全局效果评估指标汇总（FR-10）✅ V1.0 |
| POST | `/projects/{id}/deliver` | 触发交付流程（规划接口）|
| GET | `/projects/{id}/delivery-package` | 下载交付包（规划接口，当前可通过 `/artifacts/{id}/download` 下载）|
| GET | `/projects/{id}/coverage` | 获取需求覆盖矩阵（规划接口）|

---

## 4. 错误码约定

| code | 含义 |
|------|------|
| `PROJECT_NOT_FOUND` | 项目不存在 |
| `TASK_NOT_FOUND` | 任务不存在 |
| `INVALID_STATUS_TRANSITION` | 非法的状态跳转 |
| `DAG_CYCLE_DETECTED` | depends_on 导致环 |
| `GATE_CHECK_FAILED` | 门禁检查失败，附带未满足条件列表 |
| `AGENT_NOT_AUTHENTICATED` | Codex 未登录（AC-03-3）|
| `QUOTA_HIT` | Plus 额度触达上限 |
| `ADAPTER_NOT_VERIFIED` | Adapter 未经验证（AC-05-1）|
