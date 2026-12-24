"""
LocalEnvironmentVerifier — 本机执行环境检测（V0.3，FR-06）

检测操作系统与所需工具链（JDK、Go、Node.js、Python、Android SDK、Xcode 等）。
缺失时给出明确安装提示；iOS 原生构建（xcodebuild）需要 macOS，非 macOS 明确提示。
"""

from __future__ import annotations

import platform
import shutil
import subprocess
from dataclasses import asdict

from core.interfaces import EnvCheckResult

# 工具 → (候选可执行文件名, 版本参数, 安装提示)
_KNOWN_TOOLS: dict[str, tuple[list[str], list[str], str]] = {
    "python": (["python", "python3"], ["--version"], "安装 Python 3.11+"),
    "node": (["node"], ["--version"], "安装 Node.js"),
    "npm": (["npm"], ["--version"], "随 Node.js 安装"),
    "java": (["java"], ["-version"], "安装 JDK 17+"),
    "mvn": (["mvn"], ["-v"], "安装 Maven"),
    "gradle": (["gradle"], ["--version"], "安装 Gradle"),
    "go": (["go"], ["version"], "安装 Go 工具链"),
    "git": (["git"], ["--version"], "安装 Git"),
    "gh": (["gh"], ["--version"], "安装 GitHub CLI（gh）"),
    "xcodebuild": (["xcodebuild"], ["-version"], "需要 macOS + Xcode"),
    "adb": (["adb"], ["version"], "安装 Android SDK platform-tools"),
}

# 需要 macOS 的工具
_MACOS_ONLY = {"xcodebuild"}


def _default_runner(args: list[str], cwd=None) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )


class LocalEnvironmentVerifier:
    """本机执行环境检测器（FR-06）。"""

    def __init__(self, which=None, runner=None, system_name: str | None = None) -> None:
        self._which = which or shutil.which
        self._runner = runner or _default_runner
        self.system_name = system_name or platform.system()

    def _check_one(self, tool: str) -> EnvCheckResult:
        candidates, version_args, hint = _KNOWN_TOOLS.get(
            tool, ([tool], ["--version"], f"安装 {tool}")
        )
        path = ""
        for exe in candidates:
            found = self._which(exe)
            if found:
                path = found
                break

        if not path:
            note = hint
            if tool in _MACOS_ONLY and self.system_name != "Darwin":
                note = f"需要 macOS + Xcode（当前系统: {self.system_name}）"
            return EnvCheckResult(tool=tool, available=False, note=note)

        version = ""
        try:
            cp = self._runner([path, *version_args], None)
            text = (cp.stdout or "") + (cp.stderr or "")
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            version = lines[0] if lines else ""
        except Exception:  # noqa: BLE001 — 版本读取失败不影响可用性判断
            version = ""

        return EnvCheckResult(tool=tool, available=True, version=version, path=path)

    def check(self, requirements: list[str]) -> list[EnvCheckResult]:
        """检测所需工具是否可用"""
        return [self._check_one(tool) for tool in requirements]

    def check_all(self) -> dict[str, EnvCheckResult]:
        """检测所有已知工具"""
        return {tool: self._check_one(tool) for tool in _KNOWN_TOOLS}

    def check_all_as_dicts(self) -> dict:
        """check_all 的 JSON 友好形式（供 API 返回）"""
        return {k: asdict(v) for k, v in self.check_all().items()}
