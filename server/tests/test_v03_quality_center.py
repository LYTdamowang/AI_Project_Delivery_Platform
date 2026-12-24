"""
V0.3-04 QualityCenter 测试（FR-07：按已验证 Adapter 执行 build/test/lint，写事件与产物）
"""

import sys

from core.database import get_db
from main import app
from models.database import TechnologyAdapter


def py_cmd(code: str) -> str:
    return f'"{sys.executable}" -c "{code}"'


def make_project(client, **kwargs) -> dict:
    payload = {"name": "质量中心项目", "priority": "normal", **kwargs}
    r = client.post("/api/v1/projects", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def make_adapter(client, **overrides) -> dict:
    payload = {
        "name": "py-quality",
        "technology_type": "backend",
        "languages": ["python"],
        "environment_tools": [],
        "build_command": py_cmd("print('build ok')"),
        "test_command": py_cmd("print('2 passed')"),
        "lint_command": py_cmd("print('lint ok')"),
    }
    payload.update(overrides)
    r = client.post("/api/v1/adapters", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def verify(client, adapter_id: int, workspace: str) -> None:
    r = client.post(
        f"/api/v1/adapters/{adapter_id}/verify",
        params={"workspace_path": workspace},
    )
    assert r.status_code == 200, r.text
    assert r.json()["verified"] is True, r.text


def link_component(client, project_id: int, adapter_id: int) -> None:
    r = client.post("/api/v1/components", json={
        "project_id": project_id, "name": "backend", "adapter_id": adapter_id,
    })
    assert r.status_code == 201, r.text


def mark_verified(adapter_id: int) -> None:
    """绕过验证流程直接标记为已验证（仅用于构造失败场景）"""
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        row = db.get(TechnologyAdapter, adapter_id)
        row.is_verified = True
        db.commit()
    finally:
        db.close()
        gen.close()


class TestQualityCenter:
    def test_run_quality_success(self, client):
        p = make_project(client)
        pid = p["id"]
        a = make_adapter(client)
        verify(client, a["id"], p["project_path"])
        link_component(client, pid, a["id"])

        r = client.post(f"/api/v1/projects/{pid}/quality/run")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["passed"] is True
        assert [x["runner"] for x in body["results"]] == ["build", "test", "lint"]

        events = client.get(f"/api/v1/events?project_id={pid}").json()
        types = {e["event_type"] for e in events}
        for expected in ("build.started", "build.passed", "test.started", "test.passed", "lint.completed"):
            assert expected in types, f"缺少事件 {expected}"

        # 测试通过 → 登记 test_report 产物（供阶段门禁使用）
        artifacts = client.get(
            f"/api/v1/artifacts?project_id={pid}&document_type=test_report"
        ).json()
        assert len(artifacts) == 1

    def test_build_failure_stops_flow(self, client):
        p = make_project(client)
        pid = p["id"]
        a = make_adapter(client, build_command=py_cmd("import sys; sys.exit(1)"))
        mark_verified(a["id"])
        link_component(client, pid, a["id"])

        r = client.post(f"/api/v1/projects/{pid}/quality/run")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["passed"] is False
        assert [x["runner"] for x in body["results"]] == ["build"]

        types = {e["event_type"] for e in client.get(f"/api/v1/events?project_id={pid}").json()}
        assert "build.failed" in types
        assert "test.started" not in types, "构建失败后不应继续测试"

    def test_test_failure_no_report_artifact(self, client):
        p = make_project(client)
        pid = p["id"]
        a = make_adapter(client, test_command=py_cmd("import sys; sys.exit(1)"))
        mark_verified(a["id"])
        link_component(client, pid, a["id"])

        body = client.post(f"/api/v1/projects/{pid}/quality/run").json()
        assert body["passed"] is False

        types = {e["event_type"] for e in client.get(f"/api/v1/events?project_id={pid}").json()}
        assert "test.failed" in types
        artifacts = client.get(
            f"/api/v1/artifacts?project_id={pid}&document_type=test_report"
        ).json()
        assert artifacts == [], "测试失败不应登记 test_report 产物"

    def test_unverified_adapter_rejected(self, client):
        """AC-05-1：未验证的 Adapter 不能用于质量检查"""
        p = make_project(client)
        a = make_adapter(client)
        link_component(client, p["id"], a["id"])

        r = client.post(f"/api/v1/projects/{p['id']}/quality/run")
        assert r.status_code == 409
        assert "未通过验证" in r.json()["detail"]

    def test_no_adapter_rejected(self, client):
        p = make_project(client)
        r = client.post(f"/api/v1/projects/{p['id']}/quality/run")
        assert r.status_code == 409
        assert "未关联 Adapter" in r.json()["detail"]

    def test_project_not_found(self, client):
        r = client.post("/api/v1/projects/999999/quality/run")
        assert r.status_code == 404
