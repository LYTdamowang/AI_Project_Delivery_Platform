"""
效果评估指标 API（FR-10）
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.database import get_db
from services.metrics import compute_global_metrics, compute_project_metrics

router = APIRouter()


@router.get("/projects/{project_id}/metrics")
def project_metrics(project_id: int, db: Session = Depends(get_db)):
    """返回单个项目的效果评估指标。"""
    try:
        return compute_project_metrics(db, project_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/metrics/summary")
def global_metrics_summary(db: Session = Depends(get_db)):
    """返回平台全局效果评估指标汇总。"""
    return compute_global_metrics(db)
