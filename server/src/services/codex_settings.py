"""
Codex 账号与执行器配置（V0.4 设置页，FR-03 / ADR-003）

配置来源：core.config.settings（env/.env）+ 本地覆盖文件 data/runtime_settings.json。
仅保存 auth_mode / cli_path / max_concurrency / api_key（可选后备）。
不读取、不复制 Codex 的登录凭据文件（Plus 账号通过终端 `codex login` 登录，平台只复用登录态）。

TODO(TBD-04)：`codex login status` 命令行为待按官方文档核实。
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from core.config import settings

_REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_STORE_PATH = _REPO_ROOT / "server" / "data" / "runtime_settings.json"

_ALLOWED_AUTH_MODES = {"chatgpt", "api_key"}


class CodexSettingsError(ValueError):
    """Codex 设置参数错误"""


class CodexSettingsService:
    """读写 Codex 运行时设置（覆盖 env 默认值并持久化到本地 JSON）"""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path is not None else Path(DEFAULT_STORE_PATH)

    # ─── 文件读写 ───────────────────────────────────────────────────────────

    def _read(self) -> dict:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def _apply(self, data: dict) -> None:
        if "auth_mode" in data:
            settings.codex_auth_mode = data["auth_mode"]
        if "cli_path" in data:
            settings.codex_cli_path = data["cli_path"]
        if "max_concurrency" in data:
            settings.codex_max_concurrency = data["max_concurrency"]
        if "api_key" in data:
            settings.codex_api_key = data["api_key"] or None

    def load_overrides(self) -> None:
        """启动时调用：把本地覆盖文件应用到 settings"""
        self._apply(self._read())

    # ─── 状态检测 ───────────────────────────────────────────────────────────

    def check_cli_status(self) -> dict:
        """检测 codex CLI 是否安装以及登录状态（TODO TBD-04 核实命令行为）"""
        exe = settings.codex_cli_path or "codex"
        found = shutil.which(exe) or (exe if Path(exe).exists() else None)
        if not found:
            return {
                "installed": False,
                "authenticated": False,
                "message": "未检测到 codex CLI。请安装 Codex CLI，并在终端执行 `codex login` 用 ChatGPT Plus 账号登录。",
            }
        try:
            cp = subprocess.run(
                [found, "login", "status"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            authenticated = cp.returncode == 0
            return {
                "installed": True,
                "authenticated": authenticated,
                "message": "Codex 已登录" if authenticated else "Codex 未登录，请在终端执行 `codex login`",
            }
        except Exception as exc:  # noqa: BLE001 — 检测失败按未登录处理
            return {
                "installed": True,
                "authenticated": False,
                "message": f"无法检测登录状态: {exc}",
            }

    # ─── 对外接口 ───────────────────────────────────────────────────────────

    def get_public(self) -> dict:
        """返回给前端的配置视图（不返回 api_key 原文）"""
        return {
            "auth_mode": settings.codex_auth_mode,
            "cli_path": settings.codex_cli_path,
            "max_concurrency": settings.codex_max_concurrency,
            "api_key_configured": bool(settings.codex_api_key),
            "executor": settings.codex_executor,
            "status": self.check_cli_status(),
        }

    def update(self, payload: dict) -> dict:
        """校验并保存更新，返回最新公开视图"""
        changes: dict = {}

        if payload.get("auth_mode") is not None:
            mode = payload["auth_mode"]
            if mode not in _ALLOWED_AUTH_MODES:
                raise CodexSettingsError("auth_mode 只能是 chatgpt 或 api_key")
            changes["auth_mode"] = mode

        if payload.get("cli_path") is not None:
            changes["cli_path"] = str(payload["cli_path"]).strip() or "codex"

        if payload.get("max_concurrency") is not None:
            try:
                value = int(payload["max_concurrency"])
            except (TypeError, ValueError) as exc:
                raise CodexSettingsError("max_concurrency 必须是正整数") from exc
            if value < 1 or value > 20:
                raise CodexSettingsError("max_concurrency 需在 1~20 之间")
            changes["max_concurrency"] = value

        if payload.get("api_key") is not None:
            # 空字符串表示清除已保存的 api_key
            changes["api_key"] = str(payload["api_key"]).strip()

        merged = {**self._read(), **changes}
        self._write(merged)
        self._apply(merged)
        return self.get_public()
