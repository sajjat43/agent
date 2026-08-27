from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader

TEXT_SUFFIXES = {
    ".md",
    ".txt",
    ".py",
    ".json",
    ".yaml",
    ".yml",
    ".csv",
    ".toml",
    ".rst",
    ".html",
    ".htm",
    ".css",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".svg",
    ".xml",
}

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".heic", ".heif", ".tif", ".tiff"}


def read_document(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in TEXT_SUFFIXES or suffix == "":
        return path.read_text(encoding="utf-8", errors="replace")
    if suffix in IMAGE_SUFFIXES:
        size = path.stat().st_size
        return f"[Image: {path.name} ({size} bytes)] Saved in the vault. Describe it from the filename unless a vision model is used."
    if suffix == ".pdf":
        reader = PdfReader(str(path))
        pages = []
        for page in reader.pages:
            pages.append(page.extract_text() or "")
        return "\n\n".join(pages)
    raise ValueError(f"Unsupported document type: {suffix or path.name}")
