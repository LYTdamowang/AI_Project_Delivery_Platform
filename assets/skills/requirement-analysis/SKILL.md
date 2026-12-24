# Skill: 需求分析（requirement-analysis）

## 目标

把客户提供的需求材料（文本或文档）整理成结构化需求规格与待确认问题。

## 输入

- `docs/requirements/raw/` 下的需求材料（`requirement.md` 文本、上传的需求文档）
- 项目 `AGENTS.md` 中的规则

## 输出（必须写入以下文件）

- `docs/requirements/requirement-spec.md`：需求规格说明书
  - 背景与目标
  - 功能清单（每条有编号 FR-xx）
  - 角色与权限
  - 验收标准（每条功能对应 AC 编号）
- `docs/requirements/open-questions.md`：待确认问题清单（不确定的地方写这里，**不要自行假设**）

## 验收标准

- `requirement-spec.md` 存在且非空
- 每条功能有编号与验收标准
- 有歧义的地方写入 `open-questions.md`

## 约束

- 只写 `docs/requirements/` 下的文件
- 不要修改 `src/`、`tests/`、`AGENTS.md`
