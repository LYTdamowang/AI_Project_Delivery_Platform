"""
工作流驱动 / 任务计划导入 / 失败恢复 API（GAP-05 / FR-02 AC-02-1）
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.config import settings
from core.database import get_db
from executors import ArtifactProducingMockExecutor, get_executor
from models.database import Project
from schemas import TaskResponse
from services.recovery import recover_failed_tasks
from services.workflow_driver import (
    WorkflowDriver,
    import_tasks_from_plan,
    is_project_driving,
    start_background_drive,
    stop_background_drive,
)

router = APIRouter()


@router.post("/{project_id}/drive")
async def drive_project(
    project_id: int,
    use_mock: bool = False,
    db: Session = Depends(get_db),
):
    """驱动项目工作流执行一步（规划任务 → 调度执行 → 同步产物 → 门禁推进）。"""
    if use_mock:
        executor = ArtifactProducingMockExecutor()
    else:
        try:
            executor = get_executor(settings.codex_executor)
        except (NotImplementedError, ValueError) as exc:
            raise HTTPException(status_code=503, detail=str(exc))

    driver = WorkflowDriver(db, executor)
    try:
        return await driver.drive_step(project_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/{project_id}/drive/start")
async def start_drive_project(
    project_id: int,
    use_mock: bool = False,
    db: Session = Depends(get_db),
):
    """在后台非阻塞启动项目自动编排执行（每个小任务完成后强制暂停待评审）。"""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    if not use_mock:
        try:
            get_executor(settings.codex_executor)
        except (NotImplementedError, ValueError) as exc:
            raise HTTPException(status_code=503, detail=str(exc))

    started = start_background_drive(project_id, use_mock=use_mock)
    return {
        "project_id": project_id,
        "started": started,
        "running": is_project_driving(project_id),
    }


@router.post("/{project_id}/drive/stop")
async def stop_drive_project(project_id: int, db: Session = Depends(get_db)):
    """停止项目的后台自动编排执行并尝试中断当前运行中的任务。"""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    stopped = await stop_background_drive(project_id)
    return {"project_id": project_id, "stopped": stopped, "running": False}


@router.post("/{project_id}/tasks/from-plan", response_model=list[TaskResponse])
def create_tasks_from_plan(
    project_id: int,
    plan_path: str = "docs/plan/tasks.json",
    db: Session = Depends(get_db),
):
    """从工作区 docs/plan/tasks.json 校验并幂等导入任务 DAG。"""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    try:
        return import_tasks_from_plan(db, project, plan_rel_path=plan_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/{project_id}/recover")
def recover_project(project_id: int, db: Session = Depends(get_db)):
    """恢复项目下所有 failed 任务为 pending，从失败节点继续执行。"""
    try:
        recovered_ids = recover_failed_tasks(db, project_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"project_id": project_id, "recovered_task_ids": recovered_ids}
