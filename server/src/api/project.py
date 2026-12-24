"""
项目管理 API
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.database import get_db
from models.database import AgentRun, DocumentArtifact, Event, Project, Task
from schemas import (
    ProjectCreate, ProjectResponse, ProjectUpdate, ResponseModel,
)
from providers.github import GitProviderError, GitHubProvider, HighRiskOperationError
from services.pr_flow import PRFlowError, TaskDeliveryFlow
from services.workflow_engine import (
    GateCheckFailed,
    InvalidTransitionError,
    ProjectNotFound,
    WorkflowEngine,
)
from services.workspace_init import WorkspaceInitService
from services.workspace_sync import sync_workspaces
from services.worktree import WorktreeError, WorktreeManager
from workflow.state_machine import REVIEW_STATES, forward_states

router = APIRouter()


def get_git_provider() -> GitHubProvider:
    """FastAPI 依赖：GitProvider 实例（测试可通过 dependency_overrides 替换）"""
    return GitHubProvider()


@router.get("", response_model=list[ProjectResponse])
def list_projects(db: Session = Depends(get_db)):
    """列出所有项目（本地单用户，不分页）"""
    return db.query(Project).order_by(Project.id.desc()).all()


@router.post("", response_model=ProjectResponse, status_code=201)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    """创建项目并初始化工作区（AC-01-2：目录、git 仓库、AGENTS.md、阶段文档骨架）"""
    project = Project(
        name=payload.name,
        description=payload.description,
        customer=payload.customer,
        priority=payload.priority.value,
        due_date=payload.due_date,
        technology_type=payload.technology_type,
        technology_stack=payload.technology_stack,
        template_id=payload.template_id,
        template_name=payload.template_name,
    )
    db.add(project)
    db.flush()  # 拿到 project.id 和 created_at

    # 初始化最小固定骨架工作区
    service = WorkspaceInitService()
    created_at = project.created_at.isoformat() if project.created_at else ""
    result = service.init_workspace(project.id, project.name, created_at)
    project.project_path = str(result.workspace_path)

    # 事件留痕（FR-09）
    db.add(Event(
        project_id=project.id,
        event_type="project.created",
        severity="info",
        message="项目创建",
        details={"name": project.name},
        context={},
    ))
    db.add(Event(
        project_id=project.id,
        event_type="workspace.initialized",
        severity="info",
        message=f"工作区初始化完成：{result.workspace_path}",
        details={
            "workspace_path": str(result.workspace_path),
            "created": result.created,
            "git_initialized": result.git_initialized,
        },
        context={},
    ))

    # 需求文本（可选）：创建项目时一并提交客户需求
    if payload.requirement_text and payload.requirement_text.strip():
        from services.requirement_input import save_requirement_text

        save_requirement_text(db, project, payload.requirement_text)

    db.commit()
    db.refresh(project)
    return project


@router.get("/overview")
def projects_overview(
    page: int = 1,
    page_size: int = 4,
    db: Session = Depends(get_db),
):
    """项目总览（V0.4 首页卡片用，分页）：每个项目聚合任务/产物/执行统计与最新事件"""
    # 自动同步：workspaces/ 下手动创建/复制的受管工作区目录自动登记为项目
    sync_workspaces(db)

    page = max(1, page)
    page_size = max(1, min(page_size, 50))
    total = db.query(Project).count()
    projects = (
        db.query(Project)
        .order_by(Project.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    items = []
    for p in projects:
        tasks = db.query(Task).filter(Task.project_id == p.id).all()
        artifacts_count = (
            db.query(DocumentArtifact).filter(DocumentArtifact.project_id == p.id).count()
        )
        runs_count = db.query(AgentRun).filter(AgentRun.project_id == p.id).count()
        latest = (
            db.query(Event)
            .filter(Event.project_id == p.id)
            .order_by(Event.id.desc())
            .first()
        )
        items.append({
            "id": p.id,
            "name": p.name,
            "description": p.description,
            "customer": p.customer,
            "status": p.status,
            "priority": p.priority,
            "technology_type": p.technology_type,
            "needs_human_review": p.needs_human_review,
            "created_at": p.created_at.isoformat() if p.created_at else None,
            "updated_at": p.updated_at.isoformat() if p.updated_at else None,
            "task_total": len(tasks),
            "task_completed": sum(1 for t in tasks if t.status == "completed"),
            "task_failed": sum(1 for t in tasks if t.status == "failed"),
            "artifact_count": artifacts_count,
            "agent_run_count": runs_count,
            "latest_event": (
                {
                    "event_type": latest.event_type,
                    "message": latest.message,
                    "severity": latest.severity,
                    "created_at": latest.created_at.isoformat() if latest.created_at else None,
                }
                if latest is not None
                else None
            ),
        })
    total_pages = max(1, (total + page_size - 1) // page_size)
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "items": items,
    }


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(project_id: int, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    return project


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(project_id: int, payload: ProjectUpdate, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    data = payload.model_dump(exclude_unset=True)
    if "status" in data and data["status"] is not None:
        project.status = data["status"].value if hasattr(data["status"], "value") else data["status"]
    if "priority" in data and data["priority"] is not None:
        project.priority = data["priority"].value if hasattr(data["priority"], "value") else data["priority"]
    for field in ("name", "description", "customer", "due_date", "needs_human_review", "human_reviewed"):
        if field in data:
            setattr(project, field, data[field])
    db.commit()
    db.refresh(project)
    return project


@router.delete("/{project_id}", response_model=ResponseModel)
def delete_project(project_id: int, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    db.delete(project)
    db.commit()
    return ResponseModel(success=True, message="项目已删除")


# ─── 阶段状态机操作（V0.2，FR-02）───────────────────────────────────────────

@router.get("/{project_id}/stage-check")
def stage_check(project_id: int, target: str | None = None, db: Session = Depends(get_db)):
    """阶段验收检查：当前状态、可进入的下一状态、逐项门禁清单（前端验收面板用）"""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")

    engine = WorkflowEngine(db)
    src = project.status
    candidates = sorted(forward_states(src))
    if target is None:
        if src == "requirement_review":
            target = "design"
        elif src == "design_review":
            target = "prototyping"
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


@router.post("/{project_id}/advance", response_model=ProjectResponse)
def advance_project(project_id: int, target: str | None = None, db: Session = Depends(get_db)):
    """推进到下一阶段（执行门禁检查）；testing 等分叉状态需显式指定 target"""
    engine = WorkflowEngine(db)
    try:
        return engine.advance(project_id, target)
    except ProjectNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except GateCheckFailed as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": "GATE_CHECK_FAILED", "missing": exc.missing},
        )
    except InvalidTransitionError as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": "INVALID_STATUS_TRANSITION", "message": str(exc)},
        )


@router.post("/{project_id}/review", response_model=ProjectResponse)
def review_project(project_id: int, approved: bool, db: Session = Depends(get_db)):
    """人工确认（approved=true）或打回（approved=false）评审状态"""
    engine = WorkflowEngine(db)
    try:
        return engine.review(project_id, approved)
    except ProjectNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except GateCheckFailed as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": "GATE_CHECK_FAILED", "missing": exc.missing},
        )
    except InvalidTransitionError as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": "INVALID_STATUS_TRANSITION", "message": str(exc)},
        )


@router.post("/{project_id}/cancel", response_model=ProjectResponse)
def cancel_project(project_id: int, db: Session = Depends(get_db)):
    """取消项目"""
    engine = WorkflowEngine(db)
    try:
        return engine.cancel(project_id)
    except ProjectNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except InvalidTransitionError as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": "INVALID_STATUS_TRANSITION", "message": str(exc)},
        )


# ─── GitHub 仓库关联与任务交付流程（V0.2-05，FR-11）──────────────────────────

@router.post("/{project_id}/repo", response_model=ProjectResponse)
def link_repo(project_id: int, repo_url: str, db: Session = Depends(get_db)):
    """为项目关联 GitHub 仓库（写 repo.linked 事件）"""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    project.git_repository = repo_url
    db.add(Event(
        project_id=project.id,
        event_type="repo.linked",
        severity="info",
        message=f"关联仓库: {repo_url}",
        details={"repo_url": repo_url},
        context={},
    ))
    db.commit()
    db.refresh(project)
    return project


@router.post("/{project_id}/tasks/{task_id}/deliver")
async def deliver_task(
    project_id: int,
    task_id: int,
    base: str = "main",
    db: Session = Depends(get_db),
    provider: GitHubProvider = Depends(get_git_provider),
):
    """任务交付：任务分支/Worktree → 提交 → 推送 → 创建 PR（AC-11-1）"""
    task = db.get(Task, task_id)
    if task is None or task.project_id != project_id:
        raise HTTPException(status_code=404, detail="任务不存在")
    project = db.get(Project, project_id)
    worktree_manager = (
        WorktreeManager(project.project_path) if project and project.project_path else None
    )
    flow = TaskDeliveryFlow(db, provider, worktree_manager=worktree_manager)
    try:
        result = await flow.deliver_task(task_id, base=base)
    except PRFlowError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except (GitProviderError, WorktreeError) as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    return {
        "task_id": result.task_id,
        "branch": result.branch,
        "pr_number": result.pr_number,
        "pr_url": result.pr_url,
    }


@router.post("/{project_id}/tasks/{task_id}/pr/review")
async def review_task_pr(
    project_id: int,
    task_id: int,
    approved: bool,
    db: Session = Depends(get_db),
    provider: GitHubProvider = Depends(get_git_provider),
):
    """评审任务 PR：通过则合并（高风险审批），打回则不合并"""
    task = db.get(Task, task_id)
    if task is None or task.project_id != project_id:
        raise HTTPException(status_code=404, detail="任务不存在")
    project = db.get(Project, project_id)
    worktree_manager = (
        WorktreeManager(project.project_path) if project and project.project_path else None
    )
    flow = TaskDeliveryFlow(db, provider, worktree_manager=worktree_manager)
    try:
        await flow.review_pr(task_id, approved)
    except PRFlowError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except (GitProviderError, HighRiskOperationError, WorktreeError) as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    return {"task_id": task_id, "approved": approved}
