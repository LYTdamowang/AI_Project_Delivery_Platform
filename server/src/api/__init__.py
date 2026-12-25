"""
AI Project Delivery Platform - API 路由聚合
"""

from fastapi import APIRouter

from api import (
    project, task, agent, event, artifact, template, scheduler, adapter,
    environment, component, quality, dashboard, stream, codex_settings,
    workspace, requirement, workflow, delivery, metrics, approval,
)

router = APIRouter()

# 包含各个子路由
router.include_router(project.router, prefix="/projects", tags=["projects"])
router.include_router(task.router, prefix="/tasks", tags=["tasks"])
router.include_router(agent.router, prefix="/agents", tags=["agents"])
router.include_router(event.router, prefix="/events", tags=["events"])
router.include_router(artifact.router, prefix="/artifacts", tags=["artifacts"])
router.include_router(template.router, prefix="/templates", tags=["templates"])
router.include_router(scheduler.router, prefix="/scheduler", tags=["scheduler"])
router.include_router(adapter.router, prefix="/adapters", tags=["adapters"])
router.include_router(environment.router, prefix="/environment", tags=["environment"])
router.include_router(component.router, prefix="/components", tags=["components"])
router.include_router(quality.router, tags=["quality"])
router.include_router(dashboard.router, tags=["dashboard"])
router.include_router(stream.router, tags=["stream"])
router.include_router(codex_settings.router, prefix="/settings", tags=["settings"])
router.include_router(workspace.router, prefix="/workspaces", tags=["workspaces"])
router.include_router(requirement.router, prefix="/projects", tags=["requirements"])
router.include_router(workflow.router, prefix="/projects", tags=["workflow"])
router.include_router(delivery.router, prefix="/projects", tags=["delivery"])
router.include_router(metrics.router, tags=["metrics"])
router.include_router(approval.router, prefix="/approvals", tags=["approvals"])


@router.get("/health")
async def health_check():
    """健康检查"""
    return {"status": "healthy"}


@router.get("/")
async def root():
    """根路径"""
    return {
        "name": "AI Project Delivery Platform API",
        "version": "0.1.0",
        "description": "AI 自动化项目交付平台后端服务"
    }
