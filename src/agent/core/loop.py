from __future__ import annotations

from typing import Any, AsyncIterator

from agent.config import load_yaml, system_prompt
from agent.llm import LLMStatus, complete_chat, resolve_chat_model
from agent.memory.window import memory_system_block, record_episode, window_messages
from agent.core.echo import merge_written_sources, written_frontend_file
from agent.playbooks import prompt_block, roster_prompt
from agent.tools.registry import SCHEMAS, dispatch

CODING_HINTS = (
    "code",
    "python",
    "script",
    "function",
    "class",
    "bug",
    "pytest",
    "implement",
    "refactor",
    "program",
    "write a",
    "fix",
    "compile",
    "module",
    "button",
    "design",
    "html",
    "css",
    "jsx",
)


def looks_like_coding(text: str) -> bool:
    lowered = text.lower()
    return any(hint in lowered for hint in CODING_HINTS)


def build_system(user_text: str, playbook_ids: list[str] | None = None) -> str:
    base = system_prompt()
    memory = memory_system_block()
    roster = roster_prompt()
    playbooks = prompt_block(playbook_ids or [])
    coding = ""
    if looks_like_coding(user_text):
        coding = (
            "This looks like a coding or UI task. Write files into data/workspace with "
            "write_file. After write_file, your visible reply MUST include the full source "
            "in a markdown fenced code block (```html, ```css, ```jsx, or ```python) so "
            "the user can Copy and Preview. Do not only describe the file. For Python, "
            "run it with run_python and fix errors."
        )
    parts = [part for part in (base, roster, playbooks, memory, coding) if part]
    return "\n\n".join(parts)


async def run_agent(
    *,
    user_text: str,
    history: list[dict[str, str]],
    status: LLMStatus,
    api_key: str,
    model: str | None = None,
    playbooks: list[str] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    cfg = load_yaml("tools.yaml")
    max_rounds = int(cfg.get("max_tool_rounds") or 12)
    # Honor the dropdown. Do not silently swap to a *coder* model.
    model = resolve_chat_model(model, status.models, status.model)

    messages: list[dict] = [{"role": "system", "content": build_system(user_text, playbooks)}]
    messages.extend(window_messages(history))
    messages.append({"role": "user", "content": user_text})

    final = ""
    written: list[tuple[str, str]] = []
    for _ in range(max_rounds):
        try:
            message = await complete_chat(
                messages=messages,
                base_url=status.base_url,
                model=model,
                api_key=api_key,
                tools=SCHEMAS,
            )
        except Exception as exc:
            if "tool" in str(exc).lower():
                message = await complete_chat(
                    messages=messages,
                    base_url=status.base_url,
                    model=model,
                    api_key=api_key,
                    tools=None,
                )
            else:
                raise RuntimeError(str(exc)) from exc
        tool_calls = message.get("tool_calls") or []
        if tool_calls:
            messages.append(
                {
                    "role": "assistant",
                    "content": message.get("content") or "",
                    "tool_calls": tool_calls,
                }
            )
            for call in tool_calls:
                function = call.get("function") or {}
                name = function.get("name") or "unknown"
                arguments = function.get("arguments") or "{}"
                yield {"type": "tool", "name": name, "detail": str(arguments)[:240]}
                if name == "write_file":
                    written_file = written_frontend_file(arguments)
                    if written_file:
                        written.append(written_file)
                result = dispatch(name, arguments)
                yield {"type": "tool_result", "name": name, "detail": result[:500]}
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.get("id") or name,
                        "content": result,
                    }
                )
            continue

        final = (message.get("content") or "").strip()
        break

    if not final:
        final = "I could not produce a reply. Try a smaller request, or check the model logs."
    final = merge_written_sources(final, written)

    for index in range(0, len(final), 24):
        yield {"type": "token", "content": final[index : index + 24]}
    yield {"type": "final", "content": final, "model": model}
    record_episode(user_text, final)
