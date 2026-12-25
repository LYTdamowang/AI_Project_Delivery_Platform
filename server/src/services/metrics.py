"""
效果评估指标服务（FR-10）

计算单项目与全局交付指标：交付耗时、任务完成率、人工介入次数、返工次数、
首次通过率、文档完整率、模板复用率、Token 用量统计。
"""

from __future__ import annotations

from datetime import datetime, UTC
from typing import Any

from sqlalchemy.orm import Session

from models.database import AgentRun, DocumentArtifact, Event, Project, Task

CORE_DOC_TYPES: tuple[str, ...] = (
    "requirements",
    "architecture",
    "design",
    "demo",
    "test_report",
    "delivery",
)

_HUMAN_INTERVENTION_EVENTS = {
    "human_review.done",
    "task.accepted",
    "task.rejected",
    "task.paused",
}
_REWORK_EVENTS = {
    "task.rejected",
    "agent.retrying",
}


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def compute_project_metrics(db: Session, project_id: int) -> dict[str, Any]:
    """计算单个项目的效果评估指标。"""
    project = db.get(Project, project_id)
    if project is None:
        raise LookupError(f"项目不存在: {project_id}")

    tasks = db.query(Task).filter(Task.project_id == project_id).all()
    runs = db.query(AgentRun).filter(AgentRun.project_id == project_id).all()
    artifacts = db.query(DocumentArtifact).filter(DocumentArtifact.project_id == project_id).all()
    events = db.query(Event).filter(Event.project_id == project_id).all()

    now = datetime.now(UTC)
    created = _to_utc(project.created_at)
    end = _to_utc(project.completed_at) or now
    duration_seconds = round(max(0.0, (end - created).total_seconds()), 2) if created else 0.0

    task_total = len(tasks)
    task_completed = sum(1 for t in tasks if t.status == "completed")
    task_failed = sum(1 for t in tasks if t.status == "failed")
    task_review = sum(1 for t in tasks if t.status == "review")
    task_completion_rate = round(task_completed / task_total, 4) if task_total > 0 else 0.0

    runs_by_task: dict[int, list[AgentRun]] = {}
    for r in runs:
        runs_by_task.setdefault(r.task_id, []).append(r)

    tasks_with_runs = [t for t in tasks if t.status == "completed" and runs_by_task.get(t.id)]
    if tasks_with_runs:
        first_pass = sum(1 for t in tasks_with_runs if len(runs_by_task[t.id]) == 1)
        first_pass_test_rate: float | None = round(first_pass / len(tasks_with_runs), 4)
    else:
        first_pass_test_rate = None

    human_interventions = sum(1 for e in events if e.event_type in _HUMAN_INTERVENTION_EVENTS)
    rework_count = sum(1 for e in events if e.event_type in _REWORK_EVENTS)

    doc_types_present = {a.document_type for a in artifacts if a.document_type}
    covered = [d for d in CORE_DOC_TYPES if d in doc_types_present]
    missing = [d for d in CORE_DOC_TYPES if d not in doc_types_present]
    doc_completeness_rate = round(len(covered) / len(CORE_DOC_TYPES), 4)

    total_input_tokens = sum(int(r.input_tokens or 0) for r in runs)
    total_output_tokens = sum(int(r.output_tokens or 0) for r in runs)

    return {
        "project_id": project.id,
        "status": project.status,
        "delivery_duration_seconds": duration_seconds,
        "task_total": task_total,
        "task_completed": task_completed,
        "task_failed": task_failed,
        "task_review": task_review,
        "task_completion_rate": task_completion_rate,
        "human_interventions": human_interventions,
        "rework_count": rework_count,
        "first_pass_test_rate": first_pass_test_rate,
        "doc_completeness_rate": doc_completeness_rate,
        "covered_doc_types": covered,
        "missing_doc_types": missing,
        "template_reused": bool(project.template_id),
        "total_runs": len(runs),
        "total_input_tokens": total_input_tokens,
        "total_output_tokens": total_output_tokens,
        "total_tokens": total_input_tokens + total_output_tokens,
    }


def compute_global_metrics(db: Session) -> dict[str, Any]:
    """聚合全部项目的全局效果评估指标。"""
    projects = db.query(Project).order_by(Project.id).all()
    if not projects:
        return {
            "project_total": 0,
            "project_completed": 0,
            "avg_doc_completeness_rate": 0.0,
            "template_reuse_rate": 0.0,
            "total_tokens": 0,
            "total_rework_count": 0,
            "total_human_interventions": 0,
        }

    items = [compute_project_metrics(db, p.id) for p in projects]
    total = len(items)
    completed = sum(1 for p in projects if p.status == "completed")
    avg_doc = round(sum(i["doc_completeness_rate"] for i in items) / total, 4)
    reuse_rate = round(sum(1 for i in items if i["template_reused"]) / total, 4)
    return {
        "project_total": total,
        "project_completed": completed,
        "avg_doc_completeness_rate": avg_doc,
        "template_reuse_rate": reuse_rate,
        "total_tokens": sum(i["total_tokens"] for i in items),
        "total_rework_count": sum(i["rework_count"] for i in items),
        "total_human_interventions": sum(i["human_interventions"] for i in items),
    }
