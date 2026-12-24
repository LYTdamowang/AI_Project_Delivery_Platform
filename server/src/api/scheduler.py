"""
调度器 API（V0.2，FR-02）
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.config import settings
from core.database import get_db
from executors import get_executor
from services.scheduler import Scheduler

router = APIRouter()


@router.post("/{project_id}/tick")
async def scheduler_tick(project_id: int, db: Session = Depends(get_db)):
    """执行一轮任务调度：启动就绪任务（受并发上限约束），返回本轮启动的任务 ID"""
    try:
        executor = get_executor(settings.codex_executor)
    except NotImplementedError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    scheduler = Scheduler(db, executor)
    try:
        started = await scheduler.tick(project_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"project_id": project_id, "started_task_ids": started}
