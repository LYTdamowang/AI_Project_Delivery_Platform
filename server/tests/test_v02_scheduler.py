"""
V0.2 任务 DAG 调度器测试（FR-02）

覆盖：就绪判定（依赖未完成不启动）、并发上限、成功执行、重试与熔断、QUOTA_HIT 等待。
"""

import pytest

from api import scheduler as scheduler_api
from core.config import settings
from core.interfaces import ExecutionResult, ExecutionStatus
from executors import MockExecutor


def make_project(client, **kwargs) -> dict:
    payload = {"name": "调度测试项目", "priority": "normal", **kwargs}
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
    """调度器使用 MockExecutor，放宽并发便于测试"""
    monkeypatch.setattr(settings, "codex_executor", "mock")
    monkeypatch.setattr(settings, "codex_max_concurrency", 5)
    monkeypatch.setattr(settings, "max_concurrent_tasks", 5)
    monkeypatch.setattr(settings, "max_retry_count", 3)


class TestDagScheduling:
    def test_dependencies_respected(self, client, mock_mode):
        """AC-02-2：无依赖且文件范围不相交的任务并行；有依赖任务在依赖完成前不启动"""
        p = make_project(client)
        pid = p["id"]
        a = make_task(client, pid, name="任务A", files_scope=["src/a/"])
        b = make_task(client, pid, name="任务B", files_scope=["src/b/"])
        c = make_task(client, pid, name="任务C", depends_on=[a["id"], b["id"]])

        started = tick(client, pid)
        assert set(started) == {a["id"], b["id"]}, "只应启动无依赖的 A、B"
        assert c["id"] not in started

        # A、B 已完成，C 仍 pending
        tasks = {t["id"]: t for t in client.get(f"/api/v1/tasks?project_id={pid}").json()}
        assert tasks[a["id"]]["status"] == "completed"
        assert tasks[b["id"]]["status"] == "completed"
        assert tasks[c["id"]]["status"] == "pending"

        # 下一轮 tick 启动 C
        started = tick(client, pid)
        assert started == [c["id"]]
        tasks = {t["id"]: t for t in client.get(f"/api/v1/tasks?project_id={pid}").json()}
        assert tasks[c["id"]]["status"] == "completed"

    def test_concurrency_limit(self, client, mock_mode, monkeypatch):
        """并发上限：codex_max_concurrency=1 时每轮只启动 1 个任务"""
        monkeypatch.setattr(settings, "codex_max_concurrency", 1)
        p = make_project(client)
        pid = p["id"]
        t1 = make_task(client, pid, name="T1")
        t2 = make_task(client, pid, name="T2")

        started = tick(client, pid)
        assert len(started) == 1
        started2 = tick(client, pid)
        assert len(started2) == 1
        assert {started[0], started2[0]} == {t1["id"], t2["id"]}

    def test_success_records_agent_run_and_events(self, client, mock_mode):
        p = make_project(client)
        pid = p["id"]
        t = make_task(client, pid, name="开发任务", task_type="development")

        tick(client, pid)

        runs = client.get(f"/api/v1/agents?task_id={t['id']}").json()
        assert len(runs) == 1
        assert runs[0]["status"] == "completed"
        assert runs[0]["agent_type"] == "dev_agent"

        events = client.get(f"/api/v1/events?project_id={pid}").json()
        types = {e["event_type"] for e in events}
        for expected in ("task.started", "agent.started", "agent.completed", "task.completed"):
            assert expected in types, f"缺少事件 {expected}"


class TestRetryAndCircuitBreaker:
    def test_retry_then_circuit_break(self, client, mock_mode, monkeypatch):
        """AC-02-3：失败重试达到上限后熔断，不会无限循环"""
        monkeypatch.setattr(settings, "max_retry_count", 2)
        failing = MockExecutor(
            result_factory=lambda ctx: ExecutionResult(
                status=ExecutionStatus.FAILED, output="", error_message="boom",
            )
        )
        monkeypatch.setattr(scheduler_api, "get_executor", lambda name: failing)

        p = make_project(client)
        pid = p["id"]
        t = make_task(client, pid, name="会失败的任务")

        tick(client, pid)  # 第 1 次失败 → pending（可重试）
        tasks = {x["id"]: x for x in client.get(f"/api/v1/tasks?project_id={pid}").json()}
        assert tasks[t["id"]]["status"] == "pending"

        tick(client, pid)  # 第 2 次失败 → 达到上限 → failed + 熔断
        tasks = {x["id"]: x for x in client.get(f"/api/v1/tasks?project_id={pid}").json()}
        assert tasks[t["id"]]["status"] == "failed"

        events = client.get(f"/api/v1/events?project_id={pid}").json()
        types = [e["event_type"] for e in events]
        assert "agent.retrying" in types
        assert "task.circuit_broken" in types
        assert types.count("agent.failed") == 2

        # 熔断后不再被调度
        assert tick(client, pid) == []

    def test_quota_hit_requeues_without_failure(self, client, mock_mode, monkeypatch):
        """ADR-003：QUOTA_HIT 时任务回到 pending，不计失败、不消耗重试次数"""
        quota_exec = MockExecutor(
            result_factory=lambda ctx: ExecutionResult(
                status=ExecutionStatus.QUOTA_HIT, output="", error_message="",
            )
        )
        monkeypatch.setattr(scheduler_api, "get_executor", lambda name: quota_exec)
        monkeypatch.setattr(settings, "max_retry_count", 1)

        p = make_project(client)
        pid = p["id"]
        t = make_task(client, pid, name="额度任务")

        tick(client, pid)

        tasks = {x["id"]: x for x in client.get(f"/api/v1/tasks?project_id={pid}").json()}
        assert tasks[t["id"]]["status"] == "pending"
        runs = client.get(f"/api/v1/agents?task_id={t['id']}").json()
        assert runs[0]["status"] == "waiting"

        events = client.get(f"/api/v1/events?project_id={pid}&event_type=quota.hit").json()
        assert len(events) == 1
        assert events[0]["severity"] == "warning"
        # 未触发熔断
        assert client.get(f"/api/v1/events?project_id={pid}&event_type=task.circuit_broken").json() == []
