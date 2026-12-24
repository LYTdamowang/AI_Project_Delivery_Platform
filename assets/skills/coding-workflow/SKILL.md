# Skill: 开发执行（coding-workflow）

## 目标

按任务描述与文件范围实现代码，并补充测试。

## 输入

- 任务描述与验收标准
- `docs/requirements/requirement-spec.md`
- `docs/architecture/architecture.md`、`docs/architecture/data-model.md`

## 输出

- `src/` 下的实现代码
- `tests/` 下的测试代码

## 验收标准

- 代码实现任务描述中的功能
- 相关测试存在且通过

## 约束

- **只修改 `files_scope` 声明范围内的文件**（平台会用 git diff 校验，超出范围任务直接判失败）
- 不修改 `AGENTS.md`、`PROJECT_STATUS.md`
- 修改后运行相关测试，测试失败必须记录原因，不得伪造通过
