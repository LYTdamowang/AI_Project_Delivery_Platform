# ADR-004：GitHub 为代码权威源

- 状态：已采纳
- 日期：2026-12-24

## 背景

用户确认关联 GitHub（OPEN-04）：平台仓库 `LYTdamowang/AI_Project_Delivery_Platform`，公开；受管项目使用各自仓库，默认私有。

## 决策

1. GitHub 是代码权威源；本地仓库只作为 Codex 执行、构建、测试的工作副本
2. 版本管理操作统一走 `GitProvider` 接口（GitHubProvider 基于 gh CLI；预留 GitLab/Gitee/LocalGit 实现）
3. 每个任务对应一个分支和一个 PR；代码差异人工确认在 PR Review 中完成
4. 仓库分离约束：受管项目代码只存在于 `workspaces/`（已 gitignore）；GitProvider.push 必须校验推送目标 remote 不得为平台仓库
5. 高风险操作（force push、删分支、合并主分支、改可见性）需审批
6. 平台仓库为公开例外：受管项目新建仓库默认私有，推送前做敏感信息扫描
7. 认证使用 gh CLI（token 存系统凭据管理器），不使用明文 PAT 入库
8. 网络策略：默认直连推送；失败时单条命令级代理重试，不改全局 gitconfig

## 后果

- 正面：代码评审与追溯有权威界面；PR 提供天然的人工确认点
- 负面：离线场景推送会失败（明确报错，不静默本地提交，AC-11-2）

## 门禁影响

GitProvider 实现列入 V0.1-07。
