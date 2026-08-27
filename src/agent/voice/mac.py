from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path


def tts_available() -> bool:
    return shutil.which("say") is not None


def stt_available() -> bool:
    try:
        import mlx_whisper  # noqa: F401

        return True
    except Exception:
        return False


def speak(text: str) -> str:
    text = (text or "").strip()
    if not text:
        return "Nothing to speak."
    if not tts_available():
        raise RuntimeError("macOS `say` is not available.")
    subprocess.run(["say", "-r", "190", text[:1500]], check=False, timeout=60)
    return "Spoken."


def transcribe(audio_bytes: bytes, suffix: str = ".webm") -> str:
    try:
        import mlx_whisper
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "Speech-to-text needs mlx-whisper. Install with: pip install mlx-whisper"
        ) from exc
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
        handle.write(audio_bytes)
        path = handle.name
    try:
        result = mlx_whisper.transcribe(path, path_or_hf_repo="mlx-community/whisper-large-v3-turbo")
        return (result.get("text") or "").strip()
    finally:
        Path(path).unlink(missing_ok=True)
