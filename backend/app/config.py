# app/config.py
"""Configuración central. Todo tiene valores por defecto; backend/.env es opcional.

Las rutas relativas se resuelven contra la carpeta backend/.
"""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent

load_dotenv(BACKEND_DIR / ".env")


def _path(env: str, default: str) -> Path:
    p = Path(os.getenv(env, default))
    return p if p.is_absolute() else BACKEND_DIR / p


@dataclass(frozen=True)
class Settings:
    database_path: Path = _path("DATABASE_PATH", "data/knowledge.db")
    storage_dir: Path = _path("STORAGE_DIR", "storage")
    model_dir: Path = _path("MODEL_DIR", "models")
    model_name: str = os.getenv("MODEL_NAME", "paraphrase-multilingual-MiniLM-L12-v2")
    embedding_dim: int = int(os.getenv("EMBEDDING_DIM", "384"))
    chunk_size: int = int(os.getenv("CHUNK_SIZE", "500"))
    chunk_overlap: int = int(os.getenv("CHUNK_OVERLAP", "80"))
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "50"))
    # Orígenes del frontend autorizados (separados por coma)
    cors_origins: tuple[str, ...] = tuple(
        o.strip()
        for o in os.getenv("CORS_ORIGINS", "http://127.0.0.1:5500,http://localhost:5500").split(",")
        if o.strip()
    )
    # Si es true, las rutas que escriben (upload, tables/create) solo aceptan peticiones del propio equipo
    admin_local_only: bool = os.getenv("ADMIN_LOCAL_ONLY", "true").lower() in ("1", "true", "yes")

    @property
    def model_path(self) -> Path:
        return self.model_dir / self.model_name


settings = Settings()
