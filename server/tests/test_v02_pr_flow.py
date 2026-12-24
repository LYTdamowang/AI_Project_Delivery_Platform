"""
V0.2-05 GitHub 分支 + PR 任务交付流程测试（FR-11，AC-11-1）

使用 FakeGitProvider 替换 GitProvider 依赖，不访问真实 GitHub；
本地 git 操作（Worktree / commit）在临时工作区真实执行。
"""

import asyncio
import subprocess

import pytest

from api.project import get_git_provider
from core.database import get_db
from core.interfaces import PRInfo, RepoInfo
from main import app
from models.database import Project
from services.pr_flow import TaskDeliveryFlow
from services.worktree import WorktreeManager


class FakeGitProvider:
    """GitProvider 测试替身：记录调用，不访问网络"""

    def __init__(self, pr_number: int = 7) -> None:
        self.pr_number = pr_number
        self.pushes: list[dict] = []
        self.prs: list[dict] = []
        self.merges: list[dict] = []

    async def create_repo(self, name: str, private: bool = True, description: str = "") -> RepoInfo:
        return RepoInfo(url=f"https://github.com/me/{name}", name=name,
                        visibility="private" if private else "public")

    async def create_branch(self, repo_url: str, branch: str, from_ref: str = "main") -> str:
        return branch

    async def push(self, local_path: str, repo_url: str, branch: str,
                   force: bool = False, approved: bool = False) -> None:
        self.pushes.append({"local_path": local_path, "repo_url": repo_url, "branch": branch})

    async def create_pr(self, repo_url: str, head: str, base: str, title: str, body: str = "") -> PRInfo:
        self.prs.append({"repo_url": repo_url, "head": head, "base": base, "title": title, "body": body})
        return PRInfo(
            pr_number=self.pr_number,
            url=f"https://github.com/me/proj/pull/{self.pr_number}",
            title=title,
            state="open",
        )

    async def merge_pr(self, repo_url: str, pr_number: int, approved: bool = False) -> None:
        self.merges.append({"repo_url": repo_url, "pr_number": pr_number, "approved": approved})


@pytest.fixture()
def fake_provider():
    return FakeGitProvider()


@pytest.fixture(autouse=True)
def _override_provider(fake_provider):
    app.dependency_overrides[get_git_provider] = lambda: fake_provider
    yield
    app.dependency_overrides.pop(get_git_provider, None)


def make_project(client, **kwargs) -> dict:
    payload = {"name": "交付流程项目", "priority": "normal", **kwargs}
    r = client.post("/api/v1/projects", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def make_task(client, project_id: int, **kwargs) -> dict:
    payload = {"project_id": project_id, "name": "任务", "task_type": "development", **kwargs}
    r = client.post("/api/v1/tasks", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def link_repo(client, project_id: int, url: str = "https://github.com/me/proj") -> None:
    r = client.post(f"/api/v1/projects/{project_id}/repo", params={"repo_url": url})
    assert r.status_code == 200, r.text


class TestRepoLink:
    def test_link_repo_records_event(self, client):
        p = make_project(client)
        r = client.post(
            f"/api/v1/projects/{p['id']}/repo",
            params={"repo_url": "https://github.com/me/proj"},
        )
        assert r.status_code == 200
        assert r.json()["git_repository"] == "https://github.com/me/proj"
        events = client.get(
            f"/api/v1/events?project_id={p['id']}&event_type=repo.linked"
        ).json()
        assert len(events) == 1
        assert events[0]["details"]["repo_url"] == "https://github.com/me/proj"


class TestTaskDeliveryFlow:
    def test_deliver_creates_branch_push_and_pr(self, client, fake_provider):
        """AC-11-1：建分支 → 推送 → 建 PR 全过程可追溯到 Task"""
        p = make_project(client)
        pid = p["id"]
        link_repo(client, pid)
        t = make_task(client, pid, name="实现登录")

        r = client.post(f"/api/v1/projects/{pid}/tasks/{t['id']}/deliver")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["branch"] == f"task-{t['id']}"
        assert body["pr_number"] == 7

        # Provider 收到 push 与 create_pr 调用
        assert len(fake_provider.pushes) == 1
        push = fake_provider.pushes[0]
        assert push["branch"] == f"task-{t['id']}"
        assert push["repo_url"] == "https://github.com/me/proj"
        assert ".worktrees" in push["local_path"], "推送应来自独立 Worktree"

        assert len(fake_provider.prs) == 1
        assert fake_provider.prs[0]["head"] == f"task-{t['id']}"
        assert fake_provider.prs[0]["base"] == "main"

        # 事件链：branch.created → repo.pushed → pr.created，且都关联该 Task
        events = client.get(f"/api/v1/events?project_id={pid}").json()
        task_events = [e for e in events if e["task_id"] == t["id"]]
        types = {e["event_type"] for e in task_events}
        assert {"branch.created", "repo.pushed", "pr.created"} <= types

        # PR 信息记录在 task.config 中
        task = client.get(f"/api/v1/tasks/{t['id']}").json()
        assert task["config"]["pr"]["number"] == 7

    def test_deliver_commits_worktree_changes(self, client, fake_provider):
        """Worktree 内的改动被提交到任务分支"""
        p = make_project(client)
        pid = p["id"]
        link_repo(client, pid)
        t = make_task(client, pid, name="开发登录")

        gen = app.dependency_overrides[get_db]()
        db = next(gen)
        try:
            project = db.get(Project, pid)
            mgr = WorktreeManager(project.project_path)
            wt = mgr.create(t["id"], branch=f"task-{t['id']}")
            (wt / "login.py").write_text("print('login')\n", encoding="utf-8")

            flow = TaskDeliveryFlow(db, fake_provider, worktree_manager=mgr)
            result = asyncio.run(flow.deliver_task(t["id"]))
            assert result.pr_number == 7

            log = subprocess.run(
                ["git", "-C", str(wt), "log", "--oneline", "-1"],
                capture_output=True, text=True, encoding="utf-8",
            )
            assert f"task-{t['id']}" in log.stdout
        finally:
            db.close()
            gen.close()

    def test_deliver_without_repo_link_returns_409(self, client, fake_provider):
        p = make_project(client)
        t = make_task(client, p["id"])
        r = client.post(f"/api/v1/projects/{p['id']}/tasks/{t['id']}/deliver")
        assert r.status_code == 409
        assert "未关联" in r.json()["detail"]

    def test_review_approved_merges_pr(self, client, fake_provider):
        p = make_project(client)
        pid = p["id"]
        link_repo(client, pid)
        t = make_task(client, pid, name="实现登录")
        assert client.post(f"/api/v1/projects/{pid}/tasks/{t['id']}/deliver").status_code == 200

        r = client.post(
            f"/api/v1/projects/{pid}/tasks/{t['id']}/pr/review",
            params={"approved": True},
        )
        assert r.status_code == 200
        assert len(fake_provider.merges) == 1
        assert fake_provider.merges[0]["approved"] is True

        types = {
            e["event_type"]
            for e in client.get(f"/api/v1/events?project_id={pid}").json()
            if e["task_id"] == t["id"]
        }
        assert {"pr.reviewed", "pr.merged"} <= types

        task = client.get(f"/api/v1/tasks/{t['id']}").json()
        assert task["config"]["pr"]["state"] == "merged"

    def test_review_rejected_does_not_merge(self, client, fake_provider):
        p = make_project(client)
        pid = p["id"]
        link_repo(client, pid)
        t = make_task(client, pid, name="实现登录")
        assert client.post(f"/api/v1/projects/{pid}/tasks/{t['id']}/deliver").status_code == 200

        r = client.post(
            f"/api/v1/projects/{pid}/tasks/{t['id']}/pr/review",
            params={"approved": False},
        )
        assert r.status_code == 200
        assert fake_provider.merges == []

        types = {
            e["event_type"]
            for e in client.get(f"/api/v1/events?project_id={pid}").json()
            if e["task_id"] == t["id"]
        }
        assert "pr.reviewed" in types
        assert "pr.merged" not in types

        task = client.get(f"/api/v1/tasks/{t['id']}").json()
        assert task["config"]["pr"]["state"] == "open"

    def test_review_without_pr_returns_409(self, client, fake_provider):
        p = make_project(client)
        pid = p["id"]
        link_repo(client, pid)
        t = make_task(client, pid, name="没有 PR 的任务")
        r = client.post(
            f"/api/v1/projects/{pid}/tasks/{t['id']}/pr/review",
            params={"approved": True},
        )
        assert r.status_code == 409
        assert "尚未创建 PR" in r.json()["detail"]
