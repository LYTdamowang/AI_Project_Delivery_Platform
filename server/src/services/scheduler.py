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
import os
import subprocess
import threading
from datetime import datetime, UTC
from pathlib import Path

from sqlalchemy.orm import Session

from core.config import settings
from core.database import SessionLocal
from core.interfaces import AgentExecutor, ExecutionContext, ExecutionResult, ExecutionStatus
from models.database import AgentRun, Event, Project, Task
from services.pr_flow import PRFlowError, commit_all
from services.prompt_builder import build_task_prompt
from services.requirement_input import commit_requirement_paths
from services.run_logger import append_run_log
from services.worktree import WorktreeError, WorktreeManager
from utils.redact import redact_data, redact_text


def _is_codex_executor(executor: AgentExecutor) -> bool:
    """判断是否为真实 Codex 执行器（硬性执行小任务步步评审规则）。"""
    from executors.codex_app_server import CodexAppServerExecutor
    return isinstance(executor, CodexAppServerExecutor)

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


_IGNORABLE_CACHE_PARTS = {
    "__pycache__",
    ".pytest_cache",
    ".pytest-tmp",
    ".mypy_cache",
    ".ruff_cache",
    "htmlcov",
    "node_modules",
    ".venv",
    "runs",
}
_IGNORABLE_CACHE_SUFFIXES = (".pyc", ".pyo", ".pyd", ".tmp")
_IGNORABLE_CACHE_FILENAMES = {".coverage", ".ds_store", "thumbs.db"}


def is_ignorable_cache_path(rel_path: str) -> bool:
    """判断路径是否为运行时生成的缓存/临时文件（不应触发范围越界或提交入库）。"""
    norm = _normalize_scope_path(rel_path)
    if not norm:
        return False
    parts = [p.lower() for p in norm.split("/") if p]
    for p in parts:
        if p in _IGNORABLE_CACHE_PARTS or p.endswith(".egg-info"):
            return True
    name = parts[-1] if parts else ""
    if name in _IGNORABLE_CACHE_FILENAMES:
        return True
    return name.endswith(_IGNORABLE_CACHE_SUFFIXES)


def _purge_untracked_cache_files(wt: Path) -> None:
    """清理 Worktree 中的未跟踪缓存文件，并对已跟踪被改写的缓存文件尝试还原。"""
    if not wt.is_dir() or not (wt / ".git").exists():
        return
    env = os.environ.copy()
    env["GIT_CEILING_DIRECTORIES"] = str(wt.resolve().parent)
    try:
        cp = subprocess.run(
            ["git", "-C", str(wt), "status", "--porcelain", "--untracked-files=all"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, env=env,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return
    if cp.returncode != 0:
        return
    tracked_to_restore: list[str] = []
    for line in cp.stdout.splitlines():
        if len(line) < 4:
            continue
        code = line[:2]
        name = line[3:].strip()
        if " -> " in name:
            name = name.split(" -> ")[-1].strip()
        if name.startswith('"') and name.endswith('"'):
            name = name[1:-1]
        if not is_ignorable_cache_path(name):
            continue
        if code == "??":
            target = (wt / name).resolve()
            if target.is_relative_to(wt.resolve()) and target.is_file():
                try:
                    target.unlink()
                except OSError:
                    pass
        else:
            tracked_to_restore.append(name)
    if tracked_to_restore:
        try:
            subprocess.run(
                ["git", "-C", str(wt), "checkout", "--", *tracked_to_restore],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, env=env,
            )
        except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
            pass


def _git_changed_files(path: Path, *, include_ignored_cache: bool = False) -> list[str]:
    """列出 worktree 中已改动（含未跟踪）的文件（相对路径）。

    严格校验 `.git` 存在并设置 `GIT_CEILING_DIRECTORIES`，防止空僵尸目录时
    git 向上穿透到平台主仓库，把平台代码误报为任务范围越界。
    默认过滤 `__pycache__`、`.pyc`、`.pytest-tmp` 等运行时缓存文件。
    """
    if not path.is_dir() or not (path / ".git").exists():
        return []
    env = os.environ.copy()
    env["GIT_CEILING_DIRECTORIES"] = str(path.resolve().parent)
    try:
        cp = subprocess.run(
            ["git", "-C", str(path), "status", "--porcelain", "--untracked-files=all"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, env=env,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []
    if cp.returncode != 0:
        return []
    files: list[str] = []
    for line in cp.stdout.splitlines():
        if len(line) < 4:
            continue
        name = line[3:].strip()
        if " -> " in name:
            name = name.split(" -> ")[-1].strip()
        if name.startswith('"') and name.endswith('"'):
            name = name[1:-1]
        if not include_ignored_cache and is_ignorable_cache_path(name):
            continue
        files.append(name)
    return files


# 活跃运行中的 AgentRun 注册表：run_id -> AgentExecutor（用于取消正在执行的任务）
_ACTIVE_RUNS: dict[int, AgentExecutor] = {}


async def cancel_active_run(run_id: int) -> bool:
    """若指定 AgentRun 正在运行，通知其执行器中断。"""
    executor = _ACTIVE_RUNS.get(run_id)
    if executor is None:
        return False
    try:
        return bool(await executor.cancel(run_id))
    except Exception:  # noqa: BLE001 — 取消异常不阻断状态更新
        return False


async def cancel_task_active_runs(db: Session, task_id: int) -> int:
    """中断指定任务关联的所有正在运行的 AgentRun，返回中断数量。"""
    runs = (
        db.query(AgentRun)
        .filter(AgentRun.task_id == task_id, AgentRun.status == "running")
        .all()
    )
    cancelled = 0
    for r in runs:
        if await cancel_active_run(r.id):
            cancelled += 1
    return cancelled


def _normalize_scope_path(path: str) -> str:
    """归一化 files_scope 路径：统一斜杠、去首部 ./ 与尾 /。"""
    p = path.strip().replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p.strip("/")


def _scopes_overlap(scope_a: list[str], scope_b: list[str]) -> bool:
    """判断两组 files_scope 是否存在重叠或父子目录包含关系（任一为空视为冲突）。"""
    norm_a = [_normalize_scope_path(s) for s in scope_a if s and s.strip()]
    norm_b = [_normalize_scope_path(s) for s in scope_b if s and s.strip()]
    if not norm_a or not norm_b:
        return True
    for a in norm_a:
        for b in norm_b:
            if not a or not b:
                return True
            if a == b or a.startswith(b + "/") or b.startswith(a + "/"):
                return True
    return False


def _out_of_scope(changed: list[str], files_scope: list[str]) -> list[str]:
    """返回超出 files_scope 声明范围的改动文件列表（files_scope 为空表示不限制，忽略缓存文件）"""
    scopes = [_normalize_scope_path(s) for s in files_scope if s and s.strip()]
    if not scopes:
        return []
    out: list[str] = []
    for raw in changed:
        if is_ignorable_cache_path(raw):
            continue
        f = _normalize_scope_path(raw)
        if not any(f == s or f.startswith(s + "/") for s in scopes):
            out.append(raw)
    return out


def _cleanup_task_worktree(project: Project | None, task_id: int) -> None:
    """尽力清理任务的旧 Worktree 与分支（打回重做 / 越界失败 / 取消时使用）。"""
    if project is None or not project.project_path:
        return
    try:
        WorktreeManager(project.project_path).remove(task_id, delete_branch=True)
    except WorktreeError:
        pass


def _cleanup_worktree_with_retry(repo_path: str, task_id: int, project_id: int, wt: Path) -> None:
    """独立清理已合并完成的 Worktree；失败时回收空闲共享进程重试，仍失败仅记录警告。"""
    manager = WorktreeManager(repo_path)
    try:
        manager.remove(task_id, delete_branch=True)
    except WorktreeError as first_exc:
        from executors.codex_app_server import recycle_shared_app_server_if_idle_sync
        recycled = recycle_shared_app_server_if_idle_sync()
        try:
            if recycled:
                manager.remove(task_id, delete_branch=True)
                return
            raise first_exc
        except WorktreeError as exc:
            try:
                manager._git("worktree", "prune")
            except Exception:  # noqa: BLE001
                pass
            try:
                with SessionLocal() as evt_db:
                    evt_db.add(Event(
                        project_id=project_id,
                        task_id=task_id,
                        event_type="worktree.cleanup_deferred",
                        severity="warning",
                        message=redact_text(f"任务改动已合并，但 worktree 暂未移除（已延后清理）: {exc}"),
                        details=redact_data({"worktree_path": str(wt), "error": str(exc)}),
                        context={},
                    ))
                    evt_db.commit()
            except Exception:  # noqa: BLE001
                pass


def finalize_task_worktree(
    db: Session,
    project: Project,
    task: Task,
    *,
    async_cleanup: bool = False,
) -> bool:
    """提交 worktree 改动并合并回主工作区；合并成功后独立清理目录。

    阶段 A（清理缓存 + 提交 + 合并）：失败才视为合并冲突（发射 task.merge_conflict 并返回 False）。
    阶段 B（清理 Worktree）：合并已成功后，若 async_cleanup=True 则后台 daemon 线程异步清理，
    避免 HTTP 验收接口被 Windows 目录句柄重试阻塞。
    """
    if not project.project_path:
        return True
    manager = WorktreeManager(project.project_path)
    wt = manager.worktree_path(task.id)
    if not (wt / ".git").exists():
        return True

    # 提交前清理/还原运行时缓存文件，杜绝把 .pyc / .pytest-tmp 误提交入库
    _purge_untracked_cache_files(wt)

    # 阶段 A：提交并合并
    try:
        commit_all(wt, f"task-{task.id}: {task.name}")
        manager.merge(task.id)
    except (PRFlowError, WorktreeError) as exc:
        db.add(Event(
            project_id=project.id,
            task_id=task.id,
            event_type="task.merge_conflict",
            severity="error",
            message=redact_text(f"任务改动合并失败: {exc}"),
            details=redact_data({"error": str(exc)}),
            context={},
        ))
        db.commit()
        return False

    # 阶段 B：清理 worktree（与合并结果解耦）
    if async_cleanup:
        t = threading.Thread(
            target=_cleanup_worktree_with_retry,
            args=(project.project_path, task.id, project.id, wt),
            name=f"wt-cleanup-{task.id}",
            daemon=True,
        )
        t.start()
        return True

    try:
        manager.remove(task.id, delete_branch=True)
    except WorktreeError as first_exc:
        from executors.codex_app_server import recycle_shared_app_server_if_idle_sync
        recycled = recycle_shared_app_server_if_idle_sync()
        try:
            if recycled:
                manager.remove(task.id, delete_branch=True)
                return True
            raise first_exc
        except WorktreeError as exc:
            try:
                manager._git("worktree", "prune")
            except Exception:  # noqa: BLE001
                pass
            db.add(Event(
                project_id=project.id,
                task_id=task.id,
                event_type="worktree.cleanup_deferred",
                severity="warning",
                message=redact_text(f"任务改动已合并，但 worktree 暂未移除（已延后清理）: {exc}"),
                details=redact_data({"worktree_path": str(wt), "error": str(exc)}),
                context={},
            ))
            db.commit()
    return True


def _select_parallel_batch(ready: list[Task], capacity: int) -> list[Task]:
    """从就绪任务中选出可并行执行的一批（V0.5 并行策略）。

    默认串行：只有两个任务都声明了非空 files_scope 且无重叠/父子目录包含关系，
    才允许同批并行；未声明 files_scope 的任务视为「可能冲突」——只能单独执行。
    """
    if not ready or capacity <= 0:
        return []

    batch: list[Task] = []
    for task in ready:
        if len(batch) >= capacity:
            break
        scope = list(task.files_scope or [])
        if not scope:
            if not batch:
                return [task]
            continue
        if all(not _scopes_overlap(scope, list(other.files_scope or [])) for other in batch):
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
            message=redact_text(message),
            details=redact_data(details or {}),
            context={},
        ))

    async def tick(self, project_id: int, max_concurrent: int | None = None) -> list[int]:
        """执行一轮调度，返回本轮启动的任务 ID 列表。"""
        project = self.db.get(Project, project_id)
        if project is None:
            raise LookupError(f"项目不存在: {project_id}")

        is_codex = _is_codex_executor(self.executor)
        if is_codex:
            # 硬性步步评审闸门：存在待评审小任务时绝不派发下一个小任务
            awaiting_review = (
                self.db.query(Task)
                .filter(Task.project_id == project_id, Task.status == "review")
                .count()
            )
            if awaiting_review > 0:
                return []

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
        if is_codex:
            capacity = min(capacity, 1)
        if capacity == 0:
            return []

        ready = ready_tasks(self.db, project_id)
        batch = _select_parallel_batch(ready, capacity)
        if not batch:
            return []

        # 1) 顺序准备（共用 db session，不能并发写）：置 running、建 AgentRun、写事件
        is_parallel = len(batch) > 1
        prepared: list[tuple[Task, AgentRun, str, str]] = []
        for task in batch:
            try:
                run, agent_type, workspace_path = self._prepare_task(project, task, is_parallel=is_parallel)
                prepared.append((task, run, agent_type, workspace_path))
            except WorktreeError:
                continue
        if not prepared:
            self.db.commit()
            return []
        self.db.commit()

        # 2) 真正并发执行：登记活跃执行器支持实时取消 + 注入实时事件回调
        _LIVE_PROGRESS_EVENTS = {
            "approval.required": "warning",
            "agent.message": "info",
            "agent.thinking": "info",
            "command.started": "info",
            "command.executed": "info",
            "file.changing": "info",
            "file.changed": "info",
        }

        def _make_on_event(pid: int, tid: int, rid: int, ws_path: str | None):
            def _cb(kind: str, message: str, details: dict) -> None:
                append_run_log(ws_path, rid, "info", kind, message, details)
                severity = _LIVE_PROGRESS_EVENTS.get(kind)
                if severity is not None:
                    with SessionLocal() as evt_db:
                        evt_db.add(Event(
                            project_id=pid,
                            task_id=tid,
                            agent_run_id=rid,
                            event_type=kind,
                            severity=severity,
                            message=redact_text(message),
                            details=redact_data(details),
                            context={},
                        ))
                        evt_db.commit()
            return _cb

        contexts = [
            ExecutionContext(
                run_id=run.id,
                project_id=project.id,
                task_id=task.id,
                workspace_path=workspace_path,
                prompt=build_task_prompt(self.db, project, task) or task.description or task.name,
                agent_type=agent_type,
                extra={
                    "stage": task.stage,
                    "files_scope": list(task.files_scope or []),
                    "on_event": _make_on_event(project.id, task.id, run.id, project.project_path),
                },
            )
            for task, run, agent_type, workspace_path in prepared
        ]
        for _, run, _, _ in prepared:
            _ACTIVE_RUNS[run.id] = self.executor
        try:
            raw_results = await asyncio.gather(
                *(self.executor.execute(ctx) for ctx in contexts),
                return_exceptions=True,
            )
        finally:
            for _, run, _, _ in prepared:
                _ACTIVE_RUNS.pop(run.id, None)

        # 3) 顺序收尾：更新状态、写事件、commit
        for (task, run, agent_type, _), result in zip(prepared, raw_results):
            if isinstance(result, Exception):
                result = ExecutionResult(
                    status=ExecutionStatus.FAILED,
                    output="",
                    error_message=str(result),
                )
            self._finish_task(project, task, run, agent_type, result)

        return [task.id for task, _, _, _ in prepared]

    def _prepare_task(
        self,
        project: Project,
        task: Task,
        is_parallel: bool = False,
    ) -> tuple[AgentRun, str, str]:
        """把任务置为 running、创建 AgentRun、写开始事件；返回 (run, agent_type, workspace_path)

        workspace_path：项目工作区是 git 仓库时为该任务创建独立 Git Worktree（隔离写入）。
        并行批次下若 Worktree 创建失败，拒绝静默退回主工作区并抛 WorktreeError。
        """
        now = datetime.now(UTC)
        workspace_path = project.project_path or ""
        if workspace_path and (Path(workspace_path) / ".git").exists():
            # 兜底确保 docs/requirements/raw/ 下的原始需求材料已提交到 HEAD，
            # 避免新建 Worktree 时缺少未提交的需求文件。
            commit_requirement_paths(Path(workspace_path))
            try:
                wt = WorktreeManager(workspace_path).create(task.id, branch=f"task-{task.id}")
                workspace_path = str(wt)
            except WorktreeError as exc:
                if is_parallel:
                    task.status = "failed"
                    task.reject_reason = f"并行任务创建 Worktree 失败: {exc}"
                    self._emit(
                        project.id,
                        "task.worktree_failed",
                        task.reject_reason,
                        severity="error",
                        task_id=task.id,
                    )
                    raise
                # 串行单任务允许退回项目工作区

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
        append_run_log(
            project.project_path,
            run.id,
            "info",
            "agent.started",
            f"Agent 启动: {agent_type}",
            {"task_id": task.id, "workspace_path": workspace_path},
        )
        return run, agent_type, workspace_path

    def _finish_task(
        self,
        project: Project,
        task: Task,
        run: AgentRun,
        agent_type: str,
        result: ExecutionResult,
    ) -> None:
        """根据执行结果更新任务/AgentRun 状态并写事件（含防覆盖检查/重试/熔断/待验收）"""
        finished = datetime.now(UTC)

        # 刷新 DB 最新状态：防止用户在执行期间暂停/取消被覆盖回 completed
        self.db.refresh(task)
        self.db.refresh(run)
        if task.status in ("paused", "cancelled") or run.status == "cancelled":
            if run.status == "running":
                run.status = "cancelled"
                run.completed_at = finished
            if task.status == "cancelled":
                _cleanup_task_worktree(project, task.id)
            append_run_log(
                project.project_path,
                run.id,
                "warning",
                "agent.cancelled",
                f"任务已被外部{task.status}，跳过状态覆盖",
                {"task_status": task.status, "run_status": run.status},
            )
            self.db.commit()
            return

        # 双层日志通道：原始事件与输出落盘到 runs/<run_id>.jsonl（统一脱敏）
        for raw in result.raw_events or []:
            if isinstance(raw, dict):
                if raw.get("type") == "thread.started" and raw.get("thread_id"):
                    run.codex_session_id = str(raw["thread_id"])
                append_run_log(
                    project.project_path,
                    run.id,
                    str(raw.get("level", "debug")),
                    str(raw.get("kind", raw.get("method", raw.get("type", "agent.event")))),
                    str(raw.get("message", "")),
                    raw.get("details") if isinstance(raw.get("details"), dict) else raw,
                )
        if result.output:
            append_run_log(
                project.project_path,
                run.id,
                "info",
                "agent.output",
                result.output,
                {"files_changed": list(result.files_changed or [])},
            )
        if result.error_message:
            append_run_log(
                project.project_path,
                run.id,
                "error",
                "agent.error",
                result.error_message,
                {"status": result.status.value},
            )

        if result.status == ExecutionStatus.COMPLETED:
            # files_scope 硬校验：先清理/还原运行时缓存文件，再校验是否超出声明范围
            if task.files_scope and project.project_path:
                wt = WorktreeManager(project.project_path).worktree_path(task.id)
                if wt.exists():
                    _purge_untracked_cache_files(wt)
                    out = _out_of_scope(_git_changed_files(wt), list(task.files_scope))
                    if out:
                        run.status = "failed"
                        run.error_message = f"改动超出 files_scope: {', '.join(out)}"
                        run.completed_at = finished
                        task.status = "failed"
                        task.reject_reason = run.error_message
                        self._emit(
                            project.id,
                            "task.scope_violation",
                            f"任务改动超出声明范围: {', '.join(out)}",
                            severity="error",
                            task_id=task.id,
                            agent_run_id=run.id,
                            details={"out_of_scope": out},
                        )
                        # 清理越界脏 worktree，防止下次重跑复用脏环境
                        _cleanup_task_worktree(project, task.id)
                        self.db.commit()
                        return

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
            must_review = bool(task.requires_review) or _is_codex_executor(self.executor)
            if must_review:
                # 任务级验收（对 Codex 执行器为硬性规则）：等待人工评审确认
                task.status = "review"
                self._emit(
                    project.id,
                    "task.review_required",
                    f"任务待评审: {task.name}",
                    task_id=task.id,
                    agent_run_id=run.id,
                )
            else:
                merged_ok = finalize_task_worktree(self.db, project, task)
                if merged_ok:
                    task.status = "completed"
                    task.completed_at = finished
                    self._emit(
                        project.id,
                        "task.completed",
                        f"任务完成: {task.name}",
                        task_id=task.id,
                        agent_run_id=run.id,
                    )
                else:
                    task.status = "failed"
                    task.completed_at = None
                    task.reject_reason = "任务改动合并存在冲突，已自动回滚"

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

            # 先 flush 当前 run 的 failed/timeout 状态，确保统计包含本次失败
            self.db.flush()
            # 仅统计真实失败与超时次数：QUOTA_HIT(waiting) 与历史完成记录不消耗重试额度
            attempts = (
                self.db.query(AgentRun)
                .filter(AgentRun.task_id == task.id, AgentRun.status.in_(("failed", "timeout")))
                .count()
            )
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
