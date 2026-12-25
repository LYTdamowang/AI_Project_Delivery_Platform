"""
GitHubProvider — 基于 gh CLI 与 git 子进程的 GitProvider 实现（V0.1-07，FR-11）

安全约束（ADR-004 / FR-11）：
- 受管项目代码只能从 workspaces/ 下推送，禁止写回平台仓库
- 推送目标不得为平台自身仓库（仓库分离）
- 推送前做敏感信息扫描
- force push、合并 PR 属于高风险操作，必须显式审批（approved=True）
- 未登录/无权限/网络不可用时抛出明确异常，不静默回退到本地提交（AC-11-2）
- 网络：默认直连；失败且配置了 git_proxy_url 时，仅对该条命令临时走代理重试
"""

from __future__ import annotations

import asyncio
import re
import subprocess
from pathlib import Path
from typing import Callable

from core.config import settings
from core.interfaces import PRInfo, RepoInfo

# 仓库根目录：server/src/providers/github.py → 上溯 3 层
_REPO_ROOT = Path(__file__).resolve().parents[3]

# 敏感信息扫描模式（与 docs/02-architecture/event-model.md 脱敏规则一致）
_SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]
_SENSITIVE_FILENAMES = {".env", ".env.local", ".env.production"}
_SCAN_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__"}
_SCAN_MAX_BYTES = 1_000_000

Runner = Callable[[list[str], "Path | None"], subprocess.CompletedProcess]


class GitProviderError(RuntimeError):
    """Git 操作失败（AC-11-2：明确提示，不静默回退到本地提交）"""


class HighRiskOperationError(GitProviderError):
    """高风险操作未获审批（force push、合并到主分支等）"""


def _default_runner(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    """默认子进程执行器；命令缺失或超时转换为 GitProviderError。"""
    try:
        return subprocess.run(
            args,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
    except FileNotFoundError as exc:
        raise GitProviderError(f"命令不存在: {args[0]}（请确认已安装并在 PATH 中）") from exc
    except subprocess.TimeoutExpired as exc:
        raise GitProviderError(f"命令执行超时: {' '.join(args[:2])}") from exc


def _normalize_url(url: str) -> str:
    """归一化仓库 URL：去凭据、去 .git 后缀、去尾斜杠、小写。"""
    u = url.strip()
    if u.endswith(".git"):
        u = u[:-4]
    u = re.sub(r"^https?://[^@]+@", "https://", u)
    return u.rstrip("/").lower()


def _repo_slug(repo_url: str) -> str:
    """从仓库 URL 解析 owner/repo。"""
    parts = [p for p in _normalize_url(repo_url).split("/") if p]
    if len(parts) < 2:
        raise GitProviderError(f"无法从仓库地址解析 owner/repo: {repo_url}")
    return f"{parts[-2]}/{parts[-1]}"


class GitHubProvider:
    """GitProvider 的 GitHub 实现（gh CLI + git 子进程）。"""

    def __init__(
        self,
        runner: Runner | None = None,
        gh_cli_path: str | None = None,
        git_executable: str | None = None,
        workspaces_root: Path | str | None = None,
        platform_repo_url: str | None = None,
    ) -> None:
        self._runner = runner or _default_runner
        self.gh = gh_cli_path or settings.gh_cli_path
        self.git = git_executable or settings.git_executable
        self._workspaces_root = Path(workspaces_root) if workspaces_root else None
        self._platform_repo_url = platform_repo_url

    # ─── 安全校验 ───────────────────────────────────────────────────────────

    @property
    def workspaces_root(self) -> Path:
        if self._workspaces_root is not None:
            return self._workspaces_root
        if settings.workspaces_root:
            return Path(settings.workspaces_root)
        return _REPO_ROOT / "workspaces"

    def _platform_repo(self) -> str:
        """平台自身仓库 URL（用于仓库分离校验）。"""
        if self._platform_repo_url is not None:
            return _normalize_url(self._platform_repo_url)
        if settings.platform_repo_url:
            return _normalize_url(settings.platform_repo_url)
        cp = self._runner([self.git, "-C", str(_REPO_ROOT), "remote", "get-url", "origin"], None)
        if cp.returncode == 0:
            return _normalize_url(cp.stdout.strip())
        return ""

    def _validate_local_path(self, local_path: str) -> Path:
        """受管项目代码只能从 workspaces/ 下推送。"""
        path = Path(local_path).resolve()
        root = self.workspaces_root.resolve()
        if not path.is_relative_to(root):
            raise GitProviderError(f"受管项目代码只能从 workspaces/ 下推送（当前路径: {path}）")
        return path

    def _validate_repo_url(self, repo_url: str) -> str:
        """禁止把受管项目内容推送到平台自身仓库。"""
        platform = self._platform_repo()
        if platform and _normalize_url(repo_url) == platform:
            raise GitProviderError("禁止把受管项目内容推送到平台仓库（仓库分离约束，FR-11）")
        return repo_url

    def _scan_secrets(self, root: Path) -> list[str]:
        """扫描工作区文件中的疑似密钥，返回命中文件（相对路径）列表。"""
        findings: list[str] = []
        for file in root.rglob("*"):
            if not file.is_file():
                continue
            rel_parts = file.relative_to(root).parts
            if any(part in _SCAN_SKIP_DIRS for part in rel_parts):
                continue
            if file.name.lower() in _SENSITIVE_FILENAMES:
                findings.append(str(file.relative_to(root)))
                continue
            try:
                if file.stat().st_size > _SCAN_MAX_BYTES:
                    continue
                text = file.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if any(pattern.search(text) for pattern in _SECRET_PATTERNS):
                findings.append(str(file.relative_to(root)))
        return findings

    # ─── 认证 ───────────────────────────────────────────────────────────────

    def is_authenticated(self) -> bool:
        """检查 gh CLI 登录状态。"""
        cp = self._runner([self.gh, "auth", "status"], None)
        return cp.returncode == 0

    # ─── GitProvider 实现 ───────────────────────────────────────────────────

    async def create_repo(
        self,
        name: str,
        private: bool = True,
        description: str = "",
    ) -> RepoInfo:
        return await asyncio.to_thread(self._create_repo, name, private, description)

    def _create_repo(self, name: str, private: bool, description: str) -> RepoInfo:
        args = [self.gh, "repo", "create", name, "--private" if private else "--public"]
        if description:
            args += ["--description", description]
        cp = self._runner(args, None)
        if cp.returncode != 0:
            raise GitProviderError(f"创建仓库失败: {cp.stderr.strip() or cp.stdout.strip()}")
        lines = [line.strip() for line in cp.stdout.splitlines() if line.strip()]
        url = lines[-1] if lines else ""
        return RepoInfo(url=url, name=name, visibility="private" if private else "public")

    async def create_branch(self, repo_url: str, branch: str, from_ref: str = "main") -> str:
        return await asyncio.to_thread(self._create_branch, repo_url, branch, from_ref)

    def _create_branch(self, repo_url: str, branch: str, from_ref: str) -> str:
        slug = _repo_slug(repo_url)
        cp = self._runner(
            [self.gh, "api", f"repos/{slug}/git/ref/heads/{from_ref}", "--jq", ".object.sha"],
            None,
        )
        if cp.returncode != 0:
            raise GitProviderError(f"读取基准分支 {from_ref} 失败: {cp.stderr.strip() or cp.stdout.strip()}")
        sha = cp.stdout.strip()
        cp = self._runner(
            [self.gh, "api", f"repos/{slug}/git/refs", "-f", f"ref=refs/heads/{branch}", "-f", f"sha={sha}"],
            None,
        )
        if cp.returncode != 0:
            raise GitProviderError(f"创建分支失败: {cp.stderr.strip() or cp.stdout.strip()}")
        return branch

    async def push(
        self,
        local_path: str,
        repo_url: str,
        branch: str,
        force: bool = False,
        approved: bool = False,
    ) -> None:
        return await asyncio.to_thread(self._push, local_path, repo_url, branch, force, approved)

    def _push(self, local_path: str, repo_url: str, branch: str, force: bool, approved: bool) -> None:
        path = self._validate_local_path(local_path)
        self._validate_repo_url(repo_url)
        if force and not approved:
            raise HighRiskOperationError("force push 属于高风险操作，需要人工审批（approved=True）")
        findings = self._scan_secrets(path)
        if findings:
            raise GitProviderError(
                f"推送前敏感信息扫描未通过，发现疑似密钥: {', '.join(findings[:5])}"
            )

        args = [self.git, "-C", str(path), "push", repo_url, branch]
        if force:
            args.append("--force")
        cp = self._runner(args, None)

        # 直连失败时，仅对该条命令临时走代理重试（ADR-004）
        if cp.returncode != 0 and settings.git_proxy_url:
            proxy_args = [
                self.git, "-C", str(path),
                "-c", f"http.proxy={settings.git_proxy_url}",
                "push", repo_url, branch,
            ]
            if force:
                proxy_args.append("--force")
            cp = self._runner(proxy_args, None)

        if cp.returncode != 0:
            raise GitProviderError(
                f"推送失败（不会静默回退到本地提交）: {cp.stderr.strip() or cp.stdout.strip()}"
            )

    async def create_pr(
        self,
        repo_url: str,
        head: str,
        base: str,
        title: str,
        body: str = "",
    ) -> PRInfo:
        return await asyncio.to_thread(self._create_pr, repo_url, head, base, title, body)

    def _create_pr(self, repo_url: str, head: str, base: str, title: str, body: str) -> PRInfo:
        args = [
            self.gh, "pr", "create",
            "--repo", repo_url,
            "--head", head,
            "--base", base,
            "--title", title,
        ]
        if body:
            args += ["--body", body]
        cp = self._runner(args, None)
        if cp.returncode != 0:
            raise GitProviderError(f"创建 PR 失败: {cp.stderr.strip() or cp.stdout.strip()}")
        lines = [line.strip() for line in cp.stdout.splitlines() if line.strip()]
        url = lines[-1] if lines else ""
        match = re.search(r"/pull/(\d+)", url)
        number = int(match.group(1)) if match else 0
        return PRInfo(pr_number=number, url=url, title=title, state="open")

    async def merge_pr(self, repo_url: str, pr_number: int, approved: bool = False) -> None:
        return await asyncio.to_thread(self._merge_pr, repo_url, pr_number, approved)

    def _merge_pr(self, repo_url: str, pr_number: int, approved: bool) -> None:
        if not approved:
            raise HighRiskOperationError("合并 PR 属于高风险操作，需要人工审批（approved=True）")
        cp = self._runner(
            [self.gh, "pr", "merge", str(pr_number), "--repo", repo_url, "--merge"],
            None,
        )
        if cp.returncode != 0:
            raise GitProviderError(f"合并 PR 失败: {cp.stderr.strip() or cp.stdout.strip()}")
