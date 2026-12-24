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

- 头部：项目名 + 当前状态徽章 + 技术类型 / 工作区路径
- 阶段进度条（stepper）：初始化 → 需求分析 → 需求评审 → 技术方案 → 方案评审 → 原型 → 开发 → 测试 → 修复 → 交付 → 完成；已完成绿色、当前蓝色、未开始灰色
- 统计卡片：任务总数 / 已完成 / 失败 / Agent 执行数
- 文档与产物表：类型 / 名称 / 路径 / 阶段；点击行展开产物查看器
- 最近事件时间线：时间 / 事件类型 / 消息（错误红色、警告橙色）
- 截图：`artifacts/screenshots/development/v04-dashboard.png`

### 3. 文档产物查看器

- 点击产物行后内嵌展开，`GET /artifacts/{id}/content` 读取文件内容
- `.md` 文件用 react-markdown 渲染；其他文件以 `<pre>` 原样展示
- 文件不存在时显示明确提示
- 截图：`artifacts/screenshots/development/v04-artifact-viewer.png`

## 技术实现

- React 18 + TypeScript + Vite 5，无路由库（hash 路由 `#/`、`#/projects/{id}`）
- 开发时 Vite 将 `/api` 代理到 `http://127.0.0.1:8000`
- 依赖：react、react-dom、react-markdown

## 后续（V0.4 剩余）

- 实时事件（WebSocket / SSE）
- 暂停 / 恢复操作
- 代码变更视图、测试与质量视图
