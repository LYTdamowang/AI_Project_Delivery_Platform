"""
回归测试：
1. 需求材料自动 git commit → Worktree 可见 + prompt_builder 内联正文与步步评审硬性规则
2. finalize_task_worktree 合并与清理彻底解耦（remove Permission denied 不再误判合并冲突）
3. CodexAppServerExecutor 硬性小任务步步评审闸门 + review-preview + accept(auto_continue=true)
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

from executors.codex_app_server import CodexAppServerExecutor
from models.database import Event, Project, Task
from services import scheduler as scheduler_mod
from services.prompt_builder import build_task_prompt
from services.scheduler import (
    Scheduler,
    _git_changed_files,
    _out_of_scope,
    finalize_task_worktree,
    is_ignorable_cache_path,
)
from services.worktree import WorktreeError, WorktreeManager
from tests.test_codex_app_server import _write_mock_server


class TestZombieWorktreeGuard:
    def test_zombie_empty_dir_never_walks_up_and_is_rebuilt(self, client):
        proj = client.post("/api/v1/projects", json={"name": "僵尸目录防护测试"}).json()
        pid = proj["id"]
        ws = Path(proj["project_path"])
        req_text = "需求：防止空 worktree 目录向上穿透到平台主仓库。"
        assert client.post(f"/api/v1/projects/{pid}/requirement", json={"text": req_text}).status_code == 200

        t = client.post(
            "/api/v1/tasks",
            json={"project_id": pid, "name": "重建测试", "task_type": "requirement_analysis"},
        ).json()
        mgr = WorktreeManager(ws)
        wt_path = mgr.worktree_path(t["id"])
        wt_path.mkdir(parents=True, exist_ok=True)
        assert not (wt_path / ".git").exists()

        # 1) _git_changed_files 对无 .git 的空目录必须返回 []（不穿透到平台仓库）
        assert _git_changed_files(wt_path) == []

        # 2) create() 应识别并清理僵尸空目录，重新建出含 .git 与最新 HEAD 需求文件的有效 Worktree
        rebuilt = mgr.create(t["id"])
        try:
            assert (rebuilt / ".git").exists()
            req_file = rebuilt / "docs" / "requirements" / "raw" / "requirement.md"
            assert req_file.is_file()
            assert req_text in req_file.read_text(encoding="utf-8")
        finally:
            try:
                mgr.remove(t["id"], delete_branch=True)
            except WorktreeError:
                pass


class TestRequirementCommitAndPromptInline:
    def test_requirement_committed_visible_in_worktree_and_inlined(self, client, engine):
        proj = client.post("/api/v1/projects", json={"name": "需求可见性测试"}).json()
        pid = proj["id"]
        ws = Path(proj["project_path"])
        req_text = "开发 FocusTodo 待办与番茄钟工具，支持今日统计。"

        r = client.post(f"/api/v1/projects/{pid}/requirement", json={"text": req_text})
        assert r.status_code == 200

        # 创建任务并拉出 Worktree，验证 Worktree 里确实包含原始需求文件
        t = client.post(
            "/api/v1/tasks",
            json={
                "project_id": pid,
                "name": "技术方案与任务拆解",
                "task_type": "design",
                "stage": "design",
                "files_scope": ["docs/architecture/", "docs/plan/"],
            },
        ).json()
        wt = WorktreeManager(ws).create(t["id"])
        try:
            wt_req = wt / "docs" / "requirements" / "raw" / "requirement.md"
            assert wt_req.is_file(), "新建 Worktree 应包含已自动提交的原始需求文件"
            assert req_text in wt_req.read_text(encoding="utf-8")

            with sessionmaker(bind=engine)() as db:
                project = db.get(Project, pid)
                task = db.get(Task, t["id"])
                prompt = build_task_prompt(db, project, task)
                assert "## 原始需求材料（已内联）" in prompt
                assert req_text in prompt
                assert "## 步步评审硬性规则" in prompt
                assert "requires_review" in prompt
        finally:
            try:
                WorktreeManager(ws).remove(t["id"], delete_branch=True)
            except WorktreeError:
                pass


class TestWorktreeMergeRemoveDecoupled:
    def test_remove_permission_denied_does_not_fail_merge(self, client, engine, monkeypatch):
        proj = client.post("/api/v1/projects", json={"name": "清理容错测试"}).json()
        pid = proj["id"]
        ws = Path(proj["project_path"])
        t = client.post(
            "/api/v1/tasks",
            json={
                "project_id": pid,
                "name": "写入任务",
                "task_type": "development",
                "files_scope": ["docs/requirements/"],
            },
        ).json()
        tid = t["id"]

        wt = WorktreeManager(ws).create(tid)
        target_file = wt / "docs" / "requirements" / "requirement-spec.md"
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_text("# 需求规格\n", encoding="utf-8")

        def fail_remove(self, task_id, delete_branch=False):
            raise WorktreeError("移除 worktree 失败: Permission denied")

        monkeypatch.setattr(WorktreeManager, "remove", fail_remove)
        monkeypatch.setattr(
            "executors.codex_app_server.recycle_shared_app_server_if_idle_sync",
            lambda: False,
        )

        with sessionmaker(bind=engine)() as db:
            project = db.get(Project, pid)
            task = db.get(Task, tid)
            ok = finalize_task_worktree(db, project, task)
            assert ok is True, "合并成功后删除 worktree 失败不应误判为合并冲突"

            conflicts = (
                db.query(Event)
                .filter(Event.project_id == pid, Event.event_type == "task.merge_conflict")
                .all()
            )
            deferred = (
                db.query(Event)
                .filter(Event.project_id == pid, Event.event_type == "worktree.cleanup_deferred")
                .all()
            )
            assert len(conflicts) == 0
            assert len(deferred) == 1

        assert (ws / "docs" / "requirements" / "requirement-spec.md").is_file()


class TestCodexStepByStepReview:
    @pytest.mark.asyncio
    async def test_forces_review_blocks_next_and_preview_accept_continues(
        self, client, engine, tmp_path, monkeypatch
    ):
        script = _write_mock_server(tmp_path)
        ex = CodexAppServerExecutor(server_command=[sys.executable, str(script), "normal"])
        monkeypatch.setattr("services.workflow_driver.start_background_drive", lambda pid, use_mock=False: False)
        try:
            proj = client.post("/api/v1/projects", json={"name": "步步评审项目"}).json()
            pid = proj["id"]
            # 先把项目推进到 requirement_analysis，并提交需求
            client.post(f"/api/v1/projects/{pid}/requirement", json={"text": "做一个简易记事本"})
            adv = client.post(f"/api/v1/projects/{pid}/advance")
            assert adv.status_code == 200
            assert adv.json()["status"] == "requirement_analysis"

            t1 = client.post(
                "/api/v1/tasks",
                json={
                    "project_id": pid,
                    "name": "小任务1-需求规格",
                    "task_type": "requirement_analysis",
                    "stage": "requirement_analysis",
                    "requires_review": False,  # 故意传 False，验证对 Codex 仍强制步步评审
                },
            ).json()
            t2 = client.post(
                "/api/v1/tasks",
                json={
                    "project_id": pid,
                    "name": "小任务2-后续任务",
                    "task_type": "requirement_analysis",
                    "stage": "requirement_analysis",
                    "requires_review": False,
                },
            ).json()

            with sessionmaker(bind=engine)() as db:
                started = await Scheduler(db, ex).tick(pid)
                assert started == [t1["id"]]

                t1_db = db.get(Task, t1["id"])
                t2_db = db.get(Task, t2["id"])
                assert t1_db.status == "review", "Codex 执行完成的小任务必须强制进入 review"
                assert t2_db.status == "pending"

                # 再次 tick：硬闸门必须拦截，绝不派发下一个小任务
                started_again = await Scheduler(db, ex).tick(pid)
                assert started_again == []

            # 验证 review-preview 接口返回最新执行汇报
            preview = client.get(f"/api/v1/tasks/{t1['id']}/review-preview")
            assert preview.status_code == 200
            body = preview.json()
            assert body["task_id"] == t1["id"]
            assert body["status"] == "review"
            assert body["latest_run"] is not None
            assert body["latest_run"]["output_summary"]

            # 取消 t2，再通过 t1（auto_continue=true）→ 自动完成阶段并越过重复的 requirement_review 进入 design
            client.post(f"/api/v1/tasks/{t2['id']}/cancel")
            acc = client.post(f"/api/v1/tasks/{t1['id']}/accept?auto_continue=true")
            assert acc.status_code == 200
            assert acc.json()["status"] == "completed"

            proj_after = client.get(f"/api/v1/projects/{pid}").json()
            assert proj_after["status"] == "design"
        finally:
            await ex.shutdown()


class TestCacheFilterRejectAndAsyncCleanup:
    def test_gitignore_and_cache_filter_prevent_scope_violation(self, client):
        proj = client.post("/api/v1/projects", json={"name": "缓存过滤测试"}).json()
        pid = proj["id"]
        ws = Path(proj["project_path"])

        # A1: 工作区初始化应生成默认 .gitignore 并包含 __pycache__/ 与 .pytest-tmp/
        gi = ws / ".gitignore"
        assert gi.is_file()
        gi_text = gi.read_text(encoding="utf-8")
        assert "__pycache__/" in gi_text
        assert ".pytest-tmp/" in gi_text

        # A2: 路径判定与 _out_of_scope 过滤缓存文件
        assert is_ignorable_cache_path("tests/api/__pycache__/test_todos.cpython-312-pytest-9.2.0.pyc")
        assert is_ignorable_cache_path(".pytest-tmp/test_a0/todos.sqlite3")
        assert not is_ignorable_cache_path("src/modules/todos/__init__.py")
        assert _out_of_scope(
            [
                "src/modules/todos/__init__.py",
                "src/db/__pycache__/database.cpython-312.pyc",
                "tests/api/__pycache__/test_todos.cpython-312-pytest-9.2.0.pyc",
                ".pytest-tmp/test_a0/db.sqlite3",
            ],
            ["src/modules/todos/"],
        ) == []

        # A3: Worktree 中即使存在未跟踪的缓存文件，_git_changed_files 也默认忽略
        t = client.post(
            "/api/v1/tasks",
            json={"project_id": pid, "name": "缓存隔离", "task_type": "development", "files_scope": ["src/"]},
        ).json()
        wt = WorktreeManager(ws).create(t["id"])
        try:
            pyc = wt / "src" / "db" / "__pycache__" / "database.cpython-312.pyc"
            pyc.parent.mkdir(parents=True, exist_ok=True)
            pyc.write_bytes(b"fake")
            tmp_db = wt / ".pytest-tmp" / "t0" / "a.sqlite3"
            tmp_db.parent.mkdir(parents=True, exist_ok=True)
            tmp_db.write_bytes(b"fake")
            assert _git_changed_files(wt) == []
        finally:
            try:
                WorktreeManager(ws).remove(t["id"], delete_branch=True)
            except WorktreeError:
                pass

    def test_reject_review_keeps_worktree_and_strengthens_prompt(self, client, engine):
        proj = client.post("/api/v1/projects", json={"name": "原地打回测试"}).json()
        pid = proj["id"]
        ws = Path(proj["project_path"])
        t = client.post(
            "/api/v1/tasks",
            json={
                "project_id": pid,
                "name": "番茄钟模块",
                "task_type": "development",
                "requires_review": True,
                "files_scope": ["src/modules/pomodoros/"],
            },
        ).json()
        tid = t["id"]
        wt = WorktreeManager(ws).create(tid)
        code_file = wt / "src" / "modules" / "pomodoros" / "__init__.py"
        code_file.parent.mkdir(parents=True, exist_ok=True)
        code_file.write_text("def start():\n    pass\n", encoding="utf-8")

        # 置为 review 状态后打回 → 必须保留 Worktree 以便原地补充修改
        with sessionmaker(bind=engine)() as db:
            row = db.get(Task, tid)
            row.status = "review"
            db.commit()

        r = client.post(f"/api/v1/tasks/{tid}/reject", json={"reason": "给每个函数补全中文注释"})
        assert r.status_code == 200
        assert code_file.is_file(), "review 状态打回应保留 Worktree 以便原地修改"

        with sessionmaker(bind=engine)() as db:
            prompt = build_task_prompt(db, db.get(Project, pid), db.get(Task, tid))
            assert "严格逐项落实" in prompt
            assert "给每个函数补全中文注释" in prompt
            assert "原地修改" in prompt

        # failed 状态打回 → 仍应清理旧脏 Worktree
        with sessionmaker(bind=engine)() as db:
            row = db.get(Task, tid)
            row.status = "failed"
            db.commit()
        r2 = client.post(f"/api/v1/tasks/{tid}/reject", json={"reason": "重来"})
        assert r2.status_code == 200
        assert not wt.exists(), "failed 状态打回应清理脏 Worktree"

    def test_finalize_async_cleanup_merges_and_returns_true(self, client, engine):
        proj = client.post("/api/v1/projects", json={"name": "异步清理测试"}).json()
        pid = proj["id"]
        ws = Path(proj["project_path"])
        t = client.post(
            "/api/v1/tasks",
            json={"project_id": pid, "name": "异步合并任务", "task_type": "development", "files_scope": ["src/"]},
        ).json()
        tid = t["id"]
        wt = WorktreeManager(ws).create(tid)
        f = wt / "src" / "hello.py"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("VALUE = 42\n", encoding="utf-8")

        with sessionmaker(bind=engine)() as db:
            ok = finalize_task_worktree(db, db.get(Project, pid), db.get(Task, tid), async_cleanup=True)
            assert ok is True
        assert (ws / "src" / "hello.py").is_file()
