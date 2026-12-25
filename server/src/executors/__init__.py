"""
AgentExecutor 实现包与工厂

2026-12-25 用户决策：平台统一采用 `codex app-server`（app_server）作为唯一正式
Codex 执行引擎，不再使用 `cli`（codex exec）与 `sdk`。
"""

from __future__ import annotations

from executors.codex_app_server import (
    CodexAppServerExecutor,
    get_shared_app_server_executor,
    shutdown_shared_app_server,
)
from executors.mock import ArtifactProducingMockExecutor, MockExecutor


def get_executor(name: str) -> MockExecutor | CodexAppServerExecutor:
    """按名称返回执行器实例。

    - app_server：`codex app-server` 双向 JSON-RPC 2.0 正式执行器（支持流式/审批/额度查询）
    - mock-demo：离线全闭环演练用，按阶段与 files_scope 产出规范文档与 tasks.json
    - mock：测试替身，不访问网络、不写文件
    """
    if name == "app_server":
        return get_shared_app_server_executor()
    if name == "mock-demo":
        return ArtifactProducingMockExecutor()
    if name == "mock":
        return MockExecutor()
    if name in ("cli", "sdk"):
        raise ValueError(
            f"执行器 '{name}' 已停用：平台已统一采用 codex app-server（app_server），"
            "不再使用 cli/sdk（见 docs/02-architecture/adr/ADR-002-agent-executor-abstraction.md）"
        )
    raise ValueError(f"未知执行器: {name!r}（可选: app_server / mock-demo / mock）")


__all__ = [
    "ArtifactProducingMockExecutor",
    "CodexAppServerExecutor",
    "MockExecutor",
    "get_executor",
    "get_shared_app_server_executor",
    "shutdown_shared_app_server",
]
