from __future__ import annotations

import json
from typing import Any, Callable

from agent.memory.store import forget, list_facts, remember
from agent.memory.window import recall_episodes
from agent.playbooks import load_text, known_ids
from agent.rag.retrieve import format_citations, retrieve
from agent.tools import code, files, search

ToolFn = Callable[..., str]


def _ok(fn: Callable[..., str]) -> Callable[..., str]:
    def wrapped(**kwargs: Any) -> str:
        try:
            return fn(**kwargs)
        except Exception as exc:  # noqa: BLE001
            return f"Tool error: {exc}"

    return wrapped


def _facts() -> str:
    rows = list_facts()
    if not rows:
        return "No stored facts."
    return "\n".join(f"- {row.key}: {row.value}" for row in rows)


def _retrieve(query: str, k: int = 5) -> str:
    return format_citations(retrieve(query, k=k))


def _load_playbook(playbook_id: str) -> str:
    return load_text(playbook_id)


TOOLS: dict[str, ToolFn] = {
    "retrieve_documents": _ok(_retrieve),
    "load_playbook": _ok(_load_playbook),
    "remember": _ok(remember),
    "forget": _ok(forget),
    "recall_facts": _ok(_facts),
    "recall_episodes": _ok(recall_episodes),
    "list_files": _ok(files.list_files),
    "read_file": _ok(files.read_file),
    "write_file": _ok(files.write_file),
    "delete_file": _ok(files.delete_file),
    "run_python": _ok(code.run_python),
    "run_command": _ok(code.run_command),
    "web_search": _ok(search.web_search),
}


SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "retrieve_documents",
            "description": "Search the user's local document vault with RAG. Use for questions about their files.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}, "k": {"type": "integer"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "load_playbook",
            "description": (
                "Load a named local playbook's full rules. "
                f"Known ids: {', '.join(sorted(known_ids())) or 'none'}. "
                "Use only when the user attached or named a playbook."
            ),
            "parameters": {
                "type": "object",
                "properties": {"playbook_id": {"type": "string"}},
                "required": ["playbook_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remember",
            "description": "Store a durable fact about the user.",
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {"type": "string"},
                    "value": {"type": "string"},
                },
                "required": ["key", "value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "forget",
            "description": "Delete a stored fact by key.",
            "parameters": {
                "type": "object",
                "properties": {"key": {"type": "string"}},
                "required": ["key"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recall_facts",
            "description": "List long-term profile facts.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recall_episodes",
            "description": "Search previous conversation episodes.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files in the coding workspace (data/workspace) or vault.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file in the sandbox.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a file in data/workspace. After writing HTML/CSS/JSX, the chat will show the source as a code block for Copy and Preview.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_file",
            "description": "Delete a file in the sandbox.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": "Run Python in the workspace. Pass either a code string or a path to a .py file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {"type": "string"},
                    "path": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Run an allowlisted command in data/workspace (python, pytest, git, npm, ls, …).",
            "parameters": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web when local files are not enough. Needs network.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
]


def dispatch(name: str, arguments: dict[str, Any] | str) -> str:
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments or "{}")
        except json.JSONDecodeError:
            arguments = {}
    fn = TOOLS.get(name)
    if not fn:
        return f"Unknown tool: {name}"
    return fn(**(arguments or {}))
