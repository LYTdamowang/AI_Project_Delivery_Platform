"""
技术栈适配器 API（V0.3，FR-05）

安全约束：workspace_path 必须位于受管 workspaces/ 根目录内。
"""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.database import get_db
from services.adapters import (
    AdapterManager,
    detect_stack,
    generate_adapter_spec,
    spec_from_dict,
)
from services.workspace_sync import workspaces_root

router = APIRouter()


def _validate_workspace_path(workspace_path: str) -> str:
    """校验传入的 workspace_path 必须位于受管 workspaces/ 根目录内。"""
    cleaned = (workspace_path or "").strip()
    if not cleaned:
        raise HTTPException(status_code=422, detail="workspace_path 不能为空")
    target = Path(cleaned).resolve()
    root = workspaces_root().resolve()
    if not target.is_relative_to(root):
        raise HTTPException(
            status_code=403,
            detail="workspace_path 必须位于受管 workspaces/ 目录内",
        )
    return str(target)


class AdapterCreate(BaseModel):
    """创建 Adapter 规格请求体"""

    name: str
    technology_type: str = ""
    version: str = "1.0"
    description: str = ""
    languages: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    detection_files: list[str] = Field(default_factory=list)
    environment_tools: list[str] = Field(default_factory=list)
    build_command: str = ""
    test_command: str = ""
    lint_command: str = ""


@router.get("")
def list_adapters(verified_only: bool = False, db: Session = Depends(get_db)):
    """列出 Adapter；verified_only=true 只返回已验证的（AC-05-1 可复用范围）"""
    manager = AdapterManager(db)
    return [manager.adapter_to_dict(r) for r in manager.list_adapters(verified_only)]


@router.post("", status_code=201)
def create_adapter(payload: AdapterCreate, db: Session = Depends(get_db)):
    """创建 Adapter 规格（初始 is_verified=false，需验证后才可复用）"""
    manager = AdapterManager(db)
    row = manager.create_adapter(spec_from_dict(payload.model_dump()))
    return manager.adapter_to_dict(row)


@router.post("/detect")
def detect_workspace(workspace_path: str):
    """识别工作区技术栈并生成建议的 Adapter 规格（不落库）"""
    safe_path = _validate_workspace_path(workspace_path)
    stack = detect_stack(safe_path)
    spec = generate_adapter_spec(stack)
    return {
        "detected": {
            "technology_type": stack.technology_type,
            "language": stack.language,
            "framework": stack.framework,
            "evidence": stack.evidence,
        },
        "suggested_adapter": {
            "name": spec.name,
            "technology_type": spec.technology_type,
            "languages": spec.languages,
            "frameworks": spec.frameworks,
            "detection_files": spec.detection_files,
            "environment_tools": spec.environment_tools,
            "build_command": spec.build_command,
            "test_command": spec.test_command,
            "lint_command": spec.lint_command,
        },
    }


@router.post("/{adapter_id}/verify")
def verify_adapter(adapter_id: int, workspace_path: str, db: Session = Depends(get_db)):
    """实际验证 Adapter：环境检测 + 执行 build/test 命令；通过才 is_verified=true"""
    safe_path = _validate_workspace_path(workspace_path)
    manager = AdapterManager(db)
    try:
        return manager.verify_adapter(adapter_id, safe_path)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/{adapter_id}")
def get_adapter(adapter_id: int, db: Session = Depends(get_db)):
    manager = AdapterManager(db)
    rows = [r for r in manager.list_adapters() if r.id == adapter_id]
    if not rows:
        raise HTTPException(status_code=404, detail="Adapter 不存在")
    return manager.adapter_to_dict(rows[0])
