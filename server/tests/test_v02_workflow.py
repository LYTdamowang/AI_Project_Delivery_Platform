"""
V0.2 阶段状态机与门禁测试（FR-02）

覆盖：状态迁移合法性、门禁检查（产物/工作区/人工确认）、评审通过/打回、取消。
"""

import pytest

from workflow.state_machine import can_transition, forward_states, next_states


def make_project(client, **kwargs) -> dict:
    payload = {"name": "流程测试项目", "priority": "normal", **kwargs}
    r = client.post("/api/v1/projects", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def add_artifact(client, project_id: int, doc_type: str) -> dict:
    r = client.post(
        f"/api/v1/artifacts?project_id={project_id}"
        f"&document_type={doc_type}&document_name=doc&file_path=docs/{doc_type}.md"
    )
    assert r.status_code == 201, r.text
    return r.json()


def advance(client, project_id: int, target: str | None = None):
    params = {"target": target} if target else {}
    return client.post(f"/api/v1/projects/{project_id}/advance", params=params)


class TestStateMachineUnit:
    def test_allowed_and_forbidden_transitions(self):
        assert can_transition("initializing", "requirement_analysis") is True
        assert can_transition("initializing", "design") is False
        assert can_transition("testing", "fixing") is True
        assert can_transition("completed", "cancelled") is False
        assert forward_states("testing") == {"delivering", "fixing"}
        assert "cancelled" in next_states("developing")


class TestWorkflowAdvance:
    def test_full_happy_path(self, client):
        """完整流程：init → 需求 → 评审 → 设计 → 评审 → 原型 → 开发 → 测试 → 交付 → 完成"""
        p = make_project(client)
        pid = p["id"]

        # initializing → requirement_analysis（门禁：工作区已存在）
        r = advance(client, pid)
        assert r.status_code == 200 and r.json()["status"] == "requirement_analysis"

        # 缺 requirements 产物 → 门禁失败
        r = advance(client, pid)
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "GATE_CHECK_FAILED"
        assert any("requirements" in m for m in r.json()["detail"]["missing"])

        # 补产物 → 进入评审
        add_artifact(client, pid, "requirements")
        r = advance(client, pid)
        assert r.status_code == 200 and r.json()["status"] == "requirement_review"
        assert r.json()["needs_human_review"] is True

        # 人工确认 → design
        r = client.post(f"/api/v1/projects/{pid}/review", params={"approved": True})
        assert r.status_code == 200 and r.json()["status"] == "design"

        # design 需要 architecture 产物
        assert advance(client, pid).status_code == 409
        add_artifact(client, pid, "architecture")
        r = advance(client, pid)
        assert r.json()["status"] == "design_review"

        # 确认 → prototyping
        r = client.post(f"/api/v1/projects/{pid}/review", params={"approved": True})
        assert r.json()["status"] == "prototyping"

        # prototyping → developing 需要 demo 产物
        assert advance(client, pid).status_code == 409
        add_artifact(client, pid, "demo")
        r = advance(client, pid)
        assert r.json()["status"] == "developing"

        # developing → testing 需要 design 产物
        assert advance(client, pid).status_code == 409
        add_artifact(client, pid, "design")
        r = advance(client, pid)
        assert r.json()["status"] == "testing"

        # testing 有多个下一状态，未指定 target → 409
        r = advance(client, pid)
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "INVALID_STATUS_TRANSITION"

        # testing → fixing 需要 test_report
        assert advance(client, pid, "fixing").status_code == 409
        add_artifact(client, pid, "test_report")
        r = advance(client, pid, "fixing")
        assert r.json()["status"] == "fixing"

        # fixing → testing
        r = advance(client, pid)
        assert r.json()["status"] == "testing"

        # testing → delivering
        r = advance(client, pid, "delivering")
        assert r.json()["status"] == "delivering"

        # delivering → completed 需要 delivery 产物
        assert advance(client, pid).status_code == 409
        add_artifact(client, pid, "delivery")
        r = advance(client, pid)
        assert r.status_code == 200
        assert r.json()["status"] == "completed"
        assert r.json()["completed_at"] is not None

        # 终态不可再推进
        r = advance(client, pid)
        assert r.status_code == 409

    def test_gate_blocked_event_recorded(self, client):
        p = make_project(client)
        pid = p["id"]
        advance(client, pid)  # → requirement_analysis
        advance(client, pid)  # 缺 requirements → 409

        r = client.get(f"/api/v1/events?project_id={pid}&event_type=project.stage_blocked")
        assert r.status_code == 200
        assert len(r.json()) == 1
        assert r.json()[0]["details"]["missing"]

    def test_review_reject_goes_back(self, client):
        p = make_project(client)
        pid = p["id"]
        advance(client, pid)
        add_artifact(client, pid, "requirements")
        advance(client, pid)  # → requirement_review

        r = client.post(f"/api/v1/projects/{pid}/review", params={"approved": False})
        assert r.status_code == 200
        assert r.json()["status"] == "requirement_analysis"
        assert r.json()["human_reviewed"] is False

    def test_review_not_in_review_state(self, client):
        p = make_project(client)
        r = client.post(f"/api/v1/projects/{p['id']}/review", params={"approved": True})
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "INVALID_STATUS_TRANSITION"

    def test_invalid_transition(self, client):
        p = make_project(client)
        r = advance(client, p["id"], "design")
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "INVALID_STATUS_TRANSITION"

    def test_cancel(self, client):
        p = make_project(client)
        r = client.post(f"/api/v1/projects/{p['id']}/cancel")
        assert r.status_code == 200
        assert r.json()["status"] == "cancelled"
        # 终态不能再取消或推进
        assert client.post(f"/api/v1/projects/{p['id']}/cancel").status_code == 409
        assert advance(client, p["id"]).status_code == 409

    def test_stage_advanced_events(self, client):
        p = make_project(client)
        pid = p["id"]
        advance(client, pid)
        r = client.get(f"/api/v1/events?project_id={pid}&event_type=project.stage_advanced")
        assert r.status_code == 200
        assert len(r.json()) == 1
        assert r.json()[0]["details"]["to"] == "requirement_analysis"
