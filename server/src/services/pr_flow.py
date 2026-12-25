"""
TaskDeliveryFlow — GitHub 分支 + PR 任务交付流程（V0.2-05，FR-11）

流程：任务分支/Worktree → 提交本地改动 → 推送 → 创建 PR →（人工审批）合并
全过程写入事件，满足 AC-11-1：一个任务从建分支到 PR 合并的全过程，
都能在平台里追溯到对应的 Task。

事件：branch.created / repo.pushed / pr.created / pr.reviewed / pr.merged
"""

from __future__ import annotations

import copy
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from core.interfaces import GitProvider
from models.database import Event, Project, Task
from services.worktree import WorktreeManager

# 提交身份（工作区未配置 git user 时兜底，不影响全局 gitconfig）
_GIT_IDENTITY = [
    "-c", "user.name=AI Project Delivery Platform",
    "-c", "user.email=platform@local",
]


class PRFlowError(RuntimeError):
    """任务交付流程错误（前置条件不满足、无 PR 等）"""


@dataclass
class TaskDeliveryResult:
    """任务交付结果"""

    task_id: int
    branch: str
    pr_number: int
    pr_url: str


def _git(path: Path, *args: str) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["GIT_CEILING_DIRECTORIES"] = str(path.resolve().parent)
    try:
        return subprocess.run(
            ["git", "-C", str(path), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            env=env,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        raise PRFlowError(f"git 命令执行失败: {exc}") from exc


def commit_all(path: Path, message: str) -> bool:
    """提交 path 下全部改动；无改动时返回 False。"""
    if not (path / ".git").exists():
        raise PRFlowError(f"目录不是有效的 Git 仓库或 Worktree: {path}")
    status = _git(path, "status", "--porcelain")
    if status.returncode != 0:
        raise PRFlowError(f"git status 失败: {status.stderr.strip() or status.stdout.strip()}")
    if not status.stdout.strip():
        return False
    add = _git(path, "add", "-A")
    if add.returncode != 0:
        raise PRFlowError(f"git add 失败: {add.stderr.strip() or add.stdout.strip()}")
    commit = _git(path, *_GIT_IDENTITY, "commit", "-q", "-m", message)
    if commit.returncode != 0:
        raise PRFlowError(f"git commit 失败: {commit.stderr.strip() or commit.stdout.strip()}")
    return True


class TaskDeliveryFlow:
    """任务交付流程（每个任务 = 一个分支 + 一个 PR）。"""

    def __init__(
        self,
        db: Session,
        provider: GitProvider,
        worktree_manager: WorktreeManager | None = None,
    ) -> None:
        self.db = db
        self.provider = provider
        self.worktree_manager = worktree_manager

    # ─── 内部辅助 ───────────────────────────────────────────────────────────

    def _emit(
        self,
        project_id: int,
        task_id: int,
        event_type: str,
        message: str,
        severity: str = "info",
        details: dict | None = None,
    ) -> None:
        self.db.add(Event(
            project_id=project_id,
            task_id=task_id,
            event_type=event_type,
            severity=severity,
            message=message,
            details=details or {},
            context={},
        ))

    def _get(self, task_id: int) -> tuple[Task, Project]:
        task = self.db.get(Task, task_id)
        if task is None:
            raise PRFlowError(f"任务不存在: {task_id}")
        project = self.db.get(Project, task.project_id)
        if project is None:
            raise PRFlowError(f"项目不存在: {task.project_id}")
        if not project.git_repository:
            raise PRFlowError("项目未关联 Git 仓库（git_repository 为空），请先关联仓库")
        if not project.project_path:
            raise PRFlowError("项目工作区未初始化")
        return task, project

    # ─── 对外操作 ───────────────────────────────────────────────────────────

    async def deliver_task(
        self,
        task_id: int,
        base: str = "main",
        title: str | None = None,
        body: str = "",
    ) -> TaskDeliveryResult:
        """任务交付：建分支/Worktree → 提交 → 推送 → 创建 PR。"""
        task, project = self._get(task_id)
        branch = f"task-{task_id}"
        workspace = Path(project.project_path)

        # 1. 任务分支 / Worktree（隔离并行写入）
        if self.worktree_manager is not None:
            work_path = self.worktree_manager.create(task_id, branch=branch)
        else:
            work_path = workspace
        self._emit(
            project.id, task.id, "branch.created",
            f"创建任务分支 {branch}",
            details={"branch": branch, "path": str(work_path)},
        )

        # 2. 提交本地改动（无改动也允许继续，便于空任务流程验证）
        committed = commit_all(work_path, f"task-{task_id}: {task.name}")

        # 3. 推送到远程
        await self.provider.push(str(work_path), project.git_repository, branch)
        self._emit(
            project.id, task.id, "repo.pushed",
            f"推送分支 {branch}",
            details={"branch": branch, "repo": project.git_repository, "committed": committed},
        )

        # 4. 创建 PR
        pr_title = title or f"Task {task_id}: {task.name}"
        pr_body = body or (
            f"由 AI Project Delivery Platform 自动创建\n\n"
            f"- 任务: {task.name}\n- 分支: {branch}\n- 目标分支: {base}"
        )
        pr = await self.provider.create_pr(
            project.git_repository, head=branch, base=base, title=pr_title, body=pr_body,
        )
        self._emit(
            project.id, task.id, "pr.created",
            f"创建 PR #{pr.pr_number}",
            details={"pr_number": pr.pr_number, "url": pr.url, "branch": branch},
        )

        # 记录 PR 信息，便于后续评审/合并与追溯（AC-11-1）
        # 注意：必须深拷贝再赋值，否则原地修改嵌套 dict 时 SQLAlchemy
        # 检测不到 JSON 列变化，不会发出 UPDATE。
        cfg = copy.deepcopy(task.config or {})
        cfg["pr"] = {"number": pr.pr_number, "url": pr.url, "branch": branch, "state": pr.state}
        task.config = cfg
        self.db.commit()

        return TaskDeliveryResult(
            task_id=task.id,
            branch=branch,
            pr_number=pr.pr_number,
            pr_url=pr.url,
        )

    async def review_pr(self, task_id: int, approved: bool) -> None:
        """评审任务 PR：通过则合并（高风险操作，此处已视为人工审批），打回则不合并。"""
        task, project = self._get(task_id)
        cfg = copy.deepcopy(task.config or {})
        pr = cfg.get("pr")
        if not pr:
            raise PRFlowError("该任务尚未创建 PR")

        self._emit(
            project.id, task.id, "pr.reviewed",
            f"PR #{pr['number']} 评审: {'通过' if approved else '打回'}",
            details={"pr_number": pr["number"], "approved": approved},
        )

        if approved:
            await self.provider.merge_pr(project.git_repository, pr["number"], approved=True)
            self._emit(
                project.id, task.id, "pr.merged",
                f"PR #{pr['number']} 已合并",
                details={"pr_number": pr["number"], "url": pr.get("url", "")},
            )
            pr["state"] = "merged"
            cfg["pr"] = pr
            task.config = cfg

        self.db.commit()
