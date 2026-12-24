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

平台需要配置 Codex API 密钥和执行环境路径。参考 `config.example.yaml` 创建配置文件。
