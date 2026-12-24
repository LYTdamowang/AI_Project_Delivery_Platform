# 阶段报告 — V0.5 修正设计第一批（需求输入 + 阶段验收/推进）

- 日期：2026-12-24
- 对应：GAP-05（主链路未打通）修正，设计见 `docs/02-architecture/closed-loop-correction.md`

## 执行内容

### 1. 需求输入（文本 + 文档）

- `services/requirement_input.py`：`save_requirement_text` / `save_requirement_file`
  - 写入工作区 `docs/requirements/raw/`，登记 requirements 产物，写 `requirement.submitted` 事件
- `api/requirement.py`：
  - `POST /projects/{id}/requirement`（JSON `{text}`）
  - `POST /projects/{id}/requirement/upload`（multipart 文件，上限 20MB）
- `POST /projects` 支持可选 `requirement_text`，创建项目时一并写入
- 前端详情页新增「需求输入」面板：文本框 + 「保存需求文本」+ 「上传需求文档」

### 2. 阶段验收清单 + 推进/通过/打回

- `WorkflowEngine.gate_checklist()`：逐项门禁清单 `{condition, passed, detail}`
- `GET /projects/{id}/stage-check`：返回当前状态、可进入的下一状态、默认 target、逐项清单、`can_advance`
  - 评审状态默认 target 为「通过」目标（requirement_review→design，design_review→prototyping）
- 前端阶段面板：
  - 显示「下一阶段验收条件（xxx）」逐项 ✓/✗
  - 按钮：普通阶段「推进到下一阶段：xxx」（不满足门禁时禁用）；评审状态「通过并进入下一阶段 / 打回重做」；
    testing 分叉给出「进入交付 / 进入修复」
- 事件词汇表新增 `requirement.submitted`（需求提交）

## 测试

- `tests/test_v05_closed_loop.py` 7 用例：需求文本/空文本/文档上传/创建项目附带需求；
  stage-check 初始化可推进、缺产物阻塞、评审状态需人工确认
- 全量 **159 passed**

## 截图

- `artifacts/screenshots/development/v04-dashboard.png` 已更新（阶段验收清单 + 推进按钮 + 需求输入面板）

## 下一步

- Skills 体系 + 工作流自动驱动（Mock 可跑通闭环）
- Agent 日志双层通道
- CodexCLIExecutor
