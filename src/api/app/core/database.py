"""SQLAlchemy engine, session factory and the declarative base shared by all models."""

import logging
import threading
from collections.abc import Generator
from functools import lru_cache
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

# src/api when running locally, /app inside the Docker container
MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "alembic"

logger = logging.getLogger("speakquest.database")
_outdated_warning_lock = threading.Lock()
_outdated_warning_logged = False

engine = create_engine(
    get_settings().database_url,
    pool_pre_ping=True,
    connect_args={"connect_timeout": 3},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Parent class for every SQLAlchemy model in app/models."""


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that opens a session per request and always closes it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def database_is_reachable() -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@lru_cache
def migration_scripts() -> tuple[ScriptDirectory, frozenset[str]]:
    """The migrations of this code and their head. The files are read once per process; a new
    migration file is a new .py file, so --reload starts a new process and reads them again."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    scripts = ScriptDirectory.from_config(config)
    return scripts, frozenset(scripts.get_heads())


def schema_status() -> str:
    """Compare the database's alembic_version with the code's migration head (#132).

    "ok": they match. "outdated": migrations are waiting; a warning names them, once per process.
    "unknown": cannot tell, because the database cannot be read, has no alembic_version table (the
    tests create their tables directly) or is at a revision this code does not have (an older
    branch). Nothing is migrated here.
    """
    try:
        scripts, heads = migration_scripts()
        with engine.connect() as connection:
            if not inspect(connection).has_table("alembic_version"):
                return "unknown"
            current = set(connection.scalars(text("SELECT version_num FROM alembic_version")))
        if current == heads:
            return "ok"
        if not current <= {script.revision for script in scripts.walk_revisions()}:
            return "unknown"
        # Oldest first, the order "alembic upgrade head" applies them in
        missing = list(scripts.iterate_revisions("heads", tuple(current) or "base"))[::-1]
    except Exception:
        return "unknown"
    _warn_outdated_once(missing)
    return "outdated"


def _warn_outdated_once(missing: list) -> None:
    global _outdated_warning_logged
    with _outdated_warning_lock:
        if _outdated_warning_logged:
            return
        _outdated_warning_logged = True
    logger.warning(
        "database schema is behind the code. Missing migrations: %s. "
        "Run: docker compose restart api (without Docker: alembic upgrade head)",
        ", ".join(f"{script.revision} ({script.doc})" for script in missing),
    )
