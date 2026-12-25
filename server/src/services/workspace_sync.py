"""
工作区自动同步（V0.4 补充）

workspaces/ 是受管项目工作区的根目录，同步规则（首页加载 / 服务启动时触发）：
1. 新增：workspaces/ 下所有可见目录（除点开头的隐藏目录，如 .worktrees）自动登记为项目
2. 删除：数据库中的项目若其工作区目录已不存在，自动移除该项目及其关联数据
3. 产物：扫描项目工作区内约定的文档/产物目录，自动登记未登记的产物；
   已登记产物的文件被删则移除对应记录（按工作区文件为准，幂等）
"""

from __future__ import annotations

import re
from pathlib import Path

from sqlalchemy.orm import Session

from core.config import settings
from models.database import (
    AgentRun,
    DocumentArtifact,
    Event,
    Project,
    Task,
    TechnologyComponent,
)

# 目录前缀 → (document_type, stage)
ARTIFACT_DIR_MAP: dict[str, tuple[str, str]] = {
    "docs/requirements": ("requirements", "requirement_analysis"),
    "docs/architecture": ("architecture", "design"),
    "docs/design": ("design", "design"),
    "docs/testing": ("test_report", "testing"),
    "docs/delivery": ("delivery", "delivering"),
    "artifacts/demo": ("demo", "prototyping"),
    "artifacts/reports": ("test_report", "testing"),
    "artifacts/screenshots/prototype": ("design", "prototyping"),
    "artifacts/screenshots/development": ("design", "developing"),
    "artifacts/screenshots/testing": ("test_report", "testing"),
}

_HEADING_RE = re.compile(r"^#\s+(.+)$", re.MULTILINE)


def workspaces_root() -> Path:
    if settings.workspaces_root:
        return Path(settings.workspaces_root).resolve()
    return (Path(__file__).resolve().parents[3] / "workspaces").resolve()


def _document_name(file: Path) -> str:
    """Markdown 取首个一级标题作为文档名；其他文件取文件名（不含后缀）"""
    if file.suffix.lower() == ".md":
        try:
            text = file.read_text(encoding="utf-8", errors="ignore")
            match = _HEADING_RE.search(text)
            if match:
                return match.group(1).strip()[:120]
        except OSError:
            pass
    return file.stem


def sync_artifacts(db: Session, project: Project) -> int:
    """按工作区文件同步产物登记（幂等）。返回新增/删除的记录数。"""
    root = Path(project.project_path or "")
    if not root.is_dir():
        return 0

    existing = {
        a.file_path: a
        for a in db.query(DocumentArtifact)
        .filter(DocumentArtifact.project_id == project.id)
        .all()
    }
    changed = 0

    # 1. 扫描约定目录 → 登记未登记的产物
    for prefix, (doc_type, stage) in ARTIFACT_DIR_MAP.items():
        directory = root / prefix
        if not directory.is_dir():
            continue
        for file in sorted(directory.rglob("*")):
            if not file.is_file():
                continue
            rel = file.relative_to(root).as_posix()
            if rel in existing:
                continue
            db.add(DocumentArtifact(
                project_id=project.id,
                document_type=doc_type,
                document_name=_document_name(file),
                file_path=rel,
                stage=stage,
                version="1.0",
            ))
            changed += 1

    # 2. 已登记产物的文件不存在 → 移除记录
    for file_path, artifact in existing.items():
        raw = Path(file_path)
        resolved = raw if raw.is_absolute() else root / raw
        if not resolved.is_file():
            db.delete(artifact)
            changed += 1

    return changed


def delete_project_records(db: Session, project: Project) -> None:
    """级联删除项目及其全部关联数据（适配 SQLite 外键约束）。"""
    for model in (Event, AgentRun, DocumentArtifact, Task, TechnologyComponent):
        db.query(model).filter(model.project_id == project.id).delete(synchronize_session=False)
    db.delete(project)


# 兼容旧内部引用
_delete_project = delete_project_records


def sync_workspaces(db: Session) -> list[Project]:
    """双向同步 workspaces/ 与 projects 表（幂等）。返回本次新登记的项目列表。"""
    root = workspaces_root()
    created: list[Project] = []

    if not root.exists():
        # 工作区根目录不存在（如未挂载）时不做删除，避免误清空历史数据
        return created

    # 1. 仅移除位于 workspaces/ 根目录内且目录已被删除的受管项目
    removed = False
    for project in db.query(Project).all():
        path = project.project_path
        if not path:
            continue
        resolved = Path(path).resolve()
        if resolved.is_relative_to(root) and not resolved.is_dir():
            delete_project_records(db, project)
            removed = True
    if removed:
        db.flush()

    registered = {
        Path(p).resolve() for (p,) in db.query(Project.project_path).all() if p
    }

    # 2. 新增：登记 workspaces/ 下未登记的可见目录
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

    # 3. 所有项目：按工作区文件同步产物
    for project in db.query(Project).all():
        if project.project_path and Path(project.project_path).is_dir():
            sync_artifacts(db, project)

    if removed or created:
        db.commit()
    elif db.dirty or db.new or db.deleted:
        db.commit()
    return created
