"""
Codex 账号与执行器配置（V0.4 设置页 + V1.0 连接测试，FR-03 / ADR-003）

配置来源：core.config.settings（env/.env）+ 本地覆盖文件 data/runtime_settings.json。
仅保存 auth_mode / cli_path / executor / max_concurrency / api_key（可选后备）。
安全约束：
- cli_path 仅允许白名单内的 codex 可执行文件名（防任意程序执行）；
- runtime_settings.json 写入后尽力收敛为仅当前用户可读写权限（0600）；
- 不读取、不复制 Codex 的登录凭据文件（账号通过终端 `codex login` 登录，平台只复用登录态）。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from core.config import settings
from core.interfaces import ExecutionContext, ExecutionStatus
from executors.codex_cli import CodexCLIExecutor

_REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_STORE_PATH = _REPO_ROOT / "server" / "data" / "runtime_settings.json"

_ALLOWED_AUTH_MODES = {"chatgpt", "api_key"}
_ALLOWED_EXECUTORS = {"cli", "mock-demo", "mock"}
_ALLOWED_CLI_NAMES = {"codex", "codex.exe", "codex.cmd", "codex.bat"}


class CodexSettingsError(ValueError):
    """Codex 设置参数错误"""


def _validate_cli_path(raw: str) -> str:
    """校验 cli_path 只允许指向 codex 可执行文件（白名单）。"""
    cleaned = str(raw).strip() or "codex"
    name = Path(cleaned).name.lower()
    if name not in _ALLOWED_CLI_NAMES:
        raise CodexSettingsError(
            "cli_path 只允许指向 codex 可执行文件（codex / codex.exe / codex.cmd / codex.bat）"
        )
    return cleaned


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
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def _apply(self, data: dict) -> None:
        if "auth_mode" in data:
            settings.codex_auth_mode = data["auth_mode"]
        if "cli_path" in data:
            settings.codex_cli_path = data["cli_path"]
        if "executor" in data:
            settings.codex_executor = data["executor"]
        if "max_concurrency" in data:
            settings.codex_max_concurrency = data["max_concurrency"]
        if "api_key" in data:
            settings.codex_api_key = data["api_key"] or None

    def load_overrides(self) -> None:
        """启动时调用：把本地覆盖文件应用到 settings"""
        self._apply(self._read())

    # ─── 状态检测与连通性测试 ───────────────────────────────────────────────

    def check_cli_status(self) -> dict:
        """检测 codex CLI 是否安装、版本及登录状态。"""
        exe = settings.codex_cli_path or "codex"
        found = shutil.which(exe) or (exe if Path(exe).is_file() else None)
        if not found:
            return {
                "installed": False,
                "authenticated": False,
                "version": "",
                "message": "未检测到 codex CLI。请先在终端执行 `npm install -g @openai/codex`，再执行 `codex login` 登录。",
            }

        version = ""
        try:
            ver_cp = subprocess.run(
                [found, "--version"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
            )
            if ver_cp.returncode == 0:
                version = (ver_cp.stdout or ver_cp.stderr or "").strip().splitlines()[0]
        except Exception:  # noqa: BLE001
            version = ""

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
            raw_msg = (cp.stdout or cp.stderr or "").strip()
            return {
                "installed": True,
                "authenticated": authenticated,
                "version": version,
                "message": (
                    f"Codex 已登录（{raw_msg}）" if authenticated and raw_msg
                    else "Codex 已登录" if authenticated
                    else "Codex 未登录，请在终端执行 `codex login`"
                ),
            }
        except Exception as exc:  # noqa: BLE001 — 检测失败按未登录处理
            return {
                "installed": True,
                "authenticated": False,
                "version": version,
                "message": f"无法检测登录状态: {exc}",
            }

    async def test_connection(self, run_ping: bool = False) -> dict:
        """测试 Codex CLI 安装/登录状态，可选在临时目录以只读沙箱发送一条测试指令。"""
        status = self.check_cli_status()
        result = {
            "ok": bool(status["installed"] and (status["authenticated"] or settings.codex_auth_mode == "api_key" and settings.codex_api_key)),
            "installed": status["installed"],
            "authenticated": status["authenticated"],
            "version": status.get("version", ""),
            "executor": settings.codex_executor,
            "reply": "",
            "error": "",
            "detail": status["message"],
        }

        if not run_ping or not result["ok"]:
            return result

        executor = CodexCLIExecutor(sandbox_mode="read-only", timeout_seconds=60)
        with tempfile.TemporaryDirectory(prefix="codex_ping_") as tmpdir:
            ctx = ExecutionContext(
                run_id=0,
                project_id=0,
                task_id=0,
                workspace_path=tmpdir,
                prompt="Reply with OK only.",
                agent_type="connection_test",
            )
            exec_res = await executor.execute(ctx)

        result["ok"] = exec_res.status == ExecutionStatus.COMPLETED
        result["reply"] = exec_res.output
        result["error"] = exec_res.error_message
        if exec_res.status == ExecutionStatus.QUOTA_HIT:
            result["detail"] = "已连通 Codex，但当前账号额度或速率已达上限（QUOTA_HIT）"
        elif result["ok"]:
            result["detail"] = "Codex 连接与只读指令测试成功"
        else:
            result["detail"] = exec_res.error_message or f"执行失败（{exec_res.status.value}）"
        return result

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

        if payload.get("executor") is not None:
            ex = str(payload["executor"]).strip()
            if ex not in _ALLOWED_EXECUTORS:
                raise CodexSettingsError("executor 只能是 cli、mock-demo 或 mock")
            changes["executor"] = ex

        if payload.get("cli_path") is not None:
            changes["cli_path"] = _validate_cli_path(payload["cli_path"])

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
