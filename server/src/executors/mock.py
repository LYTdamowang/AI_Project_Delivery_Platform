"""
MockExecutor 与 ArtifactProducingMockExecutor — 测试/演练用 AI 执行器

- MockExecutor：不写入文件、不调用网络，保持既有单元/集成测试行为不变。
- ArtifactProducingMockExecutor：在 Mock 闭环演练中按阶段/任务类型在工作区
  （严格遵循 files_scope）写入规范文档与 tasks.json，驱动完整工作流闭环。
"""

from __future__ import annotations

import json
from pathlib import Path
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


def _write_file(root: Path, rel_path: str, content: str, changed: list[str]) -> None:
    """在工作区相对路径写入 UTF-8 文件并记录变更列表。"""
    target = root / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    changed.append(rel_path)


def _scope_allows(rel_path: str, files_scope: list[str]) -> bool:
    """判断目标相对路径是否位于声明的 files_scope 内（未声明则允许）。"""
    scopes = [s.rstrip("/") for s in files_scope if s and s.strip()]
    if not scopes:
        return True
    return any(rel_path == s or rel_path.startswith(s + "/") for s in scopes)


class ArtifactProducingMockExecutor(MockExecutor):
    """按阶段与 files_scope 产出规范文件的 Mock 闭环执行器。"""

    def __init__(self) -> None:
        super().__init__(result_factory=self._produce_artifacts)

    @staticmethod
    def _produce_artifacts(ctx: ExecutionContext) -> ExecutionResult:
        ws = Path(ctx.workspace_path) if ctx.workspace_path else None
        stage = str(ctx.extra.get("stage") or "")
        files_scope = list(ctx.extra.get("files_scope") or [])
        changed: list[str] = []

        if ws is not None and ws.is_dir():
            if stage == "requirement_analysis" or ctx.agent_type == "requirement_agent":
                if _scope_allows("docs/requirements/requirement-spec.md", files_scope):
                    _write_file(
                        ws,
                        "docs/requirements/requirement-spec.md",
                        (
                            "# 需求规格说明书\n\n"
                            "## 功能需求\n\n"
                            "- FR-01 核心业务流程（AC-01-1：可正常创建与查询）\n"
                            "- FR-02 数据持久化与展示（AC-02-1：刷新后数据不丢失）\n"
                        ),
                        changed,
                    )
                if _scope_allows("docs/requirements/open-questions.md", files_scope):
                    _write_file(
                        ws,
                        "docs/requirements/open-questions.md",
                        "# 待确认问题清单\n\n- 暂无阻塞问题。\n",
                        changed,
                    )

            elif stage == "design" or (ctx.agent_type == "design_agent" and stage != "prototyping"):
                if _scope_allows("docs/architecture/architecture.md", files_scope):
                    _write_file(
                        ws,
                        "docs/architecture/architecture.md",
                        (
                            "# 技术方案与系统架构\n\n"
                            "```mermaid\n"
                            "flowchart LR\n"
                            "  Web[\"前端界面\"] --> API[\"后端服务\"] --> DB[\"数据库\"]\n"
                            "```\n\n"
                            "## 模块划分\n\n"
                            "- `src/modules/core/`：核心业务逻辑\n"
                            "- `src/modules/api/`：接口与参数校验\n"
                        ),
                        changed,
                    )
                if _scope_allows("docs/architecture/data-model.md", files_scope):
                    _write_file(
                        ws,
                        "docs/architecture/data-model.md",
                        "# 数据模型与接口设计\n\n## 核心实体\n\n- Entity：id / name / status / created_at\n",
                        changed,
                    )
                if _scope_allows("docs/plan/tasks.json", files_scope):
                    plan = {
                        "version": 1,
                        "stage": "developing",
                        "tasks": [
                            {
                                "key": "core-module",
                                "name": "核心业务模块开发",
                                "type": "development",
                                "depends_on": [],
                                "files_scope": ["src/modules/core/"],
                                "acceptance": ["核心模块文件产出且可导入"],
                            },
                            {
                                "key": "api-module",
                                "name": "接口层模块开发",
                                "type": "development",
                                "depends_on": [],
                                "files_scope": ["src/modules/api/"],
                                "acceptance": ["接口层文件产出且无语法错误"],
                            },
                            {
                                "key": "module-design-doc",
                                "name": "详细设计与模块说明",
                                "type": "development",
                                "depends_on": ["core-module", "api-module"],
                                "files_scope": ["docs/design/"],
                                "acceptance": ["docs/design/module-design.md 已产出"],
                            },
                        ],
                    }
                    _write_file(
                        ws,
                        "docs/plan/tasks.json",
                        json.dumps(plan, ensure_ascii=False, indent=2),
                        changed,
                    )

            elif stage == "prototyping":
                if _scope_allows("artifacts/demo/prototype-overview.md", files_scope):
                    _write_file(
                        ws,
                        "artifacts/demo/prototype-overview.md",
                        "# UI 原型说明（Demo）\n\n## 页面清单\n\n- 总览首页\n- 详情工作台\n",
                        changed,
                    )

            elif stage == "developing" or ctx.agent_type == "dev_agent":
                if files_scope:
                    first = files_scope[0].rstrip("/")
                    if first == "docs/design":
                        target = "docs/design/module-design.md"
                        content = "# 模块详细设计\n\n- 核心模块与接口模块均已按计划完成。\n"
                    elif first.endswith(".md") or first.endswith(".py") or first.endswith(".ts"):
                        target = first
                        content = f"# mock-demo task {ctx.task_id}\n"
                    else:
                        target = f"{first}/README.md"
                        content = (
                            f"# 模块产出（Task #{ctx.task_id}）\n\n"
                            f"- 范围：`{first}/`\n"
                            "- 状态：由 Mock 闭环执行器生成\n"
                        )
                    if _scope_allows(target, files_scope):
                        _write_file(ws, target, content, changed)
                else:
                    _write_file(
                        ws,
                        "docs/design/module-design.md",
                        "# 模块详细设计\n\n- 默认开发产出已生成。\n",
                        changed,
                    )

            elif stage == "testing" or ctx.agent_type == "test_agent":
                if _scope_allows("docs/testing/test-report.md", files_scope):
                    _write_file(
                        ws,
                        "docs/testing/test-report.md",
                        "# 测试报告\n\n## 汇总\n\n- 结论：通过（Mock 闭环演练）\n",
                        changed,
                    )

            elif stage == "delivering" or ctx.agent_type == "document_agent":
                if _scope_allows("docs/delivery/delivery-summary.md", files_scope):
                    _write_file(
                        ws,
                        "docs/delivery/delivery-summary.md",
                        "# 交付说明\n\n- 本项目已通过 Mock 闭环完成全阶段产物生成。\n",
                        changed,
                    )
                if _scope_allows("docs/delivery/acceptance-report.md", files_scope):
                    _write_file(
                        ws,
                        "docs/delivery/acceptance-report.md",
                        "# 验收报告\n\n- 结论：待最终人工确认。\n",
                        changed,
                    )

        raw_events = [
            {
                "level": "debug",
                "kind": "file.changed",
                "message": f"写入产物: {p}",
                "details": {"file_path": p, "change_type": "created"},
            }
            for p in changed
        ]
        output = (
            f"[mock-demo] 已执行 {ctx.agent_type}（task={ctx.task_id}, run={ctx.run_id}），"
            f"产出 {len(changed)} 个文件"
        )
        return ExecutionResult(
            status=ExecutionStatus.COMPLETED,
            output=output,
            files_changed=changed,
            input_tokens=len(ctx.prompt),
            output_tokens=len(output),
            raw_events=raw_events,
        )
