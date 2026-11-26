# app/services/search.py
"""Búsqueda semántica: vectoriza la pregunta y busca los fragmentos más cercanos con sqlite-vec (KNN)."""
import time

import numpy as np
from sqlalchemy import text

from app.config import settings
from app.db import get_engine
from app.schema import VEC_TABLE
from app.services.embeddings import embed_texts

# La KNN va en una subconsulta: sqlite-vec exige que "MATCH" y "k" se apliquen sobre la tabla virtual
_KNN_SQL = text(f"""
    SELECT v.chunk_id, v.distance,
           c.chunk_index, c.page, c.text, c.char_count,
           d.id AS document_id, d.name AS document_name, d.version AS document_version, d.filename
    FROM (
        SELECT chunk_id, distance FROM {VEC_TABLE}
        WHERE embedding MATCH :query AND k = :k
    ) v
    JOIN chunks c ON c.id = v.chunk_id
    JOIN documents d ON d.id = c.document_id
    ORDER BY v.distance
""")


def semantic_search(query: str, k: int, include_embeddings: bool = False) -> dict:
    started = time.perf_counter()
    query_vector = embed_texts([query])[0]
    embed_ms = (time.perf_counter() - started) * 1000

    with get_engine().connect() as conn:
        rows = conn.execute(_KNN_SQL, {"query": query_vector.tobytes(), "k": k}).mappings().all()

        vectors = {}
        if include_embeddings and rows:
            ids = [r["chunk_id"] for r in rows]
            params = {f"id{i}": cid for i, cid in enumerate(ids)}
            placeholders = ", ".join(f":id{i}" for i in range(len(ids)))
            for cid, blob in conn.execute(
                text(f"SELECT chunk_id, embedding FROM {VEC_TABLE} WHERE chunk_id IN ({placeholders})"), params
            ):
                vectors[cid] = np.frombuffer(blob, dtype=np.float32).tolist()

    results = []
    for rank, r in enumerate(rows, start=1):
        distance = float(r["distance"])
        results.append({
            "rank": rank,
            "similarity": round(1.0 - distance, 6),  # distancia coseno = 1 - similitud coseno
            "distance": round(distance, 6),
            "chunk_id": r["chunk_id"],
            "chunk_index": r["chunk_index"],
            "page": r["page"],
            "text": r["text"],
            "char_count": r["char_count"],
            "document_id": r["document_id"],
            "document_name": r["document_name"],
            "document_version": r["document_version"],
            "filename": r["filename"],
            "embedding": vectors.get(r["chunk_id"]),
        })

    return {
        "query": query,
        "k": k,
        "embedding_model": settings.model_name,
        "dimensions": settings.embedding_dim,
        "embed_ms": round(embed_ms, 2),
        "total_ms": round((time.perf_counter() - started) * 1000, 2),
        "query_embedding": query_vector.tolist() if include_embeddings else None,
        "results": results,
    }
