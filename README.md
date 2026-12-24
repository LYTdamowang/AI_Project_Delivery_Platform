# AI Project Delivery Platform

AI 自动化项目交付平台 - 以 Codex 为核心执行引擎的通用软件项目交付平台

## 项目简介

这是一个本地部署的 AI 自动化项目交付平台，支持：

- 多项目并行管理
- 从需求分析到最终交付的完整自动化工作流
- AI 驱动的通用技术栈适配：不预置写死的技术栈配置，由 AI 识别项目技术栈并生成适配方案（Adapter），经实际构建和测试验证后沉淀复用；Java、Go、Web、Android、iOS 等都通过这一机制接入
- 全过程透明可视化
- 默认使用 ChatGPT Plus 账号登录的 Codex 驱动，无需 API Key

## 目录结构

```
AI_Project_Delivery_Platform/
├── server/              # Python 后端服务
├── client/              # React 前端界面
├── docs/                # 设计文档
├── assets/              # 资源文件（模板、规则等）
├── deploy/              # 部署脚本
└── tests/               # 测试文件
```

## 开发阶段

### V0.1（当前）- 基础能力
- Codex 调度
- 项目初始化
- 文档规范

### V0.2 - 多项目管理
- 多项目并行
- 任务调度
- 模板匹配

### V0.3 - 自动化测试
- 自动测试与修复
- 截图与 Demo
- 交付物生成

### V1.0 - 完整平台
- 可视化监控
- 实时事件
- 暂停恢复

## 技术栈

- 前端：React + TypeScript
- 后端：Python + FastAPI
- AI 执行：Codex SDK / CLI
- 数据库：SQLite
- 版本控制：Git + Worktree
- 浏览器自动化：Playwright

## 快速开始

```bash
# 安装后端依赖
cd server
pip install -r requirements.txt

# 运行后端服务
uvicorn main:app --reload

# 安装前端依赖
cd ../client
npm install

# 运行前端
npm start
```

## 配置

默认通过 ChatGPT Plus 账号驱动 Codex（无需 API Key）。在本机执行 `codex login` 登录后，平台会自动复用该登录态。如需使用 API Key 方式，在 `server/.env` 中设置 `codex_auth_mode=api_key` 和 `codex_api_key=...`。参考 `config.example.yaml` 了解完整配置项。

## 快速开始（后端）

```bash
cd server
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt

# 运行服务
cd src
uvicorn main:app --reload

# 运行测试
cd ..
PYTHONPATH=src pytest tests/ -v
```

## 快速开始（前端）

```bash
cd client
npm install
npm run dev        # http://localhost:3000，/api 自动代理到 127.0.0.1:8000
npm run build      # 类型检查 + 生产构建
```

