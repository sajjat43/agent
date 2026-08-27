from __future__ import annotations

import json
from pathlib import Path

FENCE_BY_SUFFIX = {
    ".html": "html",
    ".htm": "html",
    ".css": "css",
    ".svg": "svg",
    ".jsx": "jsx",
    ".tsx": "tsx",
    ".js": "javascript",
    ".ts": "typescript",
    ".vue": "vue",
}


def parse_tool_args(arguments: dict | str) -> dict:
    if isinstance(arguments, dict):
        return arguments
    try:
        data = json.loads(arguments or "{}")
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def written_frontend_file(arguments: dict | str) -> tuple[str, str] | None:
    args = parse_tool_args(arguments)
    path = str(args.get("path") or "").strip()
    content = args.get("content")
    if not path or not isinstance(content, str) or not content.strip():
        return None
    if Path(path).suffix.lower() not in FENCE_BY_SUFFIX:
        return None
    return path, content


def as_code_fence(path: str, content: str) -> str:
    lang = FENCE_BY_SUFFIX.get(Path(path).suffix.lower()) or ""
    body = content.replace("\r\n", "\n").rstrip() + "\n"
    return f"```{lang}\n{body}```"


def merge_written_sources(reply: str, files: list[tuple[str, str]]) -> str:
    extra: list[str] = []
    for path, content in files:
        stripped = content.strip()
        if stripped and stripped in reply:
            continue
        name = Path(path).name
        extra.append(f"**{name}**\n\n{as_code_fence(path, content)}")
    if not extra:
        return reply
    block = "\n\n".join(extra)
    prefix = reply.strip()
    return f"{prefix}\n\n{block}" if prefix else block
