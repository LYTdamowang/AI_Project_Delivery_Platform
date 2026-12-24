"""
V0.4 仪表盘与产物浏览后端支撑接口测试（FR-09）

- GET /projects/{id}/status：项目聚合数据（项目信息 + 统计 + 产物 + 最近事件）
- GET /artifacts/{id}/content：读取产物文件内容（前端 Markdown 渲染用）
"""

from pathlib import Path


def make_project(client, **kwargs) -> dict:
    payload = {"name": "仪表盘项目", "priority": "normal", **kwargs}
    r = client.post("/api/v1/projects", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


class TestProjectStatus:
    def test_status_aggregates_data(self, client):
        p = make_project(client)
        pid = p["id"]
        task = client.post("/api/v1/tasks", json={
            "project_id": pid, "name": "开发任务", "task_type": "development",
        }).json()
        client.post(f"/api/v1/agents?task_id={task['id']}&agent_type=dev_agent")
        client.post(f"/api/v1/events?project_id={pid}&event_type=task.created&message=任务创建")
        client.post(
            f"/api/v1/artifacts?project_id={pid}&document_type=requirements"
            f"&document_name=需求规格&file_path=docs/req.md"
        )

        r = client.get(f"/api/v1/projects/{pid}/status")
        assert r.status_code == 200, r.text
        body = r.json()

        assert body["project"]["id"] == pid
        assert body["tasks"]["total"] == 1
        assert body["tasks"]["pending"] == 1
        assert body["agent_runs"]["total"] == 1
        assert len(body["artifacts"]) == 1
        assert body["artifacts"][0]["document_type"] == "requirements"
        assert any(e["event_type"] == "task.created" for e in body["recent_events"])

    def test_status_not_found(self, client):
        r = client.get("/api/v1/projects/999999/status")
        assert r.status_code == 404


class TestProjectsOverview:
    def test_overview_aggregates_per_project(self, client):
        p = make_project(client)
        pid = p["id"]
        ws = Path(p["project_path"])
        (ws / "docs").mkdir(exist_ok=True)
        (ws / "docs" / "req.md").write_text("# 需求\n", encoding="utf-8")
        t = client.post("/api/v1/tasks", json={
            "project_id": pid, "name": "开发任务", "task_type": "development",
        }).json()
        client.post(f"/api/v1/artifacts?project_id={pid}&document_type=requirements"
                    f"&document_name=需求规格&file_path=docs/req.md")
        client.post(f"/api/v1/agents?task_id={t['id']}&agent_type=dev_agent")

        r = client.get("/api/v1/projects/overview")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["total"] == 1
        assert body["page"] == 1
        assert body["page_size"] == 4
        items = body["items"]
        item = next(x for x in items if x["id"] == pid)
        assert item["name"] == "仪表盘项目"
        assert item["task_total"] == 1
        assert item["task_completed"] == 0
        assert item["artifact_count"] == 1
        assert item["agent_run_count"] == 1
        assert item["latest_event"] is not None
        assert item["latest_event"]["event_type"]

    def test_overview_pagination(self, client):
        """首页每页 4 个，多出的分页查看"""
        for i in range(5):
            make_project(client, name=f"分页项目_{i}")

        page1 = client.get("/api/v1/projects/overview").json()
        assert page1["total"] == 5
        assert page1["total_pages"] == 2
        assert len(page1["items"]) == 4

        page2 = client.get("/api/v1/projects/overview?page=2").json()
        assert len(page2["items"]) == 1
        assert page2["page"] == 2

        # 两页合起来覆盖全部项目且不重复
        ids = [x["id"] for x in page1["items"]] + [x["id"] for x in page2["items"]]
        assert len(set(ids)) == 5


class TestArtifactContent:
    def test_content_exists(self, client):
        p = make_project(client)
        pid = p["id"]
        ws = Path(p["project_path"])
        (ws / "docs").mkdir(exist_ok=True)
        (ws / "docs" / "req.md").write_text("# 需求规格\n\n- 功能 A\n", encoding="utf-8")

        art = client.post(
            f"/api/v1/artifacts?project_id={pid}&document_type=requirements"
            f"&document_name=需求规格&file_path=docs/req.md"
        ).json()

        r = client.get(f"/api/v1/artifacts/{art['id']}/content")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["exists"] is True
        assert "需求规格" in body["content"]
        assert body["resolved_path"]

    def test_content_missing_file(self, client):
        p = make_project(client)
        art = client.post(
            f"/api/v1/artifacts?project_id={p['id']}&document_type=requirements"
            f"&document_name=不存在的文档&file_path=docs/nope.md"
        ).json()
        r = client.get(f"/api/v1/artifacts/{art['id']}/content")
        assert r.status_code == 200
        body = r.json()
        assert body["exists"] is False
        assert body["content"] is None

    def test_content_not_found(self, client):
        r = client.get("/api/v1/artifacts/999999/content")
        assert r.status_code == 404

    def test_download_artifact_file(self, client):
        """前端「下载源文件」按钮：下载接口返回文件内容 + attachment 头"""
        p = make_project(client)
        ws = Path(p["project_path"])
        (ws / "docs").mkdir(exist_ok=True)
        (ws / "docs" / "req.md").write_bytes("# 需求\n".encode("utf-8"))
        art = client.post(
            f"/api/v1/artifacts?project_id={p['id']}&document_type=requirements"
            f"&document_name=需求规格&file_path=docs/req.md"
        ).json()

        r = client.get(f"/api/v1/artifacts/{art['id']}/download")
        assert r.status_code == 200
        assert r.content.decode("utf-8") == "# 需求\n"
        assert "attachment" in r.headers["content-disposition"]
        assert ".md" in r.headers["content-disposition"]

    def test_download_missing_file(self, client):
        p = make_project(client)
        art = client.post(
            f"/api/v1/artifacts?project_id={p['id']}&document_type=requirements"
            f"&document_name=不存在的文档&file_path=docs/nope.md"
        ).json()
        r = client.get(f"/api/v1/artifacts/{art['id']}/download")
        assert r.status_code == 404
