"""
AI Project Delivery Platform - Server
主应用入口
"""

import os
import sys
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.config import settings
from core.database import init_db, SessionLocal
from api import router as api_router
from api.stream import reset_stream_shutdown, signal_stream_shutdown
from executors import shutdown_shared_app_server
from services.codex_settings import CodexSettingsService
from services.recovery import recover_interrupted_runs
from services.workspace_sync import sync_workspaces


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时
    print("AI Project Delivery Platform 服务启动")
    print(f"配置加载: {settings.env}")

    # 建表（幂等）并创建数据目录
    reset_stream_shutdown()
    if settings.database_url.startswith("sqlite"):
        db_path = settings.database_url.removeprefix("sqlite:///")
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    init_db()

    # 加载本地覆盖的 Codex 设置（如 data/runtime_settings.json 存在）
    CodexSettingsService().load_overrides()

    # 启动时恢复中断的 running 任务/AgentRun（AC-02-1）并同步 workspaces/
    with SessionLocal() as db:
        recover_interrupted_runs(db)
        sync_workspaces(db)

    yield

    # 关闭时先通知 SSE/WS 退出（防 uvicorn --reload 挂死），再停止共享 app-server 子进程
    signal_stream_shutdown()
    await shutdown_shared_app_server()
    print("AI Project Delivery Platform 服务关闭")


def create_app() -> FastAPI:
    """创建 FastAPI 应用"""

    app = FastAPI(
        title="AI Project Delivery Platform API",
        description="AI 自动化项目交付平台后端服务",
        version="0.1.0",
        lifespan=lifespan
    )

    # CORS 配置
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 路由注册
    app.include_router(api_router, prefix="/api/v1")

    return app


# 创建应用实例
app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.reload
    )
