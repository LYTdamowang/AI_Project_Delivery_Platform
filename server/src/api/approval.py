"""
高风险操作审批 API（FR-09 / codex app-server 双向审批）
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.database import get_db
from models.database import Event
from services.approvals import approval_broker
from utils.redact import redact_data

router = APIRouter()


class ApprovalResolvePayload(BaseModel):
    decision: str  # accept | acceptForSession | decline


@router.get("")
def list_approvals(project_id: int | None = None):
    """列出待人工审批的高风险操作请求（可按 project_id 过滤）。"""
    return approval_broker.list_pending(project_id=project_id)


@router.post("/{approval_id}/resolve")
def resolve_approval(
    approval_id: str,
    payload: ApprovalResolvePayload,
    db: Session = Depends(get_db),
):
    """提交人工审批决定（accept / acceptForSession / decline），唤醒暂停中的回合。"""
    try:
        resolved = approval_broker.resolve(approval_id, payload.decision)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    if resolved["project_id"] > 0:
        db.add(Event(
            project_id=resolved["project_id"],
            task_id=resolved["task_id"] if resolved["task_id"] > 0 else None,
            agent_run_id=resolved["run_id"] if resolved["run_id"] > 0 else None,
            event_type="approval.resolved",
            severity="info",
            message=f"审批完成（{resolved['decision']}）：{resolved['method']}",
            details=redact_data({
                "approval_id": approval_id,
                "method": resolved["method"],
                "decision": resolved["decision"],
            }),
            context={},
        ))
        db.commit()

    return resolved
