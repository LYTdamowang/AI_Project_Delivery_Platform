"""
V0.1-03 工作区初始化 & V0.1-04 AgentExecutor 抽象测试

覆盖：AC-01-2（项目创建后自动生成独立工作区：目录、Git 仓库、AGENTS.md、阶段文档骨架）
"""

import asyncio
from pathlib import Path

import pytest

from core.interfaces import ExecutionContext, ExecutionStatus
from executors import MockExecutor, get_executor
from services.workspace_init import WorkspaceInitService, slugify


def make_project(client, **kwargs) -> dict:
    payload = {"name": "测试项目", "priority": "normal", **kwargs}
    r = client.post("/api/v1/projects", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


# ─── V0.1-03 工作区初始化 ─────────────────────────────────────────────────────

class TestWorkspaceInit:
    """AC-01-2：项目创建后自动生成独立工作区"""

    def test_ac_01_2_create_project_initializes_workspace(self, client):
        p = make_project(client, name="My Web App")
        path = Path(p["project_path"])
        assert path.exists(), "工作区目录应被创建"
        assert path.name == f"{p['id']}_my_web_app"
        assert (path / "AGENTS.md").is_file()
        assert (path / "PROJECT_STATUS.md").is_file()
        assert (path / "src").is_dir()
        assert (path / "tests").is_dir()
        assert (path / ".git").is_dir(), "git init 应成功创建 .git 目录"

    def test_agents_md_has_three_sections(self, client):
        p = make_project(client, name="agents 检查")
        text = (Path(p["project_path"]) / "AGENTS.md").read_text(encoding="utf-8")
        assert "## 1. 公司 AI 行为约束" in text
        assert "## 2. 本项目开发规范" in text
        assert "## 3. 交付过程规范" in text
        # OPEN-01/02 注入点保留 TODO
        assert "TODO OPEN-02" in text
        assert "TODO OPEN-01" in text

    def test_project_status_rendered(self, client):
        p = make_project(client, name="StatusCheck")
        text = (Path(p["project_path"]) / "PROJECT_STATUS.md").read_text(encoding="utf-8")
        assert "StatusCheck" in text
        assert str(p["id"]) in text
        assert "{{" not in text, "占位符应全部被替换"

    def test_workspace_events_recorded(self, client):
        """FR-09：项目创建与工作区初始化必须留痕"""
        p = make_project(client, name="EventCheck")
        r = client.get(f"/api/v1/events?project_id={p['id']}")
        assert r.status_code == 200
        types = {e["event_type"] for e in r.json()}
        assert "project.created" in types
        assert "workspace.initialized" in types

    def test_init_idempotent(self, client):
        """重复初始化不报错、不覆盖已有文件"""
        p = make_project(client, name="Idem")
        svc = WorkspaceInitService()
        result = svc.init_workspace(p["id"], "Idem", "2026-12-24T00:00:00")
        assert result.created is False
        assert result.git_initialized is True

    def test_slugify(self):
        assert slugify("My Web App") == "my_web_app"
        assert slugify("订单系统") == "project", "纯非 ASCII 名称回退为 project"
        assert slugify("") == "project"


# ─── V0.1-04 AgentExecutor 抽象 + MockExecutor ───────────────────────────────

class TestMockExecutor:
    """AgentExecutor 抽象与 Mock 执行器"""

    def _ctx(self) -> ExecutionContext:
        return ExecutionContext(
            run_id=1,
            project_id=2,
            task_id=3,
            workspace_path="/tmp/workspace",
            prompt="做需求分析",
            agent_type="requirement_agent",
        )

    def test_execute_returns_completed(self):
        ex = MockExecutor()
        ctx = self._ctx()
        result = asyncio.run(ex.execute(ctx))
        assert result.status == ExecutionStatus.COMPLETED
        assert "requirement_agent" in result.output
        assert ex.calls == [ctx]

    def test_cancel_marks_run_failed(self):
        ex = MockExecutor()
        ctx = self._ctx()
        assert asyncio.run(ex.cancel(ctx.run_id)) is True
        result = asyncio.run(ex.execute(ctx))
        assert result.status == ExecutionStatus.FAILED
        assert result.error_message == "已取消"

    def test_is_authenticated(self):
        assert MockExecutor().is_authenticated() is True

    def test_get_executor_mock(self):
        assert isinstance(get_executor("mock"), MockExecutor)

    def test_get_executor_app_server(self):
        """2026-12-25 决策：平台统一采用 codex app-server，cli/sdk 已停用"""
        from executors import CodexAppServerExecutor

        assert isinstance(get_executor("app_server"), CodexAppServerExecutor)
        for deprecated in ("cli", "sdk"):
            with pytest.raises(ValueError) as exc:
                get_executor(deprecated)
            assert "app_server" in str(exc.value)

    def test_get_executor_unknown(self):
        with pytest.raises(ValueError):
            get_executor("nope")
