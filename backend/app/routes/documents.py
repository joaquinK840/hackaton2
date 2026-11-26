# app/routes/documents.py
import numpy as np
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import select, text

from app.db import get_engine
from app.schema import VEC_TABLE, chunks, documents
from app.schemas import ChunkOut, DocumentOut
from app.security import require_local_admin
from app.services.embeddings import ModelNotAvailableError
from app.services.ingestion import ingest_pdf, max_upload_bytes

router = APIRouter()


@router.post("/documents/upload", response_model=list[DocumentOut], dependencies=[Depends(require_local_admin)])
def upload_documents(files: list[UploadFile] = File(..., description="Uno o varios archivos PDF")):
    """Vectoriza cada PDF y devuelve un objeto por archivo (processed / duplicate / error)."""
    results = []
    for f in files:
        data = f.file.read(max_upload_bytes() + 1)  # +1 para detectar si se pasa del límite
        try:
            results.append(ingest_pdf(f.filename, data))
        except ModelNotAvailableError as e:
            raise HTTPException(status_code=503, detail=str(e))
    return results


@router.get("/documents", response_model=list[DocumentOut])
def list_documents():
    """Documentos vectorizados, más recientes primero."""
    with get_engine().connect() as conn:
        rows = conn.execute(select(documents).order_by(documents.c.id.desc())).mappings().all()
    return [{**r, "status": "processed"} for r in rows]


def _get_document(conn, document_id: int):
    row = conn.execute(select(documents).where(documents.c.id == document_id)).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Documento no encontrado")
    return row


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(document_id: int):
    with get_engine().connect() as conn:
        return {**_get_document(conn, document_id), "status": "processed"}


@router.get("/documents/{document_id}/chunks", response_model=list[ChunkOut], response_model_exclude_none=True)
def get_document_chunks(document_id: int, include_embeddings: bool = Query(False)):
    with get_engine().connect() as conn:
        _get_document(conn, document_id)
        rows = conn.execute(
            select(chunks).where(chunks.c.document_id == document_id).order_by(chunks.c.chunk_index)
        ).mappings().all()
        result = [dict(r) for r in rows]

        if include_embeddings and result:
            vectors = conn.execute(
                text(
                    f"SELECT v.chunk_id, v.embedding FROM {VEC_TABLE} v "
                    "JOIN chunks c ON c.id = v.chunk_id WHERE c.document_id = :doc"
                ),
                {"doc": document_id},
            ).all()
            by_id = {cid: np.frombuffer(blob, dtype=np.float32).tolist() for cid, blob in vectors}
            for r in result:
                r["embedding"] = by_id.get(r["id"])

    return result
