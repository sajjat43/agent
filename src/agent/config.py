from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
CONFIGS = ROOT / "configs"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    agent_host: str = "127.0.0.1"
    agent_port: int = 8000
    llm_base_url: str = ""
    llm_api_key: str = "local"
    llm_model: str = ""
    database_url: str = "sqlite:///data/sqlite/agent.db"

    @property
    def sqlite_path(self) -> Path:
        raw = self.database_url.removeprefix("sqlite:///")
        path = Path(raw)
        if not path.is_absolute():
            path = ROOT / path
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()


def load_yaml(name: str) -> dict:
    path = CONFIGS / name
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def system_prompt() -> str:
    app = load_yaml("app.yaml")
    return (app.get("system_prompt") or "").strip()


def configured_model_ids() -> list[str]:
    data = load_yaml("models.yaml")
    models = data.get("models") or {}
    ids = []
    for spec in models.values():
        if not isinstance(spec, dict):
            continue
        served = spec.get("served_id")
        if served:
            ids.append(served)
    default = data.get("default") or ""
    if default and default not in ids:
        ids.insert(0, default)
    return ids
