# Skills

每个阶段一个 Skill：`assets/skills/<skill-key>/SKILL.md`。
平台在执行任务时按任务所属阶段（或任务类型）读取对应 Skill，与任务信息、项目 AGENTS.md 规则、
已有产物、打回原因一起**组装成提示词**（见 `server/src/services/prompt_builder.py`）。

| Skill | 对应阶段 | 负责工作 |
|-------|----------|----------|
| requirement-analysis | requirement_analysis | 需求分析 |
| solution-design | design | 技术方案设计（含任务拆分 + DAG）|
| ui-prototype | prototyping | UI 原型与 Demo |
| coding-workflow | developing | 开发执行 |
| test-and-fix | testing / fixing | 测试与修复 |
| documentation | documentation | 文档生成 |
| delivery-review | delivering | 交付检查 |
