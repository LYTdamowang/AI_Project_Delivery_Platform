"""
执行环境检测 API（V0.3，FR-06）
"""

from fastapi import APIRouter

from services.environment import LocalEnvironmentVerifier

router = APIRouter()


@router.get("/check")
def check_environment():
    """检测本机执行环境（操作系统 + 工具链可用性）"""
    verifier = LocalEnvironmentVerifier()
    return {
        "system": verifier.system_name,
        "tools": verifier.check_all_as_dicts(),
    }
