"""
V0.3 技术栈适配中心测试（FR-05：识别、声明式规格、验证入库、未验证不可复用 AC-05-1）
"""

import sys
from types import SimpleNamespace

from core.database import get_db
from core.interfaces import EnvCheckResult
from main import app
from models.database import TechnologyAdapter
from services.adapters import (
    AdapterManager,
    AdapterSpec,
    detect_stack,
    generate_adapter_spec,
)


def py_cmd(code: str) -> str:
    return f'"{sys.executable}" -c "{code}"'


class FakeEnv:
    """环境检测替身：指定工具视为缺失"""

    def __init__(self, missing: set[str]) -> None:
        self.missing = missing

    def check(self, tools: list[str]) -> list[EnvCheckResult]:
        return [
            EnvCheckResult(
                tool=t,
                available=t not in self.missing,
                note="未安装" if t in self.missing else "",
            )
            for t in tools
        ]

    def check_all(self) -> dict:
        return {}


# ─── 技术栈识别 ──────────────────────────────────────────────────────────────

class TestDetectStack:
    def test_python_fastapi(self, tmp_path):
        (tmp_path / "pyproject.toml").write_text('[project]\ndependencies = ["fastapi"]\n', encoding="utf-8")
        stack = detect_stack(tmp_path)
        assert stack.technology_type == "backend"
        assert stack.language == "python"
        assert stack.framework == "fastapi"

    def test_web_react_typescript(self, tmp_path):
        (tmp_path / "package.json").write_text('{"dependencies": {"react": "^18"}}', encoding="utf-8")
        (tmp_path / "tsconfig.json").write_text("{}", encoding="utf-8")
        stack = detect_stack(tmp_path)
        assert stack.technology_type == "web"
        assert stack.language == "typescript"
        assert stack.framework == "react"

    def test_go(self, tmp_path):
        (tmp_path / "go.mod").write_text("module example.com/app\n", encoding="utf-8")
        stack = detect_stack(tmp_path)
        assert stack.language == "go"

    def test_java_maven(self, tmp_path):
        (tmp_path / "pom.xml").write_text("<project/>", encoding="utf-8")
        stack = detect_stack(tmp_path)
        assert stack.language == "java"
        assert stack.framework == "maven"

    def test_android(self, tmp_path):
        (tmp_path / "AndroidManifest.xml").write_text("<manifest/>", encoding="utf-8")
        stack = detect_stack(tmp_path)
        assert stack.technology_type == "mobile"
        assert stack.language == "kotlin"
        assert stack.framework == "android"

    def test_rust_unknown_to_platform(self, tmp_path):
        (tmp_path / "Cargo.toml").write_text("[package]\nname = 'x'\n", encoding="utf-8")
        stack = detect_stack(tmp_path)
        assert stack.language == "rust"

    def test_unknown(self, tmp_path):
        stack = detect_stack(tmp_path)
        assert stack.technology_type == "unknown"
        assert stack.language == "unknown"


class TestGenerateAdapterSpec:
    def test_rust_spec(self):
        stack = SimpleNamespace(technology_type="backend", language="rust", framework="cargo", evidence=[])
        spec = generate_adapter_spec(stack)
        assert spec.name == "rust-cargo"
        assert "cargo" in spec.environment_tools
        assert spec.build_command == "cargo build"

    def test_python_fastapi_spec(self):
        stack = SimpleNamespace(technology_type="backend", language="python", framework="fastapi", evidence=[])
        spec = generate_adapter_spec(stack)
        assert spec.name == "python-fastapi"
        assert spec.environment_tools == ["python"]
        assert "pytest" in spec.test_command


# ─── API：创建 / 验证 / 可复用范围 ──────────────────────────────────────────

class TestAdapterApi:
    def _create(self, client, **overrides) -> dict:
        payload = {
            "name": "test-python-adapter",
            "technology_type": "backend",
            "languages": ["python"],
            "environment_tools": [],
            "build_command": py_cmd("print('build ok')"),
            "test_command": py_cmd("print('2 passed')"),
        }
        payload.update(overrides)
        r = client.post("/api/v1/adapters", json=payload)
        assert r.status_code == 201, r.text
        return r.json()

    def test_create_is_unverified_by_default(self, client):
        adapter = self._create(client)
        assert adapter["is_verified"] is False
        assert adapter["last_verified_at"] is None

    def test_ac_05_1_unverified_not_reusable(self, client):
        """AC-05-1：未验证的 Adapter 不出现在 verified_only 列表中"""
        self._create(client)
        assert client.get("/api/v1/adapters?verified_only=true").json() == []
        assert len(client.get("/api/v1/adapters").json()) == 1

    def test_verify_success_then_reusable(self, client, tmp_path):
        ws = tmp_path / "workspaces" / "sample_ok"
        ws.mkdir(parents=True)
        adapter = self._create(client)
        r = client.post(
            f"/api/v1/adapters/{adapter['id']}/verify",
            params={"workspace_path": str(ws)},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["verified"] is True
        assert len(body["results"]) == 2  # build + test

        verified = client.get("/api/v1/adapters?verified_only=true").json()
        assert [a["id"] for a in verified] == [adapter["id"]]
        assert verified[0]["last_verified_at"] is not None

    def test_verify_failure_not_verified(self, client, tmp_path):
        ws = tmp_path / "workspaces" / "sample_fail"
        ws.mkdir(parents=True)
        adapter = self._create(
            client,
            test_command=py_cmd("import sys; sys.exit(1)"),
        )
        r = client.post(
            f"/api/v1/adapters/{adapter['id']}/verify",
            params={"workspace_path": str(ws)},
        )
        body = r.json()
        assert body["verified"] is False
        assert body["reason"] == "test 失败"
        assert client.get("/api/v1/adapters?verified_only=true").json() == []

    def test_detect_endpoint(self, client, tmp_path):
        ws = tmp_path / "workspaces" / "sample_detect"
        ws.mkdir(parents=True)
        (ws / "pyproject.toml").write_text(
            '[project]\ndependencies = ["fastapi"]\n', encoding="utf-8"
        )
        r = client.post("/api/v1/adapters/detect", params={"workspace_path": str(ws)})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["detected"]["framework"] == "fastapi"
        assert body["suggested_adapter"]["name"] == "python-fastapi"


# ─── 服务层：AC-05-2 从未接入的技术栈 ───────────────────────────────────────

class TestAdapterManagerService:
    def _db(self):
        gen = app.dependency_overrides[get_db]()
        return gen, next(gen)

    def test_ac_05_2_new_stack_verified_flow_with_missing_env(self, tmp_path):
        """AC-05-2：从未接入的 rust 项目 → 识别 → 生成规格 → 验证给出明确缺失环境结论"""
        (tmp_path / "Cargo.toml").write_text("[package]\nname='x'\n", encoding="utf-8")
        stack = detect_stack(tmp_path)
        spec = generate_adapter_spec(stack)
        assert spec.name == "rust-cargo"

        gen, db = self._db()
        try:
            manager = AdapterManager(db, env_verifier=FakeEnv({"cargo"}))
            row = manager.create_adapter(spec)
            result = manager.verify_adapter(row.id, str(tmp_path))

            assert result["verified"] is False
            assert result["reason"] == "环境缺失"
            assert result["missing_tools"] == ["cargo"]
            assert db.get(TechnologyAdapter, row.id).is_verified is False
        finally:
            db.close()
            gen.close()

    def test_verify_success_sets_verified(self, tmp_path):
        gen, db = self._db()
        try:
            manager = AdapterManager(db, env_verifier=FakeEnv(set()))
            row = manager.create_adapter(AdapterSpec(
                name="unit-python",
                technology_type="backend",
                environment_tools=[],
                build_command=py_cmd("print('ok')"),
                test_command=py_cmd("print('1 passed')"),
            ))
            result = manager.verify_adapter(row.id, str(tmp_path))
            assert result["verified"] is True
            db.refresh(row)
            assert row.is_verified is True
            assert row.last_verified_at is not None
        finally:
            db.close()
            gen.close()
