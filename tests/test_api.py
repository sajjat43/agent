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


def test_resolve_chat_model_prefers_requested():
    from agent.llm import resolve_chat_model

    available = ["nomic-embed-text:latest", "qwen3:4b", "qwen3-coder:30b"]
    assert resolve_chat_model("qwen3-coder:30b", available, "qwen3:4b") == "qwen3-coder:30b"
    assert resolve_chat_model("qwen3:4b", available, "qwen3-coder:30b") == "qwen3:4b"
    assert resolve_chat_model("nomic-embed-text", available, "qwen3:4b") == "qwen3:4b"
    assert resolve_chat_model(None, available, "qwen3:4b") == "qwen3:4b"
