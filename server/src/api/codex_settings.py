"""
Codex 设置与连接测试 API（V0.4 设置页 + V1.0 连接测试，FR-03 / ADR-003）
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from services.codex_settings import CodexSettingsError, CodexSettingsService

router = APIRouter()


class CodexSettingsUpdate(BaseModel):
    """Codex 设置更新请求体（只更新提供的字段）"""

    auth_mode: str | None = None
    cli_path: str | None = None
    executor: str | None = None
    max_concurrency: int | None = None
    api_key: str | None = None


@router.get("/codex")
def get_codex_settings():
    """获取 Codex 账号与执行器配置（不返回 api_key 原文）+ CLI 登录状态"""
    return CodexSettingsService().get_public()


@router.patch("/codex")
def update_codex_settings(payload: CodexSettingsUpdate):
    """更新 Codex 设置（认证方式 / 执行器 / CLI 路径 / 并发上限 / API Key 后备）"""
    try:
        return CodexSettingsService().update(payload.model_dump())
    except CodexSettingsError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/codex/test")
async def test_codex_connection(run_ping: bool = False):
    """测试 Codex CLI 登录状态，run_ping=true 时发送一条只读测试指令验证连通性。"""
    return await CodexSettingsService().test_connection(run_ping=run_ping)
