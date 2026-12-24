"""
项目管理 API
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.database import get_db
from models.database import Event, Project
from schemas import (
    ProjectCreate, ProjectResponse, ProjectUpdate, ResponseModel,
)
from services.workspace_init import WorkspaceInitService

router = APIRouter()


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

    db.commit()
    db.refresh(project)
    return project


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
