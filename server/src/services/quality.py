"""
SubprocessQualityRunner — 自动化质量检查执行器（V0.3，FR-07）

在指定工作区内执行 build / test / lint 命令，返回结构化结果。
支持可选的报告落盘（report_dir）与常见测试输出计数解析（pytest 风格）。
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from core.interfaces import QualityResult

_PASSED_RE = re.compile(r"(\d+)\s+passed")
_FAILED_RE = re.compile(r"(\d+)\s+failed")


class SubprocessQualityRunner:
    """在指定工作区执行命令并返回 QualityResult（FR-07）。"""

    def __init__(self, runner=None) -> None:
        self._runner = runner or self._default_runner

    @staticmethod
    def _default_runner(command: str, cwd: str, timeout: int) -> subprocess.CompletedProcess:
        return subprocess.run(
            command,
            shell=True,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )

    def run(self, workspace_path: str, config: dict) -> QualityResult:
        """执行一次质量检查。

        config:
            runner:  build / test / lint
            command: 要执行的命令（空则抛 ValueError）
            timeout: 超时秒数（默认 300）
            report_dir: 可选，输出报告落盘目录
        """
        name = config.get("runner", "check")
        command = (config.get("command") or "").strip()
        if not command:
            raise ValueError(f"{name} 未配置命令")
        timeout = int(config.get("timeout", 300))

        try:
            cp = self._runner(command, workspace_path, timeout)
            output = ((cp.stdout or "") + (cp.stderr or "")).strip()
            passed = cp.returncode == 0
            summary = self._summary(output, passed)
        except subprocess.TimeoutExpired:
            passed = False
            output = ""
            summary = f"超时（>{timeout}s）"

        total, failed = self._parse_counts(output)

        report_path = ""
        report_dir = config.get("report_dir")
        if report_dir:
            try:
                out_dir = Path(report_dir)
                out_dir.mkdir(parents=True, exist_ok=True)
                report_file = out_dir / f"{name}.txt"
                report_file.write_text(output, encoding="utf-8")
                report_path = str(report_file)
            except OSError:
                report_path = ""

        return QualityResult(
            runner=name,
            passed=passed,
            total=total,
            failed=failed,
            report_path=report_path,
            summary=summary,
        )

    @staticmethod
    def _summary(output: str, passed: bool) -> str:
        lines = [ln.strip() for ln in output.splitlines() if ln.strip()]
        if lines:
            return lines[-1][:200]
        return "通过" if passed else "失败（无输出）"

    @staticmethod
    def _parse_counts(output: str) -> tuple[int, int]:
        passed_m = _PASSED_RE.search(output)
        failed_m = _FAILED_RE.search(output)
        passed_n = int(passed_m.group(1)) if passed_m else 0
        failed_n = int(failed_m.group(1)) if failed_m else 0
        total = passed_n + failed_n
        return total, failed_n
