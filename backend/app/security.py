# app/security.py
"""El backend se expone en la red del punto de acceso para que los visitantes lean el conocimiento.
Las operaciones de administración (cargar PDFs, crear tablas) quedan restringidas al propio computador.
"""
from fastapi import HTTPException, Request

from app.config import settings

_LOOPBACK = {"127.0.0.1", "::1"}


def require_local_admin(request: Request) -> None:
    if not settings.admin_local_only:
        return
    host = request.client.host if request.client else None
    if host not in _LOOPBACK:
        raise HTTPException(status_code=403, detail="Operación disponible solo desde el computador administrador")
