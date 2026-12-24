"""
V0.2-04 Git Worktree 隔离测试（FR-03）

使用真实 git 在临时目录中验证：创建/幂等/列表/提交合并/移除。
"""

import subprocess
from pathlib import Path

import pytest

from services.worktree import WorktreeError, WorktreeManager


def init_repo(path: Path) -> Path:
    """在临时目录初始化一个带初始提交的 git 仓库"""
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    subprocess.run(["git", "-C", str(path), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(path), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(path), "commit", "--allow-empty", "-q", "-m", "init"], check=True)
    return path


def git_out(repo: Path, *args: str) -> str:
    cp = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    )
    return cp.stdout


class TestWorktreeManager:
    def test_create_isolated_worktree(self, tmp_path):
        repo = init_repo(tmp_path / "workspaces" / "1_demo")
        mgr = WorktreeManager(repo)

        wt = mgr.create(1)

        assert wt.exists()
        assert (wt / ".git").exists()
        # 独立分支已创建
        assert "task-1" in git_out(repo, "branch", "--list", "task-1")
        # Worktree 目录位于 workspaces/.worktrees 下（不在主工作区内）
        assert wt.parent == (tmp_path / "workspaces" / ".worktrees").resolve()

    def test_create_is_idempotent(self, tmp_path):
        repo = init_repo(tmp_path / "1_demo")
        mgr = WorktreeManager(repo)
        assert mgr.create(1) == mgr.create(1)

    def test_list_contains_worktree(self, tmp_path):
        repo = init_repo(tmp_path / "1_demo")
        mgr = WorktreeManager(repo)
        wt = mgr.create(2)
        paths = [p.resolve() for p in mgr.list()]
        assert wt.resolve() in paths

    def test_commit_in_worktree_isolated_then_merge(self, tmp_path):
        """任务在独立 Worktree 提交，主工作区不受影响；合并后可见"""
        repo = init_repo(tmp_path / "1_demo")
        mgr = WorktreeManager(repo)
        wt = mgr.create(3)

        (wt / "feature.txt").write_text("hello", encoding="utf-8")
        subprocess.run(["git", "-C", str(wt), "add", "."], check=True)
        subprocess.run(["git", "-C", str(wt), "commit", "-q", "-m", "task work"], check=True)

        # 主工作区还没有该文件（隔离生效）
        assert not (repo / "feature.txt").exists()

        mgr.merge(3)
        assert (repo / "feature.txt").exists()

    def test_remove_worktree(self, tmp_path):
        repo = init_repo(tmp_path / "1_demo")
        mgr = WorktreeManager(repo)
        wt = mgr.create(4)

        mgr.remove(4)
        assert not wt.exists()
        assert wt.resolve() not in [p.resolve() for p in mgr.list()]

    def test_remove_with_branch_deletion(self, tmp_path):
        repo = init_repo(tmp_path / "1_demo")
        mgr = WorktreeManager(repo)
        mgr.create(5)

        mgr.remove(5, delete_branch=True)
        assert "task-5" not in git_out(repo, "branch", "--list", "task-5")

    def test_create_on_non_git_dir_raises(self, tmp_path):
        d = tmp_path / "notgit"
        d.mkdir()
        mgr = WorktreeManager(d)
        with pytest.raises(WorktreeError):
            mgr.create(1)
