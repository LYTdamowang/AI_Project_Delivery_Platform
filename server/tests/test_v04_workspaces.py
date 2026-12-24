"""
V0.4 工作区扫描与导入测试

- GET /workspaces/unregistered：列出 workspaces/ 下未登记为项目的文件夹
- POST /workspaces/import：把已有文件夹导入为项目
"""

from pathlib import Path


def _force_rmtree(path) -> None:
    """Windows 下 .git 只读文件会让 shutil.rmtree 报 PermissionError，先改权限再删"""
    import os
    import shutil
    import stat

    def _handle(func, p, exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)

    shutil.rmtree(path, onexc=_handle)


def make_project(client, **kwargs) -> dict:
    payload = {"name": "基准项目", "priority": "normal", **kwargs}
    r = client.post("/api/v1/projects", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


class TestWorkspaceScanAndImport:
    def test_unregistered_lists_orphan_folder(self, client):
        p = make_project(client, name="已有项目")
        ws_root = Path(p["project_path"]).parent
        orphan = ws_root / "99_manual"
        orphan.mkdir()
        (orphan / "AGENTS.md").write_text("# AGENTS", encoding="utf-8")

        r = client.get("/api/v1/workspaces/unregistered")
        assert r.status_code == 200, r.text
        items = r.json()["items"]
        folders = [x["folder"] for x in items]

        assert "99_manual" in folders
        assert Path(p["project_path"]).name not in folders, "已登记项目不应出现在未登记列表"

        item = next(x for x in items if x["folder"] == "99_manual")
        assert item["has_agents"] is True
        assert item["has_git"] is False

    def test_import_workspace_creates_project(self, client):
        p = make_project(client)
        ws_root = Path(p["project_path"]).parent
        orphan = ws_root / "99_manual"
        orphan.mkdir()

        r = client.post("/api/v1/workspaces/import", json={"folder": "99_manual"})
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["name"] == "99_manual"
        assert Path(body["project_path"]).resolve() == orphan.resolve()

        # 出现在项目列表
        names = [x["name"] for x in client.get("/api/v1/projects").json()]
        assert "99_manual" in names

        # 重复导入 → 409
        assert client.post("/api/v1/workspaces/import", json={"folder": "99_manual"}).status_code == 409

        # 未登记列表不再包含它
        folders = [x["folder"] for x in client.get("/api/v1/workspaces/unregistered").json()["items"]]
        assert "99_manual" not in folders

    def test_import_missing_folder(self, client):
        r = client.post("/api/v1/workspaces/import", json={"folder": "nope"})
        assert r.status_code == 404

    def test_import_path_traversal_rejected(self, client):
        r = client.post("/api/v1/workspaces/import", json={"folder": "../outside"})
        assert r.status_code == 404


class TestWorkspaceAutoSync:
    """首页总览自动扫描 workspaces/：所有可见目录都自动登记为项目"""

    def test_sync_registers_any_folder(self, client):
        """workspaces/ 下任何可见目录都登记为项目，不要求 AGENTS.md 等特征文件"""
        p = make_project(client)
        ws_root = Path(p["project_path"]).parent
        folder = ws_root / "99_manual"
        folder.mkdir()  # 空目录也要登记

        r = client.get("/api/v1/projects/overview")
        assert r.status_code == 200
        names = [x["name"] for x in client.get("/api/v1/projects").json()]
        assert "99_manual" in names

    def test_sync_skips_hidden_folder(self, client):
        """点开头的隐藏目录（如 .worktrees）不登记为项目"""
        p = make_project(client)
        ws_root = Path(p["project_path"]).parent
        hidden = ws_root / ".worktrees"
        hidden.mkdir()

        client.get("/api/v1/projects/overview")
        names = [x["name"] for x in client.get("/api/v1/projects").json()]
        assert ".worktrees" not in names

    def test_sync_idempotent(self, client):
        p = make_project(client)
        ws_root = Path(p["project_path"]).parent
        folder = ws_root / "99_manual"
        folder.mkdir()
        (folder / "PROJECT_STATUS.md").write_text("# status", encoding="utf-8")

        client.get("/api/v1/projects/overview")
        client.get("/api/v1/projects/overview")
        names = [x["name"] for x in client.get("/api/v1/projects").json()]
        assert names.count("99_manual") == 1


class TestWorkspaceSyncBidirectional:
    """双向同步：删除文件夹→移除项目；复制文件夹→产物自动登记；删文件→产物记录移除"""

    def test_sync_removes_project_when_folder_deleted(self, client):
        p = make_project(client)
        _force_rmtree(p["project_path"])

        r = client.get("/api/v1/projects/overview")
        assert r.status_code == 200
        ids = [x["id"] for x in client.get("/api/v1/projects").json()]
        assert p["id"] not in ids

    def test_sync_artifacts_from_copied_workspace(self, client):
        import shutil

        p = make_project(client)
        ws = Path(p["project_path"])
        (ws / "docs" / "requirements").mkdir(parents=True)
        (ws / "docs" / "requirements" / "requirement-spec.md").write_text(
            "# 需求规格说明书\n\n内容\n", encoding="utf-8"
        )
        (ws / "artifacts" / "demo").mkdir(parents=True)
        (ws / "artifacts" / "demo" / "index.html").write_text("<html></html>", encoding="utf-8")

        # 模拟用户手动复制整个工作区文件夹
        shutil.copytree(ws, ws.parent / "copy_of_project")

        client.get("/api/v1/projects/overview")
        projects = client.get("/api/v1/projects").json()
        copied = next(x for x in projects if x["name"] == "copy_of_project")

        arts = client.get(f"/api/v1/artifacts?project_id={copied['id']}").json()
        names = {a["document_name"] for a in arts}
        types = {a["document_type"] for a in arts}
        assert "需求规格说明书" in names
        assert "index" in names
        assert {"requirements", "demo"} <= types

    def test_sync_removes_artifact_when_file_deleted(self, client):
        p = make_project(client)
        ws = Path(p["project_path"])
        (ws / "docs" / "requirements").mkdir(parents=True)
        f = ws / "docs" / "requirements" / "req.md"
        f.write_text("# 需求\n", encoding="utf-8")

        client.get("/api/v1/projects/overview")
        arts = client.get(f"/api/v1/artifacts?project_id={p['id']}").json()
        assert len(arts) == 1

        f.unlink()
        client.get("/api/v1/projects/overview")
        arts = client.get(f"/api/v1/artifacts?project_id={p['id']}").json()
        assert arts == []

    def test_sync_artifacts_idempotent(self, client):
        p = make_project(client)
        ws = Path(p["project_path"])
        (ws / "docs" / "requirements").mkdir(parents=True)
        (ws / "docs" / "requirements" / "req.md").write_text("# 需求\n", encoding="utf-8")

        client.get("/api/v1/projects/overview")
        client.get("/api/v1/projects/overview")
        arts = client.get(f"/api/v1/artifacts?project_id={p['id']}").json()
        assert len(arts) == 1
