"""
V0.5 Skills 体系 + 平台组装提示词测试
"""

from pathlib import Path

from api import scheduler as scheduler_api
from core.config import settings
from core.database import get_db
from core.interfaces import ExecutionResult, ExecutionStatus
from main import app
from models.database import Project, Task
from services.prompt_builder import (
    build_task_prompt,
    load_skill,
    skill_key_for,
)

SKILL_KEYS = [
    "requirement-analysis",
    "solution-design",
    "ui-prototype",
    "coding-workflow",
    "test-and-fix",
    "documentation",
    "delivery-review",
]


class TestSkills:
    def test_all_skill_files_exist(self):
        for key in SKILL_KEYS:
            text = load_skill(key)
            assert text.strip(), f"缺少 Skill 文件: {key}"

    def test_skill_key_mapping(self):
        t = Task(stage="developing", task_type="development", name="x")
        assert skill_key_for(t) == "coding-workflow"

        t2 = Task(stage=None, task_type="testing", name="y")
        assert skill_key_for(t2) == "test-and-fix"

        t3 = Task(stage=None, task_type="documentation", name="z")
        assert skill_key_for(t3) == "documentation"


class TestPromptBuilder:
    def test_prompt_contains_all_sections(self, client):
        r = client.post("/api/v1/projects", json={
            "name": "提示词项目",
            "requirement_text": "做一个登录系统",
        })
        assert r.status_code == 201
        p = r.json()
        t = client.post("/api/v1/tasks", json={
            "project_id": p["id"],
            "name": "需求分析",
            "task_type": "requirement_analysis",
            "stage": "requirement_analysis",
            "description": "整理需求",
            "acceptance": ["需求规格存在"],
            "files_scope": ["docs/requirements/"],
        }).json()

        gen = app.dependency_overrides[get_db]()
        db = next(gen)
        try:
            project = db.get(Project, p["id"])
            task = db.get(Task, t["id"])
            prompt = build_task_prompt(db, project, task)

            assert "Skill: 需求分析" in prompt
            assert "任务名称: 需求分析" in prompt
            assert "整理需求" in prompt
            assert "需求规格存在" in prompt
            assert "docs/requirements/" in prompt
            assert "AGENTS.md" in prompt
            assert "docs/requirements/raw/requirement.md" in prompt
        finally:
            db.close()
            gen.close()


class TestSchedulerUsesAssembledPrompt:
    def test_tick_passes_assembled_prompt_to_executor(self, client, monkeypatch):
        monkeypatch.setattr(settings, "codex_executor", "mock")
        monkeypatch.setattr(settings, "codex_max_concurrency", 5)
        monkeypatch.setattr(settings, "max_concurrent_tasks", 5)

        captured: dict = {}

        class CaptureExecutor:
            async def execute(self, ctx):
                captured["prompt"] = ctx.prompt
                return ExecutionResult(status=ExecutionStatus.COMPLETED, output="ok")

            async def cancel(self, run_id):
                return True

            def is_authenticated(self):
                return True

        monkeypatch.setattr(scheduler_api, "get_executor", lambda n: CaptureExecutor())

        r = client.post("/api/v1/projects", json={
            "name": "提示词调度项目",
            "requirement_text": "做一个订单系统",
        })
        pid = r.json()["id"]
        client.post("/api/v1/tasks", json={
            "project_id": pid,
            "name": "需求分析",
            "task_type": "requirement_analysis",
            "stage": "requirement_analysis",
            "files_scope": ["docs/requirements/"],
        })
        r = client.post(f"/api/v1/scheduler/{pid}/tick")
        assert r.status_code == 200

        assert "Skill: 需求分析" in captured["prompt"]
        assert "任务名称: 需求分析" in captured["prompt"]
        assert "AGENTS.md" in captured["prompt"]
        assert "requirement.md" in captured["prompt"]
