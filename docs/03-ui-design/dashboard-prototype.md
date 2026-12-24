# UI 原型说明 — 项目仪表盘（V0.4 第一批）

- 日期：2026-12-24
- 对应需求：FR-09（透明可视化，文档与产物浏览第一优先级）
- 原型截图：`artifacts/screenshots/development/`

## 页面结构

### 1. 项目总览（`#/`）

**每页 4 个**卡片网格（`auto-fill minmax(340px, 1fr)`），多出的项目通过底部分页控件查看
（「← 上一页 / 第 x / y 页 · 共 n 个项目 / 下一页 →」）。每张项目卡片显示：

- 顶部：项目名 + 状态徽章
- 描述行（有 description 时显示）
- 元信息行：ID / 客户 / 技术类型 / 优先级
- 阶段进度条：按当前阶段在 11 个阶段中的位置填充，右侧显示阶段名
- 统计行：任务 已完成/总数 · 失败数 · 产物数 · Agent 执行数
- 最新事件：事件类型 + 消息（无事件显示「暂无事件」）
- 底部：创建时间 + 「查看仪表盘 →」

顶部内联表单：输入项目名称 → 新建项目（POST /projects）。
数据来源：`GET /projects/overview?page=&page_size=4`（返回 total / page / page_size / total_pages / items）。
截图：`artifacts/screenshots/development/v04-project-list.png`

### 2. 项目仪表盘（`#/projects/{id}`）

两栏布局（`grid: 2.2fr 1fr`）：左侧主操作区 = **任务 + 文档与产物**，右侧 = 实时事件。

- 头部：项目名 + 状态徽章 + 「● 实时」标识 + 技术类型 / 工作区路径
- 阶段进度条（stepper）：11 个阶段；已完成绿色、当前蓝色、未开始灰色
- 统计卡片：任务总数 / 已完成 / 失败 / Agent 执行数
- **任务（主操作区）**：
  - 右上角内联表单：任务名称 + 类型下拉（需求分析/技术方案/原型/开发/测试/文档）+「添加任务」
  - 任务列表项：名称、#ID、task_type、状态徽章（待执行/执行中/已完成/失败/已暂停/已取消）
  - 按状态显示操作按钮：暂停 / 恢复 / 取消
- **文档与产物（主操作区）**：
  - 「+ 登记产物」展开表单：文档类型下拉、名称、文件路径、阶段 → 登记
  - 产物卡片网格（类型 / 名称 / 路径 / 阶段），点击卡片打开产物查看器（Markdown 渲染）
- **最近事件（右侧栏）**：实时时间线（时间 / 事件类型 / 消息，纵向堆叠排版）
- 截图：`artifacts/screenshots/development/v04-dashboard.png`

### 4. Codex 设置页（`#/settings`）

- 当前状态：Codex CLI 是否安装 / 登录状态 / 认证方式 / 执行器 / API Key 是否配置
  （`GET /settings/codex`，含 CLI 登录状态检测与提示）
- 配置表单：认证方式（ChatGPT Plus 账号 推荐 / API Key 可选后备）、Codex CLI 路径、
  最大并发 AgentRun 数（1~20）、API Key（留空不修改，可清除）
- 保存 → `PATCH /settings/codex`，写入本地覆盖文件 `server/data/runtime_settings.json`
- 说明文案：Plus 账号通过终端 `codex login` 登录，平台复用登录态，不读取/不复制凭据文件
- 截图：`artifacts/screenshots/development/v04-settings.png`

### 3. 文档产物查看器

- 点击产物行后内嵌展开，`GET /artifacts/{id}/content` 读取文件内容
- `.md` 文件用 react-markdown 渲染；其他文件以 `<pre>` 原样展示
- 文件不存在时显示明确提示
- 截图：`artifacts/screenshots/development/v04-artifact-viewer.png`

## 技术实现

- React 18 + TypeScript + Vite 5，无路由库（hash 路由 `#/`、`#/projects/{id}`、`#/settings`）
- 开发时 Vite 将 `/api` 代理到 `http://127.0.0.1:8000`
- 依赖：react、react-dom、react-markdown

## 视觉规范（2026-12-24 重设计）

- 使用 CSS design tokens：表面色 `#fcfcfb`、页面底色 `#f9f9f7`、墨色 `#0b0b0b` / `#52514e` / `#898781`、
  发丝边框 `rgba(11,11,11,0.10)`、强调色 `#2a78d6`、状态色 good/warning/critical（仅用于状态，配圆点 + 文字）
- 首页为 **2×2 对称卡片网格**（`repeat(2, minmax(0,1fr))`，窄屏降为单列），每张卡片：标题 + 客户 + 状态徽章
  （+ 待人工确认标记）、描述、元信息 chips、阶段进度条（当前阶段 · x/11）、4 格统计（任务完成 / 失败 / 产物 / 执行）、
  最新事件（严重程度圆点 + 类型 + 消息）、更新于 + 查看仪表盘
- 详情页：面板化（阶段进度面板、4 个 KPI 统计 tile、主操作区两栏 + 右侧实时事件栏）
- 徽章统一为「圆点 + 文字」形式，状态色不单独承载语义
- 大数字使用比例字形，时间/表格列使用 `tabular-nums`

## 信息区分与按钮（2026-12-24 补充）

- 按钮变体：`.btn-primary`（蓝色主操作：新建项目 / 添加任务 / 保存设置）、`.btn-secondary`（次级：暂停 / 登记 / 关闭 / 分页）、
  `.btn-danger`（取消任务 / 清除 API Key）、`.btn-sm`（行内小按钮）
- 信息颜色区分：
  - 统计值：任务完成（蓝）/ 失败 >0（红）/ 产物（绿）/ Agent 执行（紫）
  - KPI tile 左侧色条按指标区分
  - 元信息 chips：技术类型（蓝）、优先级 high（黄）/ critical（红）
  - 文档类型彩色徽章：requirements 蓝 / architecture 紫 / design 青 / test_report 黄 / delivery 绿 / demo 橙
  - 面板标题左侧强调条
- 产物查看器：**「下载源文件」按钮**（`GET /artifacts/{id}/download`，attachment 下载）+ Markdown 表格渲染（remark-gfm）

## 限高滚动 + 悬浮抽屉（2026-12-24 补充）

为避免任务栏 / 产物栏 / 事件栏无限向下延伸，改为「列表只留关键信息 + 点击弹右侧悬浮抽屉看详情」：

- 面板内部滚动：`.panel-scroll`（max-height 320px，overflow-y auto）应用于任务列表、产物网格、事件时间线
- 任务行可点击 → 右侧抽屉显示任务详情（ID / 类型 / 状态 / 优先级 / 创建·开始·完成时间）+ 操作按钮
- 产物卡片点击 → 右侧抽屉显示 Markdown/源码查看器 + 「下载源文件」按钮
- 最近事件栏只显示最近 8 条，右上角「查看全部」→ 抽屉显示全部事件（`GET /events?project_id=&limit=100`）
- 抽屉组件 `Drawer.tsx`：右侧滑出（宽 min(620px, 100vw)），带遮罩，点遮罩或「关闭」收起

## 时间等关键信息加强 + 返回按钮（2026-12-24 补充）

- 时间信息统一加强为**中性暖灰背景色块**（`.time-chip`：`--neutral-soft` 背景 + `--gridline` 描边 + 深色加粗数字，
  不用蓝色以免页面蓝色过多产生视觉疲劳）：
  - 首页卡片：「更新于 …」、最新事件右侧显示事件时间
  - 详情页头部：新增「创建于 / 更新于」
  - 任务行：meta 增加「创建于 …」；任务详情抽屉：创建/开始/完成时间加粗
  - 产物卡片：新增「登记于 …」；产物查看器头部显示「登记于 …」
  - 事件时间线：时间改为 ink-2 加粗 12.5px
  - 工作区路径（mono）颜色从 muted 提升为 ink-2
- 「← 返回项目总览」从纯文本链接改为次级按钮（`.btn.btn-secondary.btn-sm`）

## 英文枚举中文化（2026-12-24 补充）

前端展示的枚举值统一映射为中文（原始值保留在 `title` 悬浮提示里，`utils.ts` 提供映射函数）：

- 事件类型：`workspace.initialized` → 工作区初始化、`project.created` → 项目创建、`task.paused` → 任务暂停 等 40+ 项
- 任务类型：`development` → 开发、`requirement_analysis` → 需求分析 等
- 文档类型徽章：`REQUIREMENTS` → 需求文档、`ARCHITECTURE` → 架构文档、`TEST_REPORT` → 测试报告、`DELIVERY` → 交付文档、`DEMO` → Demo
- 阶段：`design` → 技术方案、`testing` → 测试、`delivering` → 交付 等
- 技术类型：`web` → Web 应用、`backend` → 后端服务、`mobile` → 移动端、`ai` → AI Agent
- 执行器：`cli` → Codex CLI、`sdk` → Codex SDK、`mock` → Mock 执行器
- 未映射的值原样显示（不丢信息）

## 后续（V0.4 剩余）

- 实时事件（WebSocket / SSE）
- 暂停 / 恢复操作
- 代码变更视图、测试与质量视图
