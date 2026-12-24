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
from api import router as api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时
    print("AI Project Delivery Platform 服务启动")
    print(f"配置加载: {settings.env}")

    # 可以在这里初始化一些全局资源
    # 例如数据库连接池、 Codex 客户端等

    yield

    # 关闭时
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
