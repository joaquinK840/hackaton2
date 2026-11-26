# app/services/embeddings.py
"""Modelo de embeddings local (384 dims). Nunca accede a Internet."""
import os
import threading

import numpy as np

from app.config import settings

# Deben fijarse antes de importar huggingface_hub / transformers
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

_model = None
_lock = threading.Lock()


class ModelNotAvailableError(RuntimeError):
    pass


def get_model():
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                path = settings.model_path
                if not (path / "config.json").exists():
                    raise ModelNotAvailableError(
                        f"No se encontró el modelo en {path}. "
                        "Ejecuta una vez (con Internet): python backend/scripts/download_model.py"
                    )
                from sentence_transformers import SentenceTransformer

                _model = SentenceTransformer(str(path))
    return _model


def model_ready() -> bool:
    return (settings.model_path / "config.json").exists()


def embed_texts(texts: list[str]) -> np.ndarray:
    """Embeddings normalizados (norma 1) en float32, forma (n, embedding_dim)."""
    vectors = get_model().encode(
        texts,
        batch_size=32,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    if vectors.ndim != 2 or vectors.shape[1] != settings.embedding_dim:
        raise ValueError(f"El modelo devolvió forma {vectors.shape}, se esperaban {settings.embedding_dim} dimensiones")
    return vectors.astype(np.float32)
