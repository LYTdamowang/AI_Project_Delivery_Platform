"""
V0.3 执行环境检测测试（FR-06）
"""

import subprocess

from services.environment import LocalEnvironmentVerifier


def fake_which(name):
    return f"/usr/bin/{name}" if name in {"python", "git"} else None


def fake_runner(args, cwd=None):
    return subprocess.CompletedProcess(args=args, returncode=0, stdout="Python 3.12.10\n", stderr="")


class TestLocalEnvironmentVerifier:
    def test_check_available_and_missing(self):
        v = LocalEnvironmentVerifier(which=fake_which, runner=fake_runner, system_name="Linux")
        results = v.check(["python", "go", "xcodebuild"])

        assert results[0].available is True
        assert "3.12" in results[0].version
        assert results[0].path == "/usr/bin/python"

        assert results[1].available is False
        assert "Go" in results[1].note

        assert results[2].available is False
        assert "macOS" in results[2].note, "非 macOS 上应提示需要 macOS + Xcode"

    def test_xcodebuild_available_on_macos(self):
        v = LocalEnvironmentVerifier(
            which=lambda n: "/usr/bin/xcodebuild" if n == "xcodebuild" else None,
            runner=fake_runner,
            system_name="Darwin",
        )
        r = v.check(["xcodebuild"])[0]
        assert r.available is True

    def test_check_all_returns_known_tools(self):
        v = LocalEnvironmentVerifier(which=fake_which, runner=fake_runner, system_name="Linux")
        all_tools = v.check_all()
        assert set(all_tools) >= {"python", "node", "go", "java", "xcodebuild", "adb"}
        assert all_tools["python"].available is True
        assert all_tools["go"].available is False

    def test_check_all_as_dicts(self):
        v = LocalEnvironmentVerifier(which=fake_which, runner=fake_runner, system_name="Linux")
        data = v.check_all_as_dicts()
        assert isinstance(data["python"], dict)
        assert data["python"]["available"] is True


class TestEnvironmentApi:
    def test_environment_check_endpoint(self, client):
        r = client.get("/api/v1/environment/check")
        assert r.status_code == 200
        body = r.json()
        assert "system" in body
        assert "tools" in body
        assert "python" in body["tools"]
