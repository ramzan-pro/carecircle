from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

_url = get_settings().sqlalchemy_url
# PgBouncer-style poolers (e.g. Neon "-pooler" hosts) don't keep server-side prepared statements between
# transactions; tell psycopg 3 not to create them.
_connect_args = {"prepare_threshold": None} if "pooler" in _url else {}
if _url.startswith("postgresql"):
    _connect_args["connect_timeout"] = 10  # fail fast with a clear message instead of hanging
engine = create_engine(_url, pool_pre_ping=True, pool_recycle=300, future=True, connect_args=_connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
