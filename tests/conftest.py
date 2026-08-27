from __future__ import annotations

import pytest

from agent.config import get_settings
import agent.db as dbmod
from agent.db import Base, get_engine


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    get_settings.cache_clear()
    dbmod._engine = None
    dbmod.SessionLocal = None
    get_engine()
    Base.metadata.create_all(dbmod._engine)
    yield
    get_settings.cache_clear()
    dbmod._engine = None
    dbmod.SessionLocal = None
