"""
高风险操作双向审批中心（FR-09 / codex app-server requestApproval）

当 `codex app-server` 发起 `item/commandExecution/requestApproval` 或
`item/fileChange/requestApproval` 请求时，暂停该回合并将审批请求注册到内存 Broker；
前端通过 `GET /api/v1/approvals` 查看，并通过 `POST /api/v1/approvals/{id}/resolve`
提交人工决定（accept / acceptForSession / decline），唤醒对应 Future 继续执行。
"""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import datetime, UTC
from typing import Any

from utils.redact import redact_data

ALLOWED_DECISIONS = {"accept", "acceptForSession", "decline"}


@dataclass
class PendingApproval:
    """一条待人工处理的审批请求。"""

    approval_id: str
    run_id: int
    project_id: int
    task_id: int
    method: str
    params: dict[str, Any]
    created_at: str
    future: asyncio.Future[str] = field(repr=False)

    def to_public(self) -> dict[str, Any]:
        return {
            "approval_id": self.approval_id,
            "run_id": self.run_id,
            "project_id": self.project_id,
            "task_id": self.task_id,
            "method": self.method,
            "params": redact_data(self.params),
            "created_at": self.created_at,
        }


class ApprovalBroker:
    """进程内异步审批队列。"""

    def __init__(self) -> None:
        self._pending: dict[str, PendingApproval] = {}

    def create_request(
        self,
        *,
        run_id: int,
        project_id: int,
        task_id: int,
        method: str,
        params: dict[str, Any] | None = None,
    ) -> tuple[str, asyncio.Future[str]]:
        """注册一条新的待审批请求，返回 (approval_id, decision_future)。"""
        loop = asyncio.get_running_loop()
        approval_id = uuid.uuid4().hex[:12]
        fut: asyncio.Future[str] = loop.create_future()
        item = PendingApproval(
            approval_id=approval_id,
            run_id=run_id,
            project_id=project_id,
            task_id=task_id,
            method=method,
            params=dict(params or {}),
            created_at=datetime.now(UTC).isoformat(),
            future=fut,
        )
        self._pending[approval_id] = item
        return approval_id, fut

    def list_pending(self, project_id: int | None = None) -> list[dict[str, Any]]:
        """列出当前待审批请求（可按项目过滤），已脱敏。"""
        items = list(self._pending.values())
        if project_id is not None:
            items = [x for x in items if x.project_id == project_id]
        items.sort(key=lambda x: x.created_at)
        return [x.to_public() for x in items]

    def resolve(self, approval_id: str, decision: str) -> dict[str, Any]:
        """人工审批决议：accept / acceptForSession / decline。"""
        if decision not in ALLOWED_DECISIONS:
            raise ValueError(f"decision 必须是 {sorted(ALLOWED_DECISIONS)} 之一")
        item = self._pending.pop(approval_id, None)
        if item is None:
            raise LookupError(f"审批请求不存在或已处理: {approval_id}")
        if not item.future.done():
            item.future.set_result(decision)
        payload = item.to_public()
        payload["decision"] = decision
        return payload

    def discard(self, approval_id: str) -> None:
        """超时或异常时静默移除待审批记录。"""
        self._pending.pop(approval_id, None)

    def cancel_for_run(self, run_id: int) -> int:
        """当指定 AgentRun 被取消时，自动以 decline 解除所有挂起审批。"""
        to_cancel = [k for k, v in self._pending.items() if v.run_id == run_id]
        for aid in to_cancel:
            item = self._pending.pop(aid, None)
            if item is not None and not item.future.done():
                item.future.set_result("decline")
        return len(to_cancel)


approval_broker = ApprovalBroker()
