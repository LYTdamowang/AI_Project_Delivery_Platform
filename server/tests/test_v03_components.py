"""
V0.3-05 TechnologyComponent 模型测试（FR-05：一个 Project 可包含多个技术组件）
"""


def make_project(client, **kwargs) -> dict:
    payload = {"name": "组件测试项目", "priority": "normal", **kwargs}
    r = client.post("/api/v1/projects", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def make_adapter(client, name: str = "py-test") -> dict:
    r = client.post("/api/v1/adapters", json={
        "name": name,
        "technology_type": "backend",
        "languages": ["python"],
        "environment_tools": [],
        "build_command": "echo build",
        "test_command": "echo test",
    })
    assert r.status_code == 201, r.text
    return r.json()


class TestComponents:
    def test_create_and_list_component(self, client):
        p = make_project(client)
        a = make_adapter(client)
        r = client.post("/api/v1/components", json={
            "project_id": p["id"],
            "name": "backend",
            "language": "python",
            "framework": "fastapi",
            "adapter_id": a["id"],
        })
        assert r.status_code == 201, r.text
        comp = r.json()
        assert comp["adapter_id"] == a["id"]
        assert comp["language"] == "python"

        listed = client.get(f"/api/v1/components?project_id={p['id']}").json()
        assert [c["id"] for c in listed] == [comp["id"]]

    def test_multiple_components_per_project(self, client):
        """一个 Project 可以有多个技术组件（如后端 + 前端）"""
        p = make_project(client)
        for name, lang in (("backend", "python"), ("frontend", "typescript")):
            r = client.post("/api/v1/components", json={
                "project_id": p["id"], "name": name, "language": lang,
            })
            assert r.status_code == 201
        listed = client.get(f"/api/v1/components?project_id={p['id']}").json()
        assert {c["name"] for c in listed} == {"backend", "frontend"}

    def test_component_project_not_found(self, client):
        r = client.post("/api/v1/components", json={"project_id": 999999, "name": "x"})
        assert r.status_code == 404

    def test_component_adapter_not_found(self, client):
        p = make_project(client)
        r = client.post("/api/v1/components", json={
            "project_id": p["id"], "name": "backend", "adapter_id": 999999,
        })
        assert r.status_code == 404
