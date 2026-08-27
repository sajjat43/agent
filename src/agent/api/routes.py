from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncIterator

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from agent import PHASE
from agent.config import get_settings
from agent.core.loop import run_agent
from agent.db import Conversation, Message, get_db, utcnow
from agent.llm import chat_models, probe_llm
from agent.memory.store import forget, list_facts, remember
from agent.playbooks import public_catalog, resolve as resolve_playbooks
from agent.rag.ingest import ingest_path, ingest_vault, list_chunks
from agent.security.paths import vault_root
from agent.voice import mac as voice

router = APIRouter(prefix="/api")


class ConversationOut(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    preview: str = ""


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    created_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class RenameIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ChatIn(BaseModel):
    content: str = Field(min_length=1, max_length=32000)
    model: str | None = Field(default=None, max_length=120)
    playbooks: list[str] = Field(default_factory=list)


class RememberIn(BaseModel):
    key: str
    value: str


class SpeakIn(BaseModel):
    text: str


def _preview(conversation: Conversation) -> str:
    for message in conversation.messages:
        if message.role == "user" and message.content.strip():
            text = message.content.strip().replace("\n", " ")
            return text[:80]
    return ""


def _to_out(conversation: Conversation) -> ConversationOut:
    return ConversationOut(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        preview=_preview(conversation),
    )


@router.get("/health")
async def health():
    status = await probe_llm()
    chunks = list_chunks()
    return {
        "ok": True,
        "phase": PHASE,
        "llm": {
            "reachable": status.reachable,
            "base_url": status.base_url,
            "backend": status.backend,
            "model": status.model,
            "models": status.models,
            "chat_models": chat_models(status.models),
            "error": status.error,
        },
        "capabilities": {
            "rag": True,
            "memory": True,
            "tools": True,
            "code": True,
            "search": True,
            "voice_tts": voice.tts_available(),
            "voice_stt": voice.stt_available(),
            "documents": len(chunks),
            "playbooks": public_catalog(),
        },
    }


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .order_by(Conversation.updated_at.desc())
    ).all()
    return [_to_out(row) for row in rows]


@router.post("/conversations", response_model=ConversationOut, status_code=201)
def create_conversation(db: Session = Depends(get_db)):
    now = utcnow()
    row = Conversation(
        id=str(uuid.uuid4()),
        title="New chat",
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _to_out(row)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: str, db: Session = Depends(get_db)):
    row = db.scalar(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return ConversationDetail(
        **_to_out(row).model_dump(),
        messages=[
            MessageOut(
                id=message.id,
                role=message.role,
                content=message.content,
                created_at=message.created_at,
            )
            for message in row.messages
        ],
    )


@router.patch("/conversations/{conversation_id}", response_model=ConversationOut)
def rename_conversation(
    conversation_id: str,
    body: RenameIn,
    db: Session = Depends(get_db),
):
    row = db.get(Conversation, conversation_id)
    if not row:
        raise HTTPException(status_code=404, detail="Conversation not found")
    row.title = body.title.strip()
    row.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return _to_out(row)


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: str, db: Session = Depends(get_db)):
    row = db.get(Conversation, conversation_id)
    if not row:
        raise HTTPException(status_code=404, detail="Conversation not found")
    db.delete(row)
    db.commit()
    return None


def _title_from(text: str) -> str:
    cleaned = " ".join(text.strip().split())
    if len(cleaned) <= 48:
        return cleaned or "New chat"
    return cleaned[:48].rstrip() + "…"


async def _chat_events(
    conversation_id: str,
    user_text: str,
    db: Session,
    model: str | None = None,
    playbooks: list[str] | None = None,
) -> AsyncIterator[str]:
    row = db.scalar(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id)
    )
    if not row:
        yield _sse({"type": "error", "message": "Conversation not found"})
        return

    playbook_ids, llm_text = resolve_playbooks(playbooks, user_text)

    user_message = Message(
        id=str(uuid.uuid4()),
        conversation_id=row.id,
        role="user",
        content=user_text,
        created_at=utcnow(),
    )
    db.add(user_message)
    if row.title == "New chat":
        row.title = _title_from(user_text)
    row.updated_at = utcnow()
    db.commit()

    yield _sse(
        {
            "type": "user",
            "id": user_message.id,
            "content": user_message.content,
            "created_at": user_message.created_at.isoformat(),
            "title": row.title,
        }
    )

    status = await probe_llm()
    if not status.reachable or not status.model:
        message = status.error or (
            "No local model is loaded. Start Ollama or llama-server, then retry."
        )
        yield _sse({"type": "error", "message": message})
        return

    history: list[dict[str, str]] = []
    for existing in row.messages:
        if existing.id == user_message.id:
            continue
        if existing.role in {"user", "assistant"} and existing.content:
            history.append({"role": existing.role, "content": existing.content})

    assistant_id = str(uuid.uuid4())
    yield _sse({"type": "assistant_start", "id": assistant_id})

    settings = get_settings()
    final = ""
    model_used = status.model
    try:
        async for event in run_agent(
            user_text=llm_text,
            history=history,
            status=status,
            api_key=settings.llm_api_key,
            model=model,
            playbooks=playbook_ids,
        ):
            kind = event.get("type")
            if kind == "tool":
                yield _sse(
                    {
                        "type": "tool",
                        "name": event.get("name"),
                        "detail": event.get("detail"),
                    }
                )
            elif kind == "tool_result":
                yield _sse(
                    {
                        "type": "tool_result",
                        "name": event.get("name"),
                        "detail": event.get("detail"),
                    }
                )
            elif kind == "token":
                yield _sse({"type": "token", "content": event.get("content") or ""})
            elif kind == "final":
                final = event.get("content") or ""
                model_used = event.get("model") or model_used
    except Exception as exc:  # noqa: BLE001
        yield _sse({"type": "error", "message": str(exc)})
        return

    assistant = Message(
        id=assistant_id,
        conversation_id=row.id,
        role="assistant",
        content=final,
        created_at=datetime.now(timezone.utc),
    )
    db.add(assistant)
    row.updated_at = utcnow()
    db.commit()
    yield _sse(
        {
            "type": "done",
            "id": assistant_id,
            "content": final,
            "model": model_used,
        }
    )


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("/conversations/{conversation_id}/messages")
async def send_message(
    conversation_id: str,
    body: ChatIn,
    db: Session = Depends(get_db),
):
    return StreamingResponse(
        _chat_events(conversation_id, body.content.strip(), db, body.model, body.playbooks),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/rag/ingest")
def rag_ingest():
    return ingest_vault()


@router.post("/rag/upload")
async def rag_upload(file: UploadFile = File(...)):
    name = Path(file.filename or "upload.txt").name
    dest = vault_root() / name
    dest.write_bytes(await file.read())
    chunks = ingest_path(dest)
    return {"path": str(dest), "chunks": chunks}


@router.get("/memory")
def memory_list():
    return [{"key": row.key, "value": row.value} for row in list_facts()]


@router.post("/memory")
def memory_put(body: RememberIn):
    return {"ok": True, "message": remember(body.key, body.value)}


@router.delete("/memory/{key}")
def memory_delete(key: str):
    return {"ok": True, "message": forget(key)}


@router.post("/voice/speak")
def voice_speak(body: SpeakIn):
    try:
        return {"ok": True, "message": voice.speak(body.text)}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=501, detail=str(exc)) from exc


@router.post("/voice/transcribe")
async def voice_transcribe(file: UploadFile = File(...)):
    payload = await file.read()
    suffix = Path(file.filename or "audio.webm").suffix or ".webm"
    try:
        text = voice.transcribe(payload, suffix=suffix)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    return {"text": text}
