"""
MockExecutor — 测试用 AI 执行器

不调用网络或 Codex，按预设规则返回 ExecutionResult，
用于验证 AgentExecutor 抽象、调度流程与测试用例。
"""

from __future__ import annotations

from typing import Callable

from core.interfaces import ExecutionContext, ExecutionResult, ExecutionStatus


class MockExecutor:
    """实现 AgentExecutor Protocol 的测试替身。"""

    def __init__(
        self,
        result_factory: Callable[[ExecutionContext], ExecutionResult] | None = None,
    ) -> None:
        self.calls: list[ExecutionContext] = []
        self._cancelled: set[int] = set()
        self._result_factory = result_factory or self._default_result

    async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
        """记录调用并返回预设结果；被取消的 run 返回 FAILED。"""
        self.calls.append(ctx)
        if ctx.run_id in self._cancelled:
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                output="",
                error_message="已取消",
            )
        return self._result_factory(ctx)

    async def cancel(self, run_id: int) -> bool:
        self._cancelled.add(run_id)
        return True

    def is_authenticated(self) -> bool:
        return True

    @staticmethod
    def _default_result(ctx: ExecutionContext) -> ExecutionResult:
        return ExecutionResult(
            status=ExecutionStatus.COMPLETED,
            output=f"[mock] 已执行 {ctx.agent_type}（task={ctx.task_id}, run={ctx.run_id}）",
            files_changed=[],
            input_tokens=len(ctx.prompt),
            output_tokens=0,
        )
