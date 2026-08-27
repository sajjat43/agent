from __future__ import annotations

from pathlib import Path

from agent.security.paths import resolve_in_sandbox, workspace_root


def list_files(path: str = ".") -> str:
    target = resolve_in_sandbox(path)
    if target.is_file():
        return str(target)
    entries = []
    for child in sorted(target.iterdir()):
        kind = "dir" if child.is_dir() else "file"
        entries.append(f"{kind}\t{child.name}")
    return "\n".join(entries) or "(empty)"


def read_file(path: str, max_chars: int = 20000) -> str:
    target = resolve_in_sandbox(path, must_exist=True)
    if target.is_dir():
        return list_files(path)
    text = target.read_text(encoding="utf-8", errors="replace")
    if len(text) > max_chars:
        return text[:max_chars] + "\n… truncated …"
    return text


def write_file(path: str, content: str) -> str:
    target = resolve_in_sandbox(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    rel = target.relative_to(workspace_root()) if _under_workspace(target) else target
    return f"Wrote {rel} ({len(content)} chars)."


def delete_file(path: str) -> str:
    target = resolve_in_sandbox(path, must_exist=True)
    if target.is_dir():
        raise PermissionError("Use the shell only for empty dirs; delete_file is for files.")
    target.unlink()
    return f"Deleted {target.name}."


def _under_workspace(path: Path) -> bool:
    try:
        path.relative_to(workspace_root())
        return True
    except ValueError:
        return False
