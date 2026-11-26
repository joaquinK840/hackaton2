# app/routes/tables.py
from fastapi import APIRouter, Depends, HTTPException

from app.db import get_engine
from app.schema import create_tables
from app.security import require_local_admin

router = APIRouter()


@router.post("/tables/create", dependencies=[Depends(require_local_admin)])
def create_tables_endpoint():
    """Crea las tablas (documents, chunks, vec_chunks) que todavía no existan."""
    try:
        result = create_tables(get_engine())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creando tablas: {e}")
    return {"status": "ok", **result}
