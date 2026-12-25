# 核心抽象与接口设计

版本：v0.1 · 2026-12-24

---

## 1. 设计原则

- 每个接口只描述**做什么**，不规定**怎么做**
- 所有外部依赖（Codex、GitHub、模板库、规则库）都藏在接口后面
- 接口用 Python `Protocol`（结构化子类型），不要求继承，便于 Mock 和替换
- 未核实的接口（Codex CLI/SDK 参数）标注 `TODO(TBD-04)`，只给出抽象签名

---

## 2. AgentExecutor — AI 执行引擎抽象

**职责**：接收一个结构化任务描述，驱动底层 AI 执行，返回结构化结果。

```python
from typing import Protocol, AsyncIterator
from dataclasses import dataclass, field
from enum import Enum


class ExecutionStatus(str, Enum):
    COMPLETED  = "completed"
    FAILED     = "failed"
    TIMEOUT    = "timeout"
    QUOTA_HIT  = "quota_hit"   # Plus 额度触达上限


@dataclass
class ExecutionContext:
    """一次 AgentRun 的执行上下文"""
    run_id:         int
    project_id:     int
    task_id:        int
    workspace_path: str           # 受管项目的工作目录（workspaces/<project_id>/）
    prompt:         str           # 本次任务的指令
    agent_type:     str           # requirement_agent / dev_agent …
    policies:       list[str]     # 注入的规则条目（来自 PolicySource）
    extra:          dict = field(default_factory=dict)


@dataclass
class ExecutionResult:
    """AgentRun 执行结果"""
    status:        ExecutionStatus
    output:        str            # Agent 的文字输出（已脱敏）
    files_changed: list[str]      # 相对于 workspace_path 的变更路径
    input_tokens:  int  = 0
    output_tokens: int  = 0
    error_message: str  = ""
    raw_events:    list[dict] = field(default_factory=list)  # TODO(TBD-04)：CLI 输出的原始事件


class AgentExecutor(Protocol):
    """
    AI 执行引擎接口。
    实现类：CodexAppServerExecutor（V1 主执行器，ADR-006）、CodexCLIExecutor（降级备用）、MockExecutor（测试用）。
    注：app-server 的双向审批交互可能需要扩展接口（如 resolve_approval(run_id, decision) 或
    ExecutionContext 中的 approval_handler）——实现前在此更新。
    """

    async def execute(
        self,
        ctx: ExecutionContext,
    ) -> ExecutionResult:
        """
        执行一次 Agent Run。
        - 执行过程中应通过 EventBus.publish 发出中间事件（tool.called / file.changed 等）。
        - 超时时返回 status=TIMEOUT，不抛异常。
        - Plus 额度触达时返回 status=QUOTA_HIT，调用方将任务置为 waiting。
        """
        ...

    async def cancel(self, run_id: int) -> bool:
        """取消正在执行的 Run，返回是否成功取消。"""
        ...

    def is_authenticated(self) -> bool:
        """
        检查执行器的认证状态。
        CodexAppServerExecutor / CodexCLIExecutor：检查 `codex login status`（TODO TBD-04）。
        MockExecutor：始终返回 True。
        AC-03-3：未认证时调用方需给出明确提示，不得静默降级。
        """
        ...
```

**实现矩阵**

| 实现类 | 状态 | 认证方式 | 说明 |
|--------|------|----------|------|
| `MockExecutor` | ✅ 实现 | 无需认证 | 返回预设结果，用于测试和 CI |
| `CodexAppServerExecutor` | ⬜ 待实现（V1 主）| `codex login`（Plus 账号）| ADR-006：JSON-RPC 2.0 双向，支持中途审批/追问；协议细节 TODO(TBD-04) |
| `CodexCLIExecutor` | ⬜ 降级备用 | `codex login`（Plus 账号）| `codex exec --json`，无中途审批能力 |
| `CodexSDKExecutor` | ❌ 不采用 | — | 见 ADR-006 |

---

## 3. TemplateSource — 模板库接口

**职责**：从公司模板库加载和匹配项目模板。TODO(OPEN-01)：来源形式待用户确认。

```python
from dataclasses import dataclass


@dataclass
class TemplateCandidate:
    id:           int
    name:         str
    description:  str
    tech_stack:   dict          # 语言、框架、构建工具等结构化描述
    source_path:  str           # 本地路径或 Git URL
    score:        float = 0.0   # 匹配得分（由实现类计算）


class TemplateSource(Protocol):
    """
    模板来源抽象。
    实现类：LocalDirTemplateSource（占位）、GitRepoTemplateSource（占位）。
    TODO(OPEN-01)：用户确认模板库形式后实现。
    """

    async def search(
        self,
        technology_type: str,
        technology_stack: dict,
        limit: int = 5,
    ) -> list[TemplateCandidate]:
        """
        按技术栈搜索模板，返回按得分降序的候选列表。
        匹配综合技术栈、版本、适用场景、依赖、完整度（不能只用语义相似度）。
        """
        ...

    async def get(self, template_id: int) -> TemplateCandidate | None:
        """按 ID 获取模板详情。"""
        ...

    async def copy_to(self, template_id: int, dest_path: str) -> None:
        """将模板文件复制到目标路径（项目工作区初始化用）。"""
        ...
```

---

## 4. PolicySource — AI 规则库接口

**职责**：按任务类型注入对应的规则条目。TODO(OPEN-02)：规则文档形式待用户确认。

```python
from enum import Enum


class PolicyLayer(str, Enum):
    GLOBAL       = "global"       # 所有项目必须遵循
    PROJECT_TYPE = "project_type" # 按项目类别（web/java/mobile…）
    TECH_STACK   = "tech_stack"   # 按技术栈
    STAGE        = "stage"        # 按开发阶段
    DELIVERY     = "delivery"     # 交付规范


class PolicySource(Protocol):
    """
    AI 规则来源抽象。
    实现类：MarkdownPolicySource（占位，从 assets/rules/ 加载 Markdown）。
    TODO(OPEN-02)：用户确认规则文档形式后实现。
    """

    async def get_policies(
        self,
        layers: list[PolicyLayer],
        context: dict,            # 包含 project_type / tech_stack / stage 等
    ) -> list[str]:
        """
        返回适用于当前上下文的规则条目列表。
        每条规则是一段可直接注入 Prompt 的文字。
        """
        ...

    async def get_version(self) -> str:
        """返回当前规则库的版本标识（用于 AC-04-1 追溯）。"""
        ...
```

---

## 5. GitProvider — 版本管理接口

**职责**：封装所有 Git 和 GitHub 操作，校验推送目标防止误操作。

```python
from dataclasses import dataclass


@dataclass
class RepoInfo:
    url:        str
    name:       str
    visibility: str   # public / private
    default_branch: str = "main"


@dataclass
class PRInfo:
    pr_number: int
    url:       str
    title:     str
    state:     str    # open / merged / closed


class GitProvider(Protocol):
    """
    版本管理接口。
    实现类：GitHubProvider（gh CLI）、LocalGitProvider（纯本地，无远程）。
    """

    async def create_repo(
        self,
        name: str,
        private: bool = True,     # FR-11：受管项目仓库默认私有
        description: str = "",
    ) -> RepoInfo:
        """
        创建新仓库。高风险操作，调用前需通过门禁检查。
        禁止把受管项目仓库指向平台仓库的 remote（AC-11 防外泄约束）。
        """
        ...

    async def create_branch(self, repo_url: str, branch: str, from_ref: str = "main") -> str:
        """创建分支，返回分支名。"""
        ...

    async def push(
        self,
        local_path: str,
        repo_url:   str,
        branch:     str,
        force:      bool = False,   # force=True 为高风险操作，需审批
        approved:   bool = False,   # 人工审批标记（force push 必须为 True）
    ) -> None:
        """
        推送到远程。
        推送前：校验 local_path 在 workspaces/ 下；扫描敏感信息；force push 需审批。
        """
        ...

    async def create_pr(
        self,
        repo_url: str,
        head:     str,
        base:     str,
        title:    str,
        body:     str = "",
    ) -> PRInfo:
        """创建 PR，返回 PR 信息。每个 Task/AgentRun 对应一个 PR（AC-11-1）。"""
        ...

    async def merge_pr(self, repo_url: str, pr_number: int, approved: bool = False) -> None:
        """合并 PR。高风险操作，需审批（approved=True）。"""
        ...
```

---

## 6. EnvironmentVerifier — 执行环境检测接口

**职责**：检测本机是否具备执行特定技术栈所需的工具链。

```python
from dataclasses import dataclass


@dataclass
class EnvCheckResult:
    tool:       str
    available:  bool
    version:    str = ""
    path:       str = ""
    note:       str = ""   # 缺失时的安装提示


class EnvironmentVerifier(Protocol):
    """
    执行环境检测接口。
    实现类：LocalEnvironmentVerifier。
    """

    async def check(self, requirements: list[str]) -> list[EnvCheckResult]:
        """
        检测所需工具是否可用（如 "java", "maven", "go", "node", "xcode"）。
        每项返回 EnvCheckResult；缺失项在 note 中给出安装提示。
        FR-06：iOS 原生构建需 macOS + Xcode，Windows 上明确提示不可用。
        """
        ...

    async def check_all(self) -> dict[str, EnvCheckResult]:
        """检测所有已知工具，返回 tool_name -> result 字典。"""
        ...
```

---

## 7. QualityRunner — 自动化质量检查接口

**职责**：在指定工作目录内执行构建、测试、Lint，返回结构化结果。

```python
from dataclasses import dataclass


@dataclass
class QualityResult:
    runner:     str            # build / unittest / e2e / lint
    passed:     bool
    total:      int  = 0
    failed:     int  = 0
    report_path: str = ""      # 测试报告文件路径（相对 artifacts/）
    summary:    str  = ""      # 一行摘要
    details:    list[dict] = None   # 失败条目列表


class QualityRunner(Protocol):
    """
    自动化质量检查接口。
    实现类：PytestRunner / PlaywrightRunner / GradleRunner / GoTestRunner 等。
    由 AdapterCenter 按项目技术栈选择对应实现。
    """

    async def run(
        self,
        workspace_path: str,
        config: dict,
    ) -> QualityResult:
        """
        在 workspace_path 内执行检查，返回结构化结果。
        禁止 AI 自己写测试、自己宣布通过（FR-07）：
        测试用例必须基于需求验收标准（AC 编号），不得由开发 Agent 自动生成并自动验收。
        """
        ...
```

---

## 8. 接口依赖关系

```mermaid
graph TD
    WF["WorkflowEngine"] --> AE["AgentExecutor"]
    WF --> QR["QualityRunner"]
    WF --> GP["GitProvider"]
    AE --> PS["PolicySource"]
    AE --> EB["EventBus"]
    PM["ProjectService"] --> TS["TemplateSource"]
    PM --> GP
    PM --> EV["EnvironmentVerifier"]
    AC["AdapterCenter"] --> AE
    AC --> EV
    AC --> QR
```

所有接口在 `server/src/core/interfaces.py` 中定义，各实现类在对应的子模块中。
