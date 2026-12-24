"""
需求材料写入与登记（V0.5 修正设计：需求输入 = 文本 + 文档）

需求材料统一存到项目工作区 `docs/requirements/raw/` 下，并登记为产物
（document_type=requirements，stage=requirement_analysis），供需求分析阶段读取。
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from models.database import DocumentArtifact, Event, Project

RAW_DIR = "docs/requirements/raw"


def _register_artifact(db: Session, project: Project, file_path: str, name: str) -> DocumentArtifact:
    existing = (
        db.query(DocumentArtifact)
        .filter(DocumentArtifact.project_id == project.id, DocumentArtifact.file_path == file_path)
        .first()
    )
    if existing is not None:
        existing.document_name = name
        return existing
    artifact = DocumentArtifact(
        project_id=project.id,
        document_type="requirements",
        document_name=name,
        file_path=file_path,
        stage="requirement_analysis",
        version="1.0",
    )
    db.add(artifact)
    return artifact


def save_requirement_text(db: Session, project: Project, text: str) -> str:
    """保存需求文本到工作区 docs/requirements/raw/requirement.md，并登记产物与事件"""
    root = Path(project.project_path or "")
    rel = f"{RAW_DIR}/requirement.md"
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")

    _register_artifact(db, project, rel, "原始需求（文本）")
    db.add(Event(
        project_id=project.id,
        event_type="requirement.submitted",
        severity="info",
        message="提交需求文本",
        details={"file_path": rel, "length": len(text)},
        context={},
    ))
    return rel


def save_requirement_file(db: Session, project: Project, filename: str, content: bytes) -> str:
    """保存上传的需求文档到工作区 docs/requirements/raw/<filename>，并登记产物与事件"""
    root = Path(project.project_path or "")
    safe_name = Path(filename).name
    rel = f"{RAW_DIR}/{safe_name}"
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)

    _register_artifact(db, project, rel, Path(safe_name).stem)
    db.add(Event(
        project_id=project.id,
        event_type="requirement.submitted",
        severity="info",
        message=f"上传需求文档: {safe_name}",
        details={"file_path": rel, "size": len(content)},
        context={},
    ))
    return rel
