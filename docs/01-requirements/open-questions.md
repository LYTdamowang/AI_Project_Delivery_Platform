# 待确认事项

| 编号 | 问题 | 影响模块 | 预留方式 | 状态 |
|------|------|----------|----------|------|
| OPEN-01 | 公司模板库的形式：Git 仓库 / 本地文件夹 / 组件库与脚手架 / 是否已有分类和说明 | FR-04 模板匹配、项目初始化 | TemplateSource 接口 + 本地目录实现占位 | 待用户提供（下周） |
| OPEN-02 | AI 行为约束文档的形式：Markdown / 手动 Prompt / 全局或项目 AGENTS.md | FR-04 Policy Manager | PolicySource 接口，先按五层规则加载 assets/rules 下的 Markdown | 待用户提供（下周） |
| OPEN-03 | Codex 使用规范，以及是否允许自动化程序访问项目目录、执行终端命令、运行测试、操作浏览器；需要脱敏的项目实例 | FR-03 执行器、沙箱与审批策略 | AgentExecutor 抽象 + 可配置的 sandbox / approval 策略 | 待用户提供（下周） |
| TBD-04 | Codex SDK / codex exec 的实际参数、输出事件格式、会话恢复方式 | FR-03 执行器实现 | 进入 V0.1 编码前，按当时官方文档核实，并写入 ADR | 技术核实项（我方） |
