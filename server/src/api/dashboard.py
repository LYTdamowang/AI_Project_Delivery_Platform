"""
项目仪表盘 API（V0.4，FR-09：文档与产物浏览为第一优先级）

GET /projects/{id}/status 返回前端仪表盘所需的聚合数据：
项目信息、任务/执行统计、产物列表、最近事件。
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.database import get_db
from models.database import AgentRun, DocumentArtifact, Event, Project, Task
from services.workflow_driver import is_project_driving

router = APIRouter()


def _project_dict(p: Project) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "description": p.description,
        "customer": p.customer,
        "status": p.status,
        "priority": p.priority,
        "technology_type": p.technology_type,
        "project_path": p.project_path,
        "git_repository": p.git_repository,
        "needs_human_review": p.needs_human_review,
        "human_reviewed": p.human_reviewed,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
        "completed_at": p.completed_at.isoformat() if p.completed_at else None,
    }


@router.get("/projects/{project_id}/status")
def project_status(project_id: int, db: Session = Depends(get_db)):
    """项目仪表盘数据：项目信息 + 统计 + 产物 + 最近事件"""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")

    artifacts = (
        db.query(DocumentArtifact)
        .filter(DocumentArtifact.project_id == project_id)
        .order_by(DocumentArtifact.id.desc())
        .all()
    )
    events = (
        db.query(Event)
        .filter(Event.project_id == project_id)
        .order_by(Event.id.desc())
        .limit(20)
        .all()
    )
    tasks = db.query(Task).filter(Task.project_id == project_id).all()
    runs = db.query(AgentRun).filter(AgentRun.project_id == project_id).all()

    def count(items, attr):
        return sum(1 for x in items if getattr(x, attr) == "running")

    return {
        "project": _project_dict(project),
        "driver_running": is_project_driving(project_id),
        "tasks": {
            "total": len(tasks),
            "pending": sum(1 for t in tasks if t.status == "pending"),
            "running": count(tasks, "status"),
            "completed": sum(1 for t in tasks if t.status == "completed"),
            "failed": sum(1 for t in tasks if t.status == "failed"),
            "review": sum(1 for t in tasks if t.status == "review"),
            "paused": sum(1 for t in tasks if t.status == "paused"),
            "cancelled": sum(1 for t in tasks if t.status == "cancelled"),
        },
        "task_list": [
            {
                "id": t.id,
                "name": t.name,
                "task_type": t.task_type,
                "status": t.status,
                "priority": t.priority,
                "depends_on": t.depends_on or [],
                "stage": t.stage,
                "requires_review": t.requires_review,
                "files_scope": t.files_scope or [],
                "acceptance": t.acceptance or [],
                "reject_reason": t.reject_reason,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "started_at": t.started_at.isoformat() if t.started_at else None,
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
            }
            for t in sorted(tasks, key=lambda x: x.id)
        ],
        "agent_runs": {
            "total": len(runs),
            "running": count(runs, "status"),
            "completed": sum(1 for r in runs if r.status == "completed"),
            "failed": sum(1 for r in runs if r.status in ("failed", "timeout")),
        },
        "recent_runs": [
            {
                "id": r.id,
                "task_id": r.task_id,
                "agent_type": r.agent_type,
                "run_type": r.run_type,
                "status": r.status,
                "input_tokens": r.input_tokens or 0,
                "output_tokens": r.output_tokens or 0,
                "error_message": r.error_message,
                "started_at": r.started_at.isoformat() if r.started_at else None,
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            }
            for r in sorted(runs, key=lambda x: x.id, reverse=True)[:30]
        ],
        "artifacts": [
            {
                "id": a.id,
                "document_type": a.document_type,
                "document_name": a.document_name,
                "file_path": a.file_path,
                "stage": a.stage,
                "version": a.version,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in artifacts
        ],
        "recent_events": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "severity": e.severity,
                "message": e.message,
                "task_id": e.task_id,
                "agent_run_id": e.agent_run_id,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ],
    }
