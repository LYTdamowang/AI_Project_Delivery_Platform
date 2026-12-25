"""
数据库会话与表初始化
"""

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker

from core.config import settings
from models.database import Base

is_sqlite = settings.database_url.startswith("sqlite")
connect_args = {"check_same_thread": False} if is_sqlite else {}

engine = create_engine(settings.database_url, connect_args=connect_args)


def configure_sqlite_engine(target_engine) -> None:
    """为 SQLite 连接开启外键约束、WAL 模式与锁等待超时。"""

    @event.listens_for(target_engine, "connect")
    def _set_sqlite_pragma(dbapi_conn, _connection_record) -> None:
        cursor = dbapi_conn.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=5000")
        finally:
            cursor.close()


if is_sqlite:
    configure_sqlite_engine(engine)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

# 轻量迁移：已有 SQLite 表缺失的新增列（无 Alembic 时的兜底）
_TASK_NEW_COLUMNS = {
    "stage": "VARCHAR(50)",
    "requires_review": "BOOLEAN DEFAULT 0",
    "files_scope": "JSON",
    "acceptance": "JSON",
    "reject_reason": "TEXT",
}


def _ensure_columns() -> None:
    inspector = inspect(engine)
    if "tasks" not in inspector.get_table_names():
        return
    existing = {c["name"] for c in inspector.get_columns("tasks")}
    missing = {k: v for k, v in _TASK_NEW_COLUMNS.items() if k not in existing}
    if not missing:
        return
    with engine.begin() as conn:
        for name, ddl in missing.items():
            conn.execute(text(f"ALTER TABLE tasks ADD COLUMN {name} {ddl}"))


def init_db() -> None:
    """按模型建表（幂等）+ 轻量补列"""
    Base.metadata.create_all(bind=engine)
    _ensure_columns()


def get_db():
    """FastAPI 依赖：每个请求一个会话"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
