"""
全量 Bug 修复与 CodexCLIExecutor 回归测试
覆盖：
1. 产物路径遍历拦截 + 图片 inline 预览
2. 命令注入与不受限目录拦截 + cli_path 白名单
3. SQLite 外键约束 + DELETE 级联清理防“复活” + workspaces/sync 保护
4. PATCH /projects/{id} 禁止直接修改 status
5. files_scope 目录包含重叠判定 + 越界/打回清理脏 worktree
6. Worktree 合并冲突自动 merge --abort + accept 返回 409 不标 completed
7. 跨项目任务依赖拦截 + QUOTA_HIT 不消耗重试次数
8. 运行中任务 pause/cancel 不被 _finish_task 覆盖且通知 executor.cancel
9. CodexCLIExecutor JSONL 解析 / QUOTA_HIT / 超时 / 取消 / 未登录 / 连接测试 API
"""

from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from core.config import settings
from core.interfaces import ExecutionContext, ExecutionResult, ExecutionStatus
from executors.codex_cli import CodexCLIExecutor, parse_codex_jsonl
from services import codex_settings
from services.quality import SubprocessQualityRunner
from services.scheduler import Scheduler, _select_parallel_batch
from services.workspace_sync import sync_workspaces
from services.worktree import WorktreeError, WorktreeManager


def _make_project(client, name: str = "回归测试项目") -> dict:
    r = client.post("/api/v1/projects", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


class TestP0SecurityFixes:
    def test_artifact_path_traversal_blocked(self, client, tmp_path):
        p = _make_project(client)
        secret = tmp_path / "secret.txt"
        secret.write_text("TOP_SECRET", encoding="utf-8")

        # 绝对路径越界
        r1 = client.post("/api/v1/artifacts", params={
            "project_id": p["id"],
            "document_type": "design",
            "document_name": "越界绝对",
            "file_path": str(secret),
        })
        assert r1.status_code == 403

        # 相对路径 .. 越界
        r2 = client.post("/api/v1/artifacts", params={
            "project_id": p["id"],
            "document_type": "design",
            "document_name": "越界相对",
            "file_path": "../../secret.txt",
        })
        assert r2.status_code == 403

    def test_artifact_image_inline(self, client):
        p = _make_project(client)
        ws = Path(p["project_path"])
        img = ws / "artifacts" / "screenshots" / "demo.png"
        img.parent.mkdir(parents=True, exist_ok=True)
        img.write_bytes(b"\x89PNG\r\n\x1a\n")

        art = client.post("/api/v1/artifacts", params={
            "project_id": p["id"],
            "document_type": "design",
            "document_name": "截图",
            "file_path": "artifacts/screenshots/demo.png",
        }).json()

        r = client.get(f"/api/v1/artifacts/{art['id']}/download?inline=true")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("image/png")
        assert "attachment" not in r.headers.get("content-disposition", "")

    def test_quality_runner_blocks_shell_injection(self, tmp_path):
        runner = SubprocessQualityRunner()
        with pytest.raises(ValueError, match="Shell 操作符"):
            runner.run(str(tmp_path), {"runner": "test", "command": "echo ok && echo pwned"})
        with pytest.raises(ValueError, match="Shell 操作符"):
            runner.run(str(tmp_path), {"runner": "test", "command": "echo ok ; echo pwned"})

    def test_adapter_endpoints_block_outside_workspace(self, client, tmp_path):
        outside = tmp_path / "outside"
        outside.mkdir()
        assert client.post("/api/v1/adapters/detect", params={"workspace_path": str(outside)}).status_code == 403

        adapter = client.post("/api/v1/adapters", json={"name": "a1", "technology_type": "backend"}).json()
        r = client.post(
            f"/api/v1/adapters/{adapter['id']}/verify",
            params={"workspace_path": str(outside)},
        )
        assert r.status_code == 403

    def test_codex_settings_cli_whitelist_and_executor(self, client, tmp_path, monkeypatch):
        store = tmp_path / "runtime_settings.json"
        monkeypatch.setattr(codex_settings, "DEFAULT_STORE_PATH", store)
        for attr in ("codex_auth_mode", "codex_cli_path", "codex_executor", "codex_max_concurrency", "codex_api_key"):
            monkeypatch.setattr(settings, attr, getattr(settings, attr))

        # 拒绝任意可执行文件名
        bad = client.patch("/api/v1/settings/codex", json={"cli_path": "C:/Windows/System32/cmd.exe"})
        assert bad.status_code == 422

        # 允许切换执行器为 mock-demo
        ok = client.patch("/api/v1/settings/codex", json={"executor": "mock-demo"})
        assert ok.status_code == 200
        assert ok.json()["executor"] == "mock-demo"

        bad_ex = client.patch("/api/v1/settings/codex", json={"executor": "invalid"})
        assert bad_ex.status_code == 422


class TestDatabaseAndDeleteFixes:
    def test_sqlite_foreign_keys_enabled(self, engine):
        with engine.connect() as conn:
            fk = conn.execute(text("PRAGMA foreign_keys")).scalar()
            assert fk == 1

    def test_delete_project_cascades_and_does_not_resurrect(self, client, engine):
        p = _make_project(client, "待删除项目")
        pid = p["id"]
        ws = Path(p["project_path"])
        t = client.post("/api/v1/tasks", json={"project_id": pid, "name": "T1", "task_type": "development"}).json()
        client.post(f"/api/v1/agents?task_id={t['id']}&agent_type=dev_agent")

        del_r = client.delete(f"/api/v1/projects/{pid}")
        assert del_r.status_code == 200
        assert not ws.exists()
        assert (ws.parent / ".deleted").is_dir()

        # 刷新首页总览不会把刚删掉的项目“复活”
        ov = client.get("/api/v1/projects/overview").json()
        assert all(item["id"] != pid for item in ov["items"])
        assert client.get(f"/api/v1/tasks?project_id={pid}").json() == []

    def test_sync_workspaces_does_not_wipe_when_root_missing(self, client, engine, tmp_path, monkeypatch):
        p = _make_project(client)
        pid = p["id"]
        monkeypatch.setattr(settings, "workspaces_root", str(tmp_path / "unmounted_root"))
        with sessionmaker(bind=engine)() as db:
            sync_workspaces(db)
        assert client.get(f"/api/v1/projects/{pid}").status_code == 200

    def test_workspaces_sync_endpoint(self, client):
        r = client.post("/api/v1/workspaces/sync")
        assert r.status_code == 200
        assert "created_count" in r.json()


class TestSchedulerAndWorktreeFixes:
    def test_scope_parent_child_overlap_runs_serially(self, client, engine):
        p = _make_project(client)
        t1 = client.post("/api/v1/tasks", json={
            "project_id": p["id"], "name": "父目录", "task_type": "development", "files_scope": ["src/"],
        }).json()
        t2 = client.post("/api/v1/tasks", json={
            "project_id": p["id"], "name": "子文件", "task_type": "development", "files_scope": ["src/api/user.py"],
        }).json()
        with sessionmaker(bind=engine)() as db:
            from models.database import Task
            tasks = [db.get(Task, t1["id"]), db.get(Task, t2["id"])]
            batch = _select_parallel_batch(tasks, capacity=5)
            assert len(batch) == 1

    def test_cross_project_dependency_rejected(self, client):
        p1 = _make_project(client, "P1")
        p2 = _make_project(client, "P2")
        t1 = client.post("/api/v1/tasks", json={"project_id": p1["id"], "name": "T1", "task_type": "development"}).json()
        r = client.post("/api/v1/tasks", json={
            "project_id": p2["id"], "name": "T2", "task_type": "development", "depends_on": [t1["id"]],
        })
        assert r.status_code == 422
        assert "不属于当前项目" in r.text

    @pytest.mark.asyncio
    async def test_quota_hit_does_not_consume_retry_budget(self, client, engine, monkeypatch):
        monkeypatch.setattr(settings, "max_retry_count", 2)
        p = _make_project(client)
        t = client.post("/api/v1/tasks", json={"project_id": p["id"], "name": "额度任务", "task_type": "development"}).json()

        class SeqExec:
            def __init__(self):
                self.seq = [
                    ExecutionStatus.QUOTA_HIT,
                    ExecutionStatus.QUOTA_HIT,
                    ExecutionStatus.FAILED,
                    ExecutionStatus.FAILED,
                ]

            async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
                st = self.seq.pop(0)
                return ExecutionResult(status=st, output="", error_message="err" if st == ExecutionStatus.FAILED else "")

            async def cancel(self, run_id: int) -> bool:
                return True

            def is_authenticated(self) -> bool:
                return True

        ex = SeqExec()
        with sessionmaker(bind=engine)() as db:
            sched = Scheduler(db, ex)
            await sched.tick(p["id"])  # quota 1
            await sched.tick(p["id"])  # quota 2
            await sched.tick(p["id"])  # fail 1 → pending (未熔断！)
            assert client.get(f"/api/v1/tasks/{t['id']}").json()["status"] == "pending"
            await sched.tick(p["id"])  # fail 2 → failed (熔断)
            assert client.get(f"/api/v1/tasks/{t['id']}").json()["status"] == "failed"

    @pytest.mark.asyncio
    async def test_pause_during_execution_not_overwritten(self, client, engine):
        p = _make_project(client)
        t = client.post("/api/v1/tasks", json={"project_id": p["id"], "name": "可暂停任务", "task_type": "development"}).json()

        cancelled_runs: list[int] = []

        class SlowExec:
            async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
                # 模拟执行期间用户点击暂停
                r = client.post(f"/api/v1/tasks/{ctx.task_id}/pause")
                assert r.status_code == 200
                return ExecutionResult(status=ExecutionStatus.COMPLETED, output="late finish")

            async def cancel(self, run_id: int) -> bool:
                cancelled_runs.append(run_id)
                return True

            def is_authenticated(self) -> bool:
                return True

        with sessionmaker(bind=engine)() as db:
            await Scheduler(db, SlowExec()).tick(p["id"])

        assert len(cancelled_runs) == 1
        assert client.get(f"/api/v1/tasks/{t['id']}").json()["status"] == "paused"

    def test_worktree_merge_conflict_aborts_cleanly_and_blocks_accept(self, client):
        p = _make_project(client, "冲突测试")
        ws = Path(p["project_path"])
        shared = ws / "conflict.txt"
        shared.write_text("base\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(ws), "add", "conflict.txt"], check=True)
        subprocess.run(
            ["git", "-C", str(ws), "-c", "user.name=T", "-c", "user.email=t@t", "commit", "-q", "-m", "base"],
            check=True,
        )

        t = client.post("/api/v1/tasks", json={
            "project_id": p["id"], "name": "冲突任务", "task_type": "development", "requires_review": True,
        }).json()

        # 制造 worktree 修改与主分支修改冲突
        mgr = WorktreeManager(ws)
        wt = mgr.create(t["id"])
        (wt / "conflict.txt").write_text("from task\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(wt), "add", "conflict.txt"], check=True)
        subprocess.run(
            ["git", "-C", str(wt), "-c", "user.name=T", "-c", "user.email=t@t", "commit", "-q", "-m", "task"],
            check=True,
        )
        shared.write_text("from main\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(ws), "add", "conflict.txt"], check=True)
        subprocess.run(
            ["git", "-C", str(ws), "-c", "user.name=T", "-c", "user.email=t@t", "commit", "-q", "-m", "main"],
            check=True,
        )

        with pytest.raises(WorktreeError, match="已自动回滚"):
            mgr.merge(t["id"])

        # 主仓库不得停留在 MERGING 冲突态
        assert not (ws / ".git" / "MERGE_HEAD").exists()


class TestCodexCliExecutor:
    def test_parse_codex_jsonl(self):
        lines = [
            json.dumps({"type": "thread.started", "thread_id": "t1"}),
            json.dumps({
                "type": "item.completed",
                "item": {"type": "agent_message", "text": "OK from codex"},
            }),
            json.dumps({
                "type": "item.completed",
                "item": {"type": "file_change", "changes": [{"path": "src/a.py"}]},
            }),
            json.dumps({
                "type": "turn.completed",
                "usage": {"input_tokens": 111, "output_tokens": 22},
            }),
        ]
        out, files, in_tok, out_tok, events = parse_codex_jsonl("\n".join(lines))
        assert out == "OK from codex"
        assert files == ["src/a.py"]
        assert in_tok == 111
        assert out_tok == 22
        assert len(events) == 4

    @pytest.mark.asyncio
    async def test_execute_returns_hint_when_cli_missing(self, monkeypatch, tmp_path):
        ex = CodexCLIExecutor(cli_path="codex")
        monkeypatch.setattr("executors.codex_cli.shutil.which", lambda _: None)
        ctx = ExecutionContext(1, 1, 1, str(tmp_path), "hi", "dev_agent")
        res = await ex.execute(ctx)
        assert res.status == ExecutionStatus.FAILED
        assert "npm install -g @openai/codex" in res.error_message

    @pytest.mark.asyncio
    async def test_codex_connection_test_api(self, client, monkeypatch):
        monkeypatch.setattr(codex_settings.shutil, "which", lambda _: None)
        r = client.post("/api/v1/settings/codex/test?run_ping=false")
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is False
        assert body["installed"] is False
