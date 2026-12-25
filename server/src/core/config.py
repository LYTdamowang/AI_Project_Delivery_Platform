"""
AI Project Delivery Platform - 核心配置
"""

from pathlib import Path
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# 仓库根目录：server/src/core/config.py → 上溯 3 层
_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_DB_PATH = (_REPO_ROOT / "server" / "data" / "app.db").as_posix()
_DEFAULT_TEMP_DIR = str(_REPO_ROOT / "server" / "data" / "temp")


class Settings(BaseSettings):
    """应用配置"""

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True)

    # 环境配置
    env: str = Field(default="development")
    debug: bool = Field(default=False)

    # 服务器配置
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000)
    reload: bool = Field(default=True)

    # CORS 配置
    cors_origins: List[str] = Field(default=["http://localhost:3000"])

    # 数据库配置（默认固定为仓库 server/data/app.db 绝对路径，避免受启动 cwd 影响）
    database_url: str = Field(default=f"sqlite:///{_DEFAULT_DB_PATH}")

    # Codex 执行配置（统一采用 codex app-server，见 ADR-002）
    codex_executor: str = Field(default="app_server")  # app_server | mock-demo | mock
    codex_cli_path: str = Field(default="codex")
    codex_sandbox_mode: str = Field(default="workspace-write")
    codex_approval_policy: str = Field(default="on-request")  # on-request | never | untrusted
    codex_auth_mode: str = Field(default="chatgpt")  # chatgpt（复用 codex login 登录态，默认）| api_key
    codex_api_key: Optional[str] = Field(default=None)  # 仅 codex_auth_mode=api_key 时使用
    codex_max_concurrency: int = Field(default=1)  # 受 Plus 用量上限约束

    # 项目根目录
    project_root: str = Field(default="")

    # 受管项目工作区根目录与交付流程模板目录（留空则使用仓库根目录下的默认位置）
    workspaces_root: str = Field(default="")
    templates_dir: str = Field(default="")

    # 临时文件目录
    temp_dir: str = Field(default=_DEFAULT_TEMP_DIR)

    # 日志配置
    log_level: str = Field(default="INFO")

    # 工作流配置
    max_concurrent_projects: int = Field(default=5)
    max_concurrent_tasks: int = Field(default=3)
    task_timeout_minutes: int = Field(default=60)
    max_retry_count: int = Field(default=3)

    # 技术栈适配配置
    adapter_auto_generate: bool = Field(default=True)

    # Git / GitHub 配置（FR-11 / ADR-004）
    gh_cli_path: str = Field(default="gh")
    git_executable: str = Field(default="git")
    git_proxy_url: str = Field(default="")  # 直连失败时的单命令级代理重试，留空不重试
    platform_repo_url: str = Field(default="")  # 平台自身仓库地址（留空则读取本仓库 origin）


# 全局配置实例
settings = Settings()
