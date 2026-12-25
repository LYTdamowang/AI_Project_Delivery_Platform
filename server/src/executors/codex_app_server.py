"""
CodexAppServerExecutor — 基于 `codex app-server` 双向 JSON-RPC 2.0 over stdio 的正式执行器
（ADR-002 / ADR-003，2026-12-25 用户决策：统一采用 app-server，不再使用 cli/sdk）

协议流程：
1. 启动常驻子进程：`codex app-server`（JSON-RPC 2.0 JSONL over stdio）
2. 握手：`initialize` → `initialized`
3. 会话：`thread/resume`（若传入 codex_session_id）或 `thread/start`
4. 回合：`turn/start` → 持续接收流式事件：
   - `item/agentMessage/delta`：增量文本
   - `item/completed`：`agent_message` / `file_change` / `command_execution`
   - `item/*/requestApproval`：Server→Client 审批请求 → 挂入 ApprovalBroker 等待人工决议
   - `turn/completed`：汇总结果与 Token 用量（input_tokens / output_tokens）
5. 中断：`turn/interrupt`；额度读取：`account/rateLimits/read`。
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from core.config import settings
from core.interfaces import ExecutionContext, ExecutionResult, ExecutionStatus
from services.approvals import approval_broker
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
    "未检测到 codex 可执行文件。请先在终端运行 `npm install -g @openai/codex`，"
    "再执行 `codex login` 登录你的 ChatGPT 账号。"
)


def _is_quota_error(text: str) -> bool:
    lower = (text or "").lower()
    return any(p in lower for p in _QUOTA_PATTERNS)


def _fmt_exc(exc: BaseException) -> str:
    """确保异常文案非空（避免 Windows NotImplementedError() 等无消息异常）。"""
    return str(exc).strip() or type(exc).__name__


class AppServerRPCError(RuntimeError):
    """codex app-server JSON-RPC 调用错误。"""

    def __init__(self, code: int | str, message: str, data: Any = None) -> None:
        super().__init__(f"RPC 错误 ({code}): {message}")
        self.code = code
        self.rpc_message = message
        self.data = data


@dataclass
class _ActiveTurnState:
    """单个正在执行的 turn 的流式聚合状态。"""

    run_id: int
    project_id: int
    task_id: int
    thread_id: str
    turn_id: str = ""
    on_event: Callable[[str, str, dict[str, Any]], None] | None = None
    done: asyncio.Future[dict[str, Any]] = field(repr=False, default=None)  # type: ignore[assignment]
    deltas: list[str] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)
    files_changed: list[str] = field(default_factory=list)
    raw_events: list[dict[str, Any]] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0


class CodexAppServerClient:
    """管理 `codex app-server` 长生命周期子进程与 JSON-RPC 2.0 stdio 收发。"""

    def __init__(
        self,
        command: list[str],
        env: dict[str, str] | None = None,
        approval_timeout: float = 300.0,
    ) -> None:
        self.command = list(command)
        self.env = env
        self.approval_timeout = approval_timeout

        self._proc: subprocess.Popen[str] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stdout_thread: threading.Thread | None = None
        self._stderr_thread: threading.Thread | None = None
        self._start_lock = asyncio.Lock()
        self._write_lock = threading.Lock()
        self._next_id = 1
        self._pending: dict[int, asyncio.Future[Any]] = {}
        self._turns_by_thread: dict[str, _ActiveTurnState] = {}
        self._last_stderr: list[str] = []
        self._last_rate_limits: dict[str, Any] | None = None

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    @property
    def last_rate_limits(self) -> dict[str, Any] | None:
        return self._last_rate_limits

    async def start(self) -> None:
        """幂等启动 `codex app-server` 子进程并完成 JSON-RPC 握手。

        使用 `subprocess.Popen` + 后台读线程 + `call_soon_threadsafe` 投递回事件循环，
        兼容 Windows `uvicorn --reload`（SelectorEventLoop 不支持 `create_subprocess_exec`）
        以及 `.cmd`/`.bat` 包装脚本。
        """
        async with self._start_lock:
            if self.is_running:
                return
            await self._cleanup_locked()
            self._last_stderr.clear()
            loop = asyncio.get_running_loop()
            self._loop = loop
            proc = subprocess.Popen(
                self.command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                env=self.env,
            )
            self._proc = proc
            self._stdout_thread = threading.Thread(
                target=self._reader_thread,
                args=(proc, loop),
                name="codex-app-server-stdout",
                daemon=True,
            )
            self._stderr_thread = threading.Thread(
                target=self._stderr_reader_thread,
                args=(proc,),
                name="codex-app-server-stderr",
                daemon=True,
            )
            self._stdout_thread.start()
            self._stderr_thread.start()

            try:
                await self.request(
                    "initialize",
                    {
                        "clientInfo": {
                            "name": "ai-project-delivery-platform",
                            "title": "AI Project Delivery Platform",
                            "version": "1.0.0",
                        },
                        "capabilities": {"experimentalApi": True},
                    },
                    timeout=30.0,
                )
                await self.notify("initialized")
            except Exception:
                await self._cleanup_locked()
                raise

    async def stop(self) -> None:
        """优雅终止 `codex app-server` 子进程并清理挂起请求。"""
        async with self._start_lock:
            await self._cleanup_locked()

    @staticmethod
    def _stop_process_sync(proc: subprocess.Popen[str]) -> None:
        if proc.stdin is not None:
            try:
                proc.stdin.close()
            except (OSError, ValueError):
                pass
        if proc.poll() is None:
            try:
                proc.wait(timeout=1.0)
            except (subprocess.TimeoutExpired, OSError):
                pass
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=2.5)
            except (subprocess.TimeoutExpired, OSError):
                pass
        if proc.poll() is None:
            if os.name == "nt":
                try:
                    subprocess.run(
                        ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=5,
                    )
                except (OSError, subprocess.SubprocessError):
                    pass
            try:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=2.0)
            except (subprocess.TimeoutExpired, OSError):
                pass

    async def _cleanup_locked(self) -> None:
        proc = self._proc
        self._proc = None
        self._stdout_thread = None
        self._stderr_thread = None

        if proc is not None:
            await asyncio.to_thread(self._stop_process_sync, proc)

        for fut in self._pending.values():
            if not fut.done():
                fut.set_exception(ConnectionError("codex app-server 连接已关闭"))
        self._pending.clear()

        for state in self._turns_by_thread.values():
            if state.done is not None and not state.done.done():
                state.done.set_result({"status": "failed", "error": "codex app-server 连接已中断"})
        self._turns_by_thread.clear()

    def _write_line_sync(self, proc: subprocess.Popen[str], line: str) -> None:
        with self._write_lock:
            if self._proc is not proc or proc.stdin is None or proc.poll() is not None:
                raise ConnectionError("codex app-server 未运行")
            try:
                proc.stdin.write(line)
                proc.stdin.flush()
            except (BrokenPipeError, OSError, ValueError) as exc:
                raise ConnectionError(f"写入 codex app-server 失败: {_fmt_exc(exc)}") from exc

    async def _write_json(self, payload: dict[str, Any]) -> None:
        proc = self._proc
        if proc is None or proc.stdin is None or proc.poll() is not None:
            raise ConnectionError("codex app-server 未运行")
        line = json.dumps(payload, ensure_ascii=False) + "\n"
        await asyncio.to_thread(self._write_line_sync, proc, line)

    async def request(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        timeout: float = 30.0,
    ) -> Any:
        """发送 JSON-RPC 2.0 请求并等待响应。"""
        loop = asyncio.get_running_loop()
        rpc_id = self._next_id
        self._next_id += 1
        fut: asyncio.Future[Any] = loop.create_future()
        self._pending[rpc_id] = fut

        msg: dict[str, Any] = {"jsonrpc": "2.0", "id": rpc_id, "method": method}
        if params is not None:
            msg["params"] = params
        try:
            await self._write_json(msg)
            return await asyncio.wait_for(fut, timeout=timeout)
        finally:
            self._pending.pop(rpc_id, None)

    async def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        """发送 JSON-RPC 2.0 通知（无 id，不等待响应）。"""
        msg: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        await self._write_json(msg)

    async def _send_response(self, rpc_id: Any, result: dict[str, Any]) -> None:
        await self._write_json({"jsonrpc": "2.0", "id": rpc_id, "result": result})

    def register_turn(self, state: _ActiveTurnState) -> None:
        self._turns_by_thread[state.thread_id] = state

    def unregister_turn(self, thread_id: str) -> None:
        self._turns_by_thread.pop(thread_id, None)

    def _stderr_reader_thread(self, proc: subprocess.Popen[str]) -> None:
        stderr = proc.stderr
        if stderr is None:
            return
        try:
            for raw in stderr:
                line = raw.strip()
                if line:
                    self._last_stderr.append(redact_text(line))
                    if len(self._last_stderr) > 50:
                        self._last_stderr.pop(0)
        except (OSError, ValueError):
            pass

    def _reader_thread(self, proc: subprocess.Popen[str], loop: asyncio.AbstractEventLoop) -> None:
        stdout = proc.stdout
        if stdout is not None:
            try:
                for raw in stdout:
                    line = raw.strip()
                    if not line:
                        continue
                    try:
                        msg = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(msg, dict):
                        continue
                    try:
                        loop.call_soon_threadsafe(self._dispatch_message, proc, msg)
                    except RuntimeError:
                        return
            except (OSError, ValueError):
                pass
        try:
            loop.call_soon_threadsafe(self._on_eof, proc)
        except RuntimeError:
            pass

    def _dispatch_message(self, proc: subprocess.Popen[str], msg: dict[str, Any]) -> None:
        if self._proc is not proc:
            return
        if "id" in msg and ("result" in msg or "error" in msg):
            self._handle_response(msg)
        elif "id" in msg and "method" in msg:
            asyncio.create_task(self._handle_server_request(msg))
        elif "method" in msg:
            self._handle_notification(msg)

    def _on_eof(self, proc: subprocess.Popen[str]) -> None:
        if self._proc is not proc:
            return
        # 子进程 stdout EOF：唤醒全部挂起请求
        err_detail = " | ".join(self._last_stderr[-3:]) if self._last_stderr else "进程意外退出"
        for fut in list(self._pending.values()):
            if not fut.done():
                fut.set_exception(ConnectionError(f"codex app-server 已退出: {err_detail}"))
        for state in list(self._turns_by_thread.values()):
            if state.done is not None and not state.done.done():
                state.done.set_result({"status": "failed", "error": f"codex app-server 已退出: {err_detail}"})

    def _handle_response(self, msg: dict[str, Any]) -> None:
        rpc_id = msg.get("id")
        fut = self._pending.get(rpc_id)
        if fut is None or fut.done():
            return
        if "error" in msg and msg["error"] is not None:
            err = msg["error"] if isinstance(msg["error"], dict) else {"code": -1, "message": str(msg["error"])}
            fut.set_exception(AppServerRPCError(err.get("code", -1), err.get("message", ""), err.get("data")))
        else:
            fut.set_result(msg.get("result"))

    async def _handle_server_request(self, msg: dict[str, Any]) -> None:
        """处理服务端主动发起的请求（如高风险命令/文件修改审批）。"""
        rpc_id = msg["id"]
        method = str(msg.get("method") or "")
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

        if "requestApproval" in method or "approval" in method.lower():
            thread_id = str(params.get("threadId") or "")
            state = self._turns_by_thread.get(thread_id)
            run_id = state.run_id if state else 0
            project_id = state.project_id if state else 0
            task_id = state.task_id if state else 0

            approval_id, fut = approval_broker.create_request(
                run_id=run_id,
                project_id=project_id,
                task_id=task_id,
                method=method,
                params=params,
            )
            if state is not None and state.on_event is not None:
                try:
                    state.on_event(
                        "approval.required",
                        f"等待人工审批：{method}",
                        {"approval_id": approval_id, "method": method, "params": redact_data(params)},
                    )
                except Exception:  # noqa: BLE001
                    pass

            try:
                decision = await asyncio.wait_for(fut, timeout=self.approval_timeout)
            except asyncio.TimeoutError:
                approval_broker.discard(approval_id)
                decision = "decline"

            try:
                await self._send_response(rpc_id, {"decision": decision})
            except ConnectionError:
                pass
            return

        # 未知服务端请求：回复空结果避免对端死锁
        try:
            await self._send_response(rpc_id, {})
        except ConnectionError:
            pass

    def _handle_notification(self, msg: dict[str, Any]) -> None:
        """分发服务端流式通知到对应的活跃 turn。"""
        method = str(msg.get("method") or "")
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

        if method == "account/rateLimits/updated":
            self._last_rate_limits = redact_data(params)

        thread_id = str(
            params.get("threadId")
            or (params.get("turn") or {}).get("threadId")
            or ""
        )
        state = self._turns_by_thread.get(thread_id)
        if state is None and len(self._turns_by_thread) == 1:
            # 兼容未携带 threadId 的通知
            state = next(iter(self._turns_by_thread.values()))
        if state is None:
            return

        safe_event = redact_data({"method": method, "params": params})
        state.raw_events.append(safe_event)

        if method == "item/agentMessage/delta":
            delta = params.get("delta") or ""
            if isinstance(delta, str):
                state.deltas.append(delta)

        elif method == "item/started":
            item = params.get("item") if isinstance(params.get("item"), dict) else {}
            item_type = str(item.get("type") or "")
            if item_type in ("command_execution", "commandExecution"):
                cmd_val = item.get("command") or ""
                cmd_str = " ".join(str(x) for x in cmd_val) if isinstance(cmd_val, list) else str(cmd_val)
                if state.on_event:
                    state.on_event("command.started", f"正在执行命令: {cmd_str[:160]}", {"item": redact_data(item)})
            elif item_type in ("file_change", "fileChange"):
                if state.on_event:
                    state.on_event("file.changing", "正在修改工作区文件…", {"item": redact_data(item)})
            elif item_type in ("agent_message", "agentMessage"):
                if state.on_event:
                    state.on_event("agent.thinking", "Codex 正在生成回复…", {})

        elif method == "item/completed":
            item = params.get("item") if isinstance(params.get("item"), dict) else {}
            item_type = str(item.get("type") or "")
            if item_type in ("agent_message", "agentMessage"):
                text = item.get("text") or ""
                if isinstance(text, str) and text.strip():
                    state.messages.append(text.strip())
                    if state.on_event:
                        state.on_event("agent.message", text.strip()[:200], {"item": redact_data(item)})
            elif item_type in ("file_change", "fileChange"):
                changes = item.get("changes")
                if isinstance(changes, list):
                    for ch in changes:
                        if isinstance(ch, dict) and ch.get("path"):
                            p = str(ch["path"])
                            if p not in state.files_changed:
                                state.files_changed.append(p)
                elif item.get("path"):
                    p = str(item["path"])
                    if p not in state.files_changed:
                        state.files_changed.append(p)
                if state.on_event:
                    state.on_event("file.changed", f"文件变更: {', '.join(state.files_changed[-3:])}", {"item": redact_data(item)})
            elif item_type in ("command_execution", "commandExecution"):
                cmd_val = item.get("command") or ""
                if isinstance(cmd_val, list):
                    cmd_str = " ".join(str(x) for x in cmd_val)
                else:
                    cmd_str = str(cmd_val)
                if state.on_event:
                    state.on_event("command.executed", f"执行命令: {cmd_str[:160]}", {"item": redact_data(item)})

        elif method in ("thread/tokenUsage/updated", "tokenUsage/updated"):
            usage = params.get("tokenUsage") or params.get("usage") or {}
            if isinstance(usage, dict):
                # 兼容 codex app-server 0.180.0 嵌套格式（tokenUsage.total.inputTokens）与扁平格式
                total = usage.get("total") if isinstance(usage.get("total"), dict) else None
                src = total if total is not None else usage
                if "inputTokens" in src or "outputTokens" in src:
                    state.input_tokens = int(src.get("inputTokens") or 0)
                    state.output_tokens = int(src.get("outputTokens") or 0)
                elif "input_tokens" in src or "output_tokens" in src:
                    state.input_tokens = int(src.get("input_tokens") or 0)
                    state.output_tokens = int(src.get("output_tokens") or 0)

        elif method == "turn/completed":
            turn = params.get("turn") if isinstance(params.get("turn"), dict) else params
            usage = turn.get("usage") if isinstance(turn.get("usage"), dict) else {}
            if usage:
                total = usage.get("total") if isinstance(usage.get("total"), dict) else None
                src = total if total is not None else usage
                state.input_tokens = int(src.get("input_tokens") or src.get("inputTokens") or state.input_tokens)
                state.output_tokens = int(src.get("output_tokens") or src.get("outputTokens") or state.output_tokens)
            # 从 turn.items 兜底补充最终消息
            items = turn.get("items")
            if isinstance(items, list) and not state.messages:
                for it in items:
                    if isinstance(it, dict) and it.get("type") in ("agent_message", "agentMessage"):
                        txt = str(it.get("text") or "").strip()
                        if txt:
                            state.messages.append(txt)
            if state.done is not None and not state.done.done():
                state.done.set_result({
                    "status": str(turn.get("status") or "completed"),
                    "error": str(turn.get("error") or ""),
                })


class CodexAppServerExecutor:
    """实现 AgentExecutor Protocol 的 `codex app-server` 正式执行器。"""

    def __init__(
        self,
        cli_path: str | None = None,
        sandbox_mode: str | None = None,
        approval_policy: str | None = None,
        auth_mode: str | None = None,
        api_key: str | None = None,
        timeout_seconds: int | None = None,
        server_command: list[str] | None = None,
        approval_timeout: float = 300.0,
    ) -> None:
        self._cli_path = cli_path
        self._sandbox_mode = sandbox_mode
        self._approval_policy = approval_policy
        self._auth_mode = auth_mode
        self._api_key = api_key
        self._timeout_seconds = timeout_seconds
        self._server_command = server_command
        self._approval_timeout = approval_timeout

        self._client: CodexAppServerClient | None = None
        self._active_by_run: dict[int, tuple[str, str]] = {}  # run_id -> (thread_id, turn_id)
        self._cancelled_runs: set[int] = set()

    @property
    def cli_path(self) -> str:
        return (self._cli_path or settings.codex_cli_path or "codex").strip()

    @property
    def sandbox_mode(self) -> str:
        return (self._sandbox_mode or settings.codex_sandbox_mode or "workspace-write").strip()

    @property
    def approval_policy(self) -> str:
        return (self._approval_policy or settings.codex_approval_policy or "on-request").strip()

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

    def _build_env(self) -> dict[str, str]:
        env = os.environ.copy()
        # 禁止 Python 执行测试/脚本时生成 __pycache__/*.pyc，避免触发范围越界误报
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        if self.auth_mode == "api_key" and self.api_key:
            env["OPENAI_API_KEY"] = self.api_key
        return env

    async def _ensure_client(self) -> CodexAppServerClient:
        if self._server_command is not None:
            cmd = list(self._server_command)
        else:
            exe = self._resolve_executable()
            if not exe:
                raise FileNotFoundError(_INSTALL_HINT)
            cmd = [exe, "app-server"]

        if self._client is None or self._client.command != cmd:
            if self._client is not None:
                await self._client.stop()
            self._client = CodexAppServerClient(
                command=cmd,
                env=self._build_env(),
                approval_timeout=self._approval_timeout,
            )
        await self._client.start()
        return self._client

    def is_authenticated(self) -> bool:
        """检查认证状态（测试自定义 server_command 视为已认证）。"""
        if self._server_command is not None:
            return True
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

    async def read_rate_limits(self) -> dict[str, Any]:
        """调用 `account/rateLimits/read` 获取官方实时额度快照。"""
        if self._server_command is None:
            if not self._resolve_executable():
                return {"available": False, "message": _INSTALL_HINT, "data": None}
            if not self.is_authenticated():
                return {"available": False, "message": "Codex 尚未登录，请先执行 `codex login`。", "data": None}
        try:
            client = await self._ensure_client()
            data = await client.request("account/rateLimits/read", {}, timeout=15.0)
            return {"available": True, "message": "", "data": redact_data(data)}
        except Exception as exc:  # noqa: BLE001
            return {"available": False, "message": redact_text(_fmt_exc(exc)), "data": None}

    async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
        """通过 `codex app-server` 执行一次任务回合，不向外抛异常。"""
        if ctx.run_id in self._cancelled_runs:
            self._cancelled_runs.discard(ctx.run_id)
            return ExecutionResult(status=ExecutionStatus.FAILED, output="", error_message="已取消")

        if self._server_command is None:
            if not self._resolve_executable():
                return ExecutionResult(status=ExecutionStatus.FAILED, output="", error_message=_INSTALL_HINT)
            if not self.is_authenticated():
                hint = (
                    "未配置 API Key，请在设置页配置或切换到 ChatGPT 账号登录。"
                    if self.auth_mode == "api_key"
                    else "Codex 尚未登录，请在终端执行 `codex login` 登录你的 ChatGPT 账号。"
                )
                return ExecutionResult(status=ExecutionStatus.FAILED, output="", error_message=hint)

        try:
            client = await self._ensure_client()
        except Exception as exc:  # noqa: BLE001
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                output="",
                error_message=redact_text(f"启动 codex app-server 失败: {_fmt_exc(exc)}"),
            )

        workspace = ctx.workspace_path or os.getcwd()
        resume_id = ctx.extra.get("codex_session_id")
        try:
            if resume_id:
                thread_res = await client.request(
                    "thread/resume",
                    {
                        "threadId": str(resume_id),
                        "cwd": workspace,
                        "approvalPolicy": self.approval_policy,
                        "sandbox": self.sandbox_mode,
                    },
                )
            else:
                thread_res = await client.request(
                    "thread/start",
                    {
                        "cwd": workspace,
                        "approvalPolicy": self.approval_policy,
                        "sandbox": self.sandbox_mode,
                    },
                )
        except Exception as exc:  # noqa: BLE001
            msg = _fmt_exc(exc)
            status = ExecutionStatus.QUOTA_HIT if _is_quota_error(msg) else ExecutionStatus.FAILED
            return ExecutionResult(status=status, output="", error_message=redact_text(msg))

        thread_obj = thread_res.get("thread") if isinstance(thread_res, dict) else {}
        thread_id = str((thread_obj or {}).get("id") or (thread_res or {}).get("threadId") or "")
        if not thread_id:
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                output="",
                error_message="codex app-server 未返回有效的 threadId",
            )

        loop = asyncio.get_running_loop()
        on_event = ctx.extra.get("on_event") if callable(ctx.extra.get("on_event")) else None
        state = _ActiveTurnState(
            run_id=ctx.run_id,
            project_id=ctx.project_id,
            task_id=ctx.task_id,
            thread_id=thread_id,
            on_event=on_event,
            done=loop.create_future(),
        )
        state.raw_events.append({"type": "thread.started", "thread_id": thread_id})
        client.register_turn(state)

        try:
            turn_res = await client.request(
                "turn/start",
                {
                    "threadId": thread_id,
                    "input": [{"type": "text", "text": ctx.prompt or ""}],
                },
            )
            turn_obj = turn_res.get("turn") if isinstance(turn_res, dict) else {}
            state.turn_id = str((turn_obj or {}).get("id") or (turn_res or {}).get("turnId") or "")
            self._active_by_run[ctx.run_id] = (thread_id, state.turn_id)

            outcome = await asyncio.wait_for(state.done, timeout=self.timeout_seconds)
        except asyncio.TimeoutError:
            approval_broker.cancel_for_run(ctx.run_id)
            try:
                await client.request("turn/interrupt", {"threadId": thread_id, "turnId": state.turn_id}, timeout=5.0)
            except Exception:  # noqa: BLE001
                pass
            return ExecutionResult(
                status=ExecutionStatus.TIMEOUT,
                output=redact_text("\n".join(state.messages) or "".join(state.deltas)),
                files_changed=state.files_changed,
                input_tokens=state.input_tokens,
                output_tokens=state.output_tokens,
                error_message=f"codex app-server 执行超时（>{self.timeout_seconds}s）",
                raw_events=state.raw_events,
            )
        except Exception as exc:  # noqa: BLE001
            approval_broker.cancel_for_run(ctx.run_id)
            msg = _fmt_exc(exc)
            status = ExecutionStatus.QUOTA_HIT if _is_quota_error(msg) else ExecutionStatus.FAILED
            return ExecutionResult(
                status=status,
                output=redact_text("\n".join(state.messages) or "".join(state.deltas)),
                files_changed=state.files_changed,
                input_tokens=state.input_tokens,
                output_tokens=state.output_tokens,
                error_message=redact_text(msg),
                raw_events=state.raw_events,
            )
        finally:
            self._active_by_run.pop(ctx.run_id, None)
            client.unregister_turn(thread_id)

        output = redact_text("\n".join(state.messages) if state.messages else "".join(state.deltas))
        turn_status = str(outcome.get("status") or "completed").lower()
        err_msg = str(outcome.get("error") or "")

        if ctx.run_id in self._cancelled_runs or turn_status == "interrupted":
            self._cancelled_runs.discard(ctx.run_id)
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                output=output,
                files_changed=state.files_changed,
                input_tokens=state.input_tokens,
                output_tokens=state.output_tokens,
                error_message="已取消",
                raw_events=state.raw_events,
            )

        if turn_status != "completed":
            if _is_quota_error(err_msg) or _is_quota_error(output):
                return ExecutionResult(
                    status=ExecutionStatus.QUOTA_HIT,
                    output=output,
                    files_changed=state.files_changed,
                    input_tokens=state.input_tokens,
                    output_tokens=state.output_tokens,
                    error_message=redact_text(err_msg or "额度或速率已达上限"),
                    raw_events=state.raw_events,
                )
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                output=output,
                files_changed=state.files_changed,
                input_tokens=state.input_tokens,
                output_tokens=state.output_tokens,
                error_message=redact_text(err_msg or f"codex app-server 回合状态: {turn_status}"),
                raw_events=state.raw_events,
            )

        return ExecutionResult(
            status=ExecutionStatus.COMPLETED,
            output=output,
            files_changed=state.files_changed,
            input_tokens=state.input_tokens,
            output_tokens=state.output_tokens,
            raw_events=state.raw_events,
        )

    async def cancel(self, run_id: int) -> bool:
        """取消指定 run_id 对应的回合（同时自动拒绝该 run 挂起的审批）。"""
        self._cancelled_runs.add(run_id)
        approval_broker.cancel_for_run(run_id)
        pair = self._active_by_run.get(run_id)
        if pair is None or self._client is None or not self._client.is_running:
            return True
        thread_id, turn_id = pair
        try:
            await self._client.request(
                "turn/interrupt",
                {"threadId": thread_id, "turnId": turn_id},
                timeout=10.0,
            )
            return True
        except Exception:  # noqa: BLE001
            return False

    @property
    def has_active_runs(self) -> bool:
        return bool(self._active_by_run)

    def recycle_if_idle_sync(self) -> bool:
        """若当前无活跃回合，同步回收底层 app-server 进程以释放 Windows 目录句柄。"""
        if self._active_by_run or self._client is None:
            return False
        client = self._client
        proc = client._proc
        if proc is None:
            self._client = None
            return False
        client._proc = None
        client._stdout_thread = None
        client._stderr_thread = None
        CodexAppServerClient._stop_process_sync(proc)
        self._client = None
        return True

    async def shutdown(self) -> None:
        """停止底层 `codex app-server` 子进程。"""
        if self._client is not None:
            await self._client.stop()
            self._client = None


# 全局共享实例（长生命周期复用单一 codex app-server 进程）
_SHARED_EXECUTOR: CodexAppServerExecutor | None = None


def get_shared_app_server_executor() -> CodexAppServerExecutor:
    global _SHARED_EXECUTOR
    if _SHARED_EXECUTOR is None:
        _SHARED_EXECUTOR = CodexAppServerExecutor()
    return _SHARED_EXECUTOR


async def shutdown_shared_app_server() -> None:
    global _SHARED_EXECUTOR
    if _SHARED_EXECUTOR is not None:
        await _SHARED_EXECUTOR.shutdown()
        _SHARED_EXECUTOR = None


def recycle_shared_app_server_if_idle_sync() -> bool:
    """在空闲时回收全局共享 `codex app-server` 进程（释放 worktree 句柄）。"""
    if _SHARED_EXECUTOR is None:
        return False
    return _SHARED_EXECUTOR.recycle_if_idle_sync()
