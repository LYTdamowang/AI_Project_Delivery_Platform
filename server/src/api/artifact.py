"""
文档产物记录 API（对应 FR-08）
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.database import get_db
from models.database import DocumentArtifact
from schemas import DocumentArtifactResponse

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
