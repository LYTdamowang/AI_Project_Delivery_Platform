"""
项目阶段状态机定义（docs/02-architecture/workflow-design.md、data-model.md）

状态流转与门禁条件：
    initializing → requirement_analysis → requirement_review → design
    → design_review → prototyping → developing → testing ⇄ fixing
    → delivering → completed
任意活跃状态可 → cancelled。
"""

from __future__ import annotations

# 允许的状态迁移表（cancelled 对所有活跃状态开放）
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "initializing": {"requirement_analysis", "cancelled"},
    "requirement_analysis": {"requirement_review", "cancelled"},
    "requirement_review": {"design", "requirement_analysis", "cancelled"},
    "design": {"design_review", "cancelled"},
    "design_review": {"prototyping", "design", "cancelled"},
    "prototyping": {"developing", "cancelled"},
    "developing": {"testing", "cancelled"},
    "testing": {"delivering", "fixing", "cancelled"},
    "fixing": {"testing", "cancelled"},
    "delivering": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}

# 评审状态（进入时需人工确认）
REVIEW_STATES: set[str] = {"requirement_review", "design_review"}

# 阶段门禁：键为 (源状态, 目标状态)
#   workspace: 需要工作区目录存在
#   artifacts: 需要已登记的产物类型列表
#   human_review: 需要人工确认（human_reviewed=True）
GATES: dict[tuple[str, str], dict] = {
    ("initializing", "requirement_analysis"): {"workspace": True},
    ("requirement_analysis", "requirement_review"): {"artifacts": ["requirements"]},
    ("requirement_review", "design"): {"human_review": True},
    ("design", "design_review"): {"artifacts": ["architecture"]},
    ("design_review", "prototyping"): {"human_review": True},
    ("prototyping", "developing"): {"artifacts": ["demo"]},
    ("developing", "testing"): {"artifacts": ["design"]},
    ("testing", "delivering"): {"artifacts": ["test_report"]},
    ("testing", "fixing"): {"artifacts": ["test_report"]},
    ("delivering", "completed"): {"artifacts": ["delivery"]},
}


def can_transition(src: str, dst: str) -> bool:
    """判断 src → dst 是否允许"""
    return dst in ALLOWED_TRANSITIONS.get(src, set())


def next_states(src: str) -> set[str]:
    """返回 src 的所有允许下一状态（含 cancelled）"""
    return set(ALLOWED_TRANSITIONS.get(src, set()))


def forward_states(src: str) -> set[str]:
    """返回 src 的向前下一状态（不含 cancelled）"""
    return {s for s in next_states(src) if s != "cancelled"}
