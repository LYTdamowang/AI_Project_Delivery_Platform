"""
V0.2 模板匹配测试（FR-04，demo 模板库占位 OPEN-01）

覆盖：demo 模板导入（幂等）、按技术类型/技术栈打分匹配、模板复制。
"""

from core.database import get_db
from core.interfaces import TemplateCandidate
from main import app
from services.template_source import DbTemplateSource


class TestSeedDemoTemplates:
    def test_seed_is_idempotent(self, client):
        r1 = client.post("/api/v1/templates/seed-demo")
        assert r1.status_code == 200
        assert r1.json()["seeded"] == 3

        r2 = client.post("/api/v1/templates/seed-demo")
        assert r2.json()["seeded"] == 3

        r = client.get("/api/v1/templates")
        assert len(r.json()) == 3


class TestTemplateMatch:
    def test_match_web_admin(self, client):
        client.post("/api/v1/templates/seed-demo")
        r = client.get(
            "/api/v1/templates/match",
            params={"technology_type": "web", "language": "typescript", "framework": "react"},
        )
        assert r.status_code == 200
        results = r.json()
        assert results, "应有匹配结果"
        top = results[0]
        assert top["name"] == "Web 管理后台"
        assert top["score"] == 7.0  # type +3 + language +2 + framework +2

    def test_match_backend(self, client):
        client.post("/api/v1/templates/seed-demo")
        r = client.get("/api/v1/templates/match", params={"technology_type": "backend"})
        assert r.status_code == 200
        assert r.json()[0]["name"] == "API 服务"

    def test_match_no_hit(self, client):
        client.post("/api/v1/templates/seed-demo")
        r = client.get("/api/v1/templates/match", params={"technology_type": "quantum"})
        assert r.status_code == 200
        assert r.json() == []

    def test_match_respects_limit(self, client):
        client.post("/api/v1/templates/seed-demo")
        r = client.get("/api/v1/templates/match", params={"technology_type": "web", "limit": 1})
        assert len(r.json()) == 1


class TestTemplateCopy:
    def test_copy_to_excludes_metadata(self, client, tmp_path):
        client.post("/api/v1/templates/seed-demo")
        # 取匹配结果里的模板 id
        r = client.get("/api/v1/templates/match", params={"technology_type": "web"})
        tid = r.json()[0]["id"]

        # 直接用测试数据库会话构造 source（与 API 同一内存 DB）
        override = app.dependency_overrides[get_db]
        db_gen = override()
        db = next(db_gen)
        try:
            source = DbTemplateSource(db)
            cand = source.get(tid)
            assert isinstance(cand, TemplateCandidate)
            assert cand.name == "Web 管理后台"

            dest = tmp_path / "copied"
            source.copy_to(tid, str(dest))
            assert (dest / "src" / "App.tsx").exists()
            assert (dest / "README.md").exists()
            assert not (dest / "template.yaml").exists(), "template.yaml 元数据不应被复制"
        finally:
            db.close()
            db_gen.close()
