"""
任务管理 API
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.database import get_db
from models.database import Task
from schemas import TaskCreate, TaskResponse

router = APIRouter()


@router.get("", response_model=list[TaskResponse])
def list_tasks(project_id: int | None = None, db: Session = Depends(get_db)):
    """按项目过滤任务；不传 project_id 时返回全部"""
    query = db.query(Task)
    if project_id is not None:
        query = query.filter(Task.project_id == project_id)
    return query.order_by(Task.id).all()


@router.post("", response_model=TaskResponse, status_code=201)
def create_task(payload: TaskCreate, db: Session = Depends(get_db)):
    task = Task(
        project_id=payload.project_id,
        name=payload.name,
        description=payload.description,
        task_type=payload.task_type.value,
        priority=payload.priority,
        depends_on=list(payload.depends_on or []),
        config=dict(payload.config or {}),
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(task_id: int, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return task


@router.delete("/{task_id}")
def delete_task(task_id: int, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    db.delete(task)
    db.commit()
    return {"success": True, "message": "任务已删除"}
