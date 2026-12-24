"""
自动化质量中心 API（V0.3-04，FR-07）
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.database import get_db
from services.quality_center import QualityCenter, QualityCenterError

router = APIRouter()


@router.post("/projects/{project_id}/quality/run")
def run_quality(project_id: int, db: Session = Depends(get_db)):
    """按项目已验证的 Adapter 执行 build/test/lint，返回结果并写入事件/产物"""
    center = QualityCenter(db)
    try:
        summary = center.run(project_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except QualityCenterError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {
        "project_id": summary.project_id,
        "adapter_id": summary.adapter_id,
        "passed": summary.passed,
        "results": summary.results,
    }
