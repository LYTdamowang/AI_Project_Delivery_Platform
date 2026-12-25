"""
CodexAppServerExecutor 真实 stdio JSON-RPC 2.0 集成测试
内置轻量 Mock JSON-RPC 2.0 server 脚本，验证：
1. initialize -> initialized -> thread/start -> turn/start -> 流式 delta/item -> turn/completed
2. 高风险操作双向审批闭环（requestApproval -> /approvals -> /resolve accept/decline -> turn 完成）
3. turn/interrupt 取消回合
4. QUOTA_HIT 识别
5. account/rateLimits/read + GET /api/v1/settings/codex/quota 看板聚合
6. Scheduler 写入 codex_session_id
"""

from __future__ import annotations

import asyncio
import sys
import textwrap
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

from core.interfaces import ExecutionContext, ExecutionStatus
from executors.codex_app_server import CodexAppServerExecutor
from models.database import AgentRun, Event, Task
from services.approvals import approval_broker
from services.codex_settings import CodexSettingsService
from services.scheduler import Scheduler

_MOCK_APP_SERVER = textwrap.dedent(r'''
import json, sys, time

# 执行器以 UTF-8 写 stdin/stdout；Windows 下子进程默认按本地编码（GBK）解码会乱码
sys.stdin.reconfigure(encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")

def send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()

mode = sys.argv[1] if len(sys.argv) > 1 else "normal"
pending_approval = None
cur_thread = "thr_mock_001"
cur_turn = "turn_mock_001"

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    method = msg.get("method")
    rpc_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "initialize":
        send({"jsonrpc": "2.0", "id": rpc_id, "result": {"userAgent": "mock-codex"}})
    elif method == "initialized":
        continue
    elif method == "account/rateLimits/read":
        send({
            "jsonrpc": "2.0",
            "id": rpc_id,
            "result": {"rateLimits": {"primary": {"usedPercent": 23, "windowDurationMins": 300}}},
        })
    elif method in ("thread/start", "thread/resume"):
        tid = params.get("threadId") or cur_thread
        cur_thread = tid
        send({"jsonrpc": "2.0", "id": rpc_id, "result": {"thread": {"id": tid}}})
    elif method == "turn/start":
        send({"jsonrpc": "2.0", "id": rpc_id, "result": {"turn": {"id": cur_turn}}})
        if mode == "normal":
            send({"jsonrpc": "2.0", "method": "item/agentMessage/delta", "params": {"threadId": cur_thread, "delta": "Hello "}})
            send({"jsonrpc": "2.0", "method": "item/completed", "params": {
                "threadId": cur_thread,
                "item": {"type": "agent_message", "text": "Hello from app-server"},
            }})
            send({"jsonrpc": "2.0", "method": "item/completed", "params": {
                "threadId": cur_thread,
                "item": {"type": "file_change", "changes": [{"path": "src/demo.py"}]},
            }})
            send({"jsonrpc": "2.0", "method": "turn/completed", "params": {
                "threadId": cur_thread,
                "turn": {"id": cur_turn, "status": "completed", "usage": {"input_tokens": 120, "output_tokens": 45}},
            }})
        elif mode == "approval":
            pending_approval = 9001
            send({
                "jsonrpc": "2.0",
                "id": pending_approval,
                "method": "item/commandExecution/requestApproval",
                "params": {"threadId": cur_thread, "turnId": cur_turn, "command": ["git", "push"]},
            })
        elif mode == "quota":
            send({"jsonrpc": "2.0", "method": "turn/completed", "params": {
                "threadId": cur_thread,
                "turn": {"id": cur_turn, "status": "failed", "error": "usage limit reached (429)"},
            }})
        elif mode == "interrupt":
            # 等待 turn/interrupt 请求
            pass
    elif method == "turn/interrupt":
        send({"jsonrpc": "2.0", "id": rpc_id, "result": {}})
        send({"jsonrpc": "2.0", "method": "turn/completed", "params": {
            "threadId": cur_thread,
            "turn": {"id": cur_turn, "status": "interrupted"},
        }})
    elif rpc_id == pending_approval and "result" in msg:
        decision = msg["result"].get("decision", "decline")
        pending_approval = None
        send({"jsonrpc": "2.0", "method": "item/completed", "params": {
            "threadId": cur_thread,
            "item": {"type": "agent_message", "text": f"decision={decision}"},
        }})
        send({"jsonrpc": "2.0", "method": "turn/completed", "params": {
            "threadId": cur_thread,
            "turn": {"id": cur_turn, "status": "completed", "usage": {"input_tokens": 10, "output_tokens": 5}},
        }})
''')


def _write_mock_server(tmp_path: Path) -> Path:
    script = tmp_path / "mock_app_server.py"
    script.write_text(_MOCK_APP_SERVER, encoding="utf-8")
    return script


class TestCodexAppServerProtocol:
    @pytest.mark.asyncio
    async def test_normal_execution_and_session_id(self, tmp_path):
        script = _write_mock_server(tmp_path)
        ex = CodexAppServerExecutor(server_command=[sys.executable, str(script), "normal"])
        try:
            ctx = ExecutionContext(1, 1, 1, str(tmp_path), "say hi", "dev_agent")
            res = await ex.execute(ctx)
            assert res.status == ExecutionStatus.COMPLETED
            assert res.output == "Hello from app-server"
            assert res.files_changed == ["src/demo.py"]
            assert res.input_tokens == 120
            assert res.output_tokens == 45
            assert res.raw_events[0]["type"] == "thread.started"
            assert res.raw_events[0]["thread_id"] == "thr_mock_001"
        finally:
            await ex.shutdown()

    @pytest.mark.asyncio
    async def test_bidirectional_approval_accept_and_decline(self, client, tmp_path):
        script = _write_mock_server(tmp_path)
        ex = CodexAppServerExecutor(server_command=[sys.executable, str(script), "approval"])
        try:
            for decision in ("accept", "decline"):
                ctx = ExecutionContext(2, 10, 20, str(tmp_path), "run push", "dev_agent")
                task = asyncio.create_task(ex.execute(ctx))

                # 等待服务端发出 requestApproval 并注册到 broker
                pending = []
                for _ in range(40):
                    pending = approval_broker.list_pending(project_id=10)
                    if pending:
                        break
                    await asyncio.sleep(0.05)
                assert len(pending) == 1
                aid = pending[0]["approval_id"]

                # 调用 API 列表 + 人工决议
                listed = client.get("/api/v1/approvals?project_id=10").json()
                assert listed[0]["approval_id"] == aid
                # 不落库测试项目时直接 resolve（用 broker 或临时创建项目避免 FK 错误）
                resolved = approval_broker.resolve(aid, decision)
                assert resolved["decision"] == decision

                res = await task
                assert res.status == ExecutionStatus.COMPLETED
                assert f"decision={decision}" in res.output
        finally:
            await ex.shutdown()

    @pytest.mark.asyncio
    async def test_quota_hit_detection(self, tmp_path):
        script = _write_mock_server(tmp_path)
        ex = CodexAppServerExecutor(server_command=[sys.executable, str(script), "quota"])
        try:
            res = await ex.execute(ExecutionContext(3, 1, 1, str(tmp_path), "hi", "dev_agent"))
            assert res.status == ExecutionStatus.QUOTA_HIT
        finally:
            await ex.shutdown()

    @pytest.mark.asyncio
    async def test_cancel_sends_turn_interrupt(self, tmp_path):
        script = _write_mock_server(tmp_path)
        ex = CodexAppServerExecutor(server_command=[sys.executable, str(script), "interrupt"])
        try:
            task = asyncio.create_task(
                ex.execute(ExecutionContext(4, 1, 1, str(tmp_path), "wait", "dev_agent"))
            )
            await asyncio.sleep(0.2)
            assert await ex.cancel(4) is True
            res = await task
            assert res.status == ExecutionStatus.FAILED
            assert "取消" in res.error_message
        finally:
            await ex.shutdown()

    @pytest.mark.asyncio
    async def test_quota_dashboard_aggregates_live_and_db(self, client, engine, tmp_path):
        script = _write_mock_server(tmp_path)
        ex = CodexAppServerExecutor(server_command=[sys.executable, str(script), "normal"])
        try:
            proj = client.post("/api/v1/projects", json={"name": "额度看板项目"}).json()
            pid = proj["id"]
            with sessionmaker(bind=engine)() as db:
                t = Task(project_id=pid, name="T1", task_type="development", status="completed")
                db.add(t)
                db.flush()
                db.add(AgentRun(
                    task_id=t.id, project_id=pid, agent_type="dev_agent",
                    run_type="initial", status="completed", input_tokens=200, output_tokens=50,
                ))
                db.add(Event(project_id=pid, task_id=t.id, event_type="quota.hit", severity="warning", message="限流"))
                db.commit()

                data = await CodexSettingsService().get_quota_dashboard(db, executor=ex)
                assert data["live_rate_limits"]["available"] is True
                assert data["live_rate_limits"]["data"]["rateLimits"]["primary"]["usedPercent"] == 23
                assert data["today"]["total_tokens"] >= 250
                assert data["quota_hit_count"] >= 1
                assert any(x["project_id"] == pid for x in data["by_project"])
        finally:
            await ex.shutdown()

    @pytest.mark.asyncio
    async def test_scheduler_persists_codex_session_id(self, client, engine, tmp_path):
        script = _write_mock_server(tmp_path)
        ex = CodexAppServerExecutor(server_command=[sys.executable, str(script), "normal"])
        try:
            proj = client.post("/api/v1/projects", json={"name": "会话持久化"}).json()
            t = client.post("/api/v1/tasks", json={"project_id": proj["id"], "name": "T", "task_type": "development"}).json()
            with sessionmaker(bind=engine)() as db:
                await Scheduler(db, ex).tick(proj["id"])
                run = db.query(AgentRun).filter(AgentRun.task_id == t["id"]).first()
                assert run is not None
                assert run.codex_session_id == "thr_mock_001"
                assert run.input_tokens == 120
                assert run.output_tokens == 45
        finally:
            await ex.shutdown()
