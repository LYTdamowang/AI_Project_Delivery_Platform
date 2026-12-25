"""
文档产物记录 API（对应 FR-08）

安全约束：产物路径必须位于对应项目工作区根目录内，禁止路径遍历或读取宿主机任意文件。
"""

from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from core.database import get_db
from models.database import DocumentArtifact, Project
from schemas import DocumentArtifactResponse

router = APIRouter()


def _validate_artifact_path(db: Session, project_id: int, file_path: str) -> tuple[Path, Path]:
    """校验产物路径必须落在对应项目工作区内，返回 (project_root, resolved_candidate)。"""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    if not project.project_path:
        raise HTTPException(status_code=409, detail="项目工作区尚未初始化")

    cleaned = (file_path or "").strip()
    if not cleaned:
        raise HTTPException(status_code=422, detail="产物文件路径不能为空")

    root = Path(project.project_path).resolve()
    raw = Path(cleaned)
    candidate = raw.resolve() if raw.is_absolute() else (root / raw).resolve()

    if not candidate.is_relative_to(root):
        raise HTTPException(status_code=403, detail="产物路径超出项目工作区范围")
    return root, candidate


def _resolve_artifact_path(db: Session, artifact: DocumentArtifact) -> Path | None:
    """安全解析产物文件路径（严格限制在所属项目工作区内）。"""
    _, candidate = _validate_artifact_path(db, artifact.project_id, artifact.file_path or "")
    if candidate.is_file():
        return candidate
    return None


@router.get("", response_model=list[DocumentArtifactResponse])
def list_artifacts(project_id: int | None = None, document_type: str | None = None, db: Session = Depends(get_db)):
    query = db.query(DocumentArtifact)
    if project_id is not None:
        query = query.filter(DocumentArtifact.project_id == project_id)
    if document_type is not None:
        query = query.filter(DocumentArtifact.document_type == document_type)
    return query.order_by(DocumentArtifact.id.desc()).all()


@router.post("", response_model=DocumentArtifactResponse, status_code=201)
def create_artifact(
    project_id: int,
    document_type: str,
    document_name: str,
    file_path: str,
    task_id: int | None = None,
    agent_run_id: int | None = None,
    stage: str | None = None,
    file_url: str | None = None,
    version: str = "1.0",
    db: Session = Depends(get_db),
):
    _validate_artifact_path(db, project_id, file_path)
    artifact = DocumentArtifact(
        project_id=project_id,
        task_id=task_id,
        agent_run_id=agent_run_id,
        document_type=document_type,
        document_name=document_name,
        file_path=file_path,
        file_url=file_url,
        stage=stage,
        version=version,
    )
    db.add(artifact)
    db.commit()
    db.refresh(artifact)
    return artifact


@router.delete("/{artifact_id}")
def delete_artifact(artifact_id: int, db: Session = Depends(get_db)):
    artifact = db.get(DocumentArtifact, artifact_id)
    if artifact is None:
        raise HTTPException(status_code=404, detail="产物记录不存在")
    db.delete(artifact)
    db.commit()
    return {"success": True, "message": "产物记录已删除"}


@router.get("/{artifact_id}/content")
def get_artifact_content(artifact_id: int, db: Session = Depends(get_db)):
    """读取产物文件内容（前端文档浏览用，FR-09 V0.4）"""
    artifact = db.get(DocumentArtifact, artifact_id)
    if artifact is None:
        raise HTTPException(status_code=404, detail="产物记录不存在")

    resolved = _resolve_artifact_path(db, artifact)
    content: str | None = None
    if resolved is not None:
        try:
            content = resolved.read_text(encoding="utf-8", errors="replace")[:200_000]
        except OSError:
            content = None

    return {
        "id": artifact.id,
        "document_name": artifact.document_name,
        "document_type": artifact.document_type,
        "file_path": artifact.file_path,
        "resolved_path": str(resolved) if resolved else None,
        "exists": resolved is not None,
        "content": content,
    }


@router.get("/{artifact_id}/download")
def download_artifact(
    artifact_id: int,
    inline: bool = False,
    db: Session = Depends(get_db),
):
    """下载产物源文件；inline=true 时按真实 MIME 类型内联返回（供图片预览）。"""
    artifact = db.get(DocumentArtifact, artifact_id)
    if artifact is None:
        raise HTTPException(status_code=404, detail="产物记录不存在")

    resolved = _resolve_artifact_path(db, artifact)
    if resolved is None:
        raise HTTPException(status_code=404, detail="产物文件不存在")

    if inline:
        media_type, _ = mimetypes.guess_type(str(resolved))
        return FileResponse(
            path=str(resolved),
            media_type=media_type or "application/octet-stream",
        )

    suffix = resolved.suffix
    name = artifact.document_name or resolved.stem
    filename = name if name.lower().endswith(suffix.lower()) else f"{name}{suffix}"
    return FileResponse(
        path=str(resolved),
        filename=filename,
        media_type="application/octet-stream",
    )
