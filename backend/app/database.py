from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def require_current_schema(bind):
    """Fail before serving requests if an operator has not upgraded the DB."""
    from pathlib import Path
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.script import ScriptDirectory

    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    expected = ScriptDirectory.from_config(config).get_heads()
    with bind.connect() as conn:
        installed = MigrationContext.configure(conn).get_current_heads()
    if set(installed) != set(expected):
        raise RuntimeError("Database migration required. Run alembic upgrade head from backend.")
