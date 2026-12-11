"""Model discovery asks each provider which models the stored key can use."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from evalogy import discovery
from evalogy.api.app import create_app

SENTINEL = "sk-" + "S3NT1NEL" * 4


def _transport(handler):
    calls: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return handler(request)

    return httpx.MockTransport(record), calls


def test_anthropic_models_come_back_as_run_ids_newest_first_with_the_key_in_a_header():
    transport, calls = _transport(lambda request: httpx.Response(200, json={
        "data": [
            {"id": "claude-new", "display_name": "Claude New", "created_at": "2026-11-01T00:00:00Z"},
            {"id": "claude-old", "display_name": "Claude Old", "created_at": "2025-01-01T00:00:00Z"},
        ],
        "has_more": False,
    }))
    result = discovery.list_models("anthropic", env={"ANTHROPIC_API_KEY": SENTINEL}, transport=transport)
    assert result == {"provider": "anthropic", "error": None, "models": [
        {"id": "anthropic/claude-new", "label": "Claude New"},
        {"id": "anthropic/claude-old", "label": "Claude Old"},
    ]}
    assert calls[0].headers["x-api-key"] == SENTINEL
    assert SENTINEL not in str(calls[0].url)


def test_openai_drops_models_that_cannot_answer_a_chat_and_sorts_by_creation():
    transport, calls = _transport(lambda request: httpx.Response(200, json={"data": [
        {"id": "gpt-old", "created": 1},
        {"id": "text-embedding-3-large", "created": 5},
        {"id": "gpt-new", "created": 9},
        {"id": "whisper-1", "created": 3},
        {"id": "tts-1", "created": 4},
        {"id": "dall-e-3", "created": 6},
        {"id": "omni-moderation-latest", "created": 7},
    ]}))
    result = discovery.list_models("openai", env={"OPENAI_API_KEY": SENTINEL}, transport=transport)
    assert [model["id"] for model in result["models"]] == ["openai/gpt-new", "openai/gpt-old"]
    assert calls[0].headers["authorization"] == f"Bearer {SENTINEL}"


def test_google_keeps_only_generate_content_models_and_strips_the_name_prefix():
    transport, calls = _transport(lambda request: httpx.Response(200, json={"models": [
        {"name": "models/gemini-x", "displayName": "Gemini X", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/embed-y", "displayName": "Embed Y", "supportedGenerationMethods": ["embedContent"]},
    ]}))
    result = discovery.list_models("google", env={"GOOGLE_API_KEY": SENTINEL}, transport=transport)
    assert result["models"] == [{"id": "google/gemini-x", "label": "Gemini X"}]
    assert calls[0].headers["x-goog-api-key"] == SENTINEL
    assert SENTINEL not in str(calls[0].url)


def test_xai_models_use_the_prefix_inspect_ai_runs():
    transport, _ = _transport(lambda request: httpx.Response(200, json={"data": [{"id": "grok-9"}]}))
    result = discovery.list_models("xai", env={"XAI_API_KEY": SENTINEL}, transport=transport)
    assert result["models"] == [{"id": "grok/grok-9", "label": "grok-9"}]


@pytest.mark.parametrize(("provider", "env", "url", "prefix"), [
    ("ollama", {}, "http://localhost:11434/v1/models", "ollama/"),
    ("ollama", {"OLLAMA_BASE_URL": "http://box:11434/v1/"}, "http://box:11434/v1/models", "ollama/"),
    ("mlx", {"MLX_BASE_URL": "http://localhost:8090/v1", "MLX_API_KEY": "local"}, "http://localhost:8090/v1/models", "openai-api/mlx/"),
])
def test_local_servers_are_listed_from_their_openai_compatible_endpoint(provider, env, url, prefix):
    transport, calls = _transport(lambda request: httpx.Response(200, json={"data": [{"id": "qwen"}]}))
    result = discovery.list_models(provider, env=env, transport=transport)
    assert str(calls[0].url) == url
    assert result["models"] == [{"id": f"{prefix}qwen", "label": "qwen"}]


@pytest.mark.parametrize(("provider", "env", "url"), [
    ("openai", {"OPENAI_API_KEY": SENTINEL, "OPENAI_BASE_URL": "https://gateway.corp/v1/"}, "https://gateway.corp/v1/models"),
    ("anthropic", {"ANTHROPIC_API_KEY": SENTINEL, "ANTHROPIC_BASE_URL": "https://gateway.corp"},
     "https://gateway.corp/v1/models?limit=1000"),
    ("openrouter", {"OPENROUTER_API_KEY": SENTINEL}, "https://openrouter.ai/api/v1/models/user"),
])
def test_the_key_goes_to_the_host_inference_uses(provider, env, url):
    transport, calls = _transport(lambda request: httpx.Response(200, json={"data": []}))
    discovery.list_models(provider, env=env, transport=transport)
    assert [str(call.url) for call in calls] == [url]


def test_an_openai_compatible_server_gets_its_own_key_when_one_is_set():
    transport, calls = _transport(lambda request: httpx.Response(200, json={"data": [{"id": "qwen"}]}))
    discovery.list_models("mlx", env={"MLX_BASE_URL": "http://box:8090/v1", "MLX_API_KEY": SENTINEL}, transport=transport)
    assert calls[0].headers["authorization"] == f"Bearer {SENTINEL}"


def test_a_refused_key_is_reported_as_an_error_without_the_key():
    transport, _ = _transport(lambda request: httpx.Response(401, json={"error": {"message": f"bad key {SENTINEL}"}}))
    result = discovery.list_models("openai", env={"OPENAI_API_KEY": SENTINEL}, transport=transport, sleep=lambda _: None)
    assert result["models"] == []
    assert "refused the key" in result["error"]
    assert SENTINEL not in result["error"]


def test_server_errors_are_retried_with_backoff_then_reported():
    transport, calls = _transport(lambda request: httpx.Response(503))
    waits: list[float] = []
    result = discovery.list_models("openai", env={"OPENAI_API_KEY": SENTINEL}, transport=transport, sleep=waits.append)
    assert len(calls) == 3
    assert waits == [0.5, 1.0]
    assert "503" in result["error"]


def test_an_unreachable_server_is_an_error_not_an_exception():
    def refuse(request):
        raise httpx.ConnectError("connection refused", request=request)

    transport, _ = _transport(refuse)
    result = discovery.list_models("ollama", env={}, transport=transport, sleep=lambda _: None)
    assert result["models"] == []
    assert "could not reach" in result["error"]


def test_a_malformed_body_is_an_error():
    transport, _ = _transport(lambda request: httpx.Response(200, json={"unexpected": True}))
    result = discovery.list_models("openai", env={"OPENAI_API_KEY": SENTINEL}, transport=transport)
    assert result["models"] == []
    assert result["error"]


def test_a_provider_without_a_key_is_not_called():
    transport, calls = _transport(lambda request: httpx.Response(200, json={"data": []}))
    result = discovery.list_models("openai", env={}, transport=transport)
    assert calls == []
    assert result == {"provider": "openai", "models": [], "error": "not connected"}


def test_the_api_lists_models_for_a_connected_provider(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", SENTINEL)
    monkeypatch.setattr(discovery, "list_models", lambda provider, **_: {
        "provider": provider, "error": None, "models": [{"id": "openai/gpt-x", "label": "gpt-x"}]})
    client = TestClient(create_app(home=tmp_path / "home", blueprint_dir=tmp_path / "bp", env_file=tmp_path / ".env"))
    response = client.get("/api/providers/openai/models")
    assert response.status_code == 200
    assert response.json()["models"] == [{"id": "openai/gpt-x", "label": "gpt-x"}]
    assert client.get("/api/providers/nope/models").status_code == 404
