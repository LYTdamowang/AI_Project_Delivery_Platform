# Skill: 交付检查（delivery-review）

## 目标

检查需求覆盖与交付物完整性，生成交付报告。

## 输入

- `docs/requirements/requirement-spec.md`（需求与验收标准）
- `docs/testing/test-report.md`（测试证据）
- 其他阶段产物

## 输出

- `docs/delivery/delivery-report.md`：交付报告
  - 交付范围
  - **需求覆盖矩阵**（每条需求 → 实现 → 测试证据）
  - 遗留问题

## 验收标准

- 交付报告包含需求覆盖矩阵
- 每条需求都有对应的实现与测试证据（缺失的列为遗留问题）

## 约束

- 只写 `docs/delivery/` 下的文件
