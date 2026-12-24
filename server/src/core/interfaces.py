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
    实现类：MockExecutor（V0.1 测试用）、CodexCLIExecutor（TODO TBD-04）。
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
