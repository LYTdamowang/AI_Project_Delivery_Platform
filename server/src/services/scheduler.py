"""
Scheduler — 任务 DAG 调度器（V0.2，FR-02 / docs/02-architecture/workflow-design.md）

职责：
- 就绪判定：所有 depends_on 任务 completed 的 pending 任务进入就绪队列
- 并发控制：受 max_concurrent_tasks（单项目）与 codex_max_concurrency（全局 AgentRun）限制
- 执行：通过 AgentExecutor 执行，记录 AgentRun 与事件（task.started / agent.started /
  agent.completed / task.completed / agent.retrying / task.circuit_broken / quota.hit …）
- 重试与熔断：失败次数达到 max_retry_count 后任务置 failed 并发 task.circuit_broken
- QUOTA_HIT：任务回到 pending 等待下次调度，不计失败、不消耗重试次数（ADR-003）
"""

from __future__ import annotations

import asyncio
from datetime import datetime, UTC

from sqlalchemy.orm import Session

from core.config import settings
from core.interfaces import AgentExecutor, ExecutionContext, ExecutionResult, ExecutionStatus
from models.database import AgentRun, Event, Project, Task

# task_type → agent_type 映射
TASK_TYPE_AGENT_MAP: dict[str, str] = {
    "requirement_analysis": "requirement_agent",
    "design": "design_agent",
    "prototype": "design_agent",
    "development": "dev_agent",
    "testing": "test_agent",
    "documentation": "document_agent",
}


def ready_tasks(db: Session, project_id: int) -> list[Task]:
    """返回就绪的 pending 任务（所有依赖已完成），按优先级、ID 排序。"""
    tasks = db.query(Task).filter(Task.project_id == project_id).all()
    by_id = {t.id: t for t in tasks}
    ready: list[Task] = []
    for task in tasks:
        if task.status != "pending":
            continue
        deps = task.depends_on or []
        if all(dep in by_id and by_id[dep].status == "completed" for dep in deps):
            ready.append(task)
    ready.sort(key=lambda t: (-(t.priority or 0), t.id))
    return ready


def _select_parallel_batch(ready: list[Task], capacity: int) -> list[Task]:
    """从就绪任务中选出可并行执行的一批（V0.5 并行策略）。

    默认串行：只有两个任务都声明了非空 files_scope 且范围不相交，才允许同批并行；
    未声明 files_scope 的任务视为「可能冲突」——只能单独执行。
    """
    if not ready or capacity <= 0:
        return []

    batch: list[Task] = []
    for task in ready:
        if len(batch) >= capacity:
            break
        scope = set(task.files_scope or [])
        if not scope:
            # 未声明范围：只能单独执行
            if not batch:
                return [task]
            continue
        compatible = True
        for other in batch:
            other_scope = set(other.files_scope or [])
            if not other_scope or (scope & other_scope):
                compatible = False
                break
        if compatible:
            batch.append(task)
    return batch


class Scheduler:
    """单项目调度器：一次 tick 启动尽可能多的就绪任务。"""

    def __init__(self, db: Session, executor: AgentExecutor) -> None:
        self.db = db
        self.executor = executor

    def _emit(
        self,
        project_id: int,
        event_type: str,
        message: str,
        severity: str = "info",
        task_id: int | None = None,
        agent_run_id: int | None = None,
        details: dict | None = None,
    ) -> None:
        self.db.add(Event(
            project_id=project_id,
            task_id=task_id,
            agent_run_id=agent_run_id,
            event_type=event_type,
            severity=severity,
            message=message,
            details=details or {},
            context={},
        ))

    async def tick(self, project_id: int, max_concurrent: int | None = None) -> list[int]:
        """执行一轮调度，返回本轮启动的任务 ID 列表。"""
        project = self.db.get(Project, project_id)
        if project is None:
            raise LookupError(f"项目不存在: {project_id}")

        # 并发容量
        running_tasks = (
            self.db.query(Task)
            .filter(Task.project_id == project_id, Task.status == "running")
            .count()
        )
        running_runs = (
            self.db.query(AgentRun).filter(AgentRun.status == "running").count()
        )
        task_limit = (max_concurrent or settings.max_concurrent_tasks) - running_tasks
        run_limit = settings.codex_max_concurrency - running_runs
        capacity = max(0, min(task_limit, run_limit))
        if capacity == 0:
            return []

        ready = ready_tasks(self.db, project_id)
        batch = _select_parallel_batch(ready, capacity)
        if not batch:
            return []

        # 1) 顺序准备（共用 db session，不能并发写）：置 running、建 AgentRun、写事件
        prepared: list[tuple[Task, AgentRun, str]] = []
        for task in batch:
            run, agent_type = self._prepare_task(project, task)
            prepared.append((task, run, agent_type))
        self.db.commit()

        # 2) 真正并发执行：同批任务的 executor.execute 同时跑
        contexts = [
            ExecutionContext(
                run_id=run.id,
                project_id=project.id,
                task_id=task.id,
                workspace_path=project.project_path or "",
                prompt=task.description or task.name,
                agent_type=agent_type,
            )
            for task, run, agent_type in prepared
        ]
        raw_results = await asyncio.gather(
            *(self.executor.execute(ctx) for ctx in contexts),
            return_exceptions=True,
        )

        # 3) 顺序收尾：更新状态、写事件、commit
        for (task, run, agent_type), result in zip(prepared, raw_results):
            if isinstance(result, Exception):
                result = ExecutionResult(
                    status=ExecutionStatus.FAILED,
                    output="",
                    error_message=str(result),
                )
            self._finish_task(project, task, run, agent_type, result)

        return [task.id for task, _, _ in prepared]

    def _prepare_task(self, project: Project, task: Task) -> tuple[AgentRun, str]:
        """把任务置为 running、创建 AgentRun、写开始事件（不 commit，由调用方统一提交）"""
        now = datetime.now(UTC)
        task.status = "running"
        task.started_at = now

        prior_runs = self.db.query(AgentRun).filter(AgentRun.task_id == task.id).count()
        agent_type = TASK_TYPE_AGENT_MAP.get(task.task_type or "", "dev_agent")
        run = AgentRun(
            task_id=task.id,
            project_id=project.id,
            agent_type=agent_type,
            run_type="retry" if prior_runs > 0 else "initial",
            status="running",
            started_at=now,
            config={},
        )
        self.db.add(run)
        self.db.flush()  # 取得 run.id

        self._emit(
            project.id,
            "task.started",
            f"任务开始执行: {task.name}",
            task_id=task.id,
            agent_run_id=run.id,
        )
        self._emit(
            project.id,
            "agent.started",
            f"Agent 启动: {agent_type}",
            task_id=task.id,
            agent_run_id=run.id,
        )
        return run, agent_type

    def _finish_task(
        self,
        project: Project,
        task: Task,
        run: AgentRun,
        agent_type: str,
        result: ExecutionResult,
    ) -> None:
        """根据执行结果更新任务/AgentRun 状态并写事件（含重试/熔断/待验收）"""
        finished = datetime.now(UTC)

        if result.status == ExecutionStatus.COMPLETED:
            run.status = "completed"
            run.input_tokens = result.input_tokens
            run.output_tokens = result.output_tokens
            run.completed_at = finished
            self._emit(
                project.id,
                "agent.completed",
                f"Agent 完成: {agent_type}",
                task_id=task.id,
                agent_run_id=run.id,
            )
            if task.requires_review:
                # 任务级验收：需要人工确认，等待通过/打回
                task.status = "review"
                self._emit(
                    project.id,
                    "task.review_required",
                    f"任务待验收: {task.name}",
                    task_id=task.id,
                    agent_run_id=run.id,
                )
            else:
                task.status = "completed"
                task.completed_at = finished
                self._emit(
                    project.id,
                    "task.completed",
                    f"任务完成: {task.name}",
                    task_id=task.id,
                    agent_run_id=run.id,
                )

        elif result.status == ExecutionStatus.QUOTA_HIT:
            # Plus 额度触达：等待恢复，不计失败、不消耗重试次数
            run.status = "waiting"
            run.completed_at = finished
            task.status = "pending"
            task.started_at = None
            self._emit(
                project.id,
                "quota.hit",
                "Plus 用量额度触达上限，任务等待恢复",
                severity="warning",
                task_id=task.id,
                agent_run_id=run.id,
            )

        else:  # FAILED / TIMEOUT
            run.status = "failed" if result.status == ExecutionStatus.FAILED else "timeout"
            run.error_message = result.error_message
            run.completed_at = finished
            self._emit(
                project.id,
                "agent.failed",
                f"Agent 执行失败: {result.error_message or result.status.value}",
                severity="error",
                task_id=task.id,
                agent_run_id=run.id,
            )

            attempts = self.db.query(AgentRun).filter(AgentRun.task_id == task.id).count()
            if attempts < settings.max_retry_count:
                task.status = "pending"
                task.started_at = None
                self._emit(
                    project.id,
                    "agent.retrying",
                    f"任务将重试（第 {attempts + 1} 次，上限 {settings.max_retry_count}）",
                    severity="warning",
                    task_id=task.id,
                    agent_run_id=run.id,
                )
            else:
                task.status = "failed"
                self._emit(
                    project.id,
                    "task.circuit_broken",
                    f"任务连续失败 {attempts} 次，触发熔断，需人工介入",
                    severity="error",
                    task_id=task.id,
                    agent_run_id=run.id,
                )

        self.db.commit()
