"""
QualityCenter — 自动化质量中心（V0.3-04，FR-07）

按项目关联的已验证 Adapter 执行 build / test / lint：
- 只允许使用已验证的 Adapter（AC-05-1：未验证不可复用）
- 事件：build.started / build.passed / build.failed /
        test.started / test.passed / test.failed / lint.completed
- 测试通过时登记 test_report 产物（供阶段门禁 testing→delivering 使用）
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from core.interfaces import QualityRunner
from models.database import DocumentArtifact, Event, Project, TechnologyAdapter, TechnologyComponent
from services.quality import SubprocessQualityRunner


class QualityCenterError(RuntimeError):
    """质量中心错误（未关联 Adapter、Adapter 未验证、无质量命令等）"""


@dataclass
class QualityRunSummary:
    project_id: int
    adapter_id: int
    passed: bool
    results: list[dict]


class QualityCenter:
    """按 Adapter 规格执行项目质量检查。"""

    def __init__(self, db: Session, runner: QualityRunner | None = None) -> None:
        self.db = db
        self.runner = runner or SubprocessQualityRunner()

    def _emit(
        self,
        project_id: int,
        event_type: str,
        message: str,
        severity: str = "info",
        details: dict | None = None,
    ) -> None:
        self.db.add(Event(
            project_id=project_id,
            event_type=event_type,
            severity=severity,
            message=message,
            details=details or {},
            context={},
        ))

    def resolve_adapter(self, project_id: int) -> TechnologyAdapter:
        """解析项目使用的 Adapter：优先组件关联，其次按 technology_type 匹配已验证 Adapter。"""
        components = (
            self.db.query(TechnologyComponent)
            .filter(TechnologyComponent.project_id == project_id)
            .all()
        )
        for comp in components:
            if comp.adapter_id:
                adapter = self.db.get(TechnologyAdapter, comp.adapter_id)
                if adapter is not None:
                    return adapter

        project = self.db.get(Project, project_id)
        if project is not None and project.technology_type:
            rows = (
                self.db.query(TechnologyAdapter)
                .filter(TechnologyAdapter.is_verified.is_(True))
                .all()
            )
            for row in rows:
                cfg = row.config or {}
                if cfg.get("technology_type") == project.technology_type:
                    return row

        raise QualityCenterError("项目未关联 Adapter（请先创建技术组件并关联已验证的 Adapter）")

    def run(self, project_id: int) -> QualityRunSummary:
        """执行 build / test / lint；某步失败即停止后续步骤。"""
        project = self.db.get(Project, project_id)
        if project is None:
            raise LookupError(f"项目不存在: {project_id}")

        adapter = self.resolve_adapter(project_id)
        if not adapter.is_verified:
            raise QualityCenterError(
                f"Adapter '{adapter.name}' 未通过验证，不能用于质量检查（AC-05-1）"
            )

        cfg = adapter.config or {}
        workspace = project.project_path or ""
        if not workspace or not Path(workspace).exists():
            raise QualityCenterError("项目工作区未初始化")

        report_dir = str(Path(workspace) / "artifacts" / "reports")
        steps = [
            ("build", cfg.get("build_command"), "build"),
            ("test", cfg.get("test_command"), "test"),
            ("lint", cfg.get("lint_command"), "lint"),
        ]
        results: list[dict] = []
        any_command = False

        for name, command, _ in steps:
            if not command:
                continue
            any_command = True

            if name in ("build", "test"):
                self._emit(project_id, f"{name}.started", f"{name} 开始", details={"command": command})

            result = self.runner.run(workspace, {
                "runner": name,
                "command": command,
                "report_dir": report_dir,
            })
            results.append(asdict(result))

            if name == "build":
                self._emit(
                    project_id,
                    "build.passed" if result.passed else "build.failed",
                    f"构建{'通过' if result.passed else '失败'}",
                    severity="info" if result.passed else "error",
                    details={"summary": result.summary},
                )
            elif name == "test":
                self._emit(
                    project_id,
                    "test.passed" if result.passed else "test.failed",
                    f"测试{'通过' if result.passed else '失败'}",
                    severity="info" if result.passed else "error",
                    details={"summary": result.summary, "total": result.total, "failed": result.failed},
                )
                if result.passed:
                    # 登记 test_report 产物，供阶段门禁 testing→delivering 使用
                    self.db.add(DocumentArtifact(
                        project_id=project_id,
                        document_type="test_report",
                        document_name="测试报告",
                        file_path=result.report_path or f"artifacts/reports/{name}.txt",
                        stage="testing",
                        version="1.0",
                    ))
            else:  # lint
                self._emit(
                    project_id,
                    "lint.completed",
                    f"Lint {'通过' if result.passed else '未通过'}",
                    severity="info" if result.passed else "warning",
                    details={"summary": result.summary},
                )

            if not result.passed:
                break

        if not any_command:
            raise QualityCenterError(f"Adapter '{adapter.name}' 未配置任何质量命令")

        self.db.commit()
        passed = all(r["passed"] for r in results) and bool(results)
        return QualityRunSummary(
            project_id=project_id,
            adapter_id=adapter.id,
            passed=passed,
            results=results,
        )
