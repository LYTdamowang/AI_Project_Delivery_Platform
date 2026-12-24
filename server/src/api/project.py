"""
项目管理 API
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.database import get_db
from models.database import Project
from schemas import (
    ProjectCreate, ProjectResponse, ProjectUpdate, ResponseModel,
)

router = APIRouter()


@router.get("", response_model=list[ProjectResponse])
def list_projects(db: Session = Depends(get_db)):
    """列出所有项目（本地单用户，不分页）"""
    return db.query(Project).order_by(Project.id.desc()).all()


@router.post("", response_model=ProjectResponse, status_code=201)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    """创建项目（V0.1 仅落库；工作区初始化在 V0.1-03 实现）"""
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
