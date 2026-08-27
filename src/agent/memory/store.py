from __future__ import annotations

from sqlalchemy import String, Text, select
from sqlalchemy.orm import Mapped, mapped_column

from agent.db import Base, get_db, get_engine, utcnow
from datetime import datetime


class MemoryFact(Base):
    __tablename__ = "memory_facts"

    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)


def remember(key: str, value: str) -> str:
    key = key.strip()[:120]
    value = value.strip()
    if not key or not value:
        return "key and value are required"
    get_engine()
    db = next(get_db())
    try:
        row = db.get(MemoryFact, key)
        if row:
            row.value = value
            row.updated_at = utcnow()
        else:
            db.add(MemoryFact(key=key, value=value, updated_at=utcnow()))
        db.commit()
        return f"Remembered {key}."
    finally:
        db.close()


def forget(key: str) -> str:
    get_engine()
    db = next(get_db())
    try:
        row = db.get(MemoryFact, key.strip())
        if not row:
            return f"No fact named {key}."
        db.delete(row)
        db.commit()
        return f"Forgot {key}."
    finally:
        db.close()


def list_facts() -> list[MemoryFact]:
    get_engine()
    db = next(get_db())
    try:
        return list(db.scalars(select(MemoryFact).order_by(MemoryFact.key)))
    finally:
        db.close()


def profile_prompt() -> str:
    facts = list_facts()
    if not facts:
        return ""
    lines = ["Known facts about the user:"]
    for fact in facts:
        lines.append(f"- {fact.key}: {fact.value}")
    return "\n".join(lines)
