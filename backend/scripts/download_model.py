"""Descarga el modelo de embeddings a backend/models/ (única operación que requiere Internet).

Uso (desde la raíz del repo):
    venv\\Scripts\\python backend\\scripts\\download_model.py
"""
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings  # noqa: E402


def main() -> None:
    target = settings.model_path
    if (target / "config.json").exists():
        print(f"El modelo ya existe en {target}")
        return

    os.environ.pop("HF_HUB_OFFLINE", None)
    os.environ.pop("TRANSFORMERS_OFFLINE", None)
    from sentence_transformers import SentenceTransformer

    repo = f"sentence-transformers/{settings.model_name}"
    print(f"Descargando {repo} ...")
    model = SentenceTransformer(repo)
    dim = int(model.encode(["prueba"]).shape[1])
    if dim != settings.embedding_dim:
        raise SystemExit(f"El modelo produce {dim} dimensiones, se esperaban {settings.embedding_dim}")

    target.mkdir(parents=True, exist_ok=True)
    model.save(str(target))
    print(f"Modelo guardado en {target} ({dim} dimensiones). Ya puedes trabajar offline.")


if __name__ == "__main__":
    main()
