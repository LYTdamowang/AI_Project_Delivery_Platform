"""
WorkflowEngine — 阶段状态机推进与门禁检查（V0.2，FR-02）

对应 docs/02-architecture/workflow-design.md：
- advance(): 按状态机推进，执行门禁检查；不通过则发出 project.stage_blocked 事件
- review(): 人工确认/打回评审状态
- cancel(): 取消项目
所有迁移写入 Event（FR-09 留痕）。
"""

from __future__ import annotations

from datetime import datetime, UTC
from pathlib import Path

from sqlalchemy.orm import Session

from models.database import DocumentArtifact, Event, Project
from workflow.state_machine import (
    GATES,
    REVIEW_STATES,
    can_transition,
    forward_states,
)


class WorkflowError(RuntimeError):
    """工作流错误基类"""


class ProjectNotFound(WorkflowError):
    """项目不存在"""


class InvalidTransitionError(WorkflowError):
    """非法的状态迁移"""


class GateCheckFailed(WorkflowError):
    """门禁检查未通过"""

    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        super().__init__("门禁检查未通过: " + "; ".join(missing))


class WorkflowEngine:
    """阶段状态机引擎（每次请求实例化，持有 db 会话）"""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ─── 内部辅助 ───────────────────────────────────────────────────────────

    def _get_project(self, project_id: int) -> Project:
        project = self.db.get(Project, project_id)
        if project is None:
            raise ProjectNotFound(f"项目不存在: {project_id}")
        return project

    def _emit(
        self,
        project: Project,
        event_type: str,
        message: str,
        severity: str = "info",
        details: dict | None = None,
    ) -> None:
        self.db.add(Event(
            project_id=project.id,
            event_type=event_type,
            severity=severity,
            message=message,
            details=details or {},
            context={},
        ))

    def _check_gates(self, project: Project, src: str, dst: str) -> list[str]:
        """返回未满足的门禁条件列表（空列表表示通过）"""
        spec = GATES.get((src, dst), {})
        missing: list[str] = []

        if spec.get("workspace"):
            path = project.project_path
            if not path or not Path(path).exists():
                missing.append("工作区未初始化")

        for doc_type in spec.get("artifacts", []):
            exists = (
                self.db.query(DocumentArtifact)
                .filter(DocumentArtifact.project_id == project.id)
                .filter(DocumentArtifact.document_type == doc_type)
                .first()
                is not None
            )
            if not exists:
                missing.append(f"缺少产物: {doc_type}")

        if spec.get("human_review") and not project.human_reviewed:
            missing.append("需要人工确认")

        return missing

    def gate_checklist(self, project: Project, src: str, dst: str) -> list[dict]:
        """逐项门禁检查清单（给前端验收面板用）：[{condition, passed, detail}]"""
        spec = GATES.get((src, dst), {})
        items: list[dict] = []

        if spec.get("workspace"):
            path = project.project_path
            ok = bool(path) and Path(path).exists()
            items.append({"condition": "工作区已初始化", "passed": ok, "detail": path or ""})

        for doc_type in spec.get("artifacts", []):
            exists = (
                self.db.query(DocumentArtifact)
                .filter(DocumentArtifact.project_id == project.id)
                .filter(DocumentArtifact.document_type == doc_type)
                .first()
                is not None
            )
            items.append({
                "condition": f"已登记产物: {doc_type}",
                "passed": exists,
                "detail": doc_type,
            })

        if spec.get("human_review"):
            items.append({
                "condition": "已人工确认",
                "passed": bool(project.human_reviewed),
                "detail": "",
            })

        return items

    def _apply_transition(self, project: Project, dst: str) -> None:
        """执行迁移并维护人工确认标记"""
        old = project.status
        project.status = dst
        if dst == "completed":
            project.completed_at = datetime.now(UTC)

        if dst in REVIEW_STATES:
            project.needs_human_review = True
            project.human_reviewed = False
        else:
            project.needs_human_review = False
            project.human_reviewed = False

        self._emit(
            project,
            "project.stage_advanced",
            f"阶段推进: {old} → {dst}",
            details={"from": old, "to": dst},
        )

        if dst in REVIEW_STATES:
            self._emit(
                project,
                "human_review.required",
                f"等待人工确认: {dst}",
                severity="warning",
                details={"state": dst},
            )

        if dst == "completed":
            self._emit(project, "project.completed", "项目完成交付")

    # ─── 对外操作 ───────────────────────────────────────────────────────────

    def advance(self, project_id: int, target: str | None = None) -> Project:
        """推进项目到下一阶段（或指定 target），执行门禁检查。"""
        project = self._get_project(project_id)
        src = project.status

        if src in ("completed", "cancelled"):
            raise InvalidTransitionError(f"项目已处于终态 {src}，不能推进")

        candidates = forward_states(src)
        if target is None:
            if len(candidates) == 1:
                target = next(iter(candidates))
            else:
                raise InvalidTransitionError(
                    f"当前状态 {src} 有多个下一状态 {sorted(candidates)}，请指定 target"
                )

        if not can_transition(src, target):
            raise InvalidTransitionError(f"不允许的状态迁移: {src} → {target}")

        missing = self._check_gates(project, src, target)
        if missing:
            self._emit(
                project,
                "project.stage_blocked",
                f"阶段阻塞: {src} → {target}，门禁未通过",
                severity="warning",
                details={"from": src, "to": target, "missing": missing},
            )
            self.db.commit()
            raise GateCheckFailed(missing)

        self._apply_transition(project, target)
        self.db.commit()
        self.db.refresh(project)
        return project

    def review(self, project_id: int, approved: bool) -> Project:
        """人工确认（approved=True）或打回（approved=False）评审状态。"""
        project = self._get_project(project_id)
        src = project.status
        if src not in REVIEW_STATES:
            raise InvalidTransitionError(f"当前状态 {src} 不是评审状态，无需人工确认")

        if approved:
            project.human_reviewed = True
            project.needs_human_review = False
            self._emit(
                project,
                "human_review.done",
                f"人工确认通过: {src}",
                details={"state": src, "approved": True},
            )
            self.db.flush()
            target = "design" if src == "requirement_review" else "prototyping"
            return self.advance(project_id, target)

        # 打回：回到上一阶段重新执行
        target = "requirement_analysis" if src == "requirement_review" else "design"
        self._emit(
            project,
            "human_review.done",
            f"人工确认打回: {src} → {target}",
            details={"state": src, "approved": False},
        )
        self._apply_transition(project, target)
        self.db.commit()
        self.db.refresh(project)
        return project

    def cancel(self, project_id: int) -> Project:
        """取消项目（终态为 completed/cancelled 时不允许）"""
        project = self._get_project(project_id)
        src = project.status
        if src in ("completed", "cancelled"):
            raise InvalidTransitionError(f"项目已处于终态 {src}，不能取消")
        project.status = "cancelled"
        project.needs_human_review = False
        self._emit(
            project,
            "project.cancelled",
            f"项目取消: {src} → cancelled",
            details={"from": src},
        )
        self.db.commit()
        self.db.refresh(project)
        return project
