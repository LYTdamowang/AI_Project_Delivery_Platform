# Skill: 技术方案设计（solution-design）

## 目标

基于需求规格输出技术方案，并把开发工作拆成可调度的任务 DAG。

## 输入

- `docs/requirements/requirement-spec.md`
- `docs/requirements/open-questions.md`
- 项目 `AGENTS.md` 中的规则

## 输出（必须写入以下文件）

- `docs/architecture/architecture.md`：技术选型、系统架构（含 Mermaid 图）、模块划分
- `docs/architecture/data-model.md`：数据模型（ER 图）与接口设计
- `docs/plan/tasks.json`：任务清单 + 依赖 DAG（schema 见下）

```json
{
  "version": 1,
  "stage": "developing",
  "tasks": [
    {"key": "user-module", "name": "用户管理模块", "type": "development",
     "depends_on": [], "files_scope": ["src/modules/user/"], "acceptance": ["测试通过"]},
    {"key": "api-test", "name": "接口测试", "type": "testing",
     "depends_on": ["user-module"], "files_scope": ["tests/api/"]}
  ]
}
```

## 任务拆分规则（必须遵守）

1. 任务按模块/目录切分，边界清晰
2. 只有**确认无共享文件、无数据依赖**的任务才能不写依赖（并行）
3. **有歧义（不确定会不会互相影响）→ 默认加依赖（串行）**
4. 每个任务必须声明 `files_scope`（预计修改的文件/目录范围）；未声明会被平台视为可能冲突、只能串行

## 验收标准

- `architecture.md`、`data-model.md`、`tasks.json` 存在且非空
- `tasks.json` 中所有 `depends_on` 引用的 key 都存在，且无环

## 约束

- 只写 `docs/architecture/`、`docs/plan/` 下的文件
