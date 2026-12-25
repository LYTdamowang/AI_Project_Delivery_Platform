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

    # 内联原始需求材料正文（最多 8000 字符），避免 Worktree 尚未同步或遗漏读取导致误报缺失
    raw_req_dir = ws / "docs" / "requirements" / "raw"
    if raw_req_dir.is_dir():
        req_blocks: list[str] = []
        used = 0
        limit = 8000
        for p in sorted(raw_req_dir.iterdir()):
            if not p.is_file() or p.suffix.lower() not in (".md", ".txt"):
                continue
            try:
                content = p.read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                continue
            if not content:
                continue
            remain = limit - used
            if remain <= 0:
                break
            snippet = content[:remain]
            req_blocks.append(f"### docs/requirements/raw/{p.name}\n{snippet}")
            used += len(snippet)
        if req_blocks:
            parts.append("## 原始需求材料（已内联）\n" + "\n\n".join(req_blocks))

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
        parts.append(
            "## 上次打回原因（本次必须严格逐项落实）\n"
            + task.reject_reason
            + "\n- 若工作区已保留上一版文件，请直接基于现有代码原地修改并完整落实上述意见"
            "（例如要求加注释时，需为涉及的模块、类、函数/路由及关键步骤补齐清晰中文注释，不能敷衍只加一两行）。\n"
            "- 完成后在汇报中明确列出按打回意见具体改动了哪些文件与位置。"
        )

    review_rules = [
        "## 步步评审硬性规则",
        "- 严禁一次做完多个任务或跨出允许的文件范围修改其他目录。",
        "- 当前回合只完成本一个小任务，并在结尾简要汇报改动文件、核心内容与验证要点。",
        "- 完成后必须停止，等待用户在平台中评审确认后再进入下一步。",
    ]
    if task.stage == "design" or task.task_type == "design":
        review_rules.append(
            "- 技术方案阶段需将开发工作拆分为粒度清晰、可独立评审的小任务写入 `docs/plan/tasks.json`，"
            "每项包含 `key`、`name`、`type`、`depends_on`、`files_scope`、`acceptance` 与 `requires_review: true`。"
        )
    parts.append("\n".join(review_rules))

    parts.append(
        "## 输出要求\n- 只修改允许的文件范围；产出文件按 Skill 约定路径写入项目工作区。"
    )
    return "\n\n".join(parts)
