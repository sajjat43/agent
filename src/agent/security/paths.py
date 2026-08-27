from __future__ import annotations

from pathlib import Path

from agent.config import ROOT, load_yaml

DENIED_NAMES = {
    ".env",
    ".env.local",
    "id_rsa",
    "id_ed25519",
    "credentials.json",
}
DENIED_PARTS = {
    ".git",
    ".venv",
    "node_modules",
    "__pycache__",
    "data/sqlite",
    "data/lancedb",
}


def allowed_roots() -> list[Path]:
    cfg = load_yaml("tools.yaml")
    roots = cfg.get("allowed_roots") or ["data/workspace", "data/vault"]
    resolved = []
    for item in roots:
        path = Path(item)
        if not path.is_absolute():
            path = ROOT / path
        resolved.append(path.resolve())
    return resolved


def workspace_root() -> Path:
    path = ROOT / "data" / "workspace"
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def vault_root() -> Path:
    path = ROOT / "data" / "vault"
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def _is_denied(path: Path) -> bool:
    if path.name in DENIED_NAMES:
        return True
    text = str(path)
    return any(part in text for part in DENIED_PARTS)


def resolve_in_sandbox(user_path: str, *, must_exist: bool = False) -> Path:
    raw = (user_path or "").strip() or "."
    if raw.startswith("~/"):
        raise PermissionError("Home-relative paths are blocked.")
    candidate = Path(raw)
    if raw.startswith("data/"):
        candidate = ROOT / raw
    elif not candidate.is_absolute():
        candidate = workspace_root() / candidate
    resolved = candidate.resolve()
    if _is_denied(resolved):
        raise PermissionError(f"Blocked path: {resolved}")
    if not any(_is_relative_to(resolved, root) for root in allowed_roots()):
        raise PermissionError(
            f"Path is outside the sandbox: {resolved}. Stay under data/workspace or data/vault."
        )
    if must_exist and not resolved.exists():
        raise FileNotFoundError(str(resolved))
    return resolved


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def secure_data_dir() -> None:
    data = ROOT / "data"
    data.mkdir(parents=True, exist_ok=True)
    data.chmod(0o700)
    for child in data.iterdir():
        if child.is_dir():
            child.chmod(0o700)
