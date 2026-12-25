"""
受管项目工作区初始化服务（V0.1-03，对应 FR-01 AC-01-2）

职责：为新建项目创建最小固定骨架：
    workspaces/<project_id>_<slug>/
        ├── AGENTS.md          （从交付流程模板渲染）
        ├── PROJECT_STATUS.md  （从模板渲染，填入项目信息）
        ├── src/
        ├── tests/
        └── .git/              （git init）

动态结构（docs/、artifacts/ 等）由 AI 在各阶段按需创建，
不在初始化阶段预建（见 docs/02-architecture/workspace-structure.md）。
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from core.config import settings

# 仓库根目录：server/src/services/workspace_init.py → 上溯 3 层
_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_WORKSPACES_ROOT = _REPO_ROOT / "workspaces"
_DEFAULT_TEMPLATES_DIR = _REPO_ROOT / "assets" / "templates" / "delivery-workflow"

_DEFAULT_GITIGNORE = """# Python 缓存与虚拟环境
__pycache__/
*.py[cod]
*$py.class
.pytest_cache/
.pytest-tmp/
.mypy_cache/
.ruff_cache/
.coverage
htmlcov/
*.egg-info/
.venv/
venv/

# Node 依赖
node_modules/

# 平台运行日志与系统临时文件
runs/
*.tmp
*.log
.DS_Store
Thumbs.db
"""


def slugify(name: str) -> str:
    """把项目名转为目录用 slug：仅保留 ASCII 字母数字，其余替换为下划线。

    非 ASCII 名称（如纯中文）无法转为 ASCII 时回退为 "project"，
    目录名仍由 project_id 前缀保证唯一。
    """
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", name).strip("_").lower()
    return slug or "project"


@dataclass
class WorkspaceInitResult:
    """工作区初始化结果"""

    workspace_path: Path
    created: bool          # 本次是否新建（False 表示复用已有目录，幂等）
    git_initialized: bool  # git init 是否成功


class WorkspaceInitService:
    """工作区初始化服务。"""

    def __init__(
        self,
        workspaces_root: Path | None = None,
        templates_dir: Path | None = None,
    ) -> None:
        root = workspaces_root or (Path(settings.workspaces_root) if settings.workspaces_root else _DEFAULT_WORKSPACES_ROOT)
        tpl = templates_dir or (Path(settings.templates_dir) if settings.templates_dir else _DEFAULT_TEMPLATES_DIR)
        self.workspaces_root = Path(root)
        self.templates_dir = Path(tpl)

    def workspace_dir(self, project_id: int, project_name: str) -> Path:
        """计算项目工作区路径：<workspaces_root>/<project_id>_<slug>"""
        return self.workspaces_root / f"{project_id}_{slugify(project_name)}"

    def init_workspace(
        self,
        project_id: int,
        project_name: str,
        created_at: str,
    ) -> WorkspaceInitResult:
        """创建最小固定骨架并初始化 git。已存在时幂等复用。"""
        workspace = self.workspace_dir(project_id, project_name)
        created = not workspace.exists()
        workspace.mkdir(parents=True, exist_ok=True)

        # 最小固定骨架：src / tests
        (workspace / "src").mkdir(exist_ok=True)
        (workspace / "tests").mkdir(exist_ok=True)

        # AGENTS.md：来自模板（三节结构，第 1/2 节为 OPEN-01/02 预留 TODO）
        agents_path = workspace / "AGENTS.md"
        if not agents_path.exists():
            agents_path.write_text(
                (self.templates_dir / "AGENTS.md").read_text(encoding="utf-8"),
                encoding="utf-8",
            )

        # PROJECT_STATUS.md：填充占位符
        status_path = workspace / "PROJECT_STATUS.md"
        if not status_path.exists():
            status_tpl = (self.templates_dir / "PROJECT_STATUS.md").read_text(encoding="utf-8")
            status_content = (
                status_tpl
                .replace("{{project_name}}", project_name)
                .replace("{{project_id}}", str(project_id))
                .replace("{{created_at}}", created_at)
                .replace("{{current_phase}}", "00 项目初始化")
            )
            status_path.write_text(status_content, encoding="utf-8")

        # .gitignore：默认屏蔽运行时缓存/临时目录，避免污染 Git 历史与触发范围越界误报
        gitignore_path = workspace / ".gitignore"
        if not gitignore_path.exists():
            gitignore_path.write_text(_DEFAULT_GITIGNORE, encoding="utf-8")

        git_initialized = self._git_init(workspace)

        return WorkspaceInitResult(
            workspace_path=workspace,
            created=created,
            git_initialized=git_initialized,
        )

    @staticmethod
    def _git_init(workspace: Path) -> bool:
        """在工作区执行 git init 并生成初始提交；失败不抛异常，返回 False 由调用方记录事件。"""
        if (workspace / ".git").exists():
            return True
        try:
            subprocess.run(
                ["git", "init", "-q"],
                cwd=workspace,
                capture_output=True,
                check=True,
                timeout=30,
            )
            # 初始提交：让工作区仓库有 HEAD，供后续 Worktree / 分支 / 推送操作使用
            subprocess.run(
                ["git", "-C", str(workspace), "add", "-A"],
                capture_output=True,
                check=True,
                timeout=30,
            )
            subprocess.run(
                [
                    "git", "-C", str(workspace),
                    "-c", "user.name=AI Project Delivery Platform",
                    "-c", "user.email=platform@local",
                    "commit", "-q", "-m", "chore: 初始化工作区骨架",
                ],
                capture_output=True,
                check=True,
                timeout=30,
            )
            return True
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
            return False
