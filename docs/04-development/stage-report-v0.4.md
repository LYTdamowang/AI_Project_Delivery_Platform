# 阶段报告 — V0.4（第一批：项目仪表盘 + 文档与产物浏览）

- 日期：2026-12-24
- 对应需求：FR-09（透明可视化；按需求规格 V0.4 第一优先级为文档与产物浏览）

## 执行内容

### 后端支撑接口

1. `api/dashboard.py`：`GET /projects/{id}/status`
   - 聚合返回：项目信息、任务统计（total/pending/running/completed/failed）、
     AgentRun 统计、产物列表、最近 20 条事件
2. `api/artifact.py`：`GET /artifacts/{id}/content`
   - 解析产物文件路径（绝对路径 / 相对项目工作区 / 相对当前目录），读取文本内容（上限 200KB）
   - 文件不存在返回 `exists: false`
3. 测试：`tests/test_v04_dashboard.py`（5 用例）

### 前端（client/）

- Vite 5 + React 18 + TypeScript，`/api` 开发代理到 `127.0.0.1:8000`
- `src/App.tsx`：hash 路由（`#/` 项目列表、`#/projects/{id}` 仪表盘）
- `src/pages/ProjectList.tsx`：项目表格 + 新建项目表单
- `src/pages/ProjectDashboard.tsx`：阶段 stepper、统计卡片、文档产物表、最近事件
- `src/components/ArtifactViewer.tsx`：产物内容查看器（react-markdown 渲染 .md）
- `src/components/EventTimeline.tsx`：事件时间线
- 构建验证：`npm run build`（tsc --noEmit + vite build）通过

### 截图存档（AGENTS.md 规则 5）

- `artifacts/screenshots/development/v04-project-list.png`
- `artifacts/screenshots/development/v04-dashboard.png`
- `artifacts/screenshots/development/v04-artifact-viewer.png`
- 截图脚本：`automation/scripts/screenshot_v04.py`（Playwright Chromium）

### 联调验证

- 后端 uvicorn (127.0.0.1:8000) + Vite dev server (127.0.0.1:3000)
- `GET http://127.0.0.1:3000/` → 200；经代理 `GET /api/v1/health` → `{"status":"healthy"}`；经代理 `GET /api/v1/projects` 正常返回
- 通过 Playwright 打开页面 → 项目列表 / 仪表盘 / 产物查看器三页截图成功，Markdown 正常渲染

## 遇到的问题与修改记录

1. 8000 端口上残留了早期启动的旧后端进程（旧代码无 workspace 初始化），导致 `project_path` 为 null；
   杀掉旧进程并重启后正常。
2. 截图脚本里 `httpx` 默认读取环境代理，访问 127.0.0.1 得到 502；改为 `trust_env=False` 后正常。
3. Playwright 浏览器缓存为空，执行 `playwright install chromium` 安装后截图成功。

## 测试结果

```
122 passed, 2 warnings in 47.21s
```

## 产生的文件

- 后端：`server/src/api/dashboard.py`、`server/tests/test_v04_dashboard.py`，修改 `api/artifact.py`、`api/__init__.py`
- 前端：`client/package.json`、`tsconfig.json`、`vite.config.ts`、`index.html`、`src/*`
- 脚本：`automation/scripts/screenshot_v04.py`
- 截图：`artifacts/screenshots/development/v04-*.png`
- 文档：`docs/03-ui-design/dashboard-prototype.md`、本报告

## 验收状态

V0.4-01（后端仪表盘接口）✅、V0.4-02（React 前端仪表盘与产物浏览）✅、V0.4-05（截图存档）✅。
V0.4-03（实时事件 WebSocket/SSE）、V0.4-04（暂停/恢复）待下一批。

---

## 追加：V0.4-03 实时事件 & V0.4-04 暂停/恢复/取消（2026-12-24）

### 执行内容

1. **实时事件流**（V0.4-03）
   - `api/stream.py`：
     - `WS /api/v1/ws/events?project_id=&after_id=`：WebSocket 推送新增事件；同时监听 disconnect 防止循环挂起
     - `GET /api/v1/stream/events?project_id=&after_id=&once=`：SSE 事件流（`once=true` 用于测试/一次性拉取）
     - 按 `after_id` 轮询 events 表（0.5s 间隔），`expire_all()` 确保看到其他会话提交
   - 前端 `ProjectDashboard`：用 `EventSource` 订阅 SSE，新事件实时插入时间线，头部显示「● 实时」标识
2. **暂停 / 恢复 / 取消**（V0.4-04）
   - `api/task.py`：`POST /tasks/{id}/pause`（pending/running → paused）、`/resume`（paused → pending）、`/cancel`（→ cancelled）；事件 `task.paused` / `task.resumed` / `task.cancelled`
   - `api/agent.py`：`POST /agents/{id}/cancel`（pending/running/waiting → cancelled）；事件 `agent.cancelled`
   - `schemas`：`TaskStatus` 增加 `cancelled`，`AgentRunStatus` 增加 `cancelled`
   - `api/dashboard.py`：状态接口增加 `task_list`（id/name/task_type/status/priority）
   - 前端仪表盘：新增「任务」表，按状态显示 暂停 / 恢复 / 取消 按钮
   - 调度器不领取 paused 任务；恢复后下一轮 tick 正常调度（测试覆盖）
3. 截图更新：`v04-dashboard.png`（新增任务表、实时标识）、`v04-project-list.png`、`v04-artifact-viewer.png`
   截图脚本改用 `domcontentloaded`（SSE 长连接下 `networkidle` 不会满足）

### 测试结果

```
128 passed, 2 warnings in 49.93s
```

新增 `tests/test_v04_realtime.py` 6 用例：SSE once 拉取、after_id 过滤、WS 推送、任务暂停/恢复/取消、暂停任务不被调度、AgentRun 取消。

### 遇到的问题与修改记录

- WebSocket 处理循环初版只发不收，客户端断开后服务端收不到 disconnect，TestClient 退出挂起（超时）；
  改为并发监听 `ws.receive()` 的 disconnect 事件并设置 stop 标志后正常退出。

### 验收状态

V0.4-03 ✅、V0.4-04 ✅ 完成。**V0.4 全部完成。**

---

## 追加：首页重设计 — 项目卡片总览（2026-12-24，用户反馈）

用户反馈：首页信息太少、不需要一大长排项目列表。重新设计为卡片网格：

- 后端 `GET /projects/overview`：每个项目聚合 task_total / task_completed / task_failed /
  artifact_count / agent_run_count / latest_event
- 前端 `ProjectList` 改为卡片网格：状态徽章、元信息、阶段进度条、统计行、最新事件、创建时间
- 测试：`test_v04_dashboard.py` 新增 `TestProjectsOverview`（共 6 用例），全量 129/129 通过
- 截图：`v04-project-list.png` 改为视口截图（dev 库累积测试项目时避免超长图）

### 追加：首页分页 + 开发库清理（2026-12-24，用户反馈）

- 清理本地开发库 `server/data/app.db`：只保留最近 5 个项目（63~67，含用户创建的 `hhh`），
  并删除被删项目对应的工作区目录
- `GET /projects/overview` 增加分页参数 `page` / `page_size`（默认 4），返回
  `{total, page, page_size, total_pages, items}`
- 前端首页：每页 4 个卡片，底部「上一页 / 第 x/y 页 · 共 n 个项目 / 下一页」分页控件；卡片增加描述行
- 测试：`test_overview_pagination`（5 个项目 → 2 页，4+1），全量 130/130 通过

---

## 追加：项目详情页重设计 + Codex 设置页（2026-12-24，用户反馈）

### 1. 项目详情页（仪表盘）重设计

- 两栏布局：左侧主操作区 = **任务** + **文档与产物**，右侧 = 最近事件（实时）
- 任务区：新增「新建任务」内联表单（名称 + 类型下拉）→ `POST /tasks`；
  任务项卡片显示名称/#ID/task_type/状态徽章，按状态显示 暂停/恢复/取消 按钮
- 文档与产物区：新增「+ 登记产物」表单（类型/名称/路径/阶段）→ `POST /artifacts`；
  产物改为卡片网格，点击打开 Markdown 查看器
- 修复侧栏事件时间线窄列文字竖排问题（纵向堆叠样式）

### 2. Codex 账号设置（此前缺失，用户反馈）

- 后端 `services/codex_settings.py`：`CodexSettingsService`
  - 读写本地覆盖文件 `server/data/runtime_settings.json`（gitignore），启动时 `load_overrides()` 应用到 settings
  - 字段：auth_mode（chatgpt / api_key）、cli_path、max_concurrency（1~20）、api_key（不返回原文）
  - `check_cli_status()`：检测 codex CLI 是否安装、`codex login status` 是否已登录（TODO TBD-04 核实）
- `api/codex_settings.py`：`GET /settings/codex`、`PATCH /settings/codex`
- 前端：新增「Codex 设置」页（`#/settings`）+ 顶部导航链接；展示状态卡片与配置表单，
  说明「Plus 账号在终端 codex login，平台只复用登录态」
- 测试：`tests/test_v04_codex_settings.py` 9 用例；全量 139/139 通过
- 截图：新增 `v04-settings.png`，更新 `v04-dashboard.png` / `v04-project-list.png`

---

## 追加：前端整体视觉重设计（2026-12-24，用户反馈）

用户反馈：前端整体太丑、首页 4 张卡片不对称、可以放大显示更多信息。按 dataviz 规范重设计：

- `styles.css` 全量重写为 design tokens 体系（表面/墨色/发丝边框/强调色/状态色/圆角/阴影）
- 首页改为 **2×2 对称卡片网格**，卡片放大并增加信息：客户、描述、元信息 chips、阶段进度条（x/11）、
  4 格统计（任务完成/失败/产物/执行）、最新事件（严重度圆点+类型+消息）、待人工确认标记、更新时间
- 总览接口 `/projects/overview` 增加 `updated_at`、`needs_human_review` 字段
- 详情页：阶段进度面板化、4 个 KPI tile、任务/产物主操作区面板、右侧事件时间线（圆点+时间+类型+消息分行）
- 状态徽章统一为「圆点 + 文字」；状态色仅用于状态并配合文字，不单独靠颜色承载语义
- 设置页、查看器、导航同步新样式
- 截图全部更新（`v04-project-list.png` / `v04-dashboard.png` / `v04-artifact-viewer.png` / `v04-settings.png`）
- 全量 139/139 通过

---

## 追加：信息区分 + 按钮样式 + 受管项目真实文档 + 下载源文件（2026-12-24，用户反馈）

### 1. 信息颜色区分与按钮样式

- 按钮变体：`.btn-primary` / `.btn-secondary` / `.btn-danger` / `.btn-sm`，应用到所有操作按钮
- 统计值按指标着色、KPI 左侧色条、元信息 chip 按类型/优先级着色、文档类型彩色徽章、面板标题强调条

### 2. 受管项目真实文档与产物（开发演示数据）

- `automation/scripts/seed_demo_artifacts.py`：重命名演示项目并写入真实文档：
  - 企业官网后台（67）：需求规格、待确认问题、技术方案、数据库与接口设计、测试报告、交付报告、HTML 原型 Demo（7 个产物）+ 4 个任务
  - 订单管理系统（65）：需求规格、技术方案、测试报告
  - 数据可视化平台（66）：需求规格、技术方案
  - 客户关系管理系统（63）：需求规格
- 产物文件写入各自 `workspaces/<project>/docs/...` 与 `artifacts/demo/...`，通过 API 登记

### 3. 下载源文件

- 后端 `GET /artifacts/{id}/download`：FileResponse 附件下载（文件名 = document_name + 原后缀），
  复用路径解析逻辑（绝对路径 / 相对项目工作区 / 相对当前目录）
- 前端产物查看器新增「下载源文件」按钮
- 修复 Markdown 表格不渲染：安装 `remark-gfm` 并配置 `remarkPlugins`；补充表格/代码块样式
- 测试：`test_v04_dashboard.py` 新增 download 2 用例；全量 141/141 通过

---

## 追加：面板限高滚动 + 悬浮抽屉详情（2026-12-24，用户反馈）

用户反馈：任务栏、产物栏、最近事件栏会无限向下延伸，建议「悬浮卡片，点哪个才看哪个详情」。

- 新增 `client/src/components/Drawer.tsx`：右侧悬浮抽屉（遮罩 + 标题 + 关闭）
- 任务列表、产物网格、事件时间线加 `.panel-scroll`（限高 320px，内部滚动）
- 任务行点击 → 任务详情抽屉（新增 task_list 时间字段：created_at/started_at/completed_at）+ 操作按钮
- 产物卡片点击 → 产物详情抽屉（查看器 + 下载源文件）
- 最近事件栏只显示最近 8 条，「查看全部」→ 抽屉展示全部事件（`fetchEvents` 调 `/events?limit=100`）
- 截图更新：`v04-dashboard.png`（限高滚动 + 查看全部）、`v04-artifact-viewer.png`（抽屉形式）

---

## 追加：工作区自动同步（2026-12-24，用户反馈）

用户反馈：手动在 workspaces/ 下新建的文件夹没有出现在平台（workspaces 目录数量与前端对不上）。

- 原因：平台以数据库 `projects` 表为数据源，`workspaces/` 只是文件目录；手动建目录不会自动登记。
  另外有 3 个测试残留空壳目录（62_probe / 68_v0_4 / 69_v0_4，只剩 .git）已清理。
- 方案（按用户意见：自动比手动更和谐）：
  - `services/workspace_sync.py`：`sync_workspaces(db)` 扫描 workspaces/，
    **所有可见目录（除点开头的隐藏目录，如 .worktrees）都自动登记为项目**，幂等；
    写 `project.created` + `workspace.imported` 事件
  - 触发点：`GET /projects/overview`（首页加载）与 `main.py` lifespan（服务启动）
  - 新增 `api/workspace.py`：`GET /workspaces/unregistered`、`POST /workspaces/import`（诊断/手动兜底）
  - 前端不显示手动导入入口（自动同步覆盖）
- 测试：`tests/test_v04_workspaces.py` 7 用例（任意目录登记 / 跳过隐藏目录 / 幂等 / 手动导入与路径穿越校验）
- 全量 148/148 通过

### 追加：双向同步（2026-12-24，用户反馈）

用户反馈：① 手动删除工作区文件夹后前端还在；② 复制的工作区副本里没有产物。

- `workspace_sync.py` 升级为双向同步：
  - 工作区目录不存在的项目 → 自动移除（含 tasks / agent_runs / events / artifacts / components）
  - 扫描约定目录（docs/requirements、docs/architecture、docs/design、docs/testing、docs/delivery、
    artifacts/demo、artifacts/reports、artifacts/screenshots/*）自动登记产物（Markdown 取首个 H1 作名称）
  - 已登记产物文件被删 → 移除产物记录
- 测试：新增 4 个双向同步用例（共 11 个）；`test_overview_aggregates_per_project` 补建真实文件
- 全量 152/152 通过

---

## 追加：时间信息加强 + 返回按钮样式（2026-12-24，用户反馈）

- 所有时间文字加强：`.time-strong`（深色加粗 + tabular-nums）、`.card-time`、`.event-time`
  - 首页卡片更新于时间、最新事件时间；详情页头部创建/更新时间；任务行与任务抽屉时间；
    产物卡片与查看器登记时间；事件时间线时间
- 其他关键信息同步加强：工作区路径 mono 颜色提升；返回按钮改为次级按钮样式
- 截图更新；前端构建通过；全量 152/152 通过

### 追加：时间色块改中性色（2026-12-24，用户反馈）

用户反馈：时间用蓝色背景太疲劳、页面蓝色过多。改为中性暖灰 chip（`--neutral-soft` 背景 + `--gridline` 描边 +
深色文字），时间值以「更新于/创建于/登记于 + 灰色时间块」形式呈现；截图已更新。

### 追加：英文枚举中文化（2026-12-24，用户反馈）

- `utils.ts` 新增映射：`eventTypeLabel`（40+ 事件类型）、`taskTypeLabel`、`documentTypeLabel`、
  `stageLabel`、`technologyTypeLabel`、`executorLabel`；未映射值原样返回
- 事件时间线/卡片事件、任务类型、文档类型徽章、阶段、技术类型、执行器均改为中文显示，原始值放 `title`
- 截图更新；前端构建通过
