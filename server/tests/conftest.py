"""
pytest 公共 fixture：测试数据库隔离（GAP-04）与工作区临时目录
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

# GAP-04：在导入 main 之前切换数据库到测试临时文件，
# 使 lifespan 里的 init_db() 也不会触碰真实 data/app.db。
# 环境变量优先级高于 .env，因此能稳定生效。
_TEST_DB = os.path.join(os.path.dirname(__file__), f".tmp_test_{os.getpid()}.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB.replace(os.sep, '/')}"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from main import app
from core.config import settings
from core.database import get_db
from models.database import Base


@pytest.fixture()
def engine():
    """每个测试一个全新内存数据库（StaticPool 使主线程与 TestClient 工作线程共享同一连接）"""
    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=eng)
    yield eng
    eng.dispose()


@pytest.fixture(autouse=True)
def client(engine, tmp_path, monkeypatch):
    """每个测试用例得到一个独立 TestClient；通过依赖覆盖注入测试 DB。
    同时把受管项目工作区根目录指向临时目录，不污染仓库根目录 workspaces/。
    """
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(settings, "workspaces_root", str(tmp_path / "workspaces"))

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
