# app/db.py
"""Engine SQLite con la extensión sqlite-vec cargada en cada conexión."""
from functools import lru_cache

import sqlite_vec
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine

from app.config import settings


@lru_cache
def get_engine() -> Engine:
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{settings.database_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_conn, _record):
        dbapi_conn.enable_load_extension(True)
        sqlite_vec.load(dbapi_conn)
        dbapi_conn.enable_load_extension(False)
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

    return engine
