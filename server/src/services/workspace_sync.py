"""
工作区自动同步（V0.4 补充）

平台以数据库 projects 表为数据源，而 workspaces/ 是受管项目的工作区根目录。
用户可能在 workspaces/ 下手动创建/复制项目文件夹，因此首页加载 / 服务启动时
自动扫描 workspaces/，把**所有可见目录**自动登记为项目：

- 规则：workspaces/ 下所有目录（除点开头的隐藏目录外）都登记为项目
- 隐藏目录跳过：workspaces/.worktrees 是平台内部的 Git Worktree 目录，不是项目
- 幂等：已登记的路径跳过；返回本次新登记的项目列表
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from core.config import settings
from models.database import Event, Project


def workspaces_root() -> Path:
    if settings.workspaces_root:
        return Path(settings.workspaces_root).resolve()
    return (Path(__file__).resolve().parents[3] / "workspaces").resolve()


def sync_workspaces(db: Session) -> list[Project]:
    """扫描 workspaces/ 并把所有可见目录自动登记为项目（幂等）。"""
    root = workspaces_root()
    if not root.exists():
        return []

    registered: set[Path] = set()
    for (path,) in db.query(Project.project_path).all():
        if path:
            try:
                registered.add(Path(path).resolve())
            except OSError:
                continue

    created: list[Project] = []
    for folder in sorted(root.iterdir()):
        if not folder.is_dir() or folder.name.startswith("."):
            continue
        resolved = folder.resolve()
        if resolved in registered:
            continue

        project = Project(
            name=folder.name,
            priority="normal",
            status="initializing",
            project_path=str(resolved),
            extra_data={"auto_registered": True},
        )
        db.add(project)
        db.flush()
        db.add(Event(
            project_id=project.id,
            event_type="project.created",
            severity="info",
            message="自动登记工作区为项目",
            details={"folder": folder.name},
            context={},
        ))
        db.add(Event(
            project_id=project.id,
            event_type="workspace.imported",
            severity="info",
            message=f"自动导入工作区: {resolved}",
            details={"path": str(resolved)},
            context={},
        ))
        created.append(project)

    if created:
        db.commit()
    return created
