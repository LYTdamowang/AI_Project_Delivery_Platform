"""
工作区扫描与导入 API（V0.4 补充）

平台以数据库 projects 表为唯一数据源；workspaces/ 下的文件夹只是项目的文件目录。
本模块用于：
- 扫描 workspaces/ 下未登记为项目的文件夹（例如手动创建/复制的目录）
- 把指定文件夹导入为项目（创建 Project 记录，project_path 指向该目录）
"""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.config import settings
from core.database import get_db
from models.database import Event, Project
from services.workspace_sync import sync_workspaces

router = APIRouter()


def _workspaces_root() -> Path:
    if settings.workspaces_root:
        return Path(settings.workspaces_root).resolve()
    return (Path(__file__).resolve().parents[3] / "workspaces").resolve()


def _registered_paths(db: Session) -> set[Path]:
    registered: set[Path] = set()
    for (path,) in db.query(Project.project_path).all():
        if path:
            try:
                registered.add(Path(path).resolve())
            except OSError:
                continue
    return registered


@router.get("/unregistered")
def list_unregistered(db: Session = Depends(get_db)):
    """列出 workspaces/ 下未登记为项目的文件夹"""
    root = _workspaces_root()
    registered = _registered_paths(db)
    items: list[dict] = []
    if root.exists():
        for d in sorted(root.iterdir()):
            if not d.is_dir() or d.name.startswith("."):
                continue
            if d.resolve() in registered:
                continue
            items.append({
                "folder": d.name,
                "path": str(d),
                "has_git": (d / ".git").exists(),
                "has_agents": (d / "AGENTS.md").exists(),
            })
    return {"workspaces_root": str(root), "items": items}


class ImportRequest(BaseModel):
    folder: str
    name: str | None = None


@router.post("/import", status_code=201)
def import_workspace(payload: ImportRequest, db: Session = Depends(get_db)):
    """把一个已有文件夹导入为项目（创建 Project 记录）"""
    root = _workspaces_root()
    target = (root / payload.folder).resolve()
    if not target.is_dir() or not target.is_relative_to(root):
        raise HTTPException(status_code=404, detail="工作区目录不存在")
    if target in _registered_paths(db):
        raise HTTPException(status_code=409, detail="该工作区已登记为项目")

    project = Project(
        name=payload.name or payload.folder,
        priority="normal",
        status="initializing",
        project_path=str(target),
        extra_data={"imported_from_folder": payload.folder},
    )
    db.add(project)
    db.flush()
    db.add(Event(
        project_id=project.id,
        event_type="project.created",
        severity="info",
        message="从已有工作区导入项目",
        details={"folder": payload.folder},
        context={},
    ))
    db.add(Event(
        project_id=project.id,
        event_type="workspace.imported",
        severity="info",
        message=f"导入工作区: {target}",
        details={"path": str(target)},
        context={},
    ))
    db.commit()
    db.refresh(project)
    return {
        "id": project.id,
        "name": project.name,
        "project_path": project.project_path,
    }


@router.post("/sync")
def trigger_workspace_sync(db: Session = Depends(get_db)):
    """显式触发 workspaces/ 与数据库的双向同步。"""
    created = sync_workspaces(db)
    return {
        "created_count": len(created),
        "created_project_ids": [p.id for p in created],
    }
