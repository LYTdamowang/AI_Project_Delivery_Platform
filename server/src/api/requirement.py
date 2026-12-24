"""
项目需求输入 API（V0.5：需求可以是文本，也可以是文档）

- POST /projects/{id}/requirement        提交需求文本
- POST /projects/{id}/requirement/upload 上传需求文档
"""

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.database import get_db
from models.database import Project
from services.requirement_input import save_requirement_file, save_requirement_text

router = APIRouter()

_MAX_FILE_BYTES = 20 * 1024 * 1024


class RequirementText(BaseModel):
    text: str


def _get_project(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    if not project.project_path or not Path(project.project_path).is_dir():
        raise HTTPException(status_code=409, detail="项目工作区未初始化")
    return project


@router.post("/{project_id}/requirement")
def submit_requirement_text(project_id: int, payload: RequirementText, db: Session = Depends(get_db)):
    """提交需求文本：写入 docs/requirements/raw/requirement.md 并登记产物"""
    project = _get_project(db, project_id)
    if not payload.text.strip():
        raise HTTPException(status_code=422, detail="需求内容不能为空")
    rel = save_requirement_text(db, project, payload.text)
    db.commit()
    return {"file_path": rel, "length": len(payload.text)}


@router.post("/{project_id}/requirement/upload")
async def upload_requirement_file(
    project_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """上传需求文档：保存到 docs/requirements/raw/<filename> 并登记产物"""
    project = _get_project(db, project_id)
    filename = Path(file.filename or "").name
    if not filename:
        raise HTTPException(status_code=422, detail="文件名无效")
    content = await file.read()
    if len(content) > _MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="文件过大（上限 20MB）")
    rel = save_requirement_file(db, project, filename, content)
    db.commit()
    return {"file_path": rel, "size": len(content), "filename": filename}
