"""
WorktreeManager — Git Worktree 隔离（V0.2-04，FR-03）

多个写入型 Agent 并行时，每个任务在独立的 Git Worktree（独立分支 + 独立目录）
中工作，完成后合并回主工作区再执行集成测试，避免同一 Git 工作目录被并发修改
（docs/02-architecture/workflow-design.md 第 4 节）。

Worktree 目录默认位于 <workspaces_root>/.worktrees/<repo>_task_<id>，
处于 workspaces/ 下，满足 GitProvider 的推送路径校验。
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import time
from pathlib import Path
from typing import Callable

Runner = Callable[..., subprocess.CompletedProcess]


def _force_remove_readonly(func, path, _exc) -> None:
    """Windows 下清除只读属性后重试删除（常见于 .git 元数据文件）。"""
    try:
        os.chmod(path, stat.S_IWRITE)
    except OSError:
        pass
    func(path)


class WorktreeError(RuntimeError):
    """Git Worktree 操作失败"""


def _default_runner(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            args,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
    except FileNotFoundError as exc:
        raise WorktreeError(f"命令不存在: {args[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise WorktreeError(f"命令执行超时: {' '.join(args[:2])}") from exc


class WorktreeManager:
    """管理受管项目工作区的 Git Worktree 隔离。"""

    def __init__(
        self,
        repo_path: str | Path,
        worktrees_root: str | Path | None = None,
        runner: Runner | None = None,
        git_executable: str = "git",
    ) -> None:
        self.repo_path = Path(repo_path).resolve()
        if worktrees_root is not None:
            self.worktrees_root = Path(worktrees_root).resolve()
        else:
            # 默认放在 workspaces/.worktrees/ 下（与受管项目工作区同级）
            self.worktrees_root = self.repo_path.parent / ".worktrees"
        self.git = git_executable
        self._runner = runner or _default_runner

    def _git(self, *args: str) -> subprocess.CompletedProcess:
        return self._runner([self.git, "-C", str(self.repo_path), *args], None)

    # ─── 命名 ───────────────────────────────────────────────────────────────

    def branch_name(self, task_id: int) -> str:
        return f"task-{task_id}"

    def worktree_path(self, task_id: int) -> Path:
        return self.worktrees_root / f"{self.repo_path.name}_task_{task_id}"

    # ─── 操作 ───────────────────────────────────────────────────────────────

    @staticmethod
    def is_valid_worktree(path: Path) -> bool:
        """判断目录是否为有效的 Git Worktree（必须含 .git 文件或目录）。"""
        return path.is_dir() and (path / ".git").exists()

    def create(self, task_id: int, branch: str | None = None, base_ref: str = "HEAD") -> Path:
        """为任务创建独立 Worktree（新分支）。

        若目录已存在且为有效 Worktree 则幂等返回；若为不含 `.git` 的僵尸残留目录
        （例如此前 Windows 下 remove 报 Permission denied 后留下的空目录），先清理再重建，
        避免后续 `git status` 向上穿透到平台主仓库。
        """
        path = self.worktree_path(task_id)
        if self.is_valid_worktree(path):
            return path
        if path.exists():
            try:
                shutil.rmtree(path, onerror=_force_remove_readonly)
            except OSError:
                from executors.codex_app_server import recycle_shared_app_server_if_idle_sync
                recycle_shared_app_server_if_idle_sync()
                try:
                    shutil.rmtree(path, onerror=_force_remove_readonly)
                except OSError as exc:
                    raise WorktreeError(f"清理残留无效 worktree 目录失败: {exc}") from exc
            self._git("worktree", "prune")
        branch = branch or self.branch_name(task_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        cp = self._git("worktree", "add", "-B", branch, str(path), base_ref)
        if cp.returncode != 0:
            raise WorktreeError(f"创建 worktree 失败: {cp.stderr.strip() or cp.stdout.strip()}")
        return path

    def list(self) -> list[Path]:
        """列出当前所有 worktree 路径（含主工作区）"""
        cp = self._git("worktree", "list", "--porcelain")
        if cp.returncode != 0:
            raise WorktreeError(f"列出 worktree 失败: {cp.stderr.strip() or cp.stdout.strip()}")
        paths: list[Path] = []
        for line in cp.stdout.splitlines():
            if line.startswith("worktree "):
                paths.append(Path(line[len("worktree "):].strip()))
        return paths

    def remove(self, task_id: int, delete_branch: bool = False) -> None:
        """移除任务 Worktree；可选同时删除任务分支。"""
        path = self.worktree_path(task_id)
        if path.exists():
            last_err = ""
            removed = False
            for attempt in range(3):
                cp = self._git("worktree", "remove", "--force", str(path))
                if cp.returncode == 0:
                    removed = True
                    break
                last_err = cp.stderr.strip() or cp.stdout.strip()
                if attempt < 2:
                    time.sleep(0.25)
            if not removed and path.exists():
                # 兜底清理（处理 Windows 只读文件残留）
                try:
                    shutil.rmtree(path, onerror=_force_remove_readonly)
                except OSError as exc:
                    last_err = last_err or str(exc)
            if path.exists():
                raise WorktreeError(f"移除 worktree 失败: {last_err}")
        if delete_branch:
            cp = self._git("branch", "-D", self.branch_name(task_id))
            if cp.returncode != 0 and "not found" not in (cp.stderr or "").lower():
                raise WorktreeError(f"删除分支失败: {cp.stderr.strip() or cp.stdout.strip()}")
        # 清理失效的 worktree 管理引用
        self._git("worktree", "prune")

    def merge(self, task_id: int, no_ff: bool = True) -> None:
        """把任务分支合并回主工作区当前分支（默认 --no-ff）；冲突时自动 abort 保持主工作区干净。"""
        branch = self.branch_name(task_id)
        identity = ["-c", "user.name=AI Project Delivery Platform", "-c", "user.email=platform@local"]
        if no_ff:
            args = [*identity, "merge", "--no-ff", branch, "-m", f"merge task-{task_id}"]
        else:
            args = [*identity, "merge", branch]
        cp = self._git(*args)
        if cp.returncode != 0:
            err = cp.stderr.strip() or cp.stdout.strip()
            self._git("merge", "--abort")
            raise WorktreeError(f"合并任务分支失败（已自动回滚）: {err}")
