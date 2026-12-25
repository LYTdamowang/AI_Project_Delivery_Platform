"""
需求材料写入与登记（V0.5 修正设计：需求输入 = 文本 + 文档）

需求材料统一存到项目工作区 `docs/requirements/raw/` 下，并登记为产物
（document_type=requirements，stage=requirement_analysis），供需求分析阶段读取。
"""

from __future__ import annotations

from pathlib import Path
import subprocess

from sqlalchemy.orm import Session

from models.database import DocumentArtifact, Event, Project

RAW_DIR = "docs/requirements/raw"

_GIT_IDENTITY = [
    "-c", "user.name=AI Project Delivery Platform",
    "-c", "user.email=platform@local",
]


def commit_requirement_paths(
    root: Path,
    rel_paths: list[str] | None = None,
    message: str = "chore(requirements): 提交原始需求材料",
) -> bool:
    """把工作区 docs/requirements/raw 下的未提交需求材料自动提交到 HEAD。

    目的：确保后续为任务创建的 Git Worktree（基于 HEAD）必然能看到原始需求文件。
    任何 git 异常安全返回 False，不阻断主流程。
    """
    if not root or not (root / ".git").exists():
        return False
    targets = [p for p in (rel_paths or [RAW_DIR]) if p]
    try:
        status = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain", "--", *targets],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
        )
        if status.returncode != 0 or not status.stdout.strip():
            return False
        add_cp = subprocess.run(
            ["git", "-C", str(root), "add", "--", *targets],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
        )
        if add_cp.returncode != 0:
            return False
        commit_cp = subprocess.run(
            ["git", "-C", str(root), *_GIT_IDENTITY, "commit", "-q", "-m", message, "--", *targets],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
        )
        return commit_cp.returncode == 0
    except (FileNotFoundError, OSError, subprocess.SubprocessError):
        return False


def _register_artifact(db: Session, project: Project, file_path: str, name: str) -> DocumentArtifact:
    existing = (
        db.query(DocumentArtifact)
        .filter(DocumentArtifact.project_id == project.id, DocumentArtifact.file_path == file_path)
        .first()
    )
    if existing is not None:
        existing.document_name = name
        return existing
    artifact = DocumentArtifact(
        project_id=project.id,
        document_type="requirements",
        document_name=name,
        file_path=file_path,
        stage="requirement_analysis",
        version="1.0",
    )
    db.add(artifact)
    return artifact


def save_requirement_text(db: Session, project: Project, text: str) -> str:
    """保存需求文本到工作区 docs/requirements/raw/requirement.md，并登记产物与事件"""
    root = Path(project.project_path or "")
    rel = f"{RAW_DIR}/requirement.md"
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    commit_requirement_paths(root, [rel], "chore(requirements): 提交原始需求文本")

    _register_artifact(db, project, rel, "原始需求（文本）")
    db.add(Event(
        project_id=project.id,
        event_type="requirement.submitted",
        severity="info",
        message="提交需求文本",
        details={"file_path": rel, "length": len(text)},
        context={},
    ))
    return rel


def save_requirement_file(db: Session, project: Project, filename: str, content: bytes) -> str:
    """保存上传的需求文档到工作区 docs/requirements/raw/<filename>，并登记产物与事件"""
    root = Path(project.project_path or "")
    safe_name = Path(filename).name
    rel = f"{RAW_DIR}/{safe_name}"
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    commit_requirement_paths(root, [rel], f"chore(requirements): 上传需求文档 {safe_name}")

    _register_artifact(db, project, rel, Path(safe_name).stem)
    db.add(Event(
        project_id=project.id,
        event_type="requirement.submitted",
        severity="info",
        message=f"上传需求文档: {safe_name}",
        details={"file_path": rel, "size": len(content)},
        context={},
    ))
    return rel
