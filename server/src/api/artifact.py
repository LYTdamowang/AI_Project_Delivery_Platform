"""
文档产物记录 API（对应 FR-08）
"""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from core.database import get_db
from models.database import DocumentArtifact, Project
from schemas import DocumentArtifactResponse

router = APIRouter()


def _resolve_artifact_path(db: Session, artifact: DocumentArtifact) -> Path | None:
    """解析产物文件路径：绝对路径 / 相对项目工作区 / 相对当前目录"""
    project = db.get(Project, artifact.project_id)
    raw = Path(artifact.file_path or "")
    candidates: list[Path] = []
    if raw.is_absolute():
        candidates.append(raw)
    else:
        if project is not None and project.project_path:
            candidates.append(Path(project.project_path) / raw)
        candidates.append(raw)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None

router = APIRouter()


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
def download_artifact(artifact_id: int, db: Session = Depends(get_db)):
    """下载产物源文件（前端「下载源文件」按钮用，V0.4）"""
    artifact = db.get(DocumentArtifact, artifact_id)
    if artifact is None:
        raise HTTPException(status_code=404, detail="产物记录不存在")

    resolved = _resolve_artifact_path(db, artifact)
    if resolved is None:
        raise HTTPException(status_code=404, detail="产物文件不存在")

    suffix = resolved.suffix
    name = artifact.document_name or resolved.stem
    filename = name if name.lower().endswith(suffix.lower()) else f"{name}{suffix}"
    return FileResponse(
        path=str(resolved),
        filename=filename,
        media_type="application/octet-stream",
    )
