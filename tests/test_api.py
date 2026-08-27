from agent.rag.chunk import chunk_text
from agent.security.paths import resolve_in_sandbox
from agent.tools.code import run_python


def test_health_reports_current_phase():
    from fastapi.testclient import TestClient
    from agent.api.app import create_app

    app = create_app()
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["phase"] == 7
    assert body["capabilities"]["code"] is True
    ids = {item["id"] for item in body["capabilities"]["playbooks"]}
    assert ids == {
        "fullstack-agent-playbook",
        "brainstorming-solution-architect",
        "mobile-agent-playbook",
    }


def test_conversation_crud_without_llm():
    from fastapi.testclient import TestClient
    from agent.api.app import create_app

    app = create_app()
    with TestClient(app) as client:
        created = client.post("/api/conversations")
        assert created.status_code == 201
        conv_id = created.json()["id"]

        listed = client.get("/api/conversations")
        assert listed.status_code == 200
        assert any(item["id"] == conv_id for item in listed.json())

        renamed = client.patch(
            f"/api/conversations/{conv_id}",
            json={"title": "Kitchen notes"},
        )
        assert renamed.json()["title"] == "Kitchen notes"

        detail = client.get(f"/api/conversations/{conv_id}")
        assert detail.status_code == 200
        assert detail.json()["messages"] == []

        deleted = client.delete(f"/api/conversations/{conv_id}")
        assert deleted.status_code == 204
        missing = client.get(f"/api/conversations/{conv_id}")
        assert missing.status_code == 404


def test_chunks_split_paragraphs():
    chunks = chunk_text("Hello world.\n\n" + ("More text. " * 80))
    assert len(chunks) >= 1
    assert all(chunk.strip() for chunk in chunks)


def test_sandbox_maps_workspace_prefix():
    path = resolve_in_sandbox("data/workspace/hello_agent.py")
    from agent.security.paths import workspace_root

    assert path == workspace_root() / "hello_agent.py"
    try:
        resolve_in_sandbox("../../.env")
        assert False, "should have blocked"
    except PermissionError:
        pass


def test_run_python_in_workspace():
    output = run_python(code="print(21 * 2)")
    assert "42" in output


def test_explicit_model_not_replaced_by_coder(monkeypatch):
    import asyncio

    from agent.core.loop import run_agent
    from agent.llm import LLMStatus

    used: dict[str, str] = {}

    async def fake_complete_chat(**kwargs):
        used["model"] = kwargs["model"]
        return {"role": "assistant", "content": "ok", "tool_calls": []}

    monkeypatch.setattr("agent.core.loop.complete_chat", fake_complete_chat)
    monkeypatch.setattr("agent.core.loop.record_episode", lambda *_args, **_kwargs: None)

    status = LLMStatus(
        reachable=True,
        base_url="http://127.0.0.1:11434/v1",
        model="qwen3:4b",
        models=["qwen3:4b", "qwen3-coder:30b"],
        backend="ollama",
    )

    async def collect():
        events = []
        async for event in run_agent(
            user_text="write a python script and run it",
            history=[],
            status=status,
            api_key="local",
            model="qwen3:4b",
        ):
            events.append(event)
        return events

    events = asyncio.run(collect())
    assert used["model"] == "qwen3:4b"
    assert any(event.get("type") == "final" and event.get("model") == "qwen3:4b" for event in events)


def test_resolve_chat_model_prefers_requested():
    from agent.llm import resolve_chat_model

    available = ["nomic-embed-text:latest", "qwen3:4b", "qwen3-coder:30b"]
    assert resolve_chat_model("qwen3-coder:30b", available, "qwen3:4b") == "qwen3-coder:30b"
    assert resolve_chat_model("qwen3:4b", available, "qwen3-coder:30b") == "qwen3:4b"
    assert resolve_chat_model("nomic-embed-text", available, "qwen3:4b") == "qwen3:4b"
    assert resolve_chat_model(None, available, "qwen3:4b") == "qwen3:4b"


def test_merge_written_sources_adds_html_fence():
    from agent.core.echo import merge_written_sources

    reply = "Wrote a search button."
    files = [("data/workspace/search-button.html", "<button>Search</button>")]
    merged = merge_written_sources(reply, files)
    assert "```html" in merged
    assert "<button>Search</button>" in merged
    assert merge_written_sources(merged, files) == merged


def test_read_image_does_not_fail():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from agent.rag.readers import read_document

    with TemporaryDirectory() as folder:
        image = Path(folder) / "shot.png"
        image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 24)
        text = read_document(image)
        assert "shot.png" in text
        assert "Image" in text


def test_vision_helpers_and_chat_image_roundtrip():
    import base64

    from fastapi.testclient import TestClient

    from agent.api.app import create_app
    from agent.vision import (
        is_vision_model,
        multimodal_user_content,
        resolve_vision_model,
        save_chat_images,
        vision_models,
    )

    assert is_vision_model("qwen2.5vl:3b")
    assert not is_vision_model("qwen3:4b")
    assert not is_vision_model("qwen3-coder:30b")
    assert resolve_vision_model("qwen3:4b", ["qwen3:4b", "qwen2.5vl:3b"], "qwen3:4b") == "qwen2.5vl:3b"
    assert vision_models(["qwen3:4b", "qwen2.5vl:3b"]) == ["qwen2.5vl:3b"]

    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
    saved = save_chat_images(
        [{"name": "shot.png", "mime": "image/png", "data": base64.b64encode(png).decode("ascii")}]
    )
    try:
        content = multimodal_user_content("what is this?", saved)
        assert isinstance(content, list)
        assert content[0]["text"] == "what is this?"
        assert content[1]["type"] == "image_url"

        from agent.core.loop import build_system

        vision_prompt = build_system("what is this?", ["mobile-agent-playbook"], has_images=True)
        assert "attached image" in vision_prompt.lower() or "Look at the image" in vision_prompt
        assert "PLAYBOOK" not in vision_prompt

        app = create_app()
        with TestClient(app) as client:
            listed = client.get(f"/api/attachments/{saved[0]['id']}")
            assert listed.status_code == 200
            created = client.post("/api/conversations")
            conv_id = created.json()["id"]
            rejected = client.post(
                f"/api/conversations/{conv_id}/messages",
                json={"content": ""},
            )
            assert rejected.status_code == 422
    finally:
        from agent.vision import attachments_root

        (attachments_root() / saved[0]["id"]).unlink(missing_ok=True)


def test_upload_png_does_not_500():
    from io import BytesIO

    from fastapi.testclient import TestClient

    from agent.api.app import create_app
    from agent.security.paths import vault_root

    dest = vault_root() / "pytest-upload.png"
    app = create_app()
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/rag/upload",
                files={"file": ("pytest-upload.png", BytesIO(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16), "image/png")},
            )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["name"] == "pytest-upload.png"
        assert body["chunks"] >= 1
    finally:
        dest.unlink(missing_ok=True)


def test_playbook_slash_and_catalog():
    from agent.playbooks import load_text, parse_slash, resolve

    ids, rest = parse_slash("/fullstack-agent-playbook design the API")
    assert ids == ["fullstack-agent-playbook"]
    assert rest == "design the API"

    merged, cleaned = resolve(["mobile-agent-playbook"], "/brainstorming-solution-architect pick a stack")
    assert merged == ["mobile-agent-playbook", "brainstorming-solution-architect"]
    assert cleaned == "pick a stack"

    ignored, original = parse_slash("/not-a-playbook hello")
    assert ignored == []
    assert original.startswith("/not-a-playbook")

    text = load_text("fullstack-agent-playbook")
    assert "No hardcoded intelligence" in text
    assert "HTTP API" in text
