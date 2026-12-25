"""
WorkflowDriver — 工作流自动驱动与 tasks.json 计划导入（GAP-05 核心）

职责：
1. parse_tasks_plan()：校验 docs/plan/tasks.json 的 schema、依赖引用与 DAG 无环性。
2. import_tasks_from_plan()：按拓扑序将 tasks.json 幂等导入为项目 Task（记录 config.plan_key）。
3. WorkflowDriver.drive_step()：
   - 若项目处于 initializing，先推进到 requirement_analysis；
   - 若处于评审态（requirement_review / design_review），停下等待人工确认；
   - 按当前阶段幂等准备任务（developing 阶段优先从 docs/plan/tasks.json 导入）；
   - 调用 Scheduler.tick() 执行一轮就绪任务；
   - 调用 sync_artifacts() 自动登记工作区内新产出的文档；
   - 若本阶段非取消任务全部完成且门禁检查通过，自动推进到下一阶段。
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from core.config import settings
from core.database import SessionLocal
from core.interfaces import AgentExecutor
from executors import ArtifactProducingMockExecutor, get_executor
from models.database import Event, Project, Task
from services.scheduler import Scheduler, cancel_task_active_runs
from services.workflow_engine import GateCheckFailed, InvalidTransitionError, WorkflowEngine
from services.workspace_sync import sync_artifacts
from utils.redact import redact_data, redact_text
from workflow.state_machine import REVIEW_STATES, forward_states


def parse_tasks_plan(plan_path: Path) -> list[dict[str, Any]]:
    """解析并校验 tasks.json，返回按拓扑序排列的任务定义列表。"""
    if not plan_path.is_file():
        raise FileNotFoundError(f"任务计划文件不存在: {plan_path}")
    try:
        data = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"任务计划 JSON 解析失败: {exc}") from exc

    raw_tasks = data.get("tasks") if isinstance(data, dict) else None
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise ValueError("tasks.json 必须包含非空的 tasks 列表")

    by_key: dict[str, dict[str, Any]] = {}
    for idx, item in enumerate(raw_tasks):
        if not isinstance(item, dict):
            raise ValueError(f"tasks[{idx}] 必须是对象")
        key = str(item.get("key") or "").strip()
        name = str(item.get("name") or "").strip()
        if not key or not name:
            raise ValueError(f"tasks[{idx}] 必须包含非空的 key 与 name")
        if key in by_key:
            raise ValueError(f"tasks.json 存在重复 key: {key}")
        deps = item.get("depends_on") or []
        if not isinstance(deps, list):
            raise ValueError(f"任务 {key} 的 depends_on 必须是列表")
        by_key[key] = item

    # 依赖存在性校验
    for key, item in by_key.items():
        for dep in item.get("depends_on") or []:
            if dep not in by_key:
                raise ValueError(f"任务 {key} 的依赖 key 不存在: {dep}")

    # DFS 拓扑排序 + 环检测
    ordered: list[dict[str, Any]] = []
    state: dict[str, int] = {}  # 0 未访问，1 访问中，2 已完成

    def visit(node: str) -> None:
        st = state.get(node, 0)
        if st == 1:
            raise ValueError(f"tasks.json 存在循环依赖: {node}")
        if st == 2:
            return
        state[node] = 1
        for dep in by_key[node].get("depends_on") or []:
            visit(dep)
        state[node] = 2
        ordered.append(by_key[node])

    for key in by_key:
        visit(key)

    return ordered


def import_tasks_from_plan(
    db: Session,
    project: Project,
    plan_rel_path: str = "docs/plan/tasks.json",
    force_review: bool = False,
) -> list[Task]:
    """从工作区读取 tasks.json 并按拓扑序幂等创建 Task，返回本次新创建的任务列表。"""
    root = Path(project.project_path or "")
    if not root.is_dir():
        raise FileNotFoundError("项目工作区目录不存在")
    plan_path = root / plan_rel_path
    ordered = parse_tasks_plan(plan_path)

    existing_tasks = db.query(Task).filter(Task.project_id == project.id).all()
    key_to_id: dict[str, int] = {}
    for t in existing_tasks:
        cfg = t.config or {}
        if cfg.get("plan_key"):
            key_to_id[str(cfg["plan_key"])] = t.id

    created: list[Task] = []
    for item in ordered:
        key = str(item["key"]).strip()
        if key in key_to_id:
            continue
        dep_ids = [key_to_id[d] for d in (item.get("depends_on") or []) if d in key_to_id]
        task_type = str(item.get("type") or "development")
        stage = str(item.get("stage") or "developing")
        files_scope = list(item.get("files_scope") or []) or None
        acceptance = list(item.get("acceptance") or []) or None
        task = Task(
            project_id=project.id,
            name=str(item["name"]).strip(),
            description=item.get("description"),
            task_type=task_type,
            priority=int(item.get("priority", 0) or 0),
            depends_on=dep_ids,
            config={"plan_key": key, "plan_source": plan_rel_path},
            stage=stage,
            requires_review=True if force_review else bool(item.get("requires_review", False)),
            files_scope=files_scope,
            acceptance=acceptance,
        )
        db.add(task)
        db.flush()
        key_to_id[key] = task.id
        created.append(task)
        db.add(Event(
            project_id=project.id,
            task_id=task.id,
            event_type="task.created",
            severity="info",
            message=f"从任务计划导入任务: {task.name}",
            details={"plan_key": key, "depends_on": dep_ids},
            context={},
        ))

    if created:
        db.commit()
    return created


class WorkflowDriver:
    """工作流自动驱动器：串联阶段任务规划 → 调度执行 → 产物同步 → 门禁推进。"""

    def __init__(
        self,
        db: Session,
        executor: AgentExecutor,
        require_task_review: bool | None = None,
    ) -> None:
        self.db = db
        self.executor = executor
        if require_task_review is None:
            from executors.codex_app_server import CodexAppServerExecutor
            self.require_task_review = isinstance(executor, CodexAppServerExecutor)
        else:
            self.require_task_review = bool(require_task_review)

    def _create_task(
        self,
        project: Project,
        *,
        name: str,
        task_type: str,
        stage: str,
        files_scope: list[str] | None = None,
        acceptance: list[str] | None = None,
        depends_on: list[int] | None = None,
    ) -> Task:
        task = Task(
            project_id=project.id,
            name=name,
            task_type=task_type,
            stage=stage,
            requires_review=self.require_task_review,
            files_scope=files_scope,
            acceptance=acceptance,
            depends_on=depends_on or [],
            config={"auto_planned": True},
        )
        self.db.add(task)
        self.db.flush()
        self.db.add(Event(
            project_id=project.id,
            task_id=task.id,
            event_type="task.created",
            severity="info",
            message=f"自动规划阶段任务: {name}",
            details={"stage": stage, "task_type": task_type},
            context={},
        ))
        return task

    def plan_stage_tasks(self, project: Project) -> list[Task]:
        """按项目当前阶段幂等准备任务，返回本次新创建的任务列表。"""
        stage = project.status
        existing = (
            self.db.query(Task)
            .filter(Task.project_id == project.id, Task.stage == stage, Task.status != "cancelled")
            .all()
        )
        if existing:
            return []

        created: list[Task] = []
        if stage == "requirement_analysis":
            created.append(self._create_task(
                project,
                name="需求分析与规格产出",
                task_type="requirement_analysis",
                stage="requirement_analysis",
                files_scope=["docs/requirements/"],
                acceptance=["需求规格文档已产出"],
            ))
        elif stage == "design":
            created.append(self._create_task(
                project,
                name="技术方案与任务拆解",
                task_type="design",
                stage="design",
                files_scope=["docs/architecture/", "docs/plan/"],
                acceptance=["architecture.md 与 tasks.json 已产出"],
            ))
        elif stage == "prototyping":
            created.append(self._create_task(
                project,
                name="UI 原型设计",
                task_type="prototype",
                stage="prototyping",
                files_scope=["artifacts/demo/"],
                acceptance=["原型 Demo 已产出"],
            ))
        elif stage == "developing":
            ws = Path(project.project_path or "")
            plan_file = ws / "docs" / "plan" / "tasks.json"
            if plan_file.is_file():
                created.extend(
                    import_tasks_from_plan(
                        self.db,
                        project,
                        "docs/plan/tasks.json",
                        force_review=self.require_task_review,
                    )
                )
            # 确保存在产出 docs/design/ 的任务，以满足 developing → testing 门禁
            has_design_task = any(
                any(s.rstrip("/") == "docs/design" for s in (t.files_scope or []))
                for t in created
            )
            if not has_design_task:
                created.append(self._create_task(
                    project,
                    name="模块实现与设计文档产出",
                    task_type="development",
                    stage="developing",
                    files_scope=["docs/design/"],
                    acceptance=["docs/design/ 产出已登记"],
                    depends_on=[t.id for t in created],
                ))
        elif stage == "testing":
            created.append(self._create_task(
                project,
                name="自动化测试与报告",
                task_type="testing",
                stage="testing",
                files_scope=["docs/testing/"],
                acceptance=["测试报告已产出"],
            ))
        elif stage == "delivering":
            created.append(self._create_task(
                project,
                name="交付文档与验收汇总",
                task_type="documentation",
                stage="delivering",
                files_scope=["docs/delivery/"],
                acceptance=["交付文档齐全"],
            ))

        if created:
            self.db.commit()
        return created

    def _stage_check_payload(self, engine: WorkflowEngine, project: Project) -> dict[str, Any]:
        src = project.status
        candidates = sorted(forward_states(src))
        target: str | None = None
        if src == "requirement_review":
            target = "design"
        elif src == "design_review":
            target = "prototyping"
        elif src == "testing":
            target = "delivering"
        elif len(candidates) == 1:
            target = candidates[0]
        checks = engine.gate_checklist(project, src, target) if target and target in candidates else []
        return {
            "status": src,
            "is_review_state": src in REVIEW_STATES,
            "next_states": candidates,
            "target": target,
            "checks": checks,
            "can_advance": bool(target) and all(c["passed"] for c in checks),
        }

    async def drive_step(self, project_id: int) -> dict[str, Any]:
        """推进项目执行一步，返回当前状态、新建/启动任务与是否自动进入下一阶段。"""
        project = self.db.get(Project, project_id)
        if project is None:
            raise LookupError(f"项目不存在: {project_id}")

        engine = WorkflowEngine(self.db)
        if project.status in ("completed", "cancelled"):
            return {
                "project_id": project.id,
                "status": project.status,
                "created_task_ids": [],
                "started_task_ids": [],
                "advanced": False,
                "awaiting_review": False,
                "stage_check": self._stage_check_payload(engine, project),
            }

        advanced = False
        if project.status == "initializing":
            try:
                project = engine.advance(project_id)
                advanced = True
            except (GateCheckFailed, InvalidTransitionError):
                return {
                    "project_id": project.id,
                    "status": project.status,
                    "created_task_ids": [],
                    "started_task_ids": [],
                    "advanced": False,
                    "awaiting_review": False,
                    "awaiting_task_review": False,
                    "review_task_ids": [],
                    "stage_check": self._stage_check_payload(engine, project),
                }

        # 硬性步步评审闸门：已有待评审小任务时直接暂停，绝不派发下一个小任务或推进阶段
        existing_review_ids = [
            t.id
            for t in (
                self.db.query(Task)
                .filter(Task.project_id == project.id, Task.status == "review")
                .order_by(Task.id)
                .all()
            )
        ]
        if existing_review_ids:
            return {
                "project_id": project.id,
                "status": project.status,
                "created_task_ids": [],
                "started_task_ids": [],
                "advanced": advanced,
                "awaiting_review": False,
                "awaiting_task_review": True,
                "review_task_ids": existing_review_ids,
                "stage_check": self._stage_check_payload(engine, project),
            }

        if project.status in REVIEW_STATES:
            return {
                "project_id": project.id,
                "status": project.status,
                "created_task_ids": [],
                "started_task_ids": [],
                "advanced": advanced,
                "awaiting_review": True,
                "awaiting_task_review": False,
                "review_task_ids": [],
                "stage_check": self._stage_check_payload(engine, project),
            }

        created_tasks = self.plan_stage_tasks(project)
        started_ids = await Scheduler(self.db, self.executor).tick(project_id)

        # 同步工作区约定目录内新生成的产物（例如 requirement-spec.md / architecture.md 等）
        self.db.refresh(project)
        if project.project_path and Path(project.project_path).is_dir():
            sync_artifacts(self.db, project)
            self.db.commit()

        # 执行完成后若出现待评审小任务，立刻暂停推送用户评审，不越级推进阶段
        review_task_ids = [
            t.id
            for t in (
                self.db.query(Task)
                .filter(Task.project_id == project.id, Task.status == "review")
                .order_by(Task.id)
                .all()
            )
        ]
        if review_task_ids:
            return {
                "project_id": project.id,
                "status": project.status,
                "created_task_ids": [t.id for t in created_tasks],
                "started_task_ids": started_ids,
                "advanced": advanced,
                "awaiting_review": False,
                "awaiting_task_review": True,
                "review_task_ids": review_task_ids,
                "stage_check": self._stage_check_payload(engine, project),
            }

        # 若本阶段非取消任务全部完成，且满足门禁，则自动推进到下一阶段
        stage_tasks = (
            self.db.query(Task)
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
                    self.db.query(Task)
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
                    advanced = True
                except (GateCheckFailed, InvalidTransitionError):
                    pass

        self.db.refresh(project)
        return {
            "project_id": project.id,
            "status": project.status,
            "created_task_ids": [t.id for t in created_tasks],
            "started_task_ids": started_ids,
            "advanced": advanced,
            "awaiting_review": project.status in REVIEW_STATES,
            "awaiting_task_review": False,
            "review_task_ids": [],
            "stage_check": self._stage_check_payload(engine, project),
        }


# ─── 后台非阻塞自动编排驱动管理 ────────────────────────────────────────────────

_ACTIVE_DRIVERS: dict[int, asyncio.Task[None]] = {}


def is_project_driving(project_id: int) -> bool:
    """判断指定项目是否正在后台自动编排执行。"""
    task = _ACTIVE_DRIVERS.get(project_id)
    return task is not None and not task.done()


async def _background_drive_loop(project_id: int, use_mock: bool = False) -> None:
    """后台循环驱动项目执行一步，遇小任务待评审/阶段待评审/终态/无进展即暂停退出。"""
    max_steps = 50
    try:
        executor = ArtifactProducingMockExecutor() if use_mock else get_executor(settings.codex_executor)
        for _ in range(max_steps):
            with SessionLocal() as db:
                res = await WorkflowDriver(db, executor).drive_step(project_id)
            if res.get("status") in ("completed", "cancelled"):
                break
            if res.get("awaiting_task_review") or res.get("awaiting_review"):
                break
            made_progress = bool(
                res.get("started_task_ids")
                or res.get("created_task_ids")
                or res.get("advanced")
            )
            if not made_progress:
                break
            await asyncio.sleep(0.05)
    except asyncio.CancelledError:
        pass
    except Exception as exc:  # noqa: BLE001 — 记录错误事件并安全退出后台任务
        try:
            with SessionLocal() as db:
                db.add(Event(
                    project_id=project_id,
                    event_type="workflow.error",
                    severity="error",
                    message=redact_text(f"自动编排执行异常: {exc}"),
                    details=redact_data({"error": str(exc)}),
                    context={},
                ))
                db.commit()
        except Exception:  # noqa: BLE001
            pass
    finally:
        current = asyncio.current_task()
        if _ACTIVE_DRIVERS.get(project_id) is current:
            _ACTIVE_DRIVERS.pop(project_id, None)
        # 通知前端后台驱动已退出（此时 driver_running 必然已是 False）
        try:
            with SessionLocal() as db:
                if db.get(Project, project_id) is not None:
                    db.add(Event(
                        project_id=project_id,
                        event_type="workflow.idle",
                        severity="info",
                        message="后台编排已暂停，等待下一步操作",
                        details={},
                        context={},
                    ))
                    db.commit()
        except Exception:  # noqa: BLE001
            pass


def start_background_drive(project_id: int, use_mock: bool = False) -> bool:
    """在当前事件循环启动项目后台自动编排任务（幂等，不阻塞 HTTP 响应）。"""
    if is_project_driving(project_id):
        return False
    loop = asyncio.get_running_loop()
    task = loop.create_task(
        _background_drive_loop(project_id, use_mock=use_mock),
        name=f"workflow-drive-{project_id}",
    )
    _ACTIVE_DRIVERS[project_id] = task
    return True


async def stop_background_drive(project_id: int) -> bool:
    """停止指定项目的后台自动编排，并尝试中断该项目当前运行中的任务。"""
    stopped = False
    task = _ACTIVE_DRIVERS.pop(project_id, None)
    if task is not None and not task.done():
        task.cancel()
        stopped = True
        try:
            await task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001
            pass

    with SessionLocal() as db:
        running_tasks = (
            db.query(Task)
            .filter(Task.project_id == project_id, Task.status == "running")
            .all()
        )
        for t in running_tasks:
            await cancel_task_active_runs(db, t.id)
            stopped = True
    return stopped
