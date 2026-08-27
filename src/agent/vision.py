from __future__ import annotations

import base64
import json
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

from agent.config import ROOT

IMAGE_MIMES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/bmp": ".bmp",
    "image/heic": ".heic",
    "image/heif": ".heif",
}

MAX_IMAGES = 4
MAX_BYTES = 8 * 1024 * 1024
VISION_MAX_SIDE = 1024
VISION_HINTS = ("vl", "vision", "llava", "bakllava", "moondream", "minicpm-v", "pixtral", "gemma3")
DEFAULT_IMAGE_PROMPT = "What's in this image? Describe it in detail."
VISION_PULL = "ollama pull qwen2.5vl:3b"


def attachments_root() -> Path:
    path = ROOT / "data" / "attachments"
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def is_vision_model(name: str) -> bool:
    lowered = (name or "").lower()
    if not lowered or "embed" in lowered:
        return False
    return any(hint in lowered for hint in VISION_HINTS)


def vision_models(names: list[str]) -> list[str]:
    return [name for name in names if is_vision_model(name)]


def resolve_vision_model(requested: str | None, available: list[str], fallback: str) -> str | None:
    wanted = (requested or "").strip()
    if wanted and is_vision_model(wanted):
        if wanted in available:
            return wanted
        stem = wanted.removesuffix(":latest")
        for name in available:
            if name.removesuffix(":latest") == stem:
                return name
        return wanted
    for name in available:
        if is_vision_model(name):
            return name
    if fallback and is_vision_model(fallback):
        return fallback
    return None


def parse_attachments(raw: str | None) -> list[dict[str, str]]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    out: list[dict[str, str]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        file_id = str(item.get("id") or "")
        if not file_id or file_id != Path(file_id).name:
            continue
        out.append(
            {
                "id": file_id,
                "name": str(item.get("name") or file_id),
                "mime": str(item.get("mime") or "image/png"),
            }
        )
    return out


def dump_attachments(items: list[dict[str, str]]) -> str:
    return json.dumps(
        [{"id": item["id"], "name": item["name"], "mime": item["mime"]} for item in items],
        ensure_ascii=False,
    )


def public_images(items: list[dict[str, str]]) -> list[dict[str, str]]:
    return [
        {"url": f"/api/attachments/{item['id']}", "name": item.get("name") or item["id"]}
        for item in items
        if item.get("id")
    ]


def attachment_file(file_id: str) -> Path:
    name = Path(file_id).name
    if not name or name != file_id:
        raise FileNotFoundError(file_id)
    path = attachments_root() / name
    if not path.is_file():
        raise FileNotFoundError(file_id)
    return path


def _decode_payload(raw: str) -> bytes:
    text = (raw or "").strip()
    if "base64," in text:
        text = text.split("base64,", 1)[1]
    elif text.startswith("data:") and "," in text:
        text = text.split(",", 1)[1]
    text = "".join(text.split())
    try:
        return base64.b64decode(text, validate=False)
    except Exception as exc:  # noqa: BLE001
        raise ValueError("Image data is not valid base64.") from exc


def save_chat_images(payloads: list[dict[str, Any]]) -> list[dict[str, str]]:
    if len(payloads) > MAX_IMAGES:
        raise ValueError(f"Attach at most {MAX_IMAGES} images.")
    saved: list[dict[str, str]] = []
    for item in payloads:
        mime = str(item.get("mime") or "image/png").split(";")[0].strip().lower()
        if mime not in IMAGE_MIMES:
            raise ValueError(f"Unsupported image type: {mime}")
        blob = _decode_payload(str(item.get("data") or ""))
        if not blob:
            raise ValueError("Image is empty.")
        if len(blob) > MAX_BYTES:
            raise ValueError("Each image must be 8 MB or smaller.")
        suffix = IMAGE_MIMES[mime]
        name = Path(str(item.get("name") or f"image{suffix}")).name or f"image{suffix}"
        file_id = f"{uuid.uuid4().hex}{suffix}"
        dest = attachments_root() / file_id
        dest.write_bytes(blob)
        saved.append({"id": file_id, "name": name, "mime": mime})
    return saved


def _model_image_bytes(path: Path) -> tuple[bytes, str]:
    original = path.read_bytes()
    dest: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as handle:
            dest = Path(handle.name)
        subprocess.run(
            [
                "sips",
                "-Z",
                str(VISION_MAX_SIDE),
                "-s",
                "format",
                "jpeg",
                str(path),
                "--out",
                str(dest),
            ],
            check=True,
            capture_output=True,
            timeout=15,
        )
        resized = dest.read_bytes()
        if resized:
            return resized, "image/jpeg"
    except Exception:
        pass
    finally:
        if dest is not None:
            dest.unlink(missing_ok=True)
    return original, "image/png"


def _data_url(item: dict[str, str]) -> str | None:
    path = attachments_root() / item["id"]
    if not path.is_file():
        return None
    blob, mime = _model_image_bytes(path)
    encoded = base64.b64encode(blob).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def multimodal_user_content(text: str, images: list[dict[str, str]]) -> str | list[dict[str, Any]]:
    prompt = (text or "").strip() or DEFAULT_IMAGE_PROMPT
    if not images:
        return prompt
    parts: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    for item in images:
        url = _data_url(item)
        if not url:
            continue
        parts.append({"type": "image_url", "image_url": {"url": url}})
    if len(parts) == 1:
        return prompt
    return parts
