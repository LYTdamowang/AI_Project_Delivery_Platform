"""
AgentExecutor 实现包与工厂
"""

from __future__ import annotations

from executors.mock import ArtifactProducingMockExecutor, MockExecutor


def get_executor(name: str) -> MockExecutor:
    """按名称返回执行器实例。

    - mock：测试/本地演练用，不访问网络、不写文件
    - mock-demo：闭环演练用，按阶段与 files_scope 产出规范文档与 tasks.json
    - cli / sdk：Codex 程序化接口待 TBD-04 核实后实现（见 ADR-002）
    """
    if name == "mock":
        return MockExecutor()
    if name == "mock-demo":
        return ArtifactProducingMockExecutor()
    if name in ("cli", "sdk"):
        raise NotImplementedError(
            f"执行器 '{name}' 尚未实现：Codex 程序化接口待 TBD-04 按官方文档核实"
            "（见 docs/02-architecture/adr/ADR-002-agent-executor-abstraction.md）"
        )
    raise ValueError(f"未知执行器: {name!r}（可选: mock / mock-demo / cli / sdk）")


__all__ = ["ArtifactProducingMockExecutor", "MockExecutor", "get_executor"]
