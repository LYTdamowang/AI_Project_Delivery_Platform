"""
实时事件流 API（V0.4-03，FR-09）

- WS  /ws/events?project_id=&after_id=0      WebSocket 推送新增事件
- GET /stream/events?project_id=&after_id=0&once=false   SSE 事件流（前端 EventSource）

每次轮询通过短生命周期 DB 会话在线程池读取增量事件，避免长连接占用数据库连接池或阻塞事件循环。
"""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse

from core.database import get_db
from models.database import Event

router = APIRouter()

_POLL_INTERVAL = 0.5  # 秒
_SHUTTING_DOWN = False


def reset_stream_shutdown() -> None:
    """服务启动时重置 SSE/WS 关闭标记。"""
    global _SHUTTING_DOWN
    _SHUTTING_DOWN = False


def signal_stream_shutdown() -> None:
    """通知所有活跃 SSE/WS 连接立即退出，避免 uvicorn --reload 挂死。"""
    global _SHUTTING_DOWN
    _SHUTTING_DOWN = True


async def _sleep_or_shutdown(seconds: float) -> None:
    """短步长休眠，确保服务关闭时 0.2s 内响应退出。"""
    deadline = asyncio.get_running_loop().time() + seconds
    while not _SHUTTING_DOWN:
        remain = deadline - asyncio.get_running_loop().time()
        if remain <= 0:
            return
        await asyncio.sleep(min(0.2, remain))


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


def _fetch_new_events_short(db_provider, project_id: int, after_id: int) -> list[dict]:
    """短生命周期会话读取 id > after_id 的新事件（升序），用完立即释放连接。"""
    gen = db_provider()
    db = next(gen)
    try:
        rows = (
            db.query(Event)
            .filter(Event.project_id == project_id, Event.id > after_id)
            .order_by(Event.id)
            .all()
        )
        return [_event_dict(e) for e in rows]
    finally:
        try:
            gen.close()
        except Exception:  # noqa: BLE001
            pass


def _get_db_provider(app):
    """兼容测试中的 dependency_overrides[get_db]。"""
    return app.dependency_overrides.get(get_db, get_db)


@router.websocket("/ws/events")
async def ws_events(
    ws: WebSocket,
    project_id: int,
    after_id: int = 0,
):
    """WebSocket 实时事件流：连接后推送 id > after_id 的事件，之后按短会话轮询新增。"""
    await ws.accept()
    db_provider = _get_db_provider(ws.app)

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
        while not stop.is_set() and not _SHUTTING_DOWN:
            payloads = await asyncio.to_thread(_fetch_new_events_short, db_provider, project_id, last_id)
            for payload in payloads:
                last_id = payload["id"]
                await ws.send_json(payload)
            if _SHUTTING_DOWN:
                break
            try:
                await asyncio.wait_for(stop.wait(), timeout=min(_POLL_INTERVAL, 0.25))
            except asyncio.TimeoutError:
                pass
    except (WebSocketDisconnect, asyncio.CancelledError):
        pass
    finally:
        watcher.cancel()


@router.get("/stream/events")
async def sse_events(
    request: Request,
    project_id: int,
    after_id: int = 0,
    once: bool = False,
):
    """SSE 事件流（EventSource）。once=true 时推送当前增量后结束（测试/一次性拉取用）。"""
    # 在请求时解析依赖覆盖（避免把 Session 绑死到整个长连接生命周期）
    from main import app as current_app

    db_provider = _get_db_provider(current_app)

    async def generator():
        last_id = after_id
        try:
            while not _SHUTTING_DOWN:
                if not once and await request.is_disconnected():
                    return
                payloads = await asyncio.to_thread(
                    _fetch_new_events_short, db_provider, project_id, last_id
                )
                for p in payloads:
                    last_id = p["id"]
                    yield f"id: {p['id']}\ndata: {json.dumps(p, ensure_ascii=False)}\n\n"
                if once:
                    return
                if not payloads:
                    yield ": keepalive\n\n"
                await _sleep_or_shutdown(1.0)
        except asyncio.CancelledError:
            return

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
