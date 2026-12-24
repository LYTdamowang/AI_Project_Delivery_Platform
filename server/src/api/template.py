"""
模板记录 API（对应 FR-04；模板来源接入待 OPEN-01 确认）
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.database import get_db
from models.database import Template
from schemas import TemplateResponse
from services.template_source import DbTemplateSource, seed_demo_templates

router = APIRouter()


@router.get("", response_model=list[TemplateResponse])
def list_templates(active_only: bool = False, db: Session = Depends(get_db)):
    query = db.query(Template)
    if active_only:
        query = query.filter(Template.is_active.is_(True))
    return query.order_by(Template.id).all()


@router.post("", response_model=TemplateResponse, status_code=201)
def create_template(
    name: str,
    template_type: str,
    description: str | None = None,
    supported_technologies: dict | None = None,
    source_path: str | None = None,
    config: dict | None = None,
    db: Session = Depends(get_db),
):
    template = Template(
        name=name,
        description=description,
        template_type=template_type,
        supported_technologies=supported_technologies or {},
        source_path=source_path,
        config=config or {},
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    return template


@router.post("/seed-demo")
def seed_demo(db: Session = Depends(get_db)):
    """导入 demo 模板到 templates 表（OPEN-01 前的占位，幂等）"""
    count = seed_demo_templates(db)
    return {"seeded": count}


@router.get("/match")
def match_templates(
    technology_type: str = "",
    language: str | None = None,
    framework: str | None = None,
    limit: int = 5,
    db: Session = Depends(get_db),
):
    """按技术类型与技术栈匹配模板，返回按得分降序的候选（FR-04）"""
    stack: dict = {}
    if language:
        stack["language"] = language
    if framework:
        stack["framework"] = framework
    source = DbTemplateSource(db)
    candidates = source.search(
        technology_type=technology_type,
        technology_stack=stack,
        limit=limit,
    )
    return [
        {
            "id": c.id,
            "name": c.name,
            "description": c.description,
            "tech_stack": c.tech_stack,
            "source_path": c.source_path,
            "score": c.score,
        }
        for c in candidates
    ]


@router.get("/{template_id}", response_model=TemplateResponse)
def get_template(template_id: int, db: Session = Depends(get_db)):
    template = db.get(Template, template_id)
    if template is None:
        raise HTTPException(status_code=404, detail="模板不存在")
    return template


@router.delete("/{template_id}")
def delete_template(template_id: int, db: Session = Depends(get_db)):
    template = db.get(Template, template_id)
    if template is None:
        raise HTTPException(status_code=404, detail="模板不存在")
    db.delete(template)
    db.commit()
    return {"success": True, "message": "模板已删除"}
