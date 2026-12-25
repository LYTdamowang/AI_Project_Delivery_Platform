"""
任务管理 API
"""

from datetime import datetime, UTC
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.database import get_db
from models.database import AgentRun, Event, Project, Task
from schemas import TaskCreate, TaskResponse
from services.run_logger import read_run_logs
from services.scheduler import (
    _cleanup_task_worktree,
    _git_changed_files,
    cancel_task_active_runs,
    finalize_task_worktree,
)
from services.workflow_driver import start_background_drive
from services.workflow_engine import GateCheckFailed, InvalidTransitionError, WorkflowEngine
from services.workspace_sync import sync_artifacts
from services.worktree import WorktreeManager
from workflow.state_machine import REVIEW_STATES, forward_states

router = APIRouter()


def _has_cycle(new_task_id: int, depends_on: list[int], db: Session) -> bool:
    """DFS 环检测：判断将 depends_on 加入 new_task_id 后是否形成环。

    思路：从每个直接依赖出发，沿 depends_on 链向上搜索；
    若能从某个依赖抵达 new_task_id，说明存在环。
    new_task_id 此时尚未落库，直接用 ID 作为目标节点。
    """
    target = new_task_id
    visited: set[int] = set()

    def dfs(node_id: int) -> bool:
        if node_id == target:
            return True
        if node_id in visited:
            return False
        visited.add(node_id)
        task = db.get(Task, node_id)
        if task is None or not task.depends_on:
            return False
        return any(dfs(dep) for dep in task.depends_on)

    return any(dfs(dep) for dep in depends_on)



@router.get("", response_model=list[TaskResponse])
def list_tasks(project_id: int | None = None, db: Session = Depends(get_db)):
    """按项目过滤任务；不传 project_id 时返回全部"""
    query = db.query(Task)
    if project_id is not None:
        query = query.filter(Task.project_id == project_id)
    return query.order_by(Task.id).all()


@router.post("", response_model=TaskResponse, status_code=201)
def create_task(payload: TaskCreate, db: Session = Depends(get_db)):
    deps = list(payload.depends_on or [])

    # GAP-03：依赖 ID 存在性 + 同项目归属校验 + DAG 环检测
    for dep_id in deps:
        dep_task = db.get(Task, dep_id)
        if dep_task is None:
            raise HTTPException(status_code=422, detail=f"依赖任务 {dep_id} 不存在")
        if dep_task.project_id != payload.project_id:
            raise HTTPException(status_code=422, detail=f"依赖任务 {dep_id} 不属于当前项目")

    # 新任务尚未落库，用一个临时占位 ID（取当前最大 ID + 1）做环检测
    max_id_row = db.query(Task.id).order_by(Task.id.desc()).first()
    tentative_id = (max_id_row[0] + 1) if max_id_row else 1
    if deps and _has_cycle(tentative_id, deps, db):
        raise HTTPException(status_code=422, detail="DAG_CYCLE_DETECTED：depends_on 形成环")

    task = Task(
        project_id=payload.project_id,
        name=payload.name,
        description=payload.description,
        task_type=payload.task_type.value,
        priority=payload.priority,
        depends_on=deps,
        config=dict(payload.config or {}),
        stage=payload.stage,
        requires_review=payload.requires_review,
        files_scope=list(payload.files_scope) if payload.files_scope else None,
        acceptance=list(payload.acceptance) if payload.acceptance else None,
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


# ─── 暂停 / 恢复 / 取消（V0.4-04，FR-09 控制能力）────────────────────────────

def _task_event(db: Session, task: Task, event_type: str, message: str) -> None:
    db.add(Event(
        project_id=task.project_id,
        task_id=task.id,
        event_type=event_type,
        severity="info",
        message=message,
        details={},
        context={},
    ))


@router.post("/{task_id}/pause", response_model=TaskResponse)
async def pause_task(task_id: int, db: Session = Depends(get_db)):
    """暂停任务（pending/running → paused）；同时尝试中断运行中的执行器"""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    if task.status not in ("pending", "running"):
        raise HTTPException(status_code=409, detail=f"任务状态 {task.status} 不能暂停")
    task.status = "paused"
    _task_event(db, task, "task.paused", f"任务已暂停: {task.name}")
    db.commit()
    await cancel_task_active_runs(db, task.id)
    db.refresh(task)
    return task


@router.post("/{task_id}/resume", response_model=TaskResponse)
def resume_task(task_id: int, db: Session = Depends(get_db)):
    """恢复暂停的任务（paused → pending），等待调度器重新领取"""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    if task.status != "paused":
        raise HTTPException(status_code=409, detail=f"任务状态 {task.status} 不能恢复")
    task.status = "pending"
    task.started_at = None
    _task_event(db, task, "task.resumed", f"任务已恢复: {task.name}")
    db.commit()
    db.refresh(task)
    return task


@router.post("/{task_id}/cancel", response_model=TaskResponse)
async def cancel_task(task_id: int, db: Session = Depends(get_db)):
    """取消任务（终态 completed/cancelled 不能取消）；同时尝试中断运行中的执行器"""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    if task.status in ("completed", "cancelled"):
        raise HTTPException(status_code=409, detail=f"任务已处于终态 {task.status}，不能取消")
    task.status = "cancelled"
    _task_event(db, task, "task.cancelled", f"任务已取消: {task.name}")
    db.commit()
    await cancel_task_active_runs(db, task.id)
    db.refresh(task)
    return task


# ─── 任务级验收：通过 / 打回（V0.5 修正设计）──────────────────────────────────

class RejectPayload(BaseModel):
    reason: str = ""


_PREVIEW_MAX_FILES = 20
_PREVIEW_MAX_CHARS = 15000


def _read_text_preview(path: Path) -> tuple[bool, str | None, bool]:
    """读取文本文件预览，返回 (is_binary, content, truncated)。"""
    try:
        raw = path.read_bytes()
    except OSError:
        return False, None, False
    if b"\x00" in raw[:4096]:
        return True, None, False
    text = raw.decode("utf-8", errors="replace")
    truncated = len(text) > _PREVIEW_MAX_CHARS
    return False, text[:_PREVIEW_MAX_CHARS], truncated


@router.get("/{task_id}/review-preview")
def get_task_review_preview(task_id: int, db: Session = Depends(get_db)):
    """获取待评审小任务的变更文件预览与最新执行汇报（步步评审面板用）。"""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    project = db.get(Project, task.project_id)

    changed_files: list[dict] = []
    if project and project.project_path:
        wt = WorktreeManager(project.project_path).worktree_path(task.id)
        if wt.is_dir() and (wt / ".git").exists():
            for rel in _git_changed_files(wt)[:_PREVIEW_MAX_FILES]:
                full = (wt / rel).resolve()
                if not full.is_relative_to(wt.resolve()):
                    continue
                if not full.is_file():
                    changed_files.append({
                        "path": rel,
                        "exists": False,
                        "is_binary": False,
                        "truncated": False,
                        "content": None,
                    })
                    continue
                is_bin, content, truncated = _read_text_preview(full)
                changed_files.append({
                    "path": rel,
                    "exists": True,
                    "is_binary": is_bin,
                    "truncated": truncated,
                    "content": content,
                })

    latest_run_row = (
        db.query(AgentRun)
        .filter(AgentRun.task_id == task.id)
        .order_by(AgentRun.id.desc())
        .first()
    )
    latest_run = None
    if latest_run_row is not None:
        output_summary = ""
        if project and project.project_path:
            _, entries = read_run_logs(project.project_path, latest_run_row.id, offset=0, limit=500)
            for entry in reversed(entries):
                if entry.get("kind") == "agent.output" and entry.get("message"):
                    output_summary = str(entry["message"])
                    break
        latest_run = {
            "id": latest_run_row.id,
            "agent_type": latest_run_row.agent_type,
            "status": latest_run_row.status,
            "input_tokens": latest_run_row.input_tokens or 0,
            "output_tokens": latest_run_row.output_tokens or 0,
            "output_summary": output_summary,
        }

    return {
        "task_id": task.id,
        "task_name": task.name,
        "status": task.status,
        "stage": task.stage,
        "files_scope": list(task.files_scope or []),
        "acceptance": list(task.acceptance or []),
        "changed_files": changed_files,
        "latest_run": latest_run,
    }


@router.post("/{task_id}/accept", response_model=TaskResponse)
async def accept_task(
    task_id: int,
    auto_continue: bool = False,
    db: Session = Depends(get_db),
):
    """任务级验收通过：合并 worktree → 同步产物 → review → completed；可选自动继续下一步。"""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    if task.status != "review":
        raise HTTPException(status_code=409, detail=f"任务状态 {task.status} 不在待验收状态")
    project = db.get(Project, task.project_id)
    if project is not None and not finalize_task_worktree(db, project, task, async_cleanup=True):
        raise HTTPException(
            status_code=409,
            detail="任务改动合并存在冲突（已自动回滚），请解决冲突后重试验收",
        )
    task.status = "completed"
    task.completed_at = datetime.now(UTC)
    _task_event(db, task, "task.accepted", f"任务验收通过: {task.name}")
    db.flush()

    if project is not None and project.project_path and Path(project.project_path).is_dir():
        sync_artifacts(db, project)
    db.commit()

    if auto_continue and project is not None and project.status not in ("completed", "cancelled"):
        engine = WorkflowEngine(db)
        stage_tasks = (
            db.query(Task)
            .filter(
                Task.project_id == project.id,
                Task.stage == project.status,
                Task.status != "cancelled",
            )
            .all()
        )
        all_done = bool(stage_tasks) and all(t.status == "completed" for t in stage_tasks)
        if all_done:
            candidates = forward_states(project.status)
            target: str | None = None
            if project.status == "testing":
                has_failed = (
                    db.query(Task)
                    .filter(Task.project_id == project.id, Task.status == "failed")
                    .count()
                    > 0
                )
                target = "fixing" if has_failed else "delivering"
            elif len(candidates) == 1:
                target = next(iter(candidates))
            if target:
                try:
                    project = engine.advance(project.id, target)
                    # 用户刚刚已亲自评审通过本阶段最后一个小任务，若刚好进入阶段评审态则自动通过避免二次确认
                    if project.status in REVIEW_STATES:
                        project = engine.review(project.id, approved=True)
                except (GateCheckFailed, InvalidTransitionError):
                    pass
        if project.status not in ("completed", "cancelled"):
            start_background_drive(project.id)

    db.refresh(task)
    return task


@router.post("/{task_id}/reject", response_model=TaskResponse)
async def reject_task(
    task_id: int,
    payload: RejectPayload,
    auto_continue: bool = False,
    db: Session = Depends(get_db),
):
    """任务级打回重做：review/completed/failed → pending（带原因并清理旧脏 worktree）；可选自动重做。"""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    if task.status not in ("review", "completed", "failed"):
        raise HTTPException(status_code=409, detail=f"任务状态 {task.status} 不能打回")
    prev_status = task.status
    task.status = "pending"
    task.reject_reason = payload.reason or ""
    task.started_at = None
    task.completed_at = None
    project = db.get(Project, task.project_id)
    # 仅在 failed/completed 等非待评审状态打回时清理脏 Worktree；
    # review 状态打回保留原 Worktree，让 Codex 基于现有代码原地修改（更快且保留已有实现）
    if prev_status != "review":
        _cleanup_task_worktree(project, task.id)
    db.add(Event(
        project_id=task.project_id,
        task_id=task.id,
        event_type="task.rejected",
        severity="warning",
        message=f"任务被打回重做: {task.name}",
        details={"reason": task.reject_reason},
        context={},
    ))
    db.commit()

    if auto_continue and project is not None and project.status not in ("completed", "cancelled"):
        start_background_drive(project.id)

    db.refresh(task)
    return task
