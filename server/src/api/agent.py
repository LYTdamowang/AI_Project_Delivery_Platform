"""
Agent Run 记录 API（V0.1 只做记录与查询；调度执行在 V0.1-04 实现）
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.database import get_db
from models.database import AgentRun, Event, Task
from schemas import AgentRunResponse

router = APIRouter()


@router.get("", response_model=list[AgentRunResponse])
def list_runs(task_id: int | None = None, project_id: int | None = None, db: Session = Depends(get_db)):
    """按任务或项目过滤执行记录"""
    query = db.query(AgentRun)
    if task_id is not None:
        query = query.filter(AgentRun.task_id == task_id)
    if project_id is not None:
        query = query.filter(AgentRun.project_id == project_id)
    return query.order_by(AgentRun.id).all()


@router.post("", response_model=AgentRunResponse, status_code=201)
def create_run(
    task_id: int,
    agent_type: str,
    run_type: str = "initial",
    db: Session = Depends(get_db),
):
    """为任务创建一条 Agent Run 记录（手动/调度入口）"""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    run = AgentRun(
        task_id=task_id,
        project_id=task.project_id,
        agent_type=agent_type,
        run_type=run_type,
        status="pending",
        config={},
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


@router.get("/{run_id}", response_model=AgentRunResponse)
def get_run(run_id: int, db: Session = Depends(get_db)):
    run = db.get(AgentRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="执行记录不存在")
    return run


@router.post("/{run_id}/cancel", response_model=AgentRunResponse)
def cancel_run(run_id: int, db: Session = Depends(get_db)):
    """取消 AgentRun（V0.4-04，FR-09 控制能力）：pending/running/waiting → cancelled"""
    run = db.get(AgentRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="执行记录不存在")
    if run.status not in ("pending", "running", "waiting"):
        raise HTTPException(status_code=409, detail=f"执行状态 {run.status} 不能取消")
    run.status = "cancelled"
    db.add(Event(
        project_id=run.project_id,
        task_id=run.task_id,
        agent_run_id=run.id,
        event_type="agent.cancelled",
        severity="warning",
        message="Agent 执行已取消",
        details={},
        context={},
    ))
    db.commit()
    db.refresh(run)
    return run
