# 阶段报告 — 03 核心 API 服务（V0.1-01 ～ V0.1-05）

- 阶段目标：实现 V0.1 核心 API，使后端可启动并通过测试。
- 对应任务：V0.1-01（数据模型）、V0.1-02（部分，事件 API）、V0.1-05（全部路由）、V0.1-06（测试）。

## 执行内容

1. 建 `.venv`（Python 3.12.10），安装 `requirements.txt` 全部依赖。
2. 新增 `core/database.py`：SQLAlchemy engine + SessionLocal + `init_db()`。
3. 修复 `models/database.py`：
   - `declarative_base` 改为 `sqlalchemy.orm.declarative_base`（消除 MovedIn20Warning）。
   - `datetime.utcnow` 全部替换为 `datetime.now(UTC)`（消除 DeprecationWarning）。
   - `Project.metadata` 改名为 `extra_data`（避免 SQLAlchemy 保留属性冲突）。
4. 实现 6 个路由模块：`project.py`、`task.py`、`agent.py`、`event.py`、`artifact.py`、`template.py`。
5. `api/__init__.py` 聚合路由，`main.py` 加入 `init_db()` 调用和数据目录创建。
6. `api/project.py` 中 `payload.dict()` 改为 `payload.model_dump()`（Pydantic V2）。
7. 修复 schema 中 `config`/`depends_on`/`extra_data`/`details`/`context` 的 `Dict` 必填声明（改为 `Optional`），解决响应序列化 ValidationError。
8. 编写 `tests/test_v01_api.py`，覆盖 AC-01-1、AC-03-1、AC-09-1。

## 产生的文件

- `server/src/core/database.py`
- `server/src/api/project.py`、`task.py`、`agent.py`、`event.py`、`artifact.py`、`template.py`
- `server/tests/test_v01_api.py`、`server/tests/__init__.py`
- `server/.venv/`（已加入 `.gitignore`，不入库）

## 遇到的问题与修改记录

1. `api/__init__.py` 引用的 6 个子路由模块不存在，服务无法启动 → 本次补齐。
2. `schemas` 中多处 `Dict[str, Any]` 必填字段在 ORM 返回 `None` 时触发 ResponseValidationError → 改为 `Optional`。
3. `Edit` 工具替换范围过大导致 `models/database.py` 损坏（`Task` class 定义头丢失）→ 整体重写文件修复。

## 测试结果

```
19 passed, 2 warnings in 2.25s
```

覆盖：FR-01（AC-01-1）、FR-03（AC-03-1）、FR-09（AC-09-1）及基础 CRUD。
剩余 2 条 warning（Pydantic `class Config` 写法）将在后续迁移到 `model_config = ConfigDict(...)` 时统一清理。

## 截图位置

不适用（API 测试无 UI）。

## 验收状态

V0.1-01、V0.1-05、V0.1-06（部分）通过。V0.1-02（事件 API 记录完成，EventBus 和实时推送在 V0.4 实现）、V0.1-03（工作区初始化 Git 在 V0.1 下一轮实现）、V0.1-04（AgentExecutor 抽象在下一轮实现）待继续。

---

# 阶段报告 — V0.1-03 工作区初始化 & V0.1-04 AgentExecutor 抽象（2026-12-24 续）

## 执行内容

1. `core/interfaces.py`：按 docs/02-architecture/module-interfaces.md 落地 `AgentExecutor` Protocol、`ExecutionContext`、`ExecutionResult`、`ExecutionStatus`（含 QUOTA_HIT）。
2. `executors/mock.py`：`MockExecutor`（不访问网络，支持预设结果工厂与取消）。
3. `executors/__init__.py`：`get_executor()` 工厂；`cli` / `sdk` 明确抛 `NotImplementedError` 并指向 TBD-04（不静默返回假实现）。
4. `services/workspace_init.py`：`WorkspaceInitService`（最小固定骨架：AGENTS.md、PROJECT_STATUS.md、src/、tests/、git init；幂等；slug 生成）。
5. `api/project.py`：创建项目后调用工作区初始化，回写 `project_path`，写入 `project.created`、`workspace.initialized` 事件。
6. `core/config.py`：新增 `workspaces_root`、`templates_dir` 配置（留空走仓库根目录默认位置）。
7. 测试：fixture 抽到 `tests/conftest.py`（含工作区临时目录隔离），新增 `tests/test_v01_workspace.py`（12 个用例）。

## 产生的文件

- `server/src/core/interfaces.py`
- `server/src/executors/__init__.py`、`server/src/executors/mock.py`
- `server/src/services/workspace_init.py`
- `server/tests/conftest.py`、`server/tests/test_v01_workspace.py`
- 修改：`server/src/api/project.py`、`server/src/core/config.py`、`server/tests/test_v01_api.py`

## 测试结果

```
34 passed, 2 warnings in 5.71s
```

新增覆盖：AC-01-2（工作区骨架 + git init）、AGENTS.md 三节结构、PROJECT_STATUS 占位符渲染、事件留痕、幂等初始化、MockExecutor 执行/取消/认证、get_executor 对未实现执行器的显式拒绝。

## 验收状态

V0.1-03 ✅ 完成（OPEN-01/02 注入点已预留）。V0.1-04 ◐ 抽象 + Mock 完成，CodexCLI 执行器待 TBD-04 核实。

---

# 阶段报告 — V0.1-07 GitProvider 接口 + GitHubProvider（2026-12-24 续）

## 执行内容

1. `core/interfaces.py`：新增 `RepoInfo`、`PRInfo`、`GitProvider` Protocol（create_repo / create_branch / push / create_pr / merge_pr）。
2. `providers/github.py`：`GitHubProvider`（gh CLI + git 子进程），实现 FR-11 / ADR-004 安全约束：
   - 路径校验：只允许推送 `workspaces/` 下的目录
   - 仓库分离：禁止推送到平台自身仓库（归一化 URL 比较）
   - 敏感信息扫描：`sk-*` / `gh[pousr]_*` / `AKIA*` 命中即拒绝推送
   - 高风险操作：force push、merge_pr 需显式 `approved=True`，否则抛 `HighRiskOperationError`
   - 失败处理：抛 `GitProviderError` 明确提示，不静默回退（AC-11-2）
   - 网络重试：直连失败且配置 `git_proxy_url` 时，仅对该条命令临时走代理重试一次
3. `core/config.py`：新增 `gh_cli_path`、`git_executable`、`git_proxy_url`、`platform_repo_url`。
4. 测试：`tests/test_v01_git_provider.py`（13 个用例，注入假 runner，不访问真实 GitHub）。
5. 平台仓库关联 GitHub 远程：此前已完成（origin → LYTdamowang/AI_Project_Delivery_Platform）。

## 产生的文件

- `server/src/providers/__init__.py`、`server/src/providers/github.py`
- `server/tests/test_v01_git_provider.py`
- 修改：`server/src/core/interfaces.py`、`server/src/core/config.py`

## 测试结果

```
47 passed, 2 warnings in 5.83s
```

新增 13 个用例覆盖：路径越界拒绝、平台仓库拒绝、force push 审批、敏感信息扫描拦截、推送命令构造、失败明确报错、代理重试一次、create_repo、create_branch、create_pr、merge_pr 审批、is_authenticated。

## 验收状态

V0.1-07 ✅ 完成。V0.1 全部任务完成（V0.1-02/04/06 为 ◐ 部分项，其余部分属于后续版本或待 TBD-04 核实）。


