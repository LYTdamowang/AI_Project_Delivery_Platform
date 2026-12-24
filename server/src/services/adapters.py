"""
AdapterManager — AI 技术栈适配中心（V0.3，FR-05）

- detect_stack(): 根据工作区文件启发式识别技术栈（AI 适配 Agent 的确定性占位实现）
- generate_adapter_spec(): 根据识别结果生成声明式 Adapter 规格（非插件代码）
- AdapterManager.create_adapter(): 保存规格，初始 is_verified=False
- AdapterManager.verify_adapter(): 环境检测 + 实际执行 build/test 命令，
  全部通过才置 is_verified=True 并记录验证时间（AC-05-1）
- AdapterManager.list_adapters(verified_only=True): 只返回已验证的 Adapter（AC-05-1）

TODO(TBD-04)：Codex CLI 接入后，识别与规格生成可改为由 AI 适配 Agent 产出，
本模块的检测/生成函数作为 Mock/兜底实现保留。
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, UTC
from pathlib import Path

from sqlalchemy.orm import Session

from core.interfaces import EnvironmentVerifier, QualityRunner
from models.database import TechnologyAdapter
from services.environment import LocalEnvironmentVerifier
from services.quality import SubprocessQualityRunner


@dataclass
class DetectedStack:
    """技术栈识别结果"""

    technology_type: str  # web / backend / mobile / ai / unknown
    language: str
    framework: str = ""
    evidence: list[str] = field(default_factory=list)


@dataclass
class AdapterSpec:
    """声明式 Adapter 规格（存于 TechnologyAdapter.config）"""

    name: str
    technology_type: str
    version: str = "1.0"
    description: str = ""
    languages: list[str] = field(default_factory=list)
    frameworks: list[str] = field(default_factory=list)
    detection_files: list[str] = field(default_factory=list)
    environment_tools: list[str] = field(default_factory=list)
    build_command: str = ""
    test_command: str = ""
    lint_command: str = ""

    def to_config(self) -> dict:
        return {
            "technology_type": self.technology_type,
            "description": self.description,
            "detection_files": self.detection_files,
            "environment_tools": self.environment_tools,
            "build_command": self.build_command,
            "test_command": self.test_command,
            "lint_command": self.lint_command,
        }


def detect_stack(workspace_path: str | Path) -> DetectedStack:
    """启发式识别工作区技术栈（读取关键文件内容判断框架）。"""
    root = Path(workspace_path)
    evidence: list[str] = []

    def has(name: str) -> bool:
        return (root / name).exists()

    def read(name: str) -> str:
        try:
            return (root / name).read_text(encoding="utf-8", errors="ignore").lower()
        except OSError:
            return ""

    # Python
    if has("pyproject.toml") or has("requirements.txt") or has("setup.py"):
        content = read("pyproject.toml") + read("requirements.txt")
        evidence.append("pyproject.toml/requirements.txt")
        if "fastapi" in content:
            return DetectedStack("backend", "python", "fastapi", evidence + ["fastapi"])
        if "django" in content:
            return DetectedStack("backend", "python", "django", evidence + ["django"])
        if "flask" in content:
            return DetectedStack("backend", "python", "flask", evidence + ["flask"])
        return DetectedStack("backend", "python", "", evidence)

    # Node / Web
    if has("package.json"):
        content = read("package.json")
        evidence.append("package.json")
        lang = "typescript" if has("tsconfig.json") else "javascript"
        if "react" in content:
            return DetectedStack("web", lang, "react", evidence + ["react"])
        if "vue" in content:
            return DetectedStack("web", lang, "vue", evidence + ["vue"])
        return DetectedStack("backend", lang, "node", evidence)

    # Go
    if has("go.mod"):
        return DetectedStack("backend", "go", "", ["go.mod"])

    # Android（gradle + AndroidManifest）
    if has("AndroidManifest.xml") or (has("build.gradle") and "android" in read("build.gradle")):
        return DetectedStack("mobile", "kotlin", "android", ["AndroidManifest.xml/build.gradle"])

    # Java
    if has("pom.xml"):
        return DetectedStack("backend", "java", "maven", ["pom.xml"])
    if has("build.gradle") or has("build.gradle.kts"):
        return DetectedStack("backend", "java", "gradle", ["build.gradle"])

    # iOS
    if has("Package.swift") or any(root.glob("*.xcodeproj")):
        return DetectedStack("mobile", "swift", "ios", ["Package.swift/xcodeproj"])

    # Rust（未接入技术栈示例：验证 AI 适配流程，AC-05-2）
    if has("Cargo.toml"):
        return DetectedStack("backend", "rust", "cargo", ["Cargo.toml"])

    return DetectedStack("unknown", "unknown", "", evidence)


def generate_adapter_spec(detected: DetectedStack) -> AdapterSpec:
    """根据识别结果生成声明式 Adapter 规格（确定性占位实现，TBD-04 后可由 AI 生成）。"""
    lang = detected.language
    fw = detected.framework

    if lang == "python":
        py = "python"
        build = "python -m compileall -q src"
        test = "pytest -q" if fw else "python -m pytest -q"
        lint = "ruff check src"
        return AdapterSpec(
            name=f"python-{fw}" if fw else "python",
            technology_type=detected.technology_type,
            description=f"Python{f' + {fw}' if fw else ''} 适配器",
            languages=["python"],
            frameworks=[fw] if fw else [],
            detection_files=["pyproject.toml", "requirements.txt"],
            environment_tools=[py],
            build_command=build,
            test_command=test,
            lint_command=lint,
        )

    if lang in ("javascript", "typescript"):
        return AdapterSpec(
            name=f"node-{fw}" if fw else "node",
            technology_type=detected.technology_type,
            description=f"Node{f' + {fw}' if fw else ''} 适配器",
            languages=[lang],
            frameworks=[fw] if fw else [],
            detection_files=["package.json"],
            environment_tools=["node", "npm"],
            build_command="npm run build --if-present",
            test_command="npm test --if-present",
            lint_command="npm run lint --if-present",
        )

    if lang == "go":
        return AdapterSpec(
            name="go",
            technology_type=detected.technology_type,
            description="Go 适配器",
            languages=["go"],
            detection_files=["go.mod"],
            environment_tools=["go"],
            build_command="go build ./...",
            test_command="go test ./...",
            lint_command="go vet ./...",
        )

    if lang == "java":
        tool = "mvn" if fw == "maven" else "gradle"
        build = "mvn -q -DskipTests package" if fw == "maven" else "gradle build -x test"
        test = "mvn -q test" if fw == "maven" else "gradle test"
        return AdapterSpec(
            name=f"java-{fw}" if fw else "java",
            technology_type=detected.technology_type,
            description="Java 适配器",
            languages=["java"],
            frameworks=[fw] if fw else [],
            detection_files=["pom.xml", "build.gradle"],
            environment_tools=["java", tool],
            build_command=build,
            test_command=test,
        )

    if lang == "kotlin" and fw == "android":
        return AdapterSpec(
            name="android",
            technology_type="mobile",
            description="Android 适配器",
            languages=["kotlin"],
            frameworks=["android"],
            detection_files=["AndroidManifest.xml", "build.gradle"],
            environment_tools=["java", "gradle", "adb"],
            build_command="./gradlew assembleDebug",
            test_command="./gradlew testDebugUnitTest",
        )

    if lang == "swift" and fw == "ios":
        return AdapterSpec(
            name="ios",
            technology_type="mobile",
            description="iOS 适配器（需要 macOS + Xcode）",
            languages=["swift"],
            frameworks=["ios"],
            detection_files=["Package.swift", "*.xcodeproj"],
            environment_tools=["xcodebuild"],
            build_command="xcodebuild -scheme App -destination 'generic/platform=iOS Simulator' build",
            test_command="xcodebuild test -scheme App -destination 'platform=iOS Simulator,name=iPhone 15'",
        )

    if lang == "rust":
        return AdapterSpec(
            name="rust-cargo",
            technology_type=detected.technology_type,
            description="Rust 适配器（未预先接入的技术栈示例）",
            languages=["rust"],
            frameworks=["cargo"],
            detection_files=["Cargo.toml"],
            environment_tools=["cargo"],
            build_command="cargo build",
            test_command="cargo test",
        )

    # 未知技术栈：给出最小规格，验证时由环境检测明确报告缺失
    return AdapterSpec(
        name=f"generic-{lang}",
        technology_type=detected.technology_type,
        description="未知技术栈的通用占位规格",
        languages=[lang] if lang != "unknown" else [],
        detection_files=[],
        environment_tools=[],
        build_command="",
        test_command="",
    )


class AdapterManager:
    """Adapter 管理器：创建 / 验证 / 查询（V0.3，FR-05）。"""

    def __init__(
        self,
        db: Session,
        env_verifier: EnvironmentVerifier | None = None,
        quality_runner: QualityRunner | None = None,
    ) -> None:
        self.db = db
        self.env = env_verifier or LocalEnvironmentVerifier()
        self.quality = quality_runner or SubprocessQualityRunner()

    def create_adapter(self, spec: AdapterSpec) -> TechnologyAdapter:
        """保存 Adapter 规格，初始 is_verified=False（未验证不可复用，AC-05-1）"""
        row = TechnologyAdapter(
            name=spec.name,
            version=spec.version,
            languages=spec.languages,
            frameworks=spec.frameworks,
            build_tools=[spec.build_command] if spec.build_command else [],
            test_tools=[spec.test_command] if spec.test_command else [],
            config=spec.to_config(),
            is_verified=False,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def verify_adapter(self, adapter_id: int, workspace_path: str) -> dict:
        """实际验证：环境检测 + 执行 build/test 命令；全部通过才 is_verified=True。

        返回 {"verified": bool, "reason": str, ...}
        """
        row = self.db.get(TechnologyAdapter, adapter_id)
        if row is None:
            raise LookupError(f"Adapter 不存在: {adapter_id}")
        cfg = row.config or {}
        tools = cfg.get("environment_tools") or []

        env_results = self.env.check(tools)
        missing = [r for r in env_results if not r.available]
        if missing:
            row.is_verified = False
            self.db.commit()
            return {
                "verified": False,
                "reason": "环境缺失",
                "missing_tools": [r.tool for r in missing],
                "notes": {r.tool: r.note for r in missing},
                "env": [asdict(r) for r in env_results],
            }

        results = []
        for name, command in (
            ("build", cfg.get("build_command")),
            ("test", cfg.get("test_command")),
        ):
            if not command:
                continue
            result = self.quality.run(workspace_path, {"runner": name, "command": command})
            results.append(asdict(result))
            if not result.passed:
                row.is_verified = False
                self.db.commit()
                return {
                    "verified": False,
                    "reason": f"{name} 失败",
                    "summary": result.summary,
                    "results": results,
                }

        row.is_verified = True
        row.last_verified_at = datetime.now(UTC)
        self.db.commit()
        self.db.refresh(row)
        return {"verified": True, "reason": "", "results": results}

    def list_adapters(self, verified_only: bool = False) -> list[TechnologyAdapter]:
        query = self.db.query(TechnologyAdapter)
        if verified_only:
            query = query.filter(TechnologyAdapter.is_verified.is_(True))
        return query.order_by(TechnologyAdapter.id).all()

    @staticmethod
    def adapter_to_dict(row: TechnologyAdapter) -> dict:
        return {
            "id": row.id,
            "name": row.name,
            "version": row.version,
            "languages": row.languages or [],
            "frameworks": row.frameworks or [],
            "config": row.config or {},
            "is_verified": row.is_verified,
            "last_verified_at": row.last_verified_at.isoformat() if row.last_verified_at else None,
        }


def spec_from_dict(data: dict) -> AdapterSpec:
    """从 API 请求体构造 AdapterSpec（宽松字段映射）"""
    return AdapterSpec(
        name=data.get("name", "unnamed"),
        technology_type=data.get("technology_type", ""),
        version=data.get("version", "1.0"),
        description=data.get("description", ""),
        languages=list(data.get("languages") or []),
        frameworks=list(data.get("frameworks") or []),
        detection_files=list(data.get("detection_files") or []),
        environment_tools=list(data.get("environment_tools") or []),
        build_command=data.get("build_command", ""),
        test_command=data.get("test_command", ""),
        lint_command=data.get("lint_command", ""),
    )
