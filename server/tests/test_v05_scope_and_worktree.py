"""
V0.5 硬约束测试：
- 调度器为每个任务创建独立 Git Worktree（隔离写入）
- 任务完成后按 git diff 校验 files_scope：越界 → 任务失败（不靠提示词）
- 验收通过 / 自动完成 → 提交并合并回主工作区
"""

from pathlib import Path

import pytest

from api import scheduler as scheduler_api
from core.config import settings
from core.interfaces import ExecutionResult, ExecutionStatus


def make_project(client, **kwargs) -> dict:
    payload = {"name": "约束测试项目", "priority": "normal", **kwargs}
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


class WriteFileExecutor:
    """往执行工作区（ctx.workspace_path）写文件的执行器"""

    def __init__(self, files: dict[str, str]) -> None:
        self.files = files

    async def execute(self, ctx) -> ExecutionResult:
        root = Path(ctx.workspace_path)
        for rel, content in self.files.items():
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        return ExecutionResult(status=ExecutionStatus.COMPLETED, output="ok")

    async def cancel(self, run_id: int) -> bool:
        return True

    def is_authenticated(self) -> bool:
        return True


class TestWorktreeIsolation:
    def test_executor_runs_in_isolated_worktree(self, client, mock_mode, monkeypatch):
        captured: dict = {}

        class CaptureExecutor:
            async def execute(self, ctx):
                captured["path"] = ctx.workspace_path
                return ExecutionResult(status=ExecutionStatus.COMPLETED, output="ok")

            async def cancel(self, run_id):
                return True

            def is_authenticated(self):
                return True

        monkeypatch.setattr(scheduler_api, "get_executor", lambda n: CaptureExecutor())
        p = make_project(client)
        make_task(client, p["id"], files_scope=["src/a/"])
        tick(client, p["id"])

        assert ".worktrees" in captured["path"], "任务应在独立 worktree 中执行"
        assert captured["path"] != p["project_path"]


class TestScopeValidation:
    def test_out_of_scope_change_fails_task(self, client, mock_mode, monkeypatch):
        executor = WriteFileExecutor({"src/b/evil.py": "x = 1\n"})
        monkeypatch.setattr(scheduler_api, "get_executor", lambda n: executor)
        p = make_project(client)
        t = make_task(client, p["id"], files_scope=["src/a/"])
        tick(client, p["id"])

        task = client.get(f"/api/v1/tasks/{t['id']}").json()
        assert task["status"] == "failed"
        assert "src/b/evil.py" in (task["reject_reason"] or "")

        events = client.get(
            f"/api/v1/events?project_id={p['id']}&event_type=task.scope_violation"
        ).json()
        assert len(events) == 1
        assert events[0]["details"]["out_of_scope"] == ["src/b/evil.py"]

    def test_in_scope_change_completes_and_merges(self, client, mock_mode, monkeypatch):
        executor = WriteFileExecutor({"src/a/feature.py": "print(1)\n"})
        monkeypatch.setattr(scheduler_api, "get_executor", lambda n: executor)
        p = make_project(client)
        t = make_task(client, p["id"], files_scope=["src/a/"])
        tick(client, p["id"])

        task = client.get(f"/api/v1/tasks/{t['id']}").json()
        assert task["status"] == "completed"
        ws = Path(p["project_path"])
        assert (ws / "src/a/feature.py").exists(), "验收通过后应合并回主工作区"


class TestReviewAndMerge:
    def test_review_task_merges_after_accept(self, client, mock_mode, monkeypatch):
        executor = WriteFileExecutor({"src/a/feature.py": "print(1)\n"})
        monkeypatch.setattr(scheduler_api, "get_executor", lambda n: executor)
        p = make_project(client)
        t = make_task(client, p["id"], files_scope=["src/a/"], requires_review=True)
        tick(client, p["id"])

        ws = Path(p["project_path"])
        assert client.get(f"/api/v1/tasks/{t['id']}").json()["status"] == "review"
        assert not (ws / "src/a/feature.py").exists(), "待验收时不应合并到主工作区"

        r = client.post(f"/api/v1/tasks/{t['id']}/accept")
        assert r.status_code == 200
        assert (ws / "src/a/feature.py").exists(), "验收通过后应合并回主工作区"
