# app/main.py
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings  # carga backend/.env
from app.db import get_engine
from app.routes import documents, health, search, tables
from app.schema import create_tables


@asynccontextmanager
async def lifespan(_app: FastAPI):
    create_tables(get_engine())  # idempotente
    yield


app = FastAPI(title="RAG Ambiental - Administrador", lifespan=lifespan)

# El frontend corre en su propio puerto (por defecto http://localhost:5500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(tables.router, prefix="/api", tags=["tables"])
app.include_router(documents.router, prefix="/api", tags=["documents"])
app.include_router(search.router, prefix="/api", tags=["search"])


@app.get("/", include_in_schema=False)
def root():
    return {"status": "running", "docs": "/docs", "api": "/api"}
