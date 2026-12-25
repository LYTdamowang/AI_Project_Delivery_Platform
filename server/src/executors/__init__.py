"""
AgentExecutor 实现包与工厂
"""

from __future__ import annotations

from executors.codex_cli import CodexCLIExecutor
from executors.mock import ArtifactProducingMockExecutor, MockExecutor


def get_executor(name: str) -> MockExecutor | CodexCLIExecutor:
    """按名称返回执行器实例。

    - mock：测试/本地演练用，不访问网络、不写文件
    - mock-demo：闭环演练用，按阶段与 files_scope 产出规范文档与 tasks.json
    - cli：真实 OpenAI Codex CLI 执行器（复用 `codex login` 登录态或 API Key）
    - sdk：Codex SDK 程序化接口待后续评估（见 ADR-002）
    """
    if name == "mock":
        return MockExecutor()
    if name == "mock-demo":
        return ArtifactProducingMockExecutor()
    if name == "cli":
        return CodexCLIExecutor()
    if name == "sdk":
        raise NotImplementedError(
            "执行器 'sdk' 尚未实现：Codex SDK 待 TBD-04 按官方文档核实"
            "（见 docs/02-architecture/adr/ADR-002-agent-executor-abstraction.md）"
        )
    raise ValueError(f"未知执行器: {name!r}（可选: cli / mock-demo / mock / sdk）")


__all__ = ["ArtifactProducingMockExecutor", "CodexCLIExecutor", "MockExecutor", "get_executor"]
