# Personal Agent

Local-first personal AI for Apple Silicon. Phases 1–7 are in this repo: chat, RAG, memory, tools, coding, optional voice, and a localhost security baseline.

## Run

```bash
./scripts/setup.sh
ollama serve
ollama pull qwen3:4b            # or qwen3:8b / qwen3:14b / qwen3:30b
ollama pull nomic-embed-text    # embeddings for RAG
npm run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). API: [http://127.0.0.1:8000/api/docs](http://127.0.0.1:8000/api/docs).

Everything binds to `127.0.0.1`. Chat, memory, and documents stay on disk under `data/` (gitignored databases).

## Coding with the agent

The sandbox is `data/workspace`. Ask the chat things like:

- Write a script that prints the first 20 Fibonacci numbers and run it.
- Add pytest tests for `fib.py` and run them.

It will `write_file` then `run_python` / `pytest`. Paths outside `data/workspace` and `data/vault` are blocked. `.env` and `.venv` are blocked.

## Documents (RAG)

Drop files in `data/vault` (Markdown, text, Python, PDF) and click **Index vault**, or use **Add document**. Retrieval is a tool the model calls, with file-path citations.

## Memory

Ask it to remember durable facts (`remember`). Profile facts live in SQLite; notable chats can be stored as vector episodes.

## Voice

**Speak** uses macOS `say`. Speech-to-text is optional: `pip install mlx-whisper`.

## Backup

```bash
./scripts/backup.sh
```

Writes a timestamped archive to `~/AgentBackups`.
# agent
