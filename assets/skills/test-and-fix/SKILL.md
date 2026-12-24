# Skill: 测试与修复（test-and-fix）

## 目标

执行自动化测试并记录结果；失败时定位原因并修复后复测。

## 输入

- 代码与测试（`src/`、`tests/`）
- 需求验收标准（`docs/requirements/requirement-spec.md`）
- 测试命令（来自 Adapter 或项目配置）

## 输出

- `docs/testing/test-report.md`：测试报告（用例数 / 通过 / 失败 / 失败原因 / 修复记录）
- `artifacts/screenshots/testing/`：失败截图（若适用）

## 验收标准

- `test-report.md` 存在且记录真实执行结果
- 失败的测试必须写明原因与修复记录；未通过不得标记通过

## 约束

- 只写 `docs/testing/`、`artifacts/screenshots/testing/` 以及修复所需的代码文件
- 不得虚构测试结果
