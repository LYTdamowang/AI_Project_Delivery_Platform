# AI Project Delivery Platform

AI 自动化项目交付平台 - 以 Codex 为核心执行引擎的通用软件项目交付平台

## 项目简介

这是一个本地部署的 AI 自动化项目交付平台，支持：

- 多项目并行管理与 DAG 任务依赖可视化
- 从需求输入到最终交付包生成的完整工作流闭环
- AI 驱动的通用技术栈适配（Java、Go、Web、Android、iOS 等）
- 双层日志通道（结构化事件 + 脱敏 JSONL 原始日志）与实时推送（SSE / WebSocket）
- 默认复用本机 `codex login` 登录态驱动 Codex CLI（支持免费版 / Plus 账号），无需 API Key

## 目录结构

```text
AI_Project_Delivery_Platform/
├── server/              # Python FastAPI 后端服务
├── client/              # React + TypeScript + Vite 前端界面
├── docs/                # 各阶段设计与交付文档
├── assets/              # 模板与 Skills 规则资源
├── automation/          # 自动化与截图脚本
└── deploy/              # 部署脚本
```

## 技术栈

- 前端：React + TypeScript + Vite
- 后端：Python 3.11+ / FastAPI / SQLAlchemy 2.x / SQLite（WAL + 外键约束）
- AI 执行：`codex app-server`（双向 JSON-RPC 2.0，支持流式事件/高风险审批/实时额度查询）/ Mock 闭环演练执行器
- 版本控制：Git + Worktree
- 浏览器自动化：Playwright

## 快速开始

### 1. 后端服务

```powershell
cd server
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 启动后端（默认 http://127.0.0.1:8000，Swagger 文档 http://127.0.0.1:8000/docs）
cd src
..\.venv\Scripts\uvicorn.exe main:app --reload
```

运行测试：

```powershell
cd server
$env:PYTHONPATH="src"
.\.venv\Scripts\pytest.exe tests/ -v
```

### 2. 前端界面

```powershell
cd client
npm install
npm run dev -- --host 127.0.0.1   # http://127.0.0.1:3000，/api 自动代理到 127.0.0.1:8000
npm run build                      # 类型检查 + 生产构建
```

### 3. 连接本机 Codex 账号（可选）

平台默认使用 `codex_executor=app_server`（`codex app-server` 双向 JSON-RPC 2.0），复用本机登录态：

```powershell
npm install -g @openai/codex
codex login
codex login status
```

完成后打开前端 **「Codex 设置」** 页面，即可查看 **额度与用量看板**、点击 **「测试连接（检查登录）」** 或 **「App Server 握手测试（Ping）」** 验证连通性；在项目详情页可直接处理 `codex app-server` 发起的高风险操作审批。如需离线演练完整流程，也可将执行器切换为 `Mock 闭环演练`。
