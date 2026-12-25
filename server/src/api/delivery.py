"""
阶段报告与交付包 API（FR-08 AC-08-1）
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.database import get_db
from services.delivery import DeliveryService

router = APIRouter()


@router.post("/{project_id}/stage-report")
def generate_stage_report(
    project_id: int,
    stage: str | None = None,
    db: Session = Depends(get_db),
):
    """生成标准化阶段报告 stage-report-<stage>.md 并登记产物。"""
    service = DeliveryService(db)
    try:
        return service.generate_stage_report(project_id, stage=stage)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.post("/{project_id}/delivery-package")
def generate_delivery_package(project_id: int, db: Session = Depends(get_db)):
    """生成项目交付三件套（交付说明/覆盖矩阵/验收报告）与 Zip 交付包。"""
    service = DeliveryService(db)
    try:
        return service.generate_delivery_package(project_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
