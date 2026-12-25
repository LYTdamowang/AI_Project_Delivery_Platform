"""
V1.0 测试：断点恢复（AC-02-1）、阶段报告与交付包（FR-08 AC-08-1）、效果评估指标（FR-10）
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from sqlalchemy.orm import sessionmaker

from models.database import AgentRun, DocumentArtifact, Event, Task
from services.recovery import recover_interrupted_runs


class TestRecovery:
    """断点恢复与失败任务恢复（FR-02 AC-02-1 / FR-09）"""

    def test_recover_interrupted_runs_on_startup(self, client, engine):
        proj = client.post("/api/v1/projects", json={"name": "断点恢复项目"}).json()
        pid = proj["id"]
        with sessionmaker(bind=engine)() as db_session:
            task = Task(project_id=pid, name="中断任务", task_type="development", status="running")
            db_session.add(task)
            db_session.flush()
            run = AgentRun(
                task_id=task.id,
                project_id=pid,
                agent_type="dev_agent",
                run_type="initial",
                status="running",
            )
            db_session.add(run)
            db_session.commit()

            result = recover_interrupted_runs(db_session)
            assert task.id in result["recovered_tasks"]
            assert run.id in result["recovered_runs"]

            db_session.refresh(task)
            db_session.refresh(run)
            assert task.status == "pending"
            assert run.status == "failed"

            events = db_session.query(Event).filter(
                Event.project_id == pid, Event.event_type == "recovery.resumed"
            ).all()
            assert len(events) == 1

    def test_recover_failed_tasks_api(self, client, engine):
        proj = client.post("/api/v1/projects", json={"name": "失败恢复API"}).json()
        pid = proj["id"]
        with sessionmaker(bind=engine)() as db_session:
            task = Task(project_id=pid, name="失败任务", task_type="development", status="failed")
            db_session.add(task)
            db_session.commit()
            task_id = task.id

        res = client.post(f"/api/v1/projects/{pid}/recover")
        assert res.status_code == 200
        assert res.json()["recovered_task_ids"] == [task_id]

        with sessionmaker(bind=engine)() as db_session:
            refreshed = db_session.get(Task, task_id)
            assert refreshed is not None and refreshed.status == "pending"


class TestDeliveryService:
    """阶段报告与交付包生成（FR-08 AC-08-1）"""

    def test_generate_stage_report(self, client):
        proj = client.post("/api/v1/projects", json={"name": "阶段报告项目"}).json()
        pid = proj["id"]
        ws = Path(proj["project_path"])

        res = client.post(f"/api/v1/projects/{pid}/stage-report?stage=initializing")
        assert res.status_code == 200
        body = res.json()
        report_file = ws / body["file_path"]
        assert report_file.is_file()
        content = report_file.read_text(encoding="utf-8")
        assert "## 门禁检查" in content

    def test_generate_delivery_package_and_zip(self, client):
        proj = client.post("/api/v1/projects", json={"name": "交付包项目"}).json()
        pid = proj["id"]
        ws = Path(proj["project_path"])
        client.post(
            "/api/v1/tasks",
            json={
                "project_id": pid,
                "name": "实现核心功能",
                "task_type": "development",
                "stage": "developing",
                "acceptance": ["AC-01 通过"],
            },
        )

        res = client.post(f"/api/v1/projects/{pid}/delivery-package")
        assert res.status_code == 200
        body = res.json()
        assert len(body["files"]) == 3
        for rel in body["files"]:
            assert (ws / rel).is_file()

        zip_path = ws / body["zip_path"]
        assert zip_path.is_file()
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = zf.namelist()
            assert "docs/delivery/delivery-summary.md" in names
            assert "docs/delivery/coverage-matrix.md" in names
            assert "docs/delivery/acceptance-report.md" in names
            assert "PROJECT_STATUS.md" in names

        # 幂等重复生成不新增重复产物记录
        before = len(client.get(f"/api/v1/artifacts?project_id={pid}&document_type=delivery").json())
        client.post(f"/api/v1/projects/{pid}/delivery-package")
        after = len(client.get(f"/api/v1/artifacts?project_id={pid}&document_type=delivery").json())
        assert before == after == 4


class TestMetrics:
    """效果评估指标（FR-10）"""

    def test_project_and_global_metrics(self, client, engine):
        proj = client.post(
            "/api/v1/projects",
            json={"name": "指标测试项目", "template_id": 1},
        ).json()
        pid = proj["id"]

        with sessionmaker(bind=engine)() as db_session:
            t1 = Task(project_id=pid, name="T1", task_type="development", status="completed")
            db_session.add(t1)
            db_session.flush()
            db_session.add(AgentRun(
                task_id=t1.id, project_id=pid, agent_type="dev_agent",
                run_type="initial", status="completed", input_tokens=120, output_tokens=30,
            ))
            db_session.add(DocumentArtifact(
                project_id=pid, document_type="requirements", document_name="需求",
                file_path="docs/requirements/req.md", stage="requirement_analysis",
            ))
            db_session.add(DocumentArtifact(
                project_id=pid, document_type="architecture", document_name="架构",
                file_path="docs/architecture/arch.md", stage="design",
            ))
            db_session.add(DocumentArtifact(
                project_id=pid, document_type="delivery", document_name="交付",
                file_path="docs/delivery/summary.md", stage="delivering",
            ))
            db_session.add(Event(project_id=pid, event_type="human_review.done", message="ok"))
            db_session.add(Event(project_id=pid, event_type="task.rejected", message="redo"))
            db_session.commit()

        res = client.get(f"/api/v1/projects/{pid}/metrics")
        assert res.status_code == 200
        m = res.json()
        assert m["task_total"] == 1
        assert m["task_completed"] == 1
        assert m["task_completion_rate"] == 1.0
        assert m["first_pass_test_rate"] == 1.0
        assert m["human_interventions"] == 2
        assert m["rework_count"] == 1
        assert m["doc_completeness_rate"] == 0.5
        assert m["template_reused"] is True
        assert m["total_tokens"] == 150

        g_res = client.get("/api/v1/metrics/summary")
        assert g_res.status_code == 200
        g = g_res.json()
        assert g["project_total"] >= 1
        assert g["total_tokens"] >= 150
