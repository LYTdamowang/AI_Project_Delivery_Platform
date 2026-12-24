"""
V0.1 集成测试 — 覆盖 FR-01、FR-03（部分）、FR-09 验收标准
运行方式：在 server/ 目录下执行
  PYTHONPATH=src .venv/Scripts/pytest tests/ -v --tb=short
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

import pytest
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


# ─── 辅助 ───────────────────────────────────────────────────────────────────

def make_project(**kwargs) -> dict:
    payload = {"name": "测试项目", "priority": "normal", **kwargs}
    r = client.post("/api/v1/projects", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def make_task(project_id: int, **kwargs) -> dict:
    payload = {"project_id": project_id, "name": "任务", "task_type": "requirement_analysis", **kwargs}
    r = client.post("/api/v1/tasks", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def make_run(task_id: int, agent_type: str = "requirement_agent") -> dict:
    r = client.post(f"/api/v1/agents?task_id={task_id}&agent_type={agent_type}")
    assert r.status_code == 201, r.text
    return r.json()


def make_event(project_id: int, event_type: str, **kwargs) -> dict:
    params = {"project_id": project_id, "event_type": event_type, **kwargs}
    r = client.post("/api/v1/events", params=params)
    assert r.status_code == 201, r.text
    return r.json()


# ─── FR-01 项目管理中心 ──────────────────────────────────────────────────────

class TestProjectManagement:
    """FR-01：项目创建、查询、更新、删除"""

    def test_create_project_minimal(self):
        """最小字段创建项目"""
        p = make_project(name="最小项目")
        assert p["id"] > 0
        assert p["status"] == "initializing"
        assert p["priority"] == "normal"

    def test_create_project_full(self):
        """带全部字段创建项目"""
        p = make_project(
            name="完整项目",
            customer="客户A",
            priority="high",
            description="项目描述",
            technology_type="web",
        )
        assert p["customer"] == "客户A"
        assert p["priority"] == "high"
        assert p["technology_type"] == "web"

    def test_get_project(self):
        p = make_project(name="查询项目")
        r = client.get(f"/api/v1/projects/{p['id']}")
        assert r.status_code == 200
        assert r.json()["name"] == "查询项目"

    def test_get_project_not_found(self):
        r = client.get("/api/v1/projects/999999")
        assert r.status_code == 404

    def test_update_project_status(self):
        p = make_project(name="状态更新项目")
        r = client.patch(f"/api/v1/projects/{p['id']}", json={"status": "requirement_analysis"})
        assert r.status_code == 200
        assert r.json()["status"] == "requirement_analysis"

    def test_update_project_priority(self):
        p = make_project(name="优先级项目")
        r = client.patch(f"/api/v1/projects/{p['id']}", json={"priority": "critical"})
        assert r.status_code == 200
        assert r.json()["priority"] == "critical"

    def test_delete_project(self):
        p = make_project(name="删除项目")
        r = client.delete(f"/api/v1/projects/{p['id']}")
        assert r.status_code == 200
        r2 = client.get(f"/api/v1/projects/{p['id']}")
        assert r2.status_code == 404

    def test_ac_01_1_concurrent_projects(self):
        """AC-01-1：可同时存在并查看至少 10 个进行中项目"""
        ids = []
        for i in range(10):
            p = make_project(name=f"并发项目_{i}")
            ids.append(p["id"])
        r = client.get("/api/v1/projects")
        assert r.status_code == 200
        existing = {p["id"] for p in r.json()}
        assert all(pid in existing for pid in ids), "10 个项目应全部可查"


# ─── 任务管理 ─────────────────────────────────────────────────────────────────

class TestTaskManagement:
    """任务创建与查询"""

    def test_create_task(self):
        p = make_project(name="任务项目")
        t = make_task(p["id"], name="需求分析任务", task_type="requirement_analysis")
        assert t["project_id"] == p["id"]
        assert t["status"] == "pending"
        assert t["task_type"] == "requirement_analysis"

    def test_list_tasks_by_project(self):
        p = make_project(name="多任务项目")
        make_task(p["id"], name="任务1")
        make_task(p["id"], name="任务2")
        r = client.get(f"/api/v1/tasks?project_id={p['id']}")
        assert r.status_code == 200
        assert len(r.json()) == 2

    def test_task_not_found(self):
        r = client.get("/api/v1/tasks/999999")
        assert r.status_code == 404

    def test_task_with_dependencies(self):
        p = make_project(name="依赖项目")
        t1 = make_task(p["id"], name="任务A")
        t2 = make_task(p["id"], name="任务B", depends_on=[t1["id"]])
        assert t1["id"] in (t2["depends_on"] or [])


# ─── FR-03 Agent Run ──────────────────────────────────────────────────────────

class TestAgentRun:
    """AC-03-1：同一 Task 执行 3 次产生 3 条 AgentRun"""

    def test_ac_03_1_multiple_runs_same_task(self):
        """AC-03-1：同一 Task 可产生多条 AgentRun"""
        p = make_project(name="多Run项目")
        t = make_task(p["id"])
        r1 = make_run(t["id"])
        r2 = make_run(t["id"], agent_type="requirement_agent")
        r3 = make_run(t["id"], agent_type="requirement_agent")
        assert len({r1["id"], r2["id"], r3["id"]}) == 3
        r = client.get(f"/api/v1/agents?task_id={t['id']}")
        assert r.status_code == 200
        assert len(r.json()) == 3

    def test_run_has_pending_status(self):
        p = make_project(name="状态项目")
        t = make_task(p["id"])
        run = make_run(t["id"])
        assert run["status"] == "pending"

    def test_run_nonexistent_task(self):
        r = client.post("/api/v1/agents?task_id=999999&agent_type=dev_agent")
        assert r.status_code == 404


# ─── FR-09 事件系统 ───────────────────────────────────────────────────────────

class TestEventSystem:
    """AC-09-1：任意 AgentRun 都可以回放完整事件序列"""

    def test_ac_09_1_event_replay(self):
        """AC-09-1：按 agent_run_id 过滤可取回该 Run 的全部事件"""
        p = make_project(name="事件回放项目")
        t = make_task(p["id"])
        run = make_run(t["id"])
        rid = run["id"]

        events = [
            ("agent.started",   "Agent 启动"),
            ("tool.called",     "读取需求文件"),
            ("command.executed","生成需求文档"),
            ("agent.completed", "Agent 完成"),
        ]
        for ev_type, msg in events:
            make_event(p["id"], ev_type, message=msg, task_id=t["id"], agent_run_id=rid)

        r = client.get(f"/api/v1/events?agent_run_id={rid}")
        assert r.status_code == 200
        assert len(r.json()) == len(events), f"预期 {len(events)} 条，实际 {len(r.json())} 条"

    def test_event_filter_by_type(self):
        p = make_project(name="过滤事件项目")
        make_event(p["id"], "task.created")
        make_event(p["id"], "task.created")
        make_event(p["id"], "agent.started")
        r = client.get(f"/api/v1/events?project_id={p['id']}&event_type=task.created")
        assert r.status_code == 200
        assert all(e["event_type"] == "task.created" for e in r.json())
        assert len(r.json()) >= 2

    def test_event_severity(self):
        p = make_project(name="严重级别项目")
        e = make_event(p["id"], "test.failed", severity="error")
        assert e["severity"] == "error"


# ─── 健康检查 ─────────────────────────────────────────────────────────────────

def test_health_check():
    """服务健康检查"""
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"
