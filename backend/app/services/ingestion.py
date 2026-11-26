# app/services/ingestion.py
"""Pipeline por archivo: validar → hash → parsear → fragmentar → vectorizar → guardar."""
import hashlib
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, insert, select, text

from app.config import settings
from app.db import get_engine
from app.schema import VEC_TABLE, chunks, documents
from app.services.chunker import chunk_pages
from app.services.embeddings import ModelNotAvailableError, embed_texts
from app.services.pdf_parser import extract_pages

_VERSION_SUFFIX = re.compile(r"_v\d+$", re.IGNORECASE)
_UNSAFE_CHARS = re.compile(r"[^\w\-]+")

# Serializa la ingesta: evita carreras al calcular la versión y bloqueos de escritura en SQLite
_ingest_lock = threading.Lock()


def max_upload_bytes() -> int:
    return settings.max_upload_mb * 1024 * 1024


def base_name(filename: str) -> str:
    """'Fauna_v2.pdf' -> 'Fauna'. Solo caracteres seguros para nombre de archivo."""
    stem = _VERSION_SUFFIX.sub("", Path(filename).stem)
    return _UNSAFE_CHARS.sub("_", stem).strip("_") or "documento"


def _error(original: str, detail: str) -> dict:
    return {"original_filename": original, "status": "error", "detail": detail}


def ingest_pdf(filename: str | None, data: bytes) -> dict:
    original = Path(filename or "documento.pdf").name

    if not original.lower().endswith(".pdf"):
        return _error(original, "El archivo no tiene extensión .pdf")
    if len(data) > max_upload_bytes():
        return _error(original, f"Supera el tamaño máximo de {settings.max_upload_mb} MB")
    if not data.startswith(b"%PDF-"):
        return _error(original, "El contenido no es un PDF válido")

    sha256 = hashlib.sha256(data).hexdigest()
    engine = get_engine()

    with _ingest_lock:
        with engine.connect() as conn:
            existing = conn.execute(select(documents).where(documents.c.sha256 == sha256)).mappings().first()
        if existing:
            return {
                **existing,
                "original_filename": original,
                "status": "duplicate",
                "detail": f"Este contenido ya está vectorizado como {existing['filename']}",
            }

        started = time.perf_counter()
        try:
            pages = extract_pages(data)
        except Exception as e:
            return _error(original, f"No se pudo leer el PDF: {e}")

        pieces = chunk_pages(pages, settings.chunk_size, settings.chunk_overlap)
        if not pieces:
            return _error(original, "PDF sin texto extraíble (posible escaneado, requiere OCR)")

        try:
            vectors = embed_texts([p.text for p in pieces])
        except ModelNotAvailableError:
            raise
        except Exception as e:
            return _error(original, f"Error generando embeddings: {e}")

        name = base_name(original)
        stored_path: Path | None = None
        try:
            with engine.begin() as conn:
                last = conn.execute(select(func.max(documents.c.version)).where(documents.c.name == name)).scalar()
                version = (last or 0) + 1
                record = {
                    "name": name,
                    "version": version,
                    "filename": f"{name}_v{version}.pdf",
                    "original_filename": original,
                    "sha256": sha256,
                    "size_bytes": len(data),
                    "pages": len(pages),
                    "num_chunks": len(pieces),
                    "embedding_model": settings.model_name,
                    "dimensions": settings.embedding_dim,
                    "chunk_size": settings.chunk_size,
                    "chunk_overlap": settings.chunk_overlap,
                    "processing_ms": round((time.perf_counter() - started) * 1000),
                    "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
                }
                doc_id = conn.execute(insert(documents).values(**record)).inserted_primary_key[0]

                for index, (piece, vector) in enumerate(zip(pieces, vectors)):
                    chunk_id = conn.execute(
                        insert(chunks).values(
                            document_id=doc_id,
                            chunk_index=index,
                            page=piece.page,
                            text=piece.text,
                            char_count=len(piece.text),
                        )
                    ).inserted_primary_key[0]
                    conn.execute(
                        text(f"INSERT INTO {VEC_TABLE}(chunk_id, embedding) VALUES (:id, :embedding)"),
                        {"id": chunk_id, "embedding": vector.tobytes()},
                    )

                # Al final y dentro de la transacción: si falla la escritura, no queda registro huérfano
                stored_path = settings.storage_dir / record["filename"]
                stored_path.parent.mkdir(parents=True, exist_ok=True)
                stored_path.write_bytes(data)
        except Exception as e:
            if stored_path and stored_path.exists():
                stored_path.unlink()
            return _error(original, f"Error guardando en la base de datos: {e}")

    return {"id": doc_id, **record, "status": "processed", "detail": None}
