"""
CodexCLIExecutor — 基于官方 OpenAI Codex CLI 的真实执行器（ADR-002 / ADR-003）

按官方 CLI 非交互接口约定封装：
- 登录状态检测：`codex login status`（退出码 0 表示已登录，复用 ChatGPT 账号登录态）
- 非交互执行：`codex exec --json --sandbox <mode> --cd <workspace> --skip-git-repo-check -`
  提示词通过 stdin 传入，避免 Windows 命令行长度与转义问题。
- JSONL 输出事件解析：
  - `item.completed`（`item.type == "agent_message"` → 文本输出；`"file_change"` → 变更文件路径）
  - `turn.completed`（`usage.input_tokens` / `usage.output_tokens`）
- 额度/速率限制关键词识别 → 返回 `ExecutionStatus.QUOTA_HIT`（不计失败、不消耗重试次数）
- 支持 `cancel(run_id)` 终止运行中子进程与超时返回 `ExecutionStatus.TIMEOUT`。
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from core.config import settings
from core.interfaces import ExecutionContext, ExecutionResult, ExecutionStatus
from utils.redact import redact_data, redact_text

_QUOTA_PATTERNS = (
    "usage limit",
    "rate limit",
    "quota",
    "too many requests",
    "limit reached",
    "429",
)

_INSTALL_HINT = (
    "未检测到 codex CLI。请先在终端运行 `npm install -g @openai/codex`，"
    "再执行 `codex login` 登录你的 ChatGPT 账号。"
)


def _is_quota_error(text: str) -> bool:
    """判断错误或输出文本是否属于额度/速率上限触达。"""
    lower = (text or "").lower()
    return any(p in lower for p in _QUOTA_PATTERNS)


def parse_codex_jsonl(stdout_text: str) -> tuple[str, list[str], int, int, list[dict[str, Any]]]:
    """解析 `codex exec --json` 的 JSONL 输出流。

    返回: (output_text, files_changed, input_tokens, output_tokens, raw_events)
    """
    messages: list[str] = []
    plain_lines: list[str] = []
    files_changed: list[str] = []
    raw_events: list[dict[str, Any]] = []
    input_tokens = 0
    output_tokens = 0

    for line in (stdout_text or "").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            evt = json.loads(stripped)
        except ValueError:
            plain_lines.append(stripped)
            continue
        if not isinstance(evt, dict):
            plain_lines.append(stripped)
            continue

        raw_events.append(redact_data(evt))
        evt_type = evt.get("type", "")

        if evt_type == "item.completed" and isinstance(evt.get("item"), dict):
            item = evt["item"]
            item_type = item.get("type", "")
            if item_type == "agent_message":
                text = item.get("text") or ""
                if isinstance(text, str) and text.strip():
                    messages.append(text.strip())
            elif item_type == "file_change":
                changes = item.get("changes")
                if isinstance(changes, list):
                    for ch in changes:
                        if isinstance(ch, dict) and ch.get("path"):
                            p = str(ch["path"])
                            if p not in files_changed:
                                files_changed.append(p)
                elif item.get("path"):
                    p = str(item["path"])
                    if p not in files_changed:
                        files_changed.append(p)

        elif evt_type == "turn.completed":
            usage = evt.get("usage")
            if isinstance(usage, dict):
                input_tokens += int(usage.get("input_tokens") or 0)
                output_tokens += int(usage.get("output_tokens") or 0)

    output = "\n".join(messages) if messages else "\n".join(plain_lines)
    return redact_text(output), files_changed, input_tokens, output_tokens, raw_events


class CodexCLIExecutor:
    """实现 AgentExecutor Protocol 的 Codex CLI 真实执行器。"""

    def __init__(
        self,
        cli_path: str | None = None,
        sandbox_mode: str | None = None,
        auth_mode: str | None = None,
        api_key: str | None = None,
        timeout_seconds: int | None = None,
    ) -> None:
        self._cli_path = cli_path
        self._sandbox_mode = sandbox_mode
        self._auth_mode = auth_mode
        self._api_key = api_key
        self._timeout_seconds = timeout_seconds
        self._procs: dict[int, asyncio.subprocess.Process] = {}
        self._cancelled: set[int] = set()

    @property
    def cli_path(self) -> str:
        return (self._cli_path or settings.codex_cli_path or "codex").strip()

    @property
    def sandbox_mode(self) -> str:
        return (self._sandbox_mode or settings.codex_sandbox_mode or "workspace-write").strip()

    @property
    def auth_mode(self) -> str:
        return (self._auth_mode or settings.codex_auth_mode or "chatgpt").strip()

    @property
    def api_key(self) -> str | None:
        if self._api_key is not None:
            return self._api_key
        return settings.codex_api_key

    @property
    def timeout_seconds(self) -> int:
        if self._timeout_seconds is not None:
            return self._timeout_seconds
        return max(30, int(settings.task_timeout_minutes) * 60)

    def _resolve_executable(self) -> str | None:
        exe = self.cli_path
        found = shutil.which(exe)
        if found:
            return found
        p = Path(exe)
        return str(p) if p.is_file() else None

    def is_authenticated(self) -> bool:
        """检查当前认证状态（api_key 模式看 key 非空；chatgpt 模式调 `codex login status`）。"""
        if self.auth_mode == "api_key":
            return bool(self.api_key)
        exe = self._resolve_executable()
        if not exe:
            return False
        try:
            cp = subprocess.run(
                [exe, "login", "status"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            return cp.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
        """执行一次 `codex exec --json`，不向外抛异常。"""
        if ctx.run_id in self._cancelled:
            self._cancelled.discard(ctx.run_id)
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                output="",
                error_message="已取消",
            )

        exe = self._resolve_executable()
        if not exe:
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                output="",
                error_message=_INSTALL_HINT,
            )

        if not self.is_authenticated():
            hint = (
                "未配置 API Key，请在设置页配置或切换到 ChatGPT 账号登录。"
                if self.auth_mode == "api_key"
                else "Codex CLI 尚未登录，请在终端执行 `codex login` 登录你的 ChatGPT 账号。"
            )
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                output="",
                error_message=hint,
            )

        workspace = ctx.workspace_path or os.getcwd()
        cmd = [
            exe,
            "exec",
            "--json",
            "--sandbox",
            self.sandbox_mode,
            "--cd",
            workspace,
            "--skip-git-repo-check",
            "-",
        ]
        env = os.environ.copy()
        if self.auth_mode == "api_key" and self.api_key:
            env["OPENAI_API_KEY"] = self.api_key

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )
        except OSError as exc:
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                output="",
                error_message=redact_text(f"启动 Codex CLI 失败: {exc}"),
            )

        self._procs[ctx.run_id] = proc
        try:
            stdout_b, stderr_b = await asyncio.wait_for(
                proc.communicate(input=(ctx.prompt or "").encode("utf-8")),
                timeout=self.timeout_seconds,
            )
        except asyncio.TimeoutError:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.wait()
            return ExecutionResult(
                status=ExecutionStatus.TIMEOUT,
                output="",
                error_message=f"Codex CLI 执行超时（>{self.timeout_seconds}s）",
            )
        finally:
            self._procs.pop(ctx.run_id, None)

        stdout_text = stdout_b.decode("utf-8", errors="replace") if stdout_b else ""
        stderr_text = stderr_b.decode("utf-8", errors="replace") if stderr_b else ""

        if ctx.run_id in self._cancelled:
            self._cancelled.discard(ctx.run_id)
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                output="",
                error_message="已取消",
            )

        output, files_changed, input_tokens, output_tokens, raw_events = parse_codex_jsonl(stdout_text)
        combined_err = (stderr_text or "").strip()

        if proc.returncode != 0:
            if _is_quota_error(combined_err) or _is_quota_error(stdout_text):
                return ExecutionResult(
                    status=ExecutionStatus.QUOTA_HIT,
                    output=output,
                    files_changed=files_changed,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    error_message=redact_text(combined_err or "额度或速率已达上限"),
                    raw_events=raw_events,
                )
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                output=output,
                files_changed=files_changed,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                error_message=redact_text(combined_err or f"Codex CLI 退出码 {proc.returncode}"),
                raw_events=raw_events,
            )

        return ExecutionResult(
            status=ExecutionStatus.COMPLETED,
            output=output,
            files_changed=files_changed,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            raw_events=raw_events,
        )

    async def cancel(self, run_id: int) -> bool:
        """终止指定 run_id 对应的正在运行的 Codex 子进程。"""
        self._cancelled.add(run_id)
        proc = self._procs.get(run_id)
        if proc is None:
            return True
        try:
            proc.terminate()
            return True
        except ProcessLookupError:
            return False
        except OSError:
            try:
                proc.kill()
                return True
            except OSError:
                return False
