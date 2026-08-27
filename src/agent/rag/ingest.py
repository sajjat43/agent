from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from sqlalchemy import Integer, String, Text, delete, select
from sqlalchemy.orm import Mapped, mapped_column

from agent.config import ROOT
from agent.db import Base, get_engine, get_db
from agent.rag.chunk import chunk_text
from agent.rag.readers import read_document
from agent.security.paths import vault_root


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    path: Mapped[str] = mapped_column(String(500), index=True)
    chunk_index: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    checksum: Mapped[str] = mapped_column(String(64), index=True)


def _rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def ingest_path(path: Path) -> int:
    get_engine()
    text = read_document(path)
    chunks = chunk_text(text)
    checksum = hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()
    rel = _rel(path)
    db = next(get_db())
    try:
        db.execute(delete(DocumentChunk).where(DocumentChunk.path == rel))
        for index, chunk in enumerate(chunks):
            db.add(
                DocumentChunk(
                    id=str(uuid.uuid4()),
                    path=rel,
                    chunk_index=index,
                    text=chunk,
                    checksum=checksum,
                )
            )
        db.commit()
    finally:
        db.close()
    _upsert_vectors(rel, chunks)
    return len(chunks)


def ingest_vault() -> dict:
    vault = vault_root()
    files = [
        path
        for path in vault.rglob("*")
        if path.is_file() and path.name != ".gitkeep"
    ]
    ingested = 0
    chunks = 0
    errors: list[str] = []
    for path in files:
        try:
            chunks += ingest_path(path)
            ingested += 1
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{path.name}: {exc}")
    return {"files": ingested, "chunks": chunks, "errors": errors}


def list_chunks() -> list[DocumentChunk]:
    get_engine()
    db = next(get_db())
    try:
        return list(db.scalars(select(DocumentChunk).order_by(DocumentChunk.path, DocumentChunk.chunk_index)))
    finally:
        db.close()


def _upsert_vectors(path: str, chunks: list[str]) -> None:
    try:
        from agent.llm import embed_texts_sync
        from agent.rag.vectors import upsert_doc_chunks

        vectors = embed_texts_sync(chunks)
        upsert_doc_chunks(path, chunks, vectors)
    except Exception:
        return
