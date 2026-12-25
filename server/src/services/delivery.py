"""
文档与交付包中心（FR-08 AC-08-1）

职责：
- generate_stage_report()：生成标准化阶段报告 stage-report-<stage>.md，幂等登记产物并写事件
- generate_delivery_package()：生成 delivery-summary.md、coverage-matrix.md、acceptance-report.md
  与 Zip 交付包 artifacts/delivery/project-<id>-delivery.zip，全部幂等登记为 delivery 产物
"""

from __future__ import annotations

import zipfile
from datetime import datetime, UTC
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from models.database import DocumentArtifact, Event, Project, Task, TechnologyComponent
from services.workflow_engine import WorkflowEngine
from workflow.state_machine import forward_states


def _upsert_artifact(
    db: Session,
    project_id: int,
    *,
    document_type: str,
    document_name: str,
    file_path: str,
    stage: str,
) -> DocumentArtifact:
    existing = (
        db.query(DocumentArtifact)
        .filter(DocumentArtifact.project_id == project_id, DocumentArtifact.file_path == file_path)
        .first()
    )
    if existing is not None:
        existing.document_type = document_type
        existing.document_name = document_name
        existing.stage = stage
        return existing
    artifact = DocumentArtifact(
        project_id=project_id,
        document_type=document_type,
        document_name=document_name,
        file_path=file_path,
        stage=stage,
        version="1.0",
    )
    db.add(artifact)
    db.flush()
    return artifact


class DeliveryService:
    """受管项目阶段报告与交付包生成服务。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def _get_project_and_root(self, project_id: int) -> tuple[Project, Path]:
        project = self.db.get(Project, project_id)
        if project is None:
            raise LookupError(f"项目不存在: {project_id}")
        root = Path(project.project_path or "")
        if not project.project_path or not root.is_dir():
            raise ValueError("项目工作区未初始化或目录不存在")
        return project, root

    def generate_stage_report(self, project_id: int, stage: str | None = None) -> dict[str, Any]:
        """生成指定阶段（默认当前阶段）的 stage-report-<stage>.md。"""
        project, root = self._get_project_and_root(project_id)
        target_stage = stage or project.status

        tasks = (
            self.db.query(Task)
            .filter(Task.project_id == project_id, Task.stage == target_stage)
            .order_by(Task.id)
            .all()
        )
        artifacts = (
            self.db.query(DocumentArtifact)
            .filter(DocumentArtifact.project_id == project_id, DocumentArtifact.stage == target_stage)
            .order_by(DocumentArtifact.id)
            .all()
        )

        engine = WorkflowEngine(self.db)
        candidates = sorted(forward_states(project.status))
        next_target = candidates[0] if len(candidates) == 1 else (
            "design" if project.status == "requirement_review" else
            "prototyping" if project.status == "design_review" else
            "delivering" if project.status == "testing" else None
        )
        checks = engine.gate_checklist(project, project.status, next_target) if next_target else []
        all_passed = all(c["passed"] for c in checks) if checks else True

        now_str = datetime.now(UTC).isoformat()
        lines = [
            f"# 阶段报告 — {target_stage}",
            "",
            f"- 项目：{project.name}（ID: {project.id}）",
            f"- 当前项目状态：`{project.status}`",
            f"- 生成时间：{now_str}",
            "",
            "## 阶段任务",
            "",
        ]
        if tasks:
            lines += ["| ID | 任务名称 | 类型 | 状态 |", "|----|----------|------|------|"]
            for t in tasks:
                lines.append(f"| {t.id} | {t.name} | {t.task_type or '—'} | {t.status} |")
        else:
            lines.append("- 当前阶段暂无任务记录。")

        lines += ["", "## 阶段产物", ""]
        if artifacts:
            lines += ["| ID | 类型 | 名称 | 路径 |", "|----|------|------|------|"]
            for a in artifacts:
                lines.append(f"| {a.id} | {a.document_type} | {a.document_name} | `{a.file_path}` |")
        else:
            lines.append("- 当前阶段暂无已登记产物。")

        lines += [
            "",
            "## 门禁检查",
            "",
            "| 条件 | 状态 | 说明 |",
            "|------|------|------|",
        ]
        if checks:
            for c in checks:
                mark = "✅" if c["passed"] else "❌"
                lines.append(f"| {c['condition']} | {mark} | {c.get('detail') or '—'} |")
        else:
            lines.append("| 当前阶段无待检门禁 | ✅ | — |")

        conclusion = "✅ 可进入下一阶段" if all_passed else "❌ 暂不可进入下一阶段"
        lines += ["", f"**结论：{conclusion}**", ""]

        rel_path = f"docs/delivery/stage-report-{target_stage}.md"
        out_file = root / rel_path
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text("\n".join(lines), encoding="utf-8")

        artifact = _upsert_artifact(
            self.db,
            project.id,
            document_type="delivery",
            document_name=f"阶段报告（{target_stage}）",
            file_path=rel_path,
            stage=target_stage,
        )
        self.db.add(Event(
            project_id=project.id,
            event_type="stage.report_updated",
            severity="info",
            message=f"生成阶段报告: {rel_path}",
            details={"stage": target_stage, "file_path": rel_path},
            context={},
        ))
        self.db.commit()
        return {
            "project_id": project.id,
            "stage": target_stage,
            "file_path": rel_path,
            "artifact_id": artifact.id,
        }

    def generate_delivery_package(self, project_id: int) -> dict[str, Any]:
        """生成项目交付文档三件套与 Zip 交付包（AC-08-1）。"""
        project, root = self._get_project_and_root(project_id)
        tasks = self.db.query(Task).filter(Task.project_id == project_id).order_by(Task.id).all()
        artifacts = (
            self.db.query(DocumentArtifact)
            .filter(DocumentArtifact.project_id == project_id)
            .order_by(DocumentArtifact.id)
            .all()
        )
        components = (
            self.db.query(TechnologyComponent)
            .filter(TechnologyComponent.project_id == project_id)
            .order_by(TechnologyComponent.id)
            .all()
        )

        delivery_dir = root / "docs" / "delivery"
        delivery_dir.mkdir(parents=True, exist_ok=True)
        now_str = datetime.now(UTC).isoformat()

        # 1) 交付说明
        summary_lines = [
            "# 交付说明",
            "",
            f"- 项目名称：{project.name}",
            f"- 项目 ID：{project.id}",
            f"- 客户：{project.customer or '—'}",
            f"- 技术类型：{project.technology_type or '—'}",
            f"- 当前状态：`{project.status}`",
            f"- 生成时间：{now_str}",
            "",
            "## 技术组件",
            "",
        ]
        if components:
            for c in components:
                summary_lines.append(f"- {c.name}（{c.technology_type or '—'}，路径：`{c.relative_path or '.'}`）")
        else:
            summary_lines.append("- 未单独登记技术组件。")

        summary_lines += ["", "## 已有产物清单", "", "| ID | 类型 | 名称 | 阶段 | 路径 |", "|----|------|------|------|------|"]
        for a in artifacts:
            summary_lines.append(f"| {a.id} | {a.document_type} | {a.document_name} | {a.stage or '—'} | `{a.file_path}` |")
        if not artifacts:
            summary_lines.append("| — | — | 暂无产物 | — | — |")

        summary_rel = "docs/delivery/delivery-summary.md"
        (root / summary_rel).write_text("\n".join(summary_lines) + "\n", encoding="utf-8")

        # 2) 需求覆盖矩阵（按任务与验收标准汇总）
        matrix_lines = [
            "# 需求覆盖矩阵",
            "",
            "| 任务 ID | 任务名称 | 阶段 | 状态 | 验收标准 |",
            "|---------|----------|------|------|----------|",
        ]
        if tasks:
            for t in tasks:
                acc = "；".join(t.acceptance) if t.acceptance else "—"
                matrix_lines.append(f"| {t.id} | {t.name} | {t.stage or '—'} | {t.status} | {acc} |")
        else:
            matrix_lines.append("| — | 暂无任务记录 | — | — | — |")

        matrix_rel = "docs/delivery/coverage-matrix.md"
        (root / matrix_rel).write_text("\n".join(matrix_lines) + "\n", encoding="utf-8")

        # 3) 验收报告
        completed_n = sum(1 for t in tasks if t.status == "completed")
        failed_n = sum(1 for t in tasks if t.status == "failed")
        test_reports = [a for a in artifacts if a.document_type == "test_report"]
        gate_ok = failed_n == 0 and bool(tasks) and completed_n == len(
            [t for t in tasks if t.status != "cancelled"]
        )
        acceptance_lines = [
            "# 验收报告",
            "",
            f"- 项目：{project.name}（ID: {project.id}）",
            f"- 任务总数：{len(tasks)}（已完成：{completed_n}，失败：{failed_n}）",
            f"- 测试报告产物数：{len(test_reports)}",
            f"- 生成时间：{now_str}",
            "",
            "## 门禁检查",
            "",
            "| 条件 | 状态 | 说明 |",
            "|------|------|------|",
            f"| 无失败任务 | {'✅' if failed_n == 0 else '❌'} | 失败任务数：{failed_n} |",
            f"| 存在测试报告 | {'✅' if test_reports else '❌'} | 数量：{len(test_reports)} |",
            f"| 任务完成情况 | {'✅' if gate_ok else '❌'} | {completed_n}/{len(tasks)} |",
            "",
            f"**结论：{'✅ 具备最终交付验收条件' if gate_ok else '◐ 请人工复核未完成项'}**",
            "",
        ]
        acceptance_rel = "docs/delivery/acceptance-report.md"
        (root / acceptance_rel).write_text("\n".join(acceptance_lines), encoding="utf-8")

        # 4) Zip 交付包
        zip_rel = f"artifacts/delivery/project-{project.id}-delivery.zip"
        zip_path = root / zip_rel
        zip_path.parent.mkdir(parents=True, exist_ok=True)
        included: list[str] = []
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for rel_dir in ("docs", "artifacts/reports", "artifacts/screenshots"):
                target_dir = root / rel_dir
                if not target_dir.is_dir():
                    continue
                for f in sorted(target_dir.rglob("*")):
                    if f.is_file():
                        arc = f.relative_to(root).as_posix()
                        zf.write(f, arcname=arc)
                        included.append(arc)
            for top_file in ("PROJECT_STATUS.md", "AGENTS.md"):
                f = root / top_file
                if f.is_file():
                    zf.write(f, arcname=top_file)
                    included.append(top_file)

        # 幂等登记 4 个产物
        docs_meta = [
            (summary_rel, "交付说明"),
            (matrix_rel, "需求覆盖矩阵"),
            (acceptance_rel, "验收报告"),
            (zip_rel, f"项目交付包（{len(included)} 个文件）"),
        ]
        artifact_ids: list[int] = []
        for rel_path, doc_name in docs_meta:
            art = _upsert_artifact(
                self.db,
                project.id,
                document_type="delivery",
                document_name=doc_name,
                file_path=rel_path,
                stage="delivering",
            )
            artifact_ids.append(art.id)

        self.db.add(Event(
            project_id=project.id,
            event_type="artifact.created",
            severity="info",
            message=f"生成交付包: {zip_rel}（共 {len(included)} 个文件）",
            details={"zip_path": zip_rel, "files": [m[0] for m in docs_meta], "file_count": len(included)},
            context={},
        ))
        self.db.commit()
        return {
            "project_id": project.id,
            "files": [summary_rel, matrix_rel, acceptance_rel],
            "zip_path": zip_rel,
            "artifact_ids": artifact_ids,
        }
