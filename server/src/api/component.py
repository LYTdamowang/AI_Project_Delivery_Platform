"""
技术组件 API（V0.3-05，FR-05：一个 Project 可包含多个 TechnologyComponent）
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.database import get_db
from models.database import Project, TechnologyAdapter, TechnologyComponent

router = APIRouter()


class ComponentCreate(BaseModel):
    project_id: int
    name: str
    language: str | None = None
    framework: str | None = None
    build_tool: str | None = None
    test_tool: str | None = None
    work_dir: str | None = None
    adapter_id: int | None = None
    config: dict | None = None


def _to_dict(c: TechnologyComponent) -> dict:
    return {
        "id": c.id,
        "project_id": c.project_id,
        "name": c.name,
        "language": c.language,
        "framework": c.framework,
        "build_tool": c.build_tool,
        "test_tool": c.test_tool,
        "work_dir": c.work_dir,
        "adapter_id": c.adapter_id,
        "config": c.config or {},
    }


@router.get("")
def list_components(project_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(TechnologyComponent)
    if project_id is not None:
        query = query.filter(TechnologyComponent.project_id == project_id)
    return [_to_dict(c) for c in query.order_by(TechnologyComponent.id).all()]


@router.post("", status_code=201)
def create_component(payload: ComponentCreate, db: Session = Depends(get_db)):
    if db.get(Project, payload.project_id) is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    if payload.adapter_id is not None and db.get(TechnologyAdapter, payload.adapter_id) is None:
        raise HTTPException(status_code=404, detail="Adapter 不存在")

    comp = TechnologyComponent(
        project_id=payload.project_id,
        name=payload.name,
        language=payload.language,
        framework=payload.framework,
        build_tool=payload.build_tool,
        test_tool=payload.test_tool,
        work_dir=payload.work_dir,
        adapter_id=payload.adapter_id,
        config=payload.config or {},
    )
    db.add(comp)
    db.commit()
    db.refresh(comp)
    return _to_dict(comp)
