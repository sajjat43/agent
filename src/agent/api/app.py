from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from agent import PHASE, __version__
from agent.api.routes import router
from agent.config import ROOT, get_settings
from agent.db import get_engine


def create_app() -> FastAPI:
    get_engine()
    try:
        from agent.rag.ingest import ingest_vault

        ingest_vault()
    except Exception:
        pass
    settings = get_settings()
    app = FastAPI(
        title="Personal Agent",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            f"http://{settings.agent_host}:5173",
            "http://127.0.0.1:5173",
            "http://localhost:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)

    dist = ROOT / "apps" / "web" / "dist"
    if dist.exists():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")

    @app.get("/api/version")
    def version():
        return {"version": __version__, "phase": PHASE}

    return app


app = create_app()
