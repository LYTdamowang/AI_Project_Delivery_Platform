"""
Codex App Server 设置、连接测试与额度看板 API（FR-03 / FR-10 / ADR-002 / ADR-003）
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.database import get_db
from services.codex_settings import CodexSettingsError, CodexSettingsService

router = APIRouter()


class CodexSettingsUpdate(BaseModel):
    """Codex 设置更新请求体（只更新提供的字段）"""

    auth_mode: str | None = None
    cli_path: str | None = None
    executor: str | None = None
    approval_policy: str | None = None
    max_concurrency: int | None = None
    api_key: str | None = None


@router.get("/codex")
def get_codex_settings():
    """获取 Codex App Server 配置（不返回 api_key 原文）+ 安装与登录状态"""
    return CodexSettingsService().get_public()


@router.patch("/codex")
def update_codex_settings(payload: CodexSettingsUpdate):
    """更新 Codex 设置（认证方式 / 执行器 / 审批策略 / CLI 路径 / 并发上限 / API Key 后备）"""
    try:
        return CodexSettingsService().update(payload.model_dump())
    except CodexSettingsError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/codex/test")
async def test_codex_connection(run_ping: bool = False):
    """测试 Codex 登录状态，run_ping=true 时通过 `codex app-server` 发送只读测试回合。"""
    return await CodexSettingsService().test_connection(run_ping=run_ping)


@router.get("/codex/quota")
async def get_codex_quota(db: Session = Depends(get_db)):
    """获取 Codex 实时额度快照（account/rateLimits/read）与本地用量统计看板数据。"""
    return await CodexSettingsService().get_quota_dashboard(db)
