# app/schema.py
"""Tablas de la base de conocimiento.

- documents: un registro por versión de cada PDF.
- chunks: fragmentos de texto de cada documento (con su página).
- vec_chunks: tabla virtual sqlite-vec con el embedding de cada fragmento (chunk_id = chunks.id).
"""
from sqlalchemy import Column, ForeignKey, Integer, MetaData, Table, Text, UniqueConstraint, inspect, text
from sqlalchemy.engine import Engine

from app.config import settings

metadata = MetaData()

documents = Table(
    "documents",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("name", Text, nullable=False),
    Column("version", Integer, nullable=False),
    Column("filename", Text, nullable=False),
    Column("original_filename", Text, nullable=False),
    Column("sha256", Text, nullable=False, unique=True),
    Column("size_bytes", Integer, nullable=False),
    Column("pages", Integer, nullable=False),
    Column("num_chunks", Integer, nullable=False),
    Column("embedding_model", Text, nullable=False),
    Column("dimensions", Integer, nullable=False),
    Column("chunk_size", Integer, nullable=False),
    Column("chunk_overlap", Integer, nullable=False),
    Column("processing_ms", Integer, nullable=False),
    Column("created_at", Text, nullable=False),
    UniqueConstraint("name", "version", name="uq_documents_name_version"),
)

chunks = Table(
    "chunks",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("document_id", Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("chunk_index", Integer, nullable=False),
    Column("page", Integer, nullable=False),
    Column("text", Text, nullable=False),
    Column("char_count", Integer, nullable=False),
)

VEC_TABLE = "vec_chunks"
VEC_TABLE_DDL = (
    f"CREATE VIRTUAL TABLE IF NOT EXISTS {VEC_TABLE} USING vec0("
    f"chunk_id INTEGER PRIMARY KEY, "
    f"embedding float[{settings.embedding_dim}] distance_metric=cosine)"
)

ALL_TABLES = [t.name for t in metadata.sorted_tables] + [VEC_TABLE]


def create_tables(engine: Engine) -> dict:
    """Crea las tablas que no existan. Devuelve cuáles se crearon y cuáles ya estaban."""
    existing = set(inspect(engine).get_table_names())
    created, already_existed = [], []

    with engine.begin() as conn:
        for table in metadata.sorted_tables:
            if table.name in existing:
                already_existed.append(table.name)
            else:
                table.create(conn)
                created.append(table.name)

        if VEC_TABLE in existing:
            already_existed.append(VEC_TABLE)
        else:
            conn.execute(text(VEC_TABLE_DDL))
            created.append(VEC_TABLE)

    return {"created": created, "already_existed": already_existed}
