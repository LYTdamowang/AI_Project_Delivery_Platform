"""
V0.5 任务级模型测试：
- Task 新字段（stage / requires_review / files_scope / acceptance）
- 任务级验收：review → accept / reject（带原因）
- 并行策略：files_scope 不相交才并行，未声明则串行
"""

import pytest

from core.config import settings


def make_project(client, **kwargs) -> dict:
    payload = {"name": "任务模型项目", "priority": "normal", **kwargs}
    r = client.post("/api/v1/projects", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def make_task(client, project_id: int, **kwargs) -> dict:
    payload = {"project_id": project_id, "name": "任务", "task_type": "development", **kwargs}
    r = client.post("/api/v1/tasks", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def tick(client, project_id: int) -> list[int]:
    r = client.post(f"/api/v1/scheduler/{project_id}/tick")
    assert r.status_code == 200, r.text
    return r.json()["started_task_ids"]


@pytest.fixture()
def mock_mode(monkeypatch):
    monkeypatch.setattr(settings, "codex_executor", "mock")
    monkeypatch.setattr(settings, "codex_max_concurrency", 5)
    monkeypatch.setattr(settings, "max_concurrent_tasks", 5)
    monkeypatch.setattr(settings, "max_retry_count", 3)


class TestTaskFields:
    def test_create_task_with_v05_fields(self, client):
        p = make_project(client)
        t = make_task(
            client, p["id"],
            stage="developing",
            requires_review=True,
            files_scope=["src/modules/user/"],
            acceptance=["测试通过"],
        )
        assert t["stage"] == "developing"
        assert t["requires_review"] is True
        assert t["files_scope"] == ["src/modules/user/"]
        assert t["acceptance"] == ["测试通过"]


class TestTaskAcceptance:
    def test_review_required_then_accept(self, client, mock_mode):
        p = make_project(client)
        t = make_task(client, p["id"], requires_review=True)
        tick(client, p["id"])

        task = client.get(f"/api/v1/tasks/{t['id']}").json()
        assert task["status"] == "review"

        types = {e["event_type"] for e in client.get(f"/api/v1/events?project_id={p['id']}").json()}
        assert "task.review_required" in types
        assert "task.completed" not in types

        # 待验收不算 completed：下游任务不会就绪
        t2 = make_task(client, p["id"], name="下游", depends_on=[t["id"]])
        assert tick(client, p["id"]) == []

        # 验收通过 → completed → 下游可调度
        r = client.post(f"/api/v1/tasks/{t['id']}/accept")
        assert r.status_code == 200 and r.json()["status"] == "completed"
        assert tick(client, p["id"]) == [t2["id"]]

    def test_reject_with_reason(self, client, mock_mode):
        p = make_project(client)
        t = make_task(client, p["id"], requires_review=True)
        tick(client, p["id"])

        r = client.post(f"/api/v1/tasks/{t['id']}/reject", json={"reason": "缺少异常场景"})
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "pending"
        assert body["reject_reason"] == "缺少异常场景"

        events = client.get(f"/api/v1/events?project_id={p['id']}&event_type=task.rejected").json()
        assert len(events) == 1
        assert events[0]["details"]["reason"] == "缺少异常场景"

    def test_accept_requires_review_state(self, client, mock_mode):
        p = make_project(client)
        t = make_task(client, p["id"])
        assert client.post(f"/api/v1/tasks/{t['id']}/accept").status_code == 409

    def test_reject_completed_task_requeues(self, client, mock_mode):
        p = make_project(client)
        t = make_task(client, p["id"])
        tick(client, p["id"])
        assert client.get(f"/api/v1/tasks/{t['id']}").json()["status"] == "completed"

        r = client.post(f"/api/v1/tasks/{t['id']}/reject", json={"reason": "重做"})
        assert r.status_code == 200 and r.json()["status"] == "pending"


class TestParallelPolicy:
    def test_disjoint_scopes_run_in_parallel(self, client, mock_mode):
        p = make_project(client)
        a = make_task(client, p["id"], name="A", files_scope=["src/user/"])
        b = make_task(client, p["id"], name="B", files_scope=["src/auth/"])
        started = tick(client, p["id"])
        assert set(started) == {a["id"], b["id"]}

    def test_overlapping_scopes_not_parallel(self, client, mock_mode):
        p = make_project(client)
        make_task(client, p["id"], name="A", files_scope=["src/shared/"])
        make_task(client, p["id"], name="B", files_scope=["src/shared/"])
        started = tick(client, p["id"])
        assert len(started) == 1

    def test_undeclared_scope_runs_alone(self, client, mock_mode):
        p = make_project(client)
        a = make_task(client, p["id"], name="A")  # 未声明 files_scope
        b = make_task(client, p["id"], name="B", files_scope=["src/auth/"])
        assert tick(client, p["id"]) == [a["id"]]
        # 下一轮 B 才能跑
        assert tick(client, p["id"]) == [b["id"]]
