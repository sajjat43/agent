from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

import httpx

from agent.config import configured_model_ids, get_settings

PROBE_URLS = (
    "http://127.0.0.1:11434/v1",  # Ollama
    "http://127.0.0.1:8080/v1",  # llama.cpp llama-server / mlx-lm
    "http://127.0.0.1:1234/v1",  # LM Studio
)


def _local_async_client(**kwargs: Any) -> httpx.AsyncClient:
    # Cursor/IDE HTTP_PROXY would otherwise intercept 127.0.0.1 and hide Ollama.
    kwargs.setdefault("trust_env", False)
    return httpx.AsyncClient(**kwargs)


def _local_client(**kwargs: Any) -> httpx.Client:
    kwargs.setdefault("trust_env", False)
    return httpx.Client(**kwargs)


@dataclass
class LLMStatus:
    reachable: bool
    base_url: str
    model: str
    models: list[str] = field(default_factory=list)
    backend: str = "unknown"
    error: str | None = None


def _backend_name(base_url: str) -> str:
    if ":11434" in base_url:
        return "ollama"
    if ":1234" in base_url:
        return "lmstudio"
    if ":8080" in base_url:
        return "llama.cpp / mlx"
    return "openai-compatible"


async def _list_models(client: httpx.AsyncClient, base_url: str) -> list[str]:
    response = await client.get(f"{base_url.rstrip('/')}/models")
    response.raise_for_status()
    payload = response.json()
    data = payload.get("data") or []
    names = []
    for item in data:
        name = item.get("id") or item.get("name")
        if name:
            names.append(name)
    return names


def is_chat_model(name: str) -> bool:
    lowered = name.lower()
    return "embed" not in lowered and "whisper" not in lowered


def chat_models(names: list[str]) -> list[str]:
    return [name for name in names if is_chat_model(name)]


def resolve_chat_model(requested: str | None, available: list[str], fallback: str) -> str:
    chats = chat_models(available) or available
    wanted = (requested or "").strip()
    if not wanted:
        return fallback or (chats[0] if chats else "")
    if not is_chat_model(wanted):
        return fallback or (chats[0] if chats else wanted)
    if wanted in available:
        return wanted
    stem = wanted.removesuffix(":latest")
    for name in available:
        if name.removesuffix(":latest") == stem:
            return name
    return wanted


def _pick_model(available: list[str], preferred: str) -> str:
    if preferred and (not available or preferred in available):
        return preferred
    configured = configured_model_ids()
    for candidate in configured:
        if candidate in available:
            return candidate
    # Prefer instruct / chat-sized names over embedding models.
    for name in available:
        lowered = name.lower()
        if "embed" in lowered or "whisper" in lowered:
            continue
        return name
    return preferred or (available[0] if available else "")


async def probe_llm() -> LLMStatus:
    settings = get_settings()
    candidates = []
    if settings.llm_base_url.strip():
        candidates.append(settings.llm_base_url.strip().rstrip("/"))
    else:
        candidates.extend(PROBE_URLS)

    errors: list[str] = []
    async with _local_async_client(timeout=httpx.Timeout(3.0, connect=1.5)) as client:
        for base in candidates:
            try:
                models = await _list_models(client, base)
                if not models:
                    return LLMStatus(
                        reachable=False,
                        base_url=base,
                        model="",
                        backend=_backend_name(base),
                        error=(
                            f"{base} is running but has no chat models. "
                            "Run `ollama pull qwen3:8b` or `ollama pull qwen3:4b`."
                        ),
                    )
                model = _pick_model(models, settings.llm_model.strip())
                if not model:
                    errors.append(f"{base} listed models but none are usable for chat.")
                    continue
                return LLMStatus(
                    reachable=True,
                    base_url=base,
                    model=model,
                    models=models,
                    backend=_backend_name(base),
                )
            except Exception as exc:  # noqa: BLE001 — probe every candidate
                errors.append(f"{base}: {exc}")
                continue

    return LLMStatus(
        reachable=False,
        base_url=candidates[0] if candidates else "",
        model=settings.llm_model.strip(),
        error="; ".join(errors) or "No local OpenAI-compatible server responded.",
    )


def _delta_text(chunk: dict[str, Any]) -> str:
    choices = chunk.get("choices") or []
    if not choices:
        return ""
    delta = choices[0].get("delta") or {}
    content = delta.get("content")
    if isinstance(content, str):
        return content
    # Some servers send the full message on the last chunk.
    message = choices[0].get("message") or {}
    fallback = message.get("content")
    return fallback if isinstance(fallback, str) else ""


async def stream_chat(
    *,
    messages: list[dict[str, str]],
    base_url: str,
    model: str,
    api_key: str,
) -> AsyncIterator[str]:
    headers = {
        "Authorization": f"Bearer {api_key or 'local'}",
        "Content-Type": "application/json",
    }
    body = {
        "model": model,
        "messages": messages,
        "stream": True,
        "temperature": 0.7,
    }
    url = f"{base_url.rstrip('/')}/chat/completions"
    timeout = httpx.Timeout(None, connect=5.0)
    async with _local_async_client(timeout=timeout) as client:
        async with client.stream("POST", url, headers=headers, json=body) as response:
            if response.status_code >= 400:
                error_body = (await response.aread()).decode("utf-8", errors="replace")
                raise RuntimeError(
                    f"LLM HTTP {response.status_code} from {url}: {error_body[:500]}"
                )
            async for line in response.aiter_lines():
                if not line:
                    continue
                if line.startswith(":"):
                    continue
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                try:
                    chunk = json.loads(payload)
                except json.JSONDecodeError:
                    continue
                text = _delta_text(chunk)
                if text:
                    yield text


async def complete_chat(
    *,
    messages: list[dict],
    base_url: str,
    model: str,
    api_key: str,
    tools: list[dict] | None = None,
) -> dict:
    headers = {
        "Authorization": f"Bearer {api_key or 'local'}",
        "Content-Type": "application/json",
    }
    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": False,
        "temperature": 0.4,
    }
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    if _messages_have_images(messages) and ":11434" in base_url:
        return await _complete_ollama_native(
            messages=messages,
            base_url=base_url,
            model=model,
        )
    url = f"{base_url.rstrip('/')}/chat/completions"
    async with _local_async_client(timeout=httpx.Timeout(180.0, connect=5.0)) as client:
        response = await client.post(url, headers=headers, json=body)
        if response.status_code >= 400:
            raise RuntimeError(
                f"LLM HTTP {response.status_code} from {url}: {response.text[:500]}"
            )
        payload = response.json()
    choices = payload.get("choices") or []
    if not choices:
        return {"role": "assistant", "content": ""}
    message = choices[0].get("message") or {}
    return {
        "role": message.get("role") or "assistant",
        "content": message.get("content") or "",
        "tool_calls": message.get("tool_calls") or [],
    }


def embed_texts_sync(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    settings = get_settings()
    from agent.config import load_yaml

    model = (load_yaml("tools.yaml").get("embed_model") or "nomic-embed-text").strip()
    base = settings.llm_base_url.strip().rstrip("/") or "http://127.0.0.1:11434/v1"
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key or 'local'}",
        "Content-Type": "application/json",
    }
    with _local_client(timeout=60.0) as client:
        response = client.post(
            f"{base}/embeddings",
            headers=headers,
            json={"model": model, "input": texts},
        )
        response.raise_for_status()
        data = response.json().get("data") or []
    vectors = [item.get("embedding") for item in sorted(data, key=lambda row: row.get("index", 0))]
    if len(vectors) != len(texts) or any(item is None for item in vectors):
        raise RuntimeError("Embedding model returned an unexpected payload.")
    return vectors


def _messages_have_images(messages: list[dict]) -> bool:
    for item in messages:
        content = item.get("content")
        if item.get("images"):
            return True
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "image_url":
                    return True
    return False


def _openai_to_ollama_messages(messages: list[dict]) -> list[dict]:
    converted: list[dict[str, Any]] = []
    for item in messages:
        role = item.get("role") or "user"
        content = item.get("content")
        if isinstance(content, list):
            texts: list[str] = []
            images: list[str] = []
            for part in content:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "text":
                    texts.append(str(part.get("text") or ""))
                elif part.get("type") == "image_url":
                    raw = part.get("image_url")
                    url = raw.get("url") if isinstance(raw, dict) else str(raw or "")
                    if "base64," in url:
                        images.append(url.split("base64,", 1)[1])
                    elif url:
                        images.append(url.split(",", 1)[-1] if url.startswith("data:") else url)
            row: dict[str, Any] = {
                "role": role,
                "content": "\n".join(part for part in texts if part).strip(),
            }
            if images:
                row["images"] = images
            converted.append(row)
            continue
        converted.append({"role": role, "content": content if isinstance(content, str) else ""})
    return converted


async def _complete_ollama_native(*, messages: list[dict], base_url: str, model: str) -> dict:
    root = base_url.rstrip("/").removesuffix("/v1")
    url = f"{root}/api/chat"
    body = {
        "model": model,
        "messages": _openai_to_ollama_messages(messages),
        "stream": False,
        "options": {"temperature": 0.4, "num_ctx": 16384},
    }
    async with _local_async_client(timeout=httpx.Timeout(300.0, connect=5.0)) as client:
        response = await client.post(url, json=body)
        if response.status_code >= 400:
            raise RuntimeError(
                f"LLM HTTP {response.status_code} from {url}: {response.text[:500]}"
            )
        payload = response.json()
    message = payload.get("message") or {}
    return {
        "role": message.get("role") or "assistant",
        "content": message.get("content") or "",
        "tool_calls": message.get("tool_calls") or [],
    }


def pick_coding_model(available: list[str], fallback: str) -> str:
    for name in available:
        lowered = name.lower()
        if "coder" in lowered or "code" in lowered:
            return name
    return fallback
