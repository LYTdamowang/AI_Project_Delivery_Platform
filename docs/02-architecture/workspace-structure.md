# 受管项目工作区结构设计

版本：v0.1 · 2026-12-24

---

## 1. 设计原则

受管项目的工作区结构**不由平台硬编码固定**，而是由 AI 在项目初始化阶段根据输入动态决定。

原因：
- 不同项目类型（移动端 / 后端服务 / 数据平台 / 嵌入式……）对文档和产物的组织需求差异很大
- 公司模板库（OPEN-01）和 AI 约束文档（OPEN-02）拿到后，可能对目录结构有自己的要求
- 把结构写死等于把"如何组织项目"的判断权从 AI 手里拿走，交给了开发时的猜测

---

## 2. 最小固定骨架

平台在每个受管项目初始化时**硬编码创建**，不可省略：

```
workspaces/
└── <project_id>_<slug>/
    ├── AGENTS.md           # AI 行为规范（平台生成，三节结构见下文）
    ├── PROJECT_STATUS.md   # 阶段状态一览（平台维护）
    ├── src/                # 源代码（Codex 填充）
    └── tests/              # 测试代码（Codex 填充）
```

`<project_id>_<slug>` 格式：`{uuid前8位}_{project_name_snake_case}`，例如 `a1b2c3d4_my_web_app`。

---

## 3. 动态结构

其余目录和文件由 AI 在各阶段执行时**按需创建**：

| 触发时机 | 由谁创建 | 典型产物 |
|----------|----------|----------|
| 需求分析完成后 | AI（需求分析 Skill） | `docs/requirements/`，需求规格文档 |
| 技术方案完成后 | AI（方案设计 Skill） | `docs/architecture/`，架构图、ER 图、API 文档 |
| UI 设计完成后 | AI（UI 设计 Skill） | `artifacts/screenshots/prototype/`，原型截图 |
| 开发阶段 | AI（开发 Skill） | `artifacts/screenshots/development/`，变更截图 |
| 测试阶段 | AI（测试 Skill） | `artifacts/screenshots/testing/`，失败截图、测试报告 |
| 交付阶段 | AI（交付 Skill） | `artifacts/demo/`，`docs/delivery/`，交付包 |

**路径登记规则**：每个动态产物创建后，必须调用 `ArtifactService.register()` 将路径写入数据库。
前端渲染和交付打包均依赖数据库中的注册路径，不依赖目录扫描。

---

## 4. AGENTS.md 三节结构

平台生成的 `AGENTS.md` 固定分三节，职责不重叠：

```markdown
# AGENTS.md

## 1. 公司 AI 行为约束
<!-- TODO OPEN-02：公司 AI 约束文档拿到后注入此节 -->
<!-- 管控：AI 不能修改哪些文件、必须覆盖哪些测试、安全要求等 -->

## 2. 本项目开发规范
<!-- TODO OPEN-01：公司模板库拿到后，根据 AI 识别的技术栈注入对应规范 -->
<!-- 管控：代码风格、目录约定、通用组件使用方式等 -->

## 3. 交付过程规范
<!-- 平台生成，固定内容 -->
<!-- 管控：阶段文档结构、stage-report 要求、门禁检查项 -->
```

三节各司其职，Codex 执行任务时读这一个文件即可，无需查多处文档。

---

## 5. 公司资料注入点

| 编号 | 资料 | 注入位置 | 注入方式 |
|------|------|----------|----------|
| OPEN-01 | 公司模板库 | `AGENTS.md` 第 2 节 + AI 生成 `docs/` 结构时的上下文 | Prompt 注入，不改代码 |
| OPEN-02 | 公司 AI 约束文档 | `AGENTS.md` 第 1 节 | Prompt 注入，不改代码 |

**设计要求**：注入逻辑通过配置（`PolicySource` / `TemplateSource` 抽象接口）实现，不硬编码在初始化服务中。
拿到资料后只需实现对应的 Source 类并注册，不改 `WorkspaceInitService` 主流程。

---

## 6. 与平台自身目录的关系

平台自身（本仓库）的 `docs/` 和 `artifacts/` 目录结构，是**受管项目动态结构的参考样板**，不是强制模板。

`ArtifactService` 的路径规则在设计上兼容两者，使平台开发本身就是对交付流程的持续验证。

---

## 6.1 工作区自动同步（双向）

`workspaces/` 是受管项目工作区的根目录。平台在首页加载（`GET /projects/overview`）
与服务启动时执行 `workspace_sync.sync_workspaces`（幂等）：

1. **新增**：`workspaces/` 下所有可见目录（除点开头的隐藏目录，如 `.worktrees`）自动登记为项目
2. **删除**：数据库中的项目若其工作区目录已不存在，自动移除该项目及其关联数据
   （tasks / agent_runs / events / artifacts / components）
3. **产物**：扫描项目工作区内约定目录，自动登记未登记的产物；已登记产物的文件被删则移除记录
   - 目录 → 类型映射：`docs/requirements`→requirements、`docs/architecture`→architecture、
     `docs/design`→design、`docs/testing`→test_report、`docs/delivery`→delivery、
     `artifacts/demo`→demo、`artifacts/reports`→test_report、
     `artifacts/screenshots/{prototype,development,testing}` → design / test_report
   - Markdown 文档名取首个一级标题；其他文件取文件名
   - 所以复制整个工作区文件夹后，新项目会自动带上文件里的产物

---

## 7. 待决事项

| 编号 | 问题 | 状态 |
|------|------|------|
| OPEN-01 | 公司模板库形式和内容 | ⬜ 待用户提供 |
| OPEN-02 | 公司 AI 约束文档形式和内容 | ⬜ 待用户提供 |
| TBD-05 | 交付包的具体格式（ZIP / 链接 / 文件夹展示） | ⬜ 待 V0.5 阶段确认 |
