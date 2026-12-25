"""
pytest 公共 fixture：测试数据库隔离（GAP-04）与工作区临时目录
"""

import atexit
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

# GAP-04：在导入 main（进而导入 core.database 创建 engine）之前，
# 把 settings.database_url 指向测试临时文件，使 lifespan 里的 init_db()
# 也不会触碰真实 data/app.db。
# 注意：Windows 的 os.environ 会把键名转成大写，而 Settings.case_sensitive=True
# 会按字段名精确匹配，因此环境变量覆盖在 Windows 上不生效，改为直接修改 settings。
_TEST_DB = os.path.join(os.path.dirname(__file__), f".tmp_test_{os.getpid()}.db")
_TEST_DB_URL = f"sqlite:///{_TEST_DB.replace(os.sep, '/')}"

from core.config import settings

settings.database_url = _TEST_DB_URL

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from main import app
from core.database import configure_sqlite_engine, engine as app_engine, get_db
from models.database import Base


def _cleanup_test_db() -> None:
    app_engine.dispose()
    for suffix in ("", "-wal", "-shm"):
        p = _TEST_DB + suffix
        if os.path.exists(p):
            try:
                os.remove(p)
            except OSError:
                pass


atexit.register(_cleanup_test_db)


@pytest.fixture()
def engine():
    """每个测试一个全新内存数据库（StaticPool 使主线程与 TestClient 工作线程共享同一连接）"""
    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    configure_sqlite_engine(eng)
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
