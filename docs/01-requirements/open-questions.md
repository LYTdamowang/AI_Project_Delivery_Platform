# 待确认事项

| 编号 | 问题 | 影响模块 | 预留方式 | 状态 |
|------|------|----------|----------|------|
| OPEN-01 | 公司模板库的形式：Git 仓库 / 本地文件夹 / 组件库与脚手架 / 是否已有分类和说明 | FR-04 模板匹配、项目初始化 | TemplateSource 接口 + 本地目录实现占位 | 待用户提供（下周） |
| OPEN-02 | AI 行为约束文档的形式：Markdown / 手动 Prompt / 全局或项目 AGENTS.md | FR-04 Policy Manager | PolicySource 接口，先按五层规则加载 assets/rules 下的 Markdown | 待用户提供（下周） |
| OPEN-03 | Codex 使用规范，以及是否允许自动化程序访问项目目录、执行终端命令、运行测试、操作浏览器；需要脱敏的项目实例 | FR-03 执行器、沙箱与审批策略 | AgentExecutor 抽象 + 可配置的 sandbox / approval 策略 | 待用户提供（下周） |
| TBD-04 | Codex SDK / codex exec 的实际参数、输出事件格式、会话恢复方式；ChatGPT Plus 登录态能否被 SDK / codex exec 复用、无头环境的登录方式；Plus 用量上限的具体数值、触达上限时的报错/事件格式；官方 SDK 的语言（Python 后端走 codex exec --json 还是 Node 桥接） | FR-03 执行器实现 | 进入 V0.1 编码前，按当时官方文档核实，并写入 ADR | 技术核实项（我方） |
| OPEN-04 | GitHub 仓库地址和账号/组织；认证方式（gh CLI / PAT）；仓库可见性；公司项目代码是否允许推送到 GitHub（与「公司内部资料不得外泄」的关系）；平台自身仓库和受管项目仓库是否分开 | FR-11 GitHub 集成 | GitProvider 接口，先实现 GitHub | 已确认（2026-12-24），见下方记录 |

## 已确认事项记录

### OPEN-04 GitHub 仓库（2026-12-24 确认）

- **仓库**：在 `LYTdamowang` 账号下新建 `AI_Project_Delivery_Platform`，作为 `origin`。
- **可见性**：公开。新建前已扫描工作区和提交历史，没有发现密钥或敏感文件。
- **认证方式**：gh CLI，token 存在系统凭据管理器（keyring）里，由 gh 自动刷新。
- **仓库分离**：平台仓库只放平台自身的代码和文档。用平台做的公司项目都用各自的 Git 仓库，平台只负责 clone、修改、提交、推送到那些仓库。
- **设计约束**：目标项目代码只能放在 `workspaces/` 下（已加入 `.gitignore`），不得写回平台仓库。GitProvider 的实现必须校验推送目标，禁止把受管项目内容推到平台仓库的 remote。
- **网络**：默认直连推送。失败时只在那一条命令里临时加 `-c http.https://github.com.proxy=...`，不改全局 `.gitconfig`。
- **公开仓库注意事项**：每次提交都会马上公开。提交前要确认没有 `.env`、密钥、日志、测试产物，也没有公司名称或内部流程信息。

### Codex 认证方式（2026-12-24 确认）

- 本版本优先支持 ChatGPT Plus 账号驱动：复用本机 `codex login` 的登录态，不依赖 API Key；API Key 作为可选后备。
- 调度按 Plus 用量上限约束，默认并行 Agent Run 数为 1（可配置）；触达上限时任务等待并提示，不计为失败。
- 具体接口行为待 TBD-04 核实。

### 技术栈适配方式（2026-12-24 澄清）

- 技术栈由 AI 识别和配置，平台不内置写死的技术栈清单或枚举；Java、Go、Web、Android、iOS 等只是首批验证方向。见 FR-05。

### 部署与运行环境（2026-12-24 确认）

- 平台在 Windows 上开发；后续部署到 macOS 上直接使用。
- 平台自身保持跨平台（不使用 Windows 专属 API / 路径写法）；README 开发说明以 Windows 命令为准。
- Mac 上的主要操作对象是受管项目：操作系统差异（Xcode、Android SDK、模拟器等）由 FR-06 执行环境管理中心按宿主机 OS 检测并提示，属于受管项目技术栈适配的一部分，不要求平台业务代码按 OS 分叉。
- iOS 原生构建/模拟器需要 macOS + Xcode：平台部署到 Mac 后可原生支持；Windows 上由环境检测明确提示不可用（FR-06）。
