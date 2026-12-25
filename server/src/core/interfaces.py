"""
核心抽象接口定义（对应 docs/02-architecture/module-interfaces.md）

V0.1 阶段先落地 AgentExecutor 抽象；TemplateSource / PolicySource /
GitProvider / EnvironmentVerifier / QualityRunner 在对应版本实现。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol


class ExecutionStatus(str, Enum):
    """AgentRun 执行结果状态"""

    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"
    QUOTA_HIT = "quota_hit"  # Plus 额度触达上限，调用方置为 waiting，不计失败


@dataclass
class ExecutionContext:
    """一次 AgentRun 的执行上下文"""

    run_id: int
    project_id: int
    task_id: int
    workspace_path: str  # 受管项目的工作目录（workspaces/<project_id>_<slug>/）
    prompt: str  # 本次任务的指令
    agent_type: str  # requirement_agent / dev_agent / test_agent …
    policies: list[str] = field(default_factory=list)  # 注入的规则条目（来自 PolicySource）
    extra: dict = field(default_factory=dict)


@dataclass
class ExecutionResult:
    """AgentRun 执行结果"""

    status: ExecutionStatus
    output: str  # Agent 的文字输出（已脱敏）
    files_changed: list[str] = field(default_factory=list)  # 相对 workspace_path 的变更路径
    input_tokens: int = 0
    output_tokens: int = 0
    error_message: str = ""
    raw_events: list[dict] = field(default_factory=list)  # TODO(TBD-04)：CLI 原始事件，待核实


class AgentExecutor(Protocol):
    """
    AI 执行引擎接口。
    实现类：CodexAppServerExecutor（正式）、ArtifactProducingMockExecutor（演练）、MockExecutor（测试）。
    """

    async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
        """执行一次 Agent Run；超时返回 TIMEOUT、额度触达返回 QUOTA_HIT，不抛异常。"""
        ...

    async def cancel(self, run_id: int) -> bool:
        """取消正在执行的 Run，返回是否成功取消。"""
        ...

    def is_authenticated(self) -> bool:
        """检查执行器认证状态（AC-03-3：未认证时调用方给出明确提示，不得静默降级）。"""
        ...


# ─── GitProvider（V0.1-07，FR-11）───────────────────────────────────────────

@dataclass
class RepoInfo:
    """仓库信息"""

    url: str
    name: str
    visibility: str  # public / private
    default_branch: str = "main"


@dataclass
class PRInfo:
    """Pull Request 信息"""

    pr_number: int
    url: str
    title: str
    state: str  # open / merged / closed


class GitProvider(Protocol):
    """
    版本管理接口。
    实现类：GitHubProvider（gh CLI + git 子进程）。
    """

    async def create_repo(
        self,
        name: str,
        private: bool = True,
        description: str = "",
    ) -> RepoInfo:
        """创建新仓库（受管项目仓库默认私有，FR-11 防外泄）。"""
        ...

    async def create_branch(self, repo_url: str, branch: str, from_ref: str = "main") -> str:
        """创建分支，返回分支名。"""
        ...

    async def push(
        self,
        local_path: str,
        repo_url: str,
        branch: str,
        force: bool = False,
        approved: bool = False,
    ) -> None:
        """推送到远程；推送前校验路径/目标仓库/敏感信息，force 需审批。"""
        ...

    async def create_pr(
        self,
        repo_url: str,
        head: str,
        base: str,
        title: str,
        body: str = "",
    ) -> PRInfo:
        """创建 PR（AC-11-1：每个任务对应一个分支和一个 PR）。"""
        ...

    async def merge_pr(self, repo_url: str, pr_number: int, approved: bool = False) -> None:
        """合并 PR（高风险操作，需审批）。"""
        ...


# ─── TemplateSource（V0.2，FR-04；OPEN-01 预留）─────────────────────────────

@dataclass
class TemplateCandidate:
    """模板候选（匹配结果）"""

    id: int
    name: str
    description: str
    tech_stack: dict  # {"technology_type": ..., "technology_stack": {...}, "tags": [...]}
    source_path: str
    score: float = 0.0


class TemplateSource(Protocol):
    """
    模板来源抽象。
    实现类：DbTemplateSource（V0.2 demo 模板库；OPEN-01 真实模板库接入后扩展）。
    """

    def search(
        self,
        technology_type: str = "",
        technology_stack: dict | None = None,
        limit: int = 5,
    ) -> list[TemplateCandidate]:
        """按技术栈搜索模板，返回按得分降序的候选列表。"""
        ...

    def get(self, template_id: int) -> TemplateCandidate | None:
        """按 ID 获取模板详情。"""
        ...

    def copy_to(self, template_id: int, dest_path: str) -> None:
        """将模板文件复制到目标路径。"""
        ...


# ─── EnvironmentVerifier（V0.3，FR-06）──────────────────────────────────────

@dataclass
class EnvCheckResult:
    """单个工具的环境检测结果"""

    tool: str
    available: bool
    version: str = ""
    path: str = ""
    note: str = ""  # 缺失时的安装提示 / 平台要求说明


class EnvironmentVerifier(Protocol):
    """
    执行环境检测接口。
    实现类：LocalEnvironmentVerifier（本机检测）。
    """

    def check(self, requirements: list[str]) -> list[EnvCheckResult]:
        """检测所需工具是否可用（如 "java", "maven", "go", "node", "xcodebuild"）。"""
        ...

    def check_all(self) -> dict[str, EnvCheckResult]:
        """检测所有已知工具，返回 tool_name -> result 字典。"""
        ...


# ─── QualityRunner（V0.3，FR-07）────────────────────────────────────────────

@dataclass
class QualityResult:
    """一次质量检查（构建 / 测试 / Lint）的结果"""

    runner: str            # build / test / lint
    passed: bool
    total: int = 0
    failed: int = 0
    report_path: str = ""  # 输出报告文件路径
    summary: str = ""      # 一行摘要
    details: list[dict] | None = None


class QualityRunner(Protocol):
    """
    自动化质量检查接口。
    实现类：SubprocessQualityRunner（在指定工作区执行命令）。
    """

    def run(self, workspace_path: str, config: dict) -> QualityResult:
        """在 workspace_path 内执行检查，返回结构化结果。"""
        ...

