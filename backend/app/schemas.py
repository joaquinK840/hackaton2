# app/schemas.py
from typing import Literal

from pydantic import BaseModel


class DocumentOut(BaseModel):
    id: int | None = None
    name: str | None = None
    version: int | None = None
    filename: str | None = None
    original_filename: str
    sha256: str | None = None
    size_bytes: int | None = None
    pages: int | None = None
    num_chunks: int | None = None
    embedding_model: str | None = None
    dimensions: int | None = None
    chunk_size: int | None = None
    chunk_overlap: int | None = None
    processing_ms: int | None = None
    created_at: str | None = None
    status: Literal["processed", "duplicate", "error"] = "processed"
    detail: str | None = None


class SearchHit(BaseModel):
    rank: int
    similarity: float
    distance: float
    chunk_id: int
    chunk_index: int
    page: int
    text: str
    char_count: int
    document_id: int
    document_name: str
    document_version: int
    filename: str
    embedding: list[float] | None = None


class SearchOut(BaseModel):
    query: str
    k: int
    embedding_model: str
    dimensions: int
    embed_ms: float
    total_ms: float
    query_embedding: list[float] | None = None
    results: list[SearchHit]


class ChunkOut(BaseModel):
    id: int
    chunk_index: int
    page: int
    text: str
    char_count: int
    embedding: list[float] | None = None
