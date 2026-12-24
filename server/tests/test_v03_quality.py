"""
V0.3 自动化质量检查执行器测试（FR-07）
"""

import subprocess
import sys
from pathlib import Path

import pytest

from services.quality import SubprocessQualityRunner


def py_cmd(code: str) -> str:
    """构造用当前测试解释器执行的命令"""
    return f'"{sys.executable}" -c "{code}"'


class TestSubprocessQualityRunner:
    def test_success_and_pytest_count_parse(self, tmp_path):
        runner = SubprocessQualityRunner()
        result = runner.run(
            str(tmp_path),
            {"runner": "test", "command": py_cmd("print('3 passed')")},
        )
        assert result.passed is True
        assert result.runner == "test"
        assert result.total == 3
        assert result.failed == 0
        assert "3 passed" in result.summary

    def test_failure(self, tmp_path):
        runner = SubprocessQualityRunner()
        result = runner.run(
            str(tmp_path),
            {"runner": "build", "command": py_cmd("import sys; sys.exit(2)")},
        )
        assert result.passed is False
        assert result.runner == "build"

    def test_report_written(self, tmp_path):
        runner = SubprocessQualityRunner()
        report_dir = tmp_path / "reports"
        result = runner.run(
            str(tmp_path),
            {
                "runner": "build",
                "command": py_cmd("print(1)"),
                "report_dir": str(report_dir),
            },
        )
        assert result.report_path
        assert Path(result.report_path).exists()
        assert (report_dir / "build.txt").exists()

    def test_timeout(self, tmp_path):
        runner = SubprocessQualityRunner()
        result = runner.run(
            str(tmp_path),
            {"runner": "test", "command": py_cmd("import time; time.sleep(5)"), "timeout": 1},
        )
        assert result.passed is False
        assert "超时" in result.summary

    def test_empty_command_raises(self, tmp_path):
        runner = SubprocessQualityRunner()
        with pytest.raises(ValueError):
            runner.run(str(tmp_path), {"runner": "build", "command": ""})

    def test_failed_and_passed_counts(self, tmp_path):
        """1 failed, 2 passed 输出解析"""
        def fake_runner(command, cwd, timeout):
            return subprocess.CompletedProcess(
                args=command, returncode=1,
                stdout="2 passed, 1 failed in 0.10s\n", stderr="",
            )

        runner = SubprocessQualityRunner(runner=fake_runner)
        result = runner.run(str(tmp_path), {"runner": "test", "command": "pytest"})
        assert result.passed is False
        assert result.total == 3
        assert result.failed == 1
