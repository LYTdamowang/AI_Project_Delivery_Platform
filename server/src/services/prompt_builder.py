"""
任务提示词组装（V0.5 Skills 体系）

提示词由平台组装，不由人手动输入：

    阶段 Skill 指令 + 任务信息（名称/描述/验收标准/文件范围）
    + 项目规则（AGENTS.md）+ 已有产物（输入材料）+ 上次打回原因

调度器在派工前调用 build_task_prompt() 生成 ExecutionContext.prompt。
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from models.database import DocumentArtifact, Project, Task

_REPO_ROOT = Path(__file__).resolve().parents[3]
SKILLS_ROOT = _REPO_ROOT / "assets" / "skills"

# 阶段 → Skill key
STAGE_SKILL_MAP: dict[str, str] = {
    "requirement_analysis": "requirement-analysis",
    "design": "solution-design",
    "prototyping": "ui-prototype",
    "developing": "coding-workflow",
    "testing": "test-and-fix",
    "fixing": "test-and-fix",
    "delivering": "delivery-review",
}

# 任务类型 → Skill key（任务没有 stage 时的回退）
TASK_TYPE_SKILL_MAP: dict[str, str] = {
    "requirement_analysis": "requirement-analysis",
    "design": "solution-design",
    "prototype": "ui-prototype",
    "development": "coding-workflow",
    "testing": "test-and-fix",
    "documentation": "documentation",
}


def skill_key_for(task: Task) -> str | None:
    """按任务所属阶段（优先）或任务类型决定 Skill key"""
    if task.stage and task.stage in STAGE_SKILL_MAP:
        return STAGE_SKILL_MAP[task.stage]
    if task.task_type and task.task_type in TASK_TYPE_SKILL_MAP:
        return TASK_TYPE_SKILL_MAP[task.task_type]
    return None


def load_skill(skill_key: str) -> str:
    """读取 assets/skills/<key>/SKILL.md；不存在返回空串"""
    path = SKILLS_ROOT / skill_key / "SKILL.md"
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return ""


def build_task_prompt(db: Session, project: Project, task: Task) -> str:
    """组装一次任务的完整提示词"""
    parts: list[str] = []

    skill_key = skill_key_for(task)
    if skill_key:
        skill = load_skill(skill_key)
        if skill:
            parts.append("## Skill 指令\n" + skill.strip())

    info = ["## 任务信息", f"- 任务名称: {task.name}", f"- 任务类型: {task.task_type}"]
    if task.description:
        info.append(f"- 任务描述: {task.description}")
    if task.acceptance:
        info.append("- 验收标准: " + "；".join(task.acceptance))
    if task.files_scope:
        info.append("- 允许修改的文件范围: " + ", ".join(task.files_scope))
    parts.append("\n".join(info))

    ws = Path(project.project_path or "")
    agents = ws / "AGENTS.md"
    if agents.is_file():
        parts.append("## 项目规则（AGENTS.md）\n" + agents.read_text(encoding="utf-8")[:8000])

    artifacts = (
        db.query(DocumentArtifact)
        .filter(DocumentArtifact.project_id == project.id)
        .order_by(DocumentArtifact.id)
        .all()
    )
    if artifacts:
        lines = [f"- [{a.document_type}] {a.document_name} → {a.file_path}" for a in artifacts[:50]]
        parts.append("## 已有产物（工作区内相对路径）\n" + "\n".join(lines))

    if task.reject_reason:
        parts.append("## 上次打回原因（本次必须修复）\n" + task.reject_reason)

    parts.append(
        "## 输出要求\n- 只修改允许的文件范围；产出文件按 Skill 约定路径写入项目工作区。"
    )
    return "\n\n".join(parts)
