# app/routes/search.py
from fastapi import APIRouter, HTTPException, Query

from app.schemas import SearchOut
from app.services.embeddings import ModelNotAvailableError
from app.services.search import semantic_search

router = APIRouter()


@router.get("/search", response_model=SearchOut, response_model_exclude_none=True)
def search(
    q: str = Query(..., min_length=1, max_length=1000, description="Pregunta en lenguaje natural"),
    k: int = Query(5, ge=1, le=50, description="Número de fragmentos a devolver"),
    include_embeddings: bool = Query(False, description="Incluir el vector de la pregunta y de cada resultado"),
):
    """Vectoriza la pregunta y devuelve los k fragmentos más similares (similitud coseno)."""
    q = q.strip()
    if not q:
        raise HTTPException(status_code=422, detail="La pregunta está vacía")
    try:
        return semantic_search(q, k, include_embeddings)
    except ModelNotAvailableError as e:
        raise HTTPException(status_code=503, detail=str(e))
