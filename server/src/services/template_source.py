"""
DbTemplateSource — 基于 templates 表的模板来源（V0.2，FR-04）

OPEN-01 尚未确认公司模板库形式，当前使用仓库内 assets/templates/projects/
下的 demo 模板作为占位；拿到真实模板库后只需实现/替换 TemplateSource，
不改动调用方（search / get / copy_to 接口不变）。
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import yaml
from sqlalchemy.orm import Session

from core.interfaces import TemplateCandidate
from models.database import Template

# 仓库根目录：server/src/services/template_source.py → 上溯 3 层
_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEMO_TEMPLATES_ROOT = _REPO_ROOT / "assets" / "templates" / "projects"


def seed_demo_templates(db: Session, templates_root: Path | None = None) -> int:
    """把 demo 模板目录（每个子目录含 template.yaml）导入/更新到 templates 表。

    按 source_path 幂等 upsert，返回处理的模板数量。
    """
    root = Path(templates_root) if templates_root else _DEMO_TEMPLATES_ROOT
    if not root.exists():
        return 0

    count = 0
    for tpl_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        meta_file = tpl_dir / "template.yaml"
        if not meta_file.exists():
            continue
        meta = yaml.safe_load(meta_file.read_text(encoding="utf-8")) or {}
        supported = {
            "technology_type": meta.get("technology_type", ""),
            "technology_stack": meta.get("technology_stack", {}) or {},
            "tags": meta.get("tags", []) or [],
        }
        existing = db.query(Template).filter(Template.source_path == str(tpl_dir)).first()
        if existing is not None:
            existing.name = meta.get("name", existing.name)
            existing.description = meta.get("description", existing.description)
            existing.supported_technologies = supported
            existing.is_active = True
        else:
            db.add(Template(
                name=meta.get("name", tpl_dir.name),
                description=meta.get("description", ""),
                template_type="project",
                supported_technologies=supported,
                source_path=str(tpl_dir),
                is_active=True,
                config={},
            ))
        count += 1
    db.commit()
    return count


class DbTemplateSource:
    """TemplateSource 的数据库实现（demo 模板库占位，OPEN-01 后扩展）。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def _to_candidate(row: Template, score: float = 0.0) -> TemplateCandidate:
        sup = row.supported_technologies or {}
        return TemplateCandidate(
            id=row.id,
            name=row.name,
            description=row.description or "",
            tech_stack={
                "technology_type": sup.get("technology_type", ""),
                "technology_stack": sup.get("technology_stack", {}) or {},
                "tags": sup.get("tags", []) or [],
            },
            source_path=row.source_path or "",
            score=score,
        )

    def search(
        self,
        technology_type: str = "",
        technology_stack: dict | None = None,
        limit: int = 5,
    ) -> list[TemplateCandidate]:
        """按技术类型与技术栈打分匹配，返回得分 > 0 的候选（降序）。

        打分规则：technology_type 相同 +3；stack 键值相同每项 +2；
        tag 出现在查询文本中每个 +1。只做确定性打分，不做语义相似度
        （FR-04 要求综合技术栈/适用场景，非单纯语义匹配）。
        """
        stack = technology_stack or {}
        query_text = f"{technology_type} {json.dumps(stack, ensure_ascii=False)}".lower()

        candidates: list[TemplateCandidate] = []
        rows = self.db.query(Template).filter(Template.is_active.is_(True)).all()
        for row in rows:
            sup = row.supported_technologies or {}
            score = 0.0

            row_type = str(sup.get("technology_type", "")).lower()
            if technology_type and row_type == technology_type.lower():
                score += 3.0

            row_stack = sup.get("technology_stack") or {}
            for key, value in stack.items():
                if value and str(row_stack.get(key, "")).lower() == str(value).lower():
                    score += 2.0

            for tag in sup.get("tags") or []:
                if tag and tag.lower() in query_text:
                    score += 1.0

            if score > 0:
                candidates.append(self._to_candidate(row, score))

        candidates.sort(key=lambda c: (-c.score, c.id))
        return candidates[:limit]

    def get(self, template_id: int) -> TemplateCandidate | None:
        row = self.db.get(Template, template_id)
        return self._to_candidate(row) if row is not None else None

    def copy_to(self, template_id: int, dest_path: str) -> None:
        """把模板源目录复制到目标路径（忽略 template.yaml 元数据文件）"""
        row = self.db.get(Template, template_id)
        if row is None:
            raise LookupError(f"模板不存在: {template_id}")
        src = Path(row.source_path or "")
        if not src.exists():
            raise FileNotFoundError(f"模板源目录不存在: {src}")
        shutil.copytree(
            src,
            dest_path,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("template.yaml"),
        )
