from __future__ import annotations

from agent.config import load_yaml


def web_search(query: str, max_results: int = 5) -> str:
    query = (query or "").strip()
    if not query:
        return "Empty query."
    searx = (load_yaml("tools.yaml").get("searxng_url") or "").rstrip("/")
    if searx:
        try:
            return _searx(searx, query, max_results)
        except Exception as exc:  # noqa: BLE001
            fallback = f"SearXNG failed ({exc}). Trying DuckDuckGo.\n"
        else:
            fallback = ""
    else:
        fallback = ""
    try:
        from ddgs import DDGS

        rows = DDGS().text(query, max_results=max_results)
        if not rows:
            return fallback + "No search results."
        lines = []
        for row in rows:
            title = row.get("title") or ""
            href = row.get("href") or row.get("url") or ""
            body = row.get("body") or ""
            lines.append(f"- {title}\n  {href}\n  {body}")
        return fallback + "\n".join(lines)
    except Exception as exc:  # noqa: BLE001
        return fallback + f"Web search failed: {exc}"


def _searx(base: str, query: str, max_results: int) -> str:
    import httpx

    response = httpx.get(
        f"{base}/search",
        params={"q": query, "format": "json"},
        timeout=12.0,
    )
    response.raise_for_status()
    results = (response.json().get("results") or [])[:max_results]
    if not results:
        raise RuntimeError("empty result set")
    lines = []
    for row in results:
        lines.append(
            f"- {row.get('title')}\n  {row.get('url')}\n  {row.get('content') or ''}"
        )
    return "\n".join(lines)
