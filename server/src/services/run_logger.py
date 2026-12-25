"""
Agent 原始运行日志服务（双层日志通道，FR-09 / GAP-05）

- 结构化里程碑事件写入 SQLite `events` 表；
- Agent 原始输出与详细事件以 JSONL 格式落盘到 `<workspace_path>/runs/<run_id>.jsonl`，
  落盘前统一经过 utils.redact 脱敏，避免密钥/客户敏感信息写入磁盘。
"""

from __future__ import annotations

import json
from datetime import datetime, UTC
from pathlib import Path
from typing import Any

from utils.redact import redact_data, redact_text


def log_file_path(workspace_path: str | Path, run_id: int) -> Path:
    """返回指定 AgentRun 对应的 JSONL 日志文件路径。"""
    return Path(workspace_path) / "runs" / f"{run_id}.jsonl"


def append_run_log(
    workspace_path: str | Path | None,
    run_id: int,
    level: str,
    kind: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> Path | None:
    """追加一条脱敏后的 JSONL 日志；工作区为空或目录不存在时静默返回 None。"""
    if not workspace_path:
        return None
    root = Path(workspace_path)
    if not root.is_dir():
        return None

    path = log_file_path(root, run_id)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "ts": datetime.now(UTC).isoformat(),
            "level": level,
            "kind": kind,
            "message": redact_text(message or ""),
            "details": redact_data(details or {}),
        }
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return path
    except OSError:
        return None


def read_run_logs(
    workspace_path: str | Path | None,
    run_id: int,
    offset: int = 0,
    limit: int = 200,
) -> tuple[int, list[dict[str, Any]]]:
    """分页读取指定 AgentRun 的 JSONL 日志，返回 (总行数, 当前页条目列表)。"""
    if not workspace_path:
        return 0, []
    path = log_file_path(workspace_path, run_id)
    if not path.is_file():
        return 0, []

    try:
        raw_lines = [
            line.strip()
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines()
            if line.strip()
        ]
    except OSError:
        return 0, []

    total = len(raw_lines)
    safe_offset = max(0, offset)
    safe_limit = max(1, min(limit, 1000))
    entries: list[dict[str, Any]] = []
    for line in raw_lines[safe_offset : safe_offset + safe_limit]:
        try:
            parsed = json.loads(line)
            if isinstance(parsed, dict):
                entries.append(parsed)
            else:
                entries.append({"message": str(parsed)})
        except ValueError:
            entries.append({"level": "info", "kind": "raw", "message": line, "details": {}})
    return total, entries
