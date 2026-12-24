"""
实时事件流 API（V0.4-03，FR-09）

- WS  /ws/events?project_id=&after_id=0      WebSocket 推送新增事件
- GET /stream/events?project_id=&after_id=0&once=false   SSE 事件流（前端 EventSource）

事件写入仍走 events 表（V0.1 起的持久化）；本模块按 after_id 轮询数据库，
把新增事件推送给前端。后续 EventBus 异步化后可改为事件驱动。
"""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from core.database import get_db
from models.database import Event

router = APIRouter()

_POLL_INTERVAL = 0.5  # 秒


def _event_dict(e: Event) -> dict:
    return {
        "id": e.id,
        "project_id": e.project_id,
        "task_id": e.task_id,
        "agent_run_id": e.agent_run_id,
        "event_type": e.event_type,
        "severity": e.severity,
        "message": e.message,
        "created_at": e.created_at.isoformat() if e.created_at else None,
    }


def _fetch_new_events(db: Session, project_id: int, after_id: int) -> list[dict]:
    """读取 id > after_id 的新事件（升序）。expire_all 确保看到其他会话的提交。"""
    db.expire_all()
    rows = (
        db.query(Event)
        .filter(Event.project_id == project_id, Event.id > after_id)
        .order_by(Event.id)
        .all()
    )
    return [_event_dict(e) for e in rows]


@router.websocket("/ws/events")
async def ws_events(
    ws: WebSocket,
    project_id: int,
    after_id: int = 0,
    db: Session = Depends(get_db),
):
    """WebSocket 实时事件流：连接后推送 id > after_id 的事件，之后轮询新增。

    同时监听客户端 disconnect，否则客户端断开后服务端循环不会退出。
    """
    await ws.accept()

    stop = asyncio.Event()

    async def _watch_disconnect() -> None:
        try:
            while True:
                message = await ws.receive()
                if message.get("type") == "websocket.disconnect":
                    stop.set()
                    return
        except Exception:  # noqa: BLE001 — 连接异常即视为断开
            stop.set()

    watcher = asyncio.create_task(_watch_disconnect())
    last_id = after_id
    try:
        while not stop.is_set():
            for payload in _fetch_new_events(db, project_id, last_id):
                last_id = payload["id"]
                await ws.send_json(payload)
            try:
                await asyncio.wait_for(stop.wait(), timeout=_POLL_INTERVAL)
            except asyncio.TimeoutError:
                pass
    except WebSocketDisconnect:
        pass
    finally:
        watcher.cancel()


@router.get("/stream/events")
async def sse_events(
    project_id: int,
    after_id: int = 0,
    once: bool = False,
    db: Session = Depends(get_db),
):
    """SSE 事件流（EventSource）。once=true 时推送当前增量后结束（测试/一次性拉取用）"""

    async def generator():
        last_id = after_id
        while True:
            payloads = _fetch_new_events(db, project_id, last_id)
            for p in payloads:
                last_id = p["id"]
                yield f"id: {p['id']}\ndata: {json.dumps(p, ensure_ascii=False)}\n\n"
            if once:
                return
            if not payloads:
                yield ": keepalive\n\n"
            await asyncio.sleep(1.0)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
