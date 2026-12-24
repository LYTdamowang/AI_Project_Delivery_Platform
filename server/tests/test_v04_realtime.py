"""
V0.4-03 实时事件流（SSE / WebSocket）与 V0.4-04 暂停/恢复/取消 测试（FR-09）
"""

import json

from core.config import settings


def make_project(client, **kwargs) -> dict:
    payload = {"name": "实时事件项目", "priority": "normal", **kwargs}
    r = client.post("/api/v1/projects", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def make_task(client, project_id: int, **kwargs) -> dict:
    payload = {"project_id": project_id, "name": "任务", "task_type": "development", **kwargs}
    r = client.post("/api/v1/tasks", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


class TestSseStream:
    def test_sse_once_returns_events(self, client):
        p = make_project(client)
        pid = p["id"]
        client.post(f"/api/v1/events?project_id={pid}&event_type=probe.event&message=hello")

        r = client.get(f"/api/v1/stream/events?project_id={pid}&after_id=0&once=true")
        assert r.status_code == 200
        assert "text/event-stream" in r.headers["content-type"]

        data_lines = [ln[len("data: "):] for ln in r.text.splitlines() if ln.startswith("data: ")]
        events = [json.loads(x) for x in data_lines]
        assert any(e["event_type"] == "probe.event" for e in events)

    def test_sse_after_id_filters_old_events(self, client):
        p = make_project(client)
        pid = p["id"]
        events = client.get(f"/api/v1/events?project_id={pid}").json()
        max_id = max(e["id"] for e in events)

        r = client.get(f"/api/v1/stream/events?project_id={pid}&after_id={max_id}&once=true")
        data_lines = [ln for ln in r.text.splitlines() if ln.startswith("data: ")]
        assert data_lines == []


class TestWebSocketStream:
    def test_ws_streams_events(self, client):
        p = make_project(client)
        pid = p["id"]

        with client.websocket_connect(f"/api/v1/ws/events?project_id={pid}&after_id=0") as ws:
            data = ws.receive_json()
            assert data["project_id"] == pid
            assert data["event_type"] in ("project.created", "workspace.initialized")


class TestTaskControls:
    def test_pause_resume_cancel(self, client):
        p = make_project(client)
        t = make_task(client, p["id"])

        r = client.post(f"/api/v1/tasks/{t['id']}/pause")
        assert r.status_code == 200 and r.json()["status"] == "paused"
        # 已暂停不能再暂停
        assert client.post(f"/api/v1/tasks/{t['id']}/pause").status_code == 409

        r = client.post(f"/api/v1/tasks/{t['id']}/resume")
        assert r.status_code == 200 and r.json()["status"] == "pending"
        # 非 paused 不能 resume
        assert client.post(f"/api/v1/tasks/{t['id']}/resume").status_code == 409

        r = client.post(f"/api/v1/tasks/{t['id']}/cancel")
        assert r.status_code == 200 and r.json()["status"] == "cancelled"
        # 终态不能再次取消
        assert client.post(f"/api/v1/tasks/{t['id']}/cancel").status_code == 409

        types = {e["event_type"] for e in client.get(f"/api/v1/events?project_id={p['id']}").json()}
        assert {"task.paused", "task.resumed", "task.cancelled"} <= types

    def test_paused_task_not_scheduled(self, client, monkeypatch):
        monkeypatch.setattr(settings, "codex_executor", "mock")
        monkeypatch.setattr(settings, "codex_max_concurrency", 5)
        monkeypatch.setattr(settings, "max_concurrent_tasks", 5)
        p = make_project(client)
        t = make_task(client, p["id"], name="暂停的任务")
        client.post(f"/api/v1/tasks/{t['id']}/pause")

        r = client.post(f"/api/v1/scheduler/{p['id']}/tick")
        assert r.status_code == 200
        assert r.json()["started_task_ids"] == []

        # 恢复后可以正常被调度
        client.post(f"/api/v1/tasks/{t['id']}/resume")
        r = client.post(f"/api/v1/scheduler/{p['id']}/tick")
        assert r.json()["started_task_ids"] == [t["id"]]


class TestAgentRunCancel:
    def test_cancel_agent_run(self, client):
        p = make_project(client)
        t = make_task(client, p["id"])
        run = client.post(f"/api/v1/agents?task_id={t['id']}&agent_type=dev_agent").json()

        r = client.post(f"/api/v1/agents/{run['id']}/cancel")
        assert r.status_code == 200
        assert r.json()["status"] == "cancelled"

        # 终态不能再次取消
        assert client.post(f"/api/v1/agents/{run['id']}/cancel").status_code == 409

        events = client.get(f"/api/v1/events?project_id={p['id']}&event_type=agent.cancelled").json()
        assert len(events) == 1
