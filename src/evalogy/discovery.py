"""Ask a connected provider which models its key can use, so the UI never lists a stale set.

Read-only GETs to the provider's own model-listing endpoint, with a timeout and bounded
retries. Failures come back as a scrubbed error string, never an exception: a provider
that cannot be listed must not break the page that asked.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import httpx

from evalogy.api.providers import PROVIDERS, is_configured
from evalogy.api.scrub import scrub_error

_LOG = logging.getLogger(__name__)
TIMEOUT_SECONDS = 10.0
BACKOFF_SECONDS = (0.5, 1.0)

# Model families in OpenAI-style lists that cannot answer a chat turn.
_NOT_CHAT = ("embed", "tts", "whisper", "dall-e", "moderation", "image", "audio",
             "realtime", "transcribe", "search", "davinci", "babbage", "sora", "guard")


@dataclass(frozen=True)
class _Source:
    url: Callable[[Mapping[str, str]], str]
    headers: Callable[[Mapping[str, str]], dict[str, str]]
    parse: Callable[[Any], list[dict[str, Any]]]
    prefix: str


def _bearer(env_var: str) -> Callable[[Mapping[str, str]], dict[str, str]]:
    return lambda env: {"authorization": f"Bearer {env[env_var].strip()}"}


def _openai_style(body: Any) -> list[dict[str, Any]]:
    rows = body["data"]
    chat = [row for row in rows if not any(word in str(row["id"]).lower() for word in _NOT_CHAT)]
    chat.sort(key=lambda row: (-(row.get("created") or 0), str(row["id"])))
    return [{"id": str(row["id"]), "label": str(row.get("name") or row["id"])} for row in chat]


def _anthropic(body: Any) -> list[dict[str, Any]]:
    rows = sorted(body["data"], key=lambda row: row.get("created_at") or "", reverse=True)
    return [{"id": str(row["id"]), "label": str(row.get("display_name") or row["id"])} for row in rows]


def _google(body: Any) -> list[dict[str, Any]]:
    return [
        {"id": str(row["name"]).removeprefix("models/"), "label": str(row.get("displayName") or row["name"])}
        for row in body["models"]
        if "generateContent" in row.get("supportedGenerationMethods", [])
    ]


def _base(env_vars: tuple[str, ...], default: str | None, path: str) -> Callable[[Mapping[str, str]], str]:
    """The listing URL on the same host inference uses: a configured base URL wins over the default,
    so a key meant for a gateway is never sent to the public endpoint."""
    def url(env: Mapping[str, str]) -> str:
        override = next((env[name] for name in env_vars if (env.get(name) or "").strip()), None)
        return f"{(override or default or '').strip().rstrip('/')}{path}"
    return url


def _optional_bearer(env_var: str) -> Callable[[Mapping[str, str]], dict[str, str]]:
    return lambda env: {"authorization": f"Bearer {env[env_var].strip()}"} if (env.get(env_var) or "").strip() else {}


_SOURCES: dict[str, _Source] = {
    "anthropic": _Source(
        url=_base(("ANTHROPIC_BASE_URL",), "https://api.anthropic.com", "/v1/models?limit=1000"),
        headers=lambda env: {"x-api-key": env["ANTHROPIC_API_KEY"].strip(), "anthropic-version": "2023-06-01"},
        parse=_anthropic, prefix="anthropic/"),
    "openai": _Source(_base(("OPENAI_BASE_URL",), "https://api.openai.com/v1", "/models"),
                      _bearer("OPENAI_API_KEY"), _openai_style, "openai/"),
    # /models/user applies the account's provider and model restrictions; /models is the public catalogue.
    "openrouter": _Source(_base(("OPENROUTER_BASE_URL",), "https://openrouter.ai/api/v1", "/models/user"),
                          _bearer("OPENROUTER_API_KEY"), _openai_style, "openrouter/"),
    "groq": _Source(_base(("GROQ_BASE_URL",), "https://api.groq.com/openai/v1", "/models"),
                    _bearer("GROQ_API_KEY"), _openai_style, "groq/"),
    "mistral": _Source(_base(("MISTRAL_BASE_URL",), "https://api.mistral.ai/v1", "/models"),
                       _bearer("MISTRAL_API_KEY"), _openai_style, "mistral/"),
    "xai": _Source(_base(("XAI_BASE_URL", "GROK_BASE_URL"), "https://api.x.ai/v1", "/models"),
                   _bearer("XAI_API_KEY"), _openai_style, "grok/"),
    "google": _Source(
        url=_base(("GOOGLE_BASE_URL",), "https://generativelanguage.googleapis.com/v1beta", "/models?pageSize=1000"),
        headers=lambda env: {"x-goog-api-key": env["GOOGLE_API_KEY"].strip()},
        parse=_google, prefix="google/"),
    "ollama": _Source(_base(("OLLAMA_BASE_URL",), "http://localhost:11434/v1", "/models"),
                      lambda env: {}, _openai_style, "ollama/"),
    "mlx": _Source(_base(("MLX_BASE_URL",), None, "/models"), _optional_bearer("MLX_API_KEY"), _openai_style, "openai-api/mlx/"),
}


def _fetch(source: _Source, env: Mapping[str, str], transport: httpx.BaseTransport | None,
           sleep: Callable[[float], None]) -> Any:
    url = source.url(env)
    with httpx.Client(timeout=TIMEOUT_SECONDS, transport=transport) as client:
        for attempt in range(len(BACKOFF_SECONDS) + 1):
            try:
                response = client.get(url, headers=source.headers(env))
            except httpx.TransportError:
                if attempt == len(BACKOFF_SECONDS):
                    raise
            else:
                if response.status_code < 500 or attempt == len(BACKOFF_SECONDS):
                    response.raise_for_status()
                    return response.json()
            sleep(BACKOFF_SECONDS[attempt])
    raise AssertionError("unreachable")


def list_models(
    provider_id: str,
    *,
    env: Mapping[str, str] = os.environ,
    transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Models the provider offers to this key, as run-ready ids, or an error saying why not."""
    spec = PROVIDERS.get(provider_id)
    source = _SOURCES.get(provider_id)
    if spec is None or source is None:
        return {"provider": provider_id, "models": [], "error": "unknown provider"}
    # Ollama needs no setting: its default URL is a valid target.
    if provider_id != "ollama" and not is_configured(spec, env):
        return {"provider": provider_id, "models": [], "error": "not connected"}

    started = time.perf_counter()
    try:
        rows = source.parse(_fetch(source, env, transport, sleep))
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        reason = "refused the key" if status in (401, 403) else "answered"
        error = f"{provider_id} {reason} (HTTP {status})"
    except httpx.TransportError as exc:
        error = scrub_error(f"could not reach {provider_id}: {type(exc).__name__}")
    except (KeyError, TypeError, ValueError, AttributeError):
        error = f"{provider_id} returned a model list Evalogy could not read"
    else:
        _LOG.info("listed %d models from %s in %.2fs", len(rows), provider_id, time.perf_counter() - started)
        return {
            "provider": provider_id,
            "models": [{"id": f"{source.prefix}{row['id']}", "label": row["label"]} for row in rows],
            "error": None,
        }
    _LOG.warning("model listing failed for %s: %s", provider_id, error)
    return {"provider": provider_id, "models": [], "error": error}
