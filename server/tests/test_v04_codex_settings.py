"""
V0.4 Codex 设置 API 测试（FR-03 / ADR-003）

- GET /settings/codex 返回配置 + CLI 登录状态（不含 api_key 原文）
- PATCH /settings/codex 更新认证方式 / CLI 路径 / 并发上限 / API Key
"""

import json
import subprocess

import pytest

from core.config import settings
from services import codex_settings
from services.codex_settings import CodexSettingsService


@pytest.fixture()
def codex_store(tmp_path, monkeypatch):
    """把覆盖文件指向临时路径，并隔离/还原被修改的 settings 字段（不受本机 runtime_settings.json 影响）"""
    path = tmp_path / "runtime_settings.json"
    monkeypatch.setattr(codex_settings, "DEFAULT_STORE_PATH", path)
    defaults = {
        "codex_auth_mode": "chatgpt",
        "codex_cli_path": "codex",
        "codex_max_concurrency": 1,
        "codex_api_key": None,
    }
    for attr, val in defaults.items():
        monkeypatch.setattr(settings, attr, val)
    yield path


class TestCodexSettingsApi:
    def test_get_defaults(self, codex_store, client):
        r = client.get("/api/v1/settings/codex")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["auth_mode"] == "chatgpt"
        assert body["cli_path"] == "codex"
        assert body["max_concurrency"] == 1
        assert body["api_key_configured"] is False
        assert "status" in body
        assert set(body["status"]) >= {"installed", "authenticated", "message"}
        assert "api_key" not in body, "不应返回 api_key 原文"

    def test_update_auth_mode_and_api_key(self, client, codex_store):
        r = client.patch("/api/v1/settings/codex", json={
            "auth_mode": "api_key",
            "api_key": "sk-test-1234567890",
        })
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["auth_mode"] == "api_key"
        assert body["api_key_configured"] is True
        assert "sk-test" not in r.text, "响应中不应出现 api_key 原文"

        # 持久化到本地覆盖文件
        assert codex_store.exists()
        saved = json.loads(codex_store.read_text(encoding="utf-8"))
        assert saved["auth_mode"] == "api_key"
        assert saved["api_key"] == "sk-test-1234567890"

    def test_clear_api_key(self, client, codex_store):
        client.patch("/api/v1/settings/codex", json={"api_key": "sk-test-abc"})
        r = client.patch("/api/v1/settings/codex", json={"api_key": ""})
        assert r.status_code == 200
        assert r.json()["api_key_configured"] is False

    def test_update_cli_path_and_concurrency(self, client, codex_store):
        r = client.patch("/api/v1/settings/codex", json={
            "cli_path": "/usr/local/bin/codex",
            "max_concurrency": 3,
        })
        assert r.status_code == 200
        body = r.json()
        assert body["cli_path"] == "/usr/local/bin/codex"
        assert body["max_concurrency"] == 3

    def test_invalid_auth_mode(self, client, codex_store):
        r = client.patch("/api/v1/settings/codex", json={"auth_mode": "oauth"})
        assert r.status_code == 422

    def test_invalid_concurrency(self, client, codex_store):
        assert client.patch("/api/v1/settings/codex", json={"max_concurrency": 0}).status_code == 422
        assert client.patch("/api/v1/settings/codex", json={"max_concurrency": 99}).status_code == 422


class TestCliStatusCheck:
    def test_cli_not_installed(self, monkeypatch):
        monkeypatch.setattr(codex_settings.shutil, "which", lambda name: None)
        status = CodexSettingsService().check_cli_status()
        assert status["installed"] is False
        assert status["authenticated"] is False
        assert "codex login" in status["message"]

    def test_cli_installed_and_authenticated(self, monkeypatch):
        monkeypatch.setattr(codex_settings.shutil, "which", lambda name: "/usr/bin/codex")
        monkeypatch.setattr(
            codex_settings.subprocess, "run",
            lambda *a, **kw: subprocess.CompletedProcess(args=a[0], returncode=0, stdout="logged in", stderr=""),
        )
        status = CodexSettingsService().check_cli_status()
        assert status["installed"] is True
        assert status["authenticated"] is True

    def test_cli_installed_not_authenticated(self, monkeypatch):
        monkeypatch.setattr(codex_settings.shutil, "which", lambda name: "/usr/bin/codex")
        monkeypatch.setattr(
            codex_settings.subprocess, "run",
            lambda *a, **kw: subprocess.CompletedProcess(args=a[0], returncode=1, stdout="", stderr="not logged in"),
        )
        status = CodexSettingsService().check_cli_status()
        assert status["installed"] is True
        assert status["authenticated"] is False
        assert "codex login" in status["message"]
