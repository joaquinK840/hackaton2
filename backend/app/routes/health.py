# app/routes/health.py
import time

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import inspect, text

from app.config import settings
from app.db import get_engine
from app.schema import ALL_TABLES
from app.services.embeddings import model_ready

router = APIRouter()


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/health/db")
def health_db():
    start = time.perf_counter()
    try:
        engine = get_engine()
        with engine.connect() as conn:
            sqlite_version, vec_version = conn.execute(text("SELECT sqlite_version(), vec_version()")).one()
        existing = set(inspect(engine).get_table_names())
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={"status": "error", "database": "unreachable", "detail": str(e)},
        )

    return {
        "status": "ok",
        "database": "reachable",
        "database_path": str(settings.database_path),
        "sqlite_version": sqlite_version,
        "vec_version": vec_version,
        "tables_ready": all(t in existing for t in ALL_TABLES),
        "embedding_model": settings.model_name,
        "embedding_model_ready": model_ready(),
        "dimensions": settings.embedding_dim,
        "latency_ms": round((time.perf_counter() - start) * 1000, 2),
    }
