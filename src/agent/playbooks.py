from __future__ import annotations

from pathlib import Path

from agent.config import CONFIGS, load_yaml

PLAYBOOKS_DIR = CONFIGS / "playbooks"


def catalog() -> list[dict]:
    data = load_yaml("playbooks.yaml")
    items = data.get("playbooks") or []
    out: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        pid = str(item.get("id") or "").strip()
        if not pid:
            continue
        files = item.get("files") or [f"{pid}.md"]
        names = [Path(str(name)).name for name in files if str(name).strip()]
        out.append(
            {
                "id": pid,
                "title": str(item.get("title") or pid),
                "summary": str(item.get("summary") or ""),
                "files": names,
            }
        )
    return out


def public_catalog() -> list[dict]:
    return [{"id": item["id"], "title": item["title"], "summary": item["summary"]} for item in catalog()]


def known_ids() -> set[str]:
    return {item["id"] for item in catalog()}


def roster_prompt() -> str:
    rows = catalog()
    if not rows:
        return ""
    lines = [
        "Playbooks (explicit only): toggle them in the UI, start a message with /id, "
        "or call load_playbook. Do not guess a playbook from keywords.",
    ]
    for item in rows:
        lines.append(f"- /{item['id']} — {item['title']}: {item['summary']}")
    return "\n".join(lines)


def load_text(playbook_id: str) -> str:
    spec = next((item for item in catalog() if item["id"] == playbook_id), None)
    if spec is None:
        known = ", ".join(sorted(known_ids())) or "(none)"
        return f"Unknown playbook {playbook_id!r}. Known: {known}"
    chunks: list[str] = []
    for name in spec["files"]:
        path = (PLAYBOOKS_DIR / name).resolve()
        try:
            path.relative_to(PLAYBOOKS_DIR.resolve())
        except ValueError:
            continue
        if not path.is_file():
            continue
        chunks.append(path.read_text(encoding="utf-8").strip())
    if not chunks:
        return f"Playbook {playbook_id} has no files on disk."
    header = f"PLAYBOOK {spec['id']} — {spec['title']}\nFollow these rules for this turn."
    return header + "\n\n" + "\n\n".join(chunks)


def parse_slash(text: str) -> tuple[list[str], str]:
    known = known_ids()
    ids: list[str] = []
    rest = text
    while True:
        stripped = rest.lstrip()
        if not stripped.startswith("/"):
            break
        token, *remainder = stripped.split(None, 1)
        pid = token[1:]
        if pid not in known:
            break
        if pid not in ids:
            ids.append(pid)
        rest = remainder[0] if remainder else ""
    return ids, rest


def resolve(requested: list[str] | None, user_text: str) -> tuple[list[str], str]:
    slash_ids, rest = parse_slash(user_text)
    known = known_ids()
    merged: list[str] = []
    for pid in list(requested or []) + slash_ids:
        pid = str(pid).strip()
        if pid in known and pid not in merged:
            merged.append(pid)
    cleaned = rest if slash_ids else user_text
    if slash_ids and not cleaned.strip():
        cleaned = "Follow the attached playbook(s) for this conversation."
    return merged, cleaned


def prompt_block(playbook_ids: list[str]) -> str:
    parts = [load_text(pid) for pid in playbook_ids]
    return "\n\n".join(part for part in parts if part)
