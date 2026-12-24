"""
V0.5 修正设计测试：
- 需求输入（文本 / 文档上传 / 创建项目时附带）
- 阶段验收检查（stage-check 逐项门禁清单）+ 推进/评审
"""

from pathlib import Path


def make_project(client, **kwargs) -> dict:
    payload = {"name": "闭环测试项目", "priority": "normal", **kwargs}
    r = client.post("/api/v1/projects", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


class TestRequirementInput:
    def test_submit_requirement_text(self, client):
        p = make_project(client)
        pid = p["id"]
        r = client.post(f"/api/v1/projects/{pid}/requirement", json={
            "text": "需要一个企业内部管理平台，包含用户管理、权限控制、订单管理。",
        })
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["file_path"] == "docs/requirements/raw/requirement.md"
        ws = Path(p["project_path"])
        assert (ws / "docs/requirements/raw/requirement.md").exists()

        arts = client.get(f"/api/v1/artifacts?project_id={pid}&document_type=requirements").json()
        assert any(a["file_path"] == "docs/requirements/raw/requirement.md" for a in arts)

        events = client.get(f"/api/v1/events?project_id={pid}&event_type=requirement.submitted").json()
        assert len(events) == 1

    def test_submit_empty_text_rejected(self, client):
        p = make_project(client)
        r = client.post(f"/api/v1/projects/{p['id']}/requirement", json={"text": "   "})
        assert r.status_code == 422

    def test_upload_requirement_document(self, client):
        p = make_project(client)
        pid = p["id"]
        r = client.post(
            f"/api/v1/projects/{pid}/requirement/upload",
            files={"file": ("客户需求说明.md", "# 客户需求\n\n做一个官网后台\n".encode("utf-8"), "text/markdown")},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["file_path"].startswith("docs/requirements/raw/")
        ws = Path(p["project_path"])
        saved = ws / body["file_path"]
        assert saved.exists()
        assert "官网后台" in saved.read_text(encoding="utf-8")

        arts = client.get(f"/api/v1/artifacts?project_id={pid}").json()
        assert any(a["file_path"] == body["file_path"] for a in arts)

    def test_create_project_with_requirement_text(self, client):
        p = make_project(client, requirement_text="需求：做一个订单管理系统")
        ws = Path(p["project_path"])
        assert (ws / "docs/requirements/raw/requirement.md").exists()
        arts = client.get(f"/api/v1/artifacts?project_id={p['id']}").json()
        assert any(a["document_type"] == "requirements" for a in arts)


class TestStageCheckAndReview:
    def test_stage_check_initializing(self, client):
        p = make_project(client)
        r = client.get(f"/api/v1/projects/{p['id']}/stage-check")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "initializing"
        assert body["next_states"] == ["requirement_analysis"]
        assert body["target"] == "requirement_analysis"
        assert body["can_advance"] is True
        assert all(c["passed"] for c in body["checks"])

    def test_stage_check_blocked_by_missing_artifact(self, client):
        p = make_project(client)
        pid = p["id"]
        # 推进到需求分析阶段
        assert client.post(f"/api/v1/projects/{pid}/advance").status_code == 200

        body = client.get(f"/api/v1/projects/{pid}/stage-check").json()
        assert body["status"] == "requirement_analysis"
        assert body["target"] == "requirement_review"
        assert body["can_advance"] is False
        failed = [c for c in body["checks"] if not c["passed"]]
        assert failed and "requirements" in failed[0]["condition"]

        # 提交需求文本（登记 requirements 产物）后通过检查
        client.post(f"/api/v1/projects/{pid}/requirement", json={"text": "需求文本"})
        body = client.get(f"/api/v1/projects/{pid}/stage-check").json()
        assert body["can_advance"] is True

    def test_stage_check_review_state(self, client):
        p = make_project(client)
        pid = p["id"]
        client.post(f"/api/v1/projects/{pid}/advance")
        client.post(f"/api/v1/projects/{pid}/requirement", json={"text": "需求文本"})
        client.post(f"/api/v1/projects/{pid}/advance")  # → requirement_review

        body = client.get(f"/api/v1/projects/{pid}/stage-check").json()
        assert body["status"] == "requirement_review"
        assert body["is_review_state"] is True
        # 评审状态下一步是 design，需要人工确认
        assert body["target"] == "design"
        assert body["can_advance"] is False
        assert any(c["condition"] == "已人工确认" and not c["passed"] for c in body["checks"])
