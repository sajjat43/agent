from __future__ import annotations

import uuid

from agent.memory.store import profile_prompt


def window_messages(messages: list[dict], limit: int = 16) -> list[dict]:
    keep = [item for item in messages if item.get("role") in {"user", "assistant", "tool"}]
    return keep[-limit:]


def memory_system_block() -> str:
    return profile_prompt()


def record_episode(user_text: str, assistant_text: str) -> None:
    blob = f"User: {user_text.strip()}\nAssistant: {assistant_text.strip()}".strip()
    if len(blob) < 40:
        return
    try:
        from agent.llm import embed_texts_sync
        from agent.rag.vectors import upsert_episode

        vector = embed_texts_sync([blob])[0]
        upsert_episode(str(uuid.uuid4()), blob, vector)
    except Exception:
        return


def recall_episodes(query: str, k: int = 3) -> str:
    try:
        from agent.llm import embed_texts_sync
        from agent.rag.vectors import search_episodes

        vector = embed_texts_sync([query])[0]
        hits = search_episodes(vector, k=k)
        if not hits:
            return "No long-term episodes matched."
        return "\n\n".join(hit.get("text", "") for hit in hits if hit.get("text"))
    except Exception:
        return "Episode memory is not available yet (needs the embedding model)."
