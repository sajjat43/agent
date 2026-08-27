from __future__ import annotations

from agent.config import ROOT

LANCEDB_DIR = ROOT / "data" / "lancedb"


def _connect():
    import lancedb

    LANCEDB_DIR.mkdir(parents=True, exist_ok=True)
    return lancedb.connect(str(LANCEDB_DIR))


def _tables(db) -> set[str]:
    if hasattr(db, "list_tables"):
        return set(db.list_tables())
    return set(db.table_names())


def upsert_doc_chunks(path: str, chunks: list[str], vectors: list[list[float]]) -> None:
    if not chunks or not vectors or len(chunks) != len(vectors):
        return
    db = _connect()
    rows = [
        {
            "id": f"{path}:{index}",
            "path": path,
            "chunk_index": index,
            "text": text,
            "vector": vector,
        }
        for index, (text, vector) in enumerate(zip(chunks, vectors, strict=True))
    ]
    names = _tables(db)
    if "docs" in names:
        table = db.open_table("docs")
        table.delete(f"path = '{path.replace(chr(39), '')}'")
        table.add(rows)
    else:
        db.create_table("docs", rows)


def search_docs(vector: list[float], k: int = 5) -> list[dict]:
    db = _connect()
    if "docs" not in _tables(db):
        return []
    table = db.open_table("docs")
    hits = table.search(vector).limit(k).to_list()
    return hits


def upsert_episode(episode_id: str, text: str, vector: list[float]) -> None:
    db = _connect()
    row = {"id": episode_id, "text": text, "vector": vector}
    names = _tables(db)
    if "episodes" in names:
        table = db.open_table("episodes")
        table.add([row])
    else:
        db.create_table("episodes", [row])


def search_episodes(vector: list[float], k: int = 3) -> list[dict]:
    db = _connect()
    if "episodes" not in _tables(db):
        return []
    table = db.open_table("episodes")
    return table.search(vector).limit(k).to_list()
