from __future__ import annotations

import re


def chunk_text(text: str, *, size: int = 900, overlap: int = 150) -> list[str]:
    cleaned = (text or "").replace("\r\n", "\n").strip()
    if not cleaned:
        return []
    parts = re.split(r"\n{2,}", cleaned)
    chunks: list[str] = []
    buf = ""
    for part in parts:
        piece = part.strip()
        if not piece:
            continue
        if len(buf) + len(piece) + 2 <= size:
            buf = f"{buf}\n\n{piece}".strip()
            continue
        if buf:
            chunks.append(buf)
        if len(piece) <= size:
            buf = piece
        else:
            start = 0
            while start < len(piece):
                end = min(len(piece), start + size)
                chunks.append(piece[start:end])
                start = max(end - overlap, start + 1)
            buf = ""
    if buf:
        chunks.append(buf)
    return chunks
