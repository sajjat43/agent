from __future__ import annotations

from agent.rag.ingest import DocumentChunk, list_chunks


def retrieve(query: str, k: int = 5) -> list[dict]:
    query = (query or "").strip()
    if not query:
        return []
    vector_hits = _vector_search(query, k)
    if vector_hits:
        return vector_hits
    return _keyword_search(query, k)


def _vector_search(query: str, k: int) -> list[dict]:
    try:
        from agent.llm import embed_texts_sync
        from agent.rag.vectors import search_docs

        vector = embed_texts_sync([query])[0]
        hits = search_docs(vector, k=k)
        return [
            {
                "path": hit.get("path", ""),
                "text": hit.get("text", ""),
                "score": float(hit.get("_distance", 0) or 0),
            }
            for hit in hits
            if hit.get("text")
        ]
    except Exception:
        return []


def _keyword_search(query: str, k: int) -> list[dict]:
    terms = [part.lower() for part in query.split() if len(part) > 2]
    scored: list[tuple[int, DocumentChunk]] = []
    for chunk in list_chunks():
        text = chunk.text.lower()
        score = sum(text.count(term) for term in terms) if terms else (1 if query.lower() in text else 0)
        if score:
            scored.append((score, chunk))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        {"path": chunk.path, "text": chunk.text, "score": float(score)}
        for score, chunk in scored[:k]
    ]


def format_citations(hits: list[dict]) -> str:
    if not hits:
        return "No matching documents."
    blocks = []
    for index, hit in enumerate(hits, start=1):
        blocks.append(f"[{index}] {hit['path']}\n{hit['text']}")
    return "\n\n".join(blocks)
