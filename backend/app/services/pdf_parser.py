# app/services/pdf_parser.py
import pymupdf


def extract_pages(data: bytes) -> list[tuple[int, str]]:
    """Devuelve [(número_de_página, texto), ...] empezando en 1."""
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("el PDF está protegido con contraseña")
        return [(i + 1, page.get_text("text")) for i, page in enumerate(doc)]
