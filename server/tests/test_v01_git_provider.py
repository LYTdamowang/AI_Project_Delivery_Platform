"""
V0.1-07 GitProvider 接口 + GitHubProvider 测试（FR-11）

使用注入的假 runner 验证命令构造与安全约束，不访问真实 GitHub。
"""

import asyncio
import subprocess

import pytest

from core.config import settings
from providers import GitHubProvider, GitProviderError, HighRiskOperationError


def fake_runner(responses):
    """构造假子进程执行器：按顺序返回 (returncode, stdout, stderr)，记录调用参数。"""
    calls: list[list[str]] = []
    queue = list(responses)

    def run(args, cwd=None):
        calls.append(list(args))
        rc, out, err = queue.pop(0) if queue else (0, "", "")
        return subprocess.CompletedProcess(args=args, returncode=rc, stdout=out, stderr=err)

    run.calls = calls
    return run


def make_provider(tmp_path, runner, platform_repo_url="https://github.com/me/platform"):
    ws = tmp_path / "workspaces"
    ws.mkdir(exist_ok=True)
    return GitHubProvider(
        runner=runner,
        workspaces_root=ws,
        platform_repo_url=platform_repo_url,
    ), ws


def make_project_dir(ws, name="1_demo"):
    project = ws / name
    project.mkdir(parents=True, exist_ok=True)
    return project


class TestPushSafety:
    """推送安全约束：路径、仓库分离、高风险审批、敏感信息扫描"""

    def test_push_rejects_path_outside_workspaces(self, tmp_path):
        runner = fake_runner([])
        provider, _ = make_provider(tmp_path, runner)
        outside = tmp_path / "elsewhere"
        outside.mkdir()
        with pytest.raises(GitProviderError) as exc:
            asyncio.run(provider.push(str(outside), "https://github.com/me/proj", "main"))
        assert "workspaces" in str(exc.value)
        assert runner.calls == [], "路径校验失败时不应调用 git"

    def test_push_rejects_platform_repo(self, tmp_path):
        runner = fake_runner([])
        provider, ws = make_provider(tmp_path, runner)
        project = make_project_dir(ws)
        with pytest.raises(GitProviderError) as exc:
            asyncio.run(provider.push(
                str(project),
                "https://github.com/me/platform.git",
                "main",
            ))
        assert "平台仓库" in str(exc.value)
        assert runner.calls == []

    def test_force_push_requires_approval(self, tmp_path):
        runner = fake_runner([])
        provider, ws = make_provider(tmp_path, runner)
        project = make_project_dir(ws)
        with pytest.raises(HighRiskOperationError):
            asyncio.run(provider.push(
                str(project), "https://github.com/me/proj", "main", force=True,
            ))
        assert runner.calls == []

    def test_push_blocks_on_secret_scan(self, tmp_path):
        runner = fake_runner([])
        provider, ws = make_provider(tmp_path, runner)
        project = make_project_dir(ws)
        (project / "config.py").write_text('KEY = "sk-' + "a" * 30 + '"\n', encoding="utf-8")
        with pytest.raises(GitProviderError) as exc:
            asyncio.run(provider.push(str(project), "https://github.com/me/proj", "main"))
        assert "敏感信息" in str(exc.value)
        assert runner.calls == []


class TestPushExecution:
    """推送命令构造、失败提示与代理重试"""

    def test_push_success_calls_git(self, tmp_path):
        runner = fake_runner([(0, "", "")])
        provider, ws = make_provider(tmp_path, runner)
        project = make_project_dir(ws)
        asyncio.run(provider.push(str(project), "https://github.com/me/proj", "main"))
        assert runner.calls == [[
            "git", "-C", str(project.resolve()),
            "push", "https://github.com/me/proj", "main",
        ]]

    def test_push_failure_raises_without_silent_fallback(self, tmp_path):
        runner = fake_runner([(1, "", "fatal: unable to access: connection reset")])
        provider, ws = make_provider(tmp_path, runner)
        project = make_project_dir(ws)
        with pytest.raises(GitProviderError) as exc:
            asyncio.run(provider.push(str(project), "https://github.com/me/proj", "main"))
        assert "不会静默回退" in str(exc.value)
        assert "connection reset" in str(exc.value)

    def test_push_retries_with_proxy_once(self, tmp_path, monkeypatch):
        monkeypatch.setattr(settings, "git_proxy_url", "http://127.0.0.1:7897")
        runner = fake_runner([
            (1, "", "fatal: connection reset"),
            (0, "", ""),
        ])
        provider, ws = make_provider(tmp_path, runner)
        project = make_project_dir(ws)
        asyncio.run(provider.push(str(project), "https://github.com/me/proj", "main"))
        assert len(runner.calls) == 2
        assert "http.proxy=http://127.0.0.1:7897" in runner.calls[1]
        assert "-c" in runner.calls[1]


class TestRepoAndPr:
    """create_repo / create_branch / create_pr / merge_pr / is_authenticated"""

    def test_create_repo(self, tmp_path):
        runner = fake_runner([(0, "https://github.com/me/new-repo\n", "")])
        provider, _ = make_provider(tmp_path, runner)
        info = asyncio.run(provider.create_repo("new-repo", private=True, description="desc"))
        assert info.url == "https://github.com/me/new-repo"
        assert info.visibility == "private"
        assert "--private" in runner.calls[0]
        assert "desc" in runner.calls[0]

    def test_create_branch(self, tmp_path):
        runner = fake_runner([
            (0, "abc123\n", ""),   # 取基准分支 sha
            (0, "", ""),           # 创建 ref
        ])
        provider, _ = make_provider(tmp_path, runner)
        branch = asyncio.run(provider.create_branch(
            "https://github.com/me/proj", "feature/x", "main",
        ))
        assert branch == "feature/x"
        assert "repos/me/proj/git/ref/heads/main" in runner.calls[0]
        assert "ref=refs/heads/feature/x" in runner.calls[1]
        assert "sha=abc123" in runner.calls[1]

    def test_create_pr_parses_number(self, tmp_path):
        runner = fake_runner([(0, "https://github.com/me/proj/pull/42\n", "")])
        provider, _ = make_provider(tmp_path, runner)
        pr = asyncio.run(provider.create_pr(
            "https://github.com/me/proj", "feature/x", "main", "标题", "body",
        ))
        assert pr.pr_number == 42
        assert pr.state == "open"
        assert pr.url.endswith("/pull/42")

    def test_merge_pr_requires_approval(self, tmp_path):
        runner = fake_runner([])
        provider, _ = make_provider(tmp_path, runner)
        with pytest.raises(HighRiskOperationError):
            asyncio.run(provider.merge_pr("https://github.com/me/proj", 1))
        assert runner.calls == []

    def test_merge_pr_approved(self, tmp_path):
        runner = fake_runner([(0, "", "")])
        provider, _ = make_provider(tmp_path, runner)
        asyncio.run(provider.merge_pr("https://github.com/me/proj", 1, approved=True))
        assert runner.calls[0][:4] == ["gh", "pr", "merge", "1"]

    def test_is_authenticated(self, tmp_path):
        provider_ok, _ = make_provider(tmp_path, fake_runner([(0, "", "")]))
        assert provider_ok.is_authenticated() is True
        provider_bad, _ = make_provider(tmp_path, fake_runner([(1, "", "not logged in")]))
        assert provider_bad.is_authenticated() is False
