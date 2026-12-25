"""
V1.0 测试：日志脱敏、双层 JSONL 日志通道、tasks.json 计划导入、工作流自动驱动（Mock 全闭环）
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.config import settings
from core.interfaces import ExecutionContext, ExecutionResult, ExecutionStatus
from executors import get_executor
from executors.mock import MockExecutor
from sqlalchemy.orm import sessionmaker
from services.run_logger import append_run_log, read_run_logs
from services.scheduler import Scheduler
from services.workflow_driver import parse_tasks_plan
from utils.redact import redact_data, redact_text


class TestRedact:
    """日志与事件脱敏规则（event-model.md 第 3 节）"""

    def test_redact_text_secrets(self):
        raw = (
            "openai=sk-1234567890abcdefghijklmnop "
            "gh=ghp_1234567890abcdefghijklmnopqrstuvwxyz1234 "
            "aws=AKIAIOSFODNN7EXAMPLE "
            "email=alice@example.com"
        )
        cleaned = redact_text(raw)
        assert "sk-1234567890" not in cleaned
        assert "[REDACTED_API_KEY]" in cleaned
        assert "ghp_1234567890" not in cleaned
        assert "[REDACTED_GH_TOKEN]" in cleaned
        assert "AKIAIOSFODNN7EXAMPLE" not in cleaned
        assert "[REDACTED_AWS_KEY]" in cleaned
        assert "alice@example.com" not in cleaned
        assert "[REDACTED_EMAIL]" in cleaned

    def test_redact_data_sensitive_keys(self):
        payload = {
            "user": "bob",
            "password": "my-secret-password",
            "nested": {
                "api_key": "abc",
                "auth_token": "xyz",
                "msg": "contact bob@company.org",
            },
            "items": ["sk-abcdefghij123456789012345"],
        }
        cleaned = redact_data(payload)
        assert cleaned["user"] == "bob"
        assert cleaned["password"] == "[REDACTED]"
        assert cleaned["nested"]["api_key"] == "[REDACTED]"
        assert cleaned["nested"]["auth_token"] == "[REDACTED]"
        assert cleaned["nested"]["msg"] == "contact [REDACTED_EMAIL]"
        assert cleaned["items"][0] == "[REDACTED_API_KEY]"


class TestRunLoggerAndApi:
    """双层日志通道与 GET /agents/{run_id}/logs"""

    def test_append_and_read_run_logs_redacted(self, tmp_path: Path):
        ws = tmp_path / "ws"
        ws.mkdir()
        path = append_run_log(
            ws,
            7,
            "info",
            "agent.output",
            "token is sk-1234567890abcdefghijklmnop",
            {"secret": "top-secret", "ok": "hello"},
        )
        assert path is not None and path.is_file()
        total, entries = read_run_logs(ws, 7)
        assert total == 1
        assert "[REDACTED_API_KEY]" in entries[0]["message"]
        assert entries[0]["details"]["secret"] == "[REDACTED]"
        assert entries[0]["details"]["ok"] == "hello"

    @pytest.mark.asyncio
    async def test_scheduler_writes_run_logs_and_api_returns(self, client, engine, tmp_path: Path):
        proj = client.post("/api/v1/projects", json={"name": "日志测试项目"}).json()
        task = client.post(
            "/api/v1/tasks",
            json={"project_id": proj["id"], "name": "日志任务", "task_type": "development"},
        ).json()

        def factory(ctx: ExecutionContext) -> ExecutionResult:
            return ExecutionResult(
                status=ExecutionStatus.COMPLETED,
                output="done sk-1234567890abcdefghijklmnop",
                raw_events=[{"level": "debug", "kind": "tool.called", "message": "read file"}],
            )

        with sessionmaker(bind=engine)() as db_session:
            await Scheduler(db_session, MockExecutor(result_factory=factory)).tick(proj["id"])

        runs = client.get(f"/api/v1/agents?task_id={task['id']}").json()
        assert len(runs) == 1
        run_id = runs[0]["id"]

        res = client.get(f"/api/v1/agents/{run_id}/logs")
        assert res.status_code == 200
        body = res.json()
        assert body["run_id"] == run_id
        assert body["total"] >= 3
        serialized = json.dumps(body["entries"], ensure_ascii=False)
        assert "sk-1234567890" not in serialized
        assert "[REDACTED_API_KEY]" in serialized


class TestTasksPlanImport:
    """tasks.json 校验与导入"""

    def test_parse_valid_and_cycle(self, tmp_path: Path):
        good = tmp_path / "tasks.json"
        good.write_text(json.dumps({
            "version": 1,
            "tasks": [
                {"key": "b", "name": "B", "depends_on": ["a"]},
                {"key": "a", "name": "A", "depends_on": []},
            ],
        }), encoding="utf-8")
        ordered = parse_tasks_plan(good)
        assert [t["key"] for t in ordered] == ["a", "b"]

        bad = tmp_path / "cycle.json"
        bad.write_text(json.dumps({
            "tasks": [
                {"key": "a", "name": "A", "depends_on": ["b"]},
                {"key": "b", "name": "B", "depends_on": ["a"]},
            ],
        }), encoding="utf-8")
        with pytest.raises(ValueError, match="循环依赖"):
            parse_tasks_plan(bad)

    def test_import_from_plan_api_idempotent(self, client):
        proj = client.post("/api/v1/projects", json={"name": "计划导入测试"}).json()
        ws = Path(proj["project_path"])
        plan_file = ws / "docs" / "plan" / "tasks.json"
        plan_file.parent.mkdir(parents=True, exist_ok=True)
        plan_file.write_text(json.dumps({
            "version": 1,
            "tasks": [
                {"key": "m1", "name": "模块1", "type": "development", "depends_on": [], "files_scope": ["src/m1/"]},
                {"key": "m2", "name": "模块2", "type": "development", "depends_on": ["m1"], "files_scope": ["src/m2/"]},
            ],
        }, ensure_ascii=False), encoding="utf-8")

        r1 = client.post(f"/api/v1/projects/{proj['id']}/tasks/from-plan")
        assert r1.status_code == 200
        created = r1.json()
        assert len(created) == 2
        assert created[1]["depends_on"] == [created[0]["id"]]

        # 幂等：重复导入不重复建任务
        r2 = client.post(f"/api/v1/projects/{proj['id']}/tasks/from-plan")
        assert r2.status_code == 200
        assert r2.json() == []


class TestWorkflowDriverEndToEnd:
    """POST /projects/{id}/drive?use_mock=true 端到端闭环（initializing → completed）"""

    def test_get_executor_mock_demo(self):
        ex = get_executor("mock-demo")
        assert ex.is_authenticated() is True

    def test_full_closed_loop_drive(self, client, monkeypatch):
        monkeypatch.setattr(settings, "codex_max_concurrency", 3)
        monkeypatch.setattr(settings, "max_concurrent_tasks", 3)
        proj = client.post("/api/v1/projects", json={"name": "V1.0 全闭环演示"}).json()
        pid = proj["id"]

        # 1) initializing → requirement_analysis → requirement_review（等待人工评审）
        r = client.post(f"/api/v1/projects/{pid}/drive?use_mock=true")
        assert r.status_code == 200
        assert r.json()["status"] == "requirement_review"
        assert r.json()["awaiting_review"] is True

        # 2) 人工通过需求评审 → design
        rv = client.post(f"/api/v1/projects/{pid}/review?approved=true")
        assert rv.status_code == 200
        assert rv.json()["status"] == "design"

        # 3) design → design_review
        r = client.post(f"/api/v1/projects/{pid}/drive?use_mock=true")
        assert r.status_code == 200
        assert r.json()["status"] == "design_review"
        assert r.json()["awaiting_review"] is True

        # 4) 人工通过方案评审 → prototyping
        rv = client.post(f"/api/v1/projects/{pid}/review?approved=true")
        assert rv.status_code == 200
        assert rv.json()["status"] == "prototyping"

        # 5) prototyping → developing
        r = client.post(f"/api/v1/projects/{pid}/drive?use_mock=true")
        assert r.status_code == 200
        assert r.json()["status"] == "developing"

        # 6) developing（从 tasks.json 导入 2 个并行 + 1 个依赖文档任务，多轮 tick 完成 → testing）
        for _ in range(5):
            r = client.post(f"/api/v1/projects/{pid}/drive?use_mock=true")
            assert r.status_code == 200
            if r.json()["status"] == "testing":
                break
        assert r.json()["status"] == "testing"

        # 7) testing → delivering
        r = client.post(f"/api/v1/projects/{pid}/drive?use_mock=true")
        assert r.status_code == 200
        assert r.json()["status"] == "delivering"

        # 8) delivering → completed
        r = client.post(f"/api/v1/projects/{pid}/drive?use_mock=true")
        assert r.status_code == 200
        assert r.json()["status"] == "completed"

        # 验证仪表盘与指标均可查询
        status = client.get(f"/api/v1/projects/{pid}/status").json()
        assert status["project"]["status"] == "completed"
        assert len(status["recent_runs"]) >= 6
        assert status["tasks"]["completed"] >= 7
