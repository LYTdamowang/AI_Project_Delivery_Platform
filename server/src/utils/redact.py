"""
日志与事件统一脱敏工具（FR-09 / docs/02-architecture/event-model.md 第 3 节）

脱敏规则：
- OpenAI / Codex API Key：sk-[A-Za-z0-9_-]{20,} → [REDACTED_API_KEY]
- GitHub Token：gh[pousr]_[A-Za-z0-9]{30,} → [REDACTED_GH_TOKEN]
- AWS Access Key：AKIA[0-9A-Z]{16} → [REDACTED_AWS_KEY]
- 邮箱地址：[\\w.+-]+@[\\w-]+\\.[a-zA-Z]{2,} → [REDACTED_EMAIL]
- 字典字段名（不区分大小写）包含 password / passwd / secret / api_key / token 时，
  其值整体替换为 [REDACTED]
"""

from __future__ import annotations

import re
from typing import Any

_TEXT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"sk-[A-Za-z0-9_-]{20,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"AKIA[0-9A-Z]{16}"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}"), "[REDACTED_EMAIL]"),
]

_SENSITIVE_KEY_PARTS: tuple[str, ...] = (
    "password",
    "passwd",
    "secret",
    "api_key",
    "token",
)


def _is_sensitive_key(key: str) -> bool:
    """判断字典键名是否属于敏感字段。"""
    lower = key.lower()
    return any(part in lower for part in _SENSITIVE_KEY_PARTS)


def redact_text(text: str) -> str:
    """对文本内容执行敏感信息脱敏。"""
    if not text:
        return text
    result = text
    for pattern, replacement in _TEXT_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


def redact_data(obj: Any) -> Any:
    """递归对 dict / list / str 数据结构执行脱敏。"""
    if isinstance(obj, str):
        return redact_text(obj)
    if isinstance(obj, dict):
        sanitized: dict[Any, Any] = {}
        for k, v in obj.items():
            if isinstance(k, str) and _is_sensitive_key(k):
                sanitized[k] = "[REDACTED]"
            else:
                sanitized[k] = redact_data(v)
        return sanitized
    if isinstance(obj, list):
        return [redact_data(item) for item in obj]
    if isinstance(obj, tuple):
        return [redact_data(item) for item in obj]
    return obj
