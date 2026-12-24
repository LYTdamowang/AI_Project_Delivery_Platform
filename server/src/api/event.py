"""
事件查询与记录 API（对应 FR-09 事件系统）
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from core.database import get_db
from models.database import Event
from schemas import EventResponse

router = APIRouter()


@router.get("", response_model=list[EventResponse])
def list_events(
    project_id: int | None = None,
    task_id: int | None = None,
    agent_run_id: int | None = None,
    event_type: str | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    """按项目/任务/执行实例/类型过滤事件，支持 AC-09-1 的回放查询"""
    query = db.query(Event)
    if project_id is not None:
        query = query.filter(Event.project_id == project_id)
    if task_id is not None:
        query = query.filter(Event.task_id == task_id)
    if agent_run_id is not None:
        query = query.filter(Event.agent_run_id == agent_run_id)
    if event_type is not None:
        query = query.filter(Event.event_type == event_type)
    return query.order_by(Event.id.desc()).limit(min(limit, 1000)).all()


@router.post("", response_model=EventResponse, status_code=201)
def create_event(
    project_id: int,
    event_type: str,
    message: str | None = None,
    task_id: int | None = None,
    agent_run_id: int | None = None,
    severity: str = "info",
    details: dict | None = None,
    context: dict | None = None,
    db: Session = Depends(get_db),
):
    """记录一条事件（V0.1 供调度器与测试写入；后续接入 EventBus）"""
    event = Event(
        project_id=project_id,
        task_id=task_id,
        agent_run_id=agent_run_id,
        event_type=event_type,
        severity=severity,
        message=message,
        details=details or {},
        context=context or {},
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event
