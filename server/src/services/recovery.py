"""
断点恢复服务（FR-02 AC-02-1 & FR-09 失败恢复）

- recover_interrupted_runs()：后端启动时扫描残留的 running AgentRun / Task，
  将中断的 AgentRun 标为 failed、任务重置为 pending 待重新调度，并写 recovery.resumed 事件。
- recover_failed_tasks()：人工/接口触发，将指定项目下所有 failed 任务重置为 pending 待重跑。
"""

from __future__ import annotations

from datetime import datetime, UTC

from sqlalchemy.orm import Session

from models.database import AgentRun, Event, Project, Task


def recover_interrupted_runs(db: Session) -> dict[str, list[int]]:
    """恢复因后端进程重启而中断的 running 任务与 AgentRun。"""
    now = datetime.now(UTC)
    running_runs = db.query(AgentRun).filter(AgentRun.status == "running").all()
    running_tasks = db.query(Task).filter(Task.status == "running").all()

    if not running_runs and not running_tasks:
        return {"recovered_tasks": [], "recovered_runs": []}

    by_project_runs: dict[int, list[int]] = {}
    by_project_tasks: dict[int, list[int]] = {}

    for run in running_runs:
        run.status = "failed"
        run.error_message = "后端进程重启中断，已自动恢复待重跑"
        run.completed_at = now
        by_project_runs.setdefault(run.project_id, []).append(run.id)

    for task in running_tasks:
        task.status = "pending"
        task.started_at = None
        by_project_tasks.setdefault(task.project_id, []).append(task.id)

    project_ids = set(by_project_runs.keys()) | set(by_project_tasks.keys())
    for pid in sorted(project_ids):
        r_tasks = by_project_tasks.get(pid, [])
        r_runs = by_project_runs.get(pid, [])
        db.add(Event(
            project_id=pid,
            event_type="recovery.resumed",
            severity="warning",
            message=f"进程重启后恢复 {len(r_tasks)} 个中断任务、{len(r_runs)} 条运行记录",
            details={
                "source": "startup",
                "recovered_task_ids": r_tasks,
                "recovered_run_ids": r_runs,
            },
            context={},
        ))

    db.commit()
    return {
        "recovered_tasks": [t.id for t in running_tasks],
        "recovered_runs": [r.id for r in running_runs],
    }


def recover_failed_tasks(db: Session, project_id: int) -> list[int]:
    """将指定项目下所有 failed 任务重置为 pending，便于从失败节点恢复继续执行。"""
    project = db.get(Project, project_id)
    if project is None:
        raise LookupError(f"项目不存在: {project_id}")

    failed_tasks = (
        db.query(Task)
        .filter(Task.project_id == project_id, Task.status == "failed")
        .order_by(Task.id)
        .all()
    )
    if not failed_tasks:
        return []

    recovered_ids: list[int] = []
    for task in failed_tasks:
        task.status = "pending"
        task.started_at = None
        task.completed_at = None
        recovered_ids.append(task.id)

    db.add(Event(
        project_id=project_id,
        event_type="recovery.resumed",
        severity="warning",
        message=f"人工恢复 {len(recovered_ids)} 个失败任务为待执行",
        details={
            "source": "manual",
            "recovered_task_ids": recovered_ids,
        },
        context={},
    ))
    db.commit()
    return recovered_ids
