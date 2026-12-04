"""PostgreSQL engine and sessions, database creation, migrations and status."""
import re
from functools import cache
from pathlib import Path
from threading import RLock

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import sessionmaker

from antibocor import settings
from antibocor.persistence.schema import Base

engine = create_engine(settings.postgres_url(), pool_pre_ping=True, connect_args={"connect_timeout": 3, "options": "-c timezone=UTC"})
Session = sessionmaker(engine, expire_on_commit=False)
# Serialises read-modify-write sequences; one API process is assumed.
lock = RLock()


def _alembic_config() -> Config:
    return Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))


def _maintain(statement: str, **params) -> object:
    """Run one statement on the server's ``postgres`` database outside a transaction."""
    admin = create_engine(settings.postgres_url("postgres"), isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 3})
    try:
        with admin.connect() as connection:
            result = connection.execute(text(statement), params)
            return result.scalar() if result.returns_rows else None
    finally:
        admin.dispose()


def _name() -> str:
    name = engine.url.database
    if not name or not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", name):
        raise ValueError(f"Unsupported database name: {name!r}")
    return engine.dialect.identifier_preparer.quote(name)


def drop_database() -> None:
    _maintain(f"DROP DATABASE IF EXISTS {_name()} WITH (FORCE)")


def create_database(*, recreate: bool = False) -> None:
    name = _name()
    if recreate:
        drop_database()
    if not _maintain("SELECT 1 FROM pg_database WHERE datname = :name", name=engine.url.database):
        _maintain(f"CREATE DATABASE {name}")


def migrate() -> None:
    command.upgrade(_alembic_config(), "head")


@cache
def head() -> str:
    return ScriptDirectory.from_config(_alembic_config()).get_current_head()


def status() -> dict:
    try:
        with engine.connect() as connection:
            revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except OperationalError:
        return {"reachable": False, "migrated": False}
    except ProgrammingError:
        return {"reachable": True, "migrated": False}
    return {"reachable": True, "migrated": revision == head()}


def truncate(session) -> None:
    names = ", ".join(engine.dialect.identifier_preparer.quote(table.name) for table in Base.metadata.sorted_tables)
    session.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
