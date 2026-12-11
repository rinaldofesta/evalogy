"""Every provider SDK installed satisfies the minimum version Inspect checks before a run."""

from __future__ import annotations

import importlib.util

import pytest
from inspect_ai.model import get_model

# Inspect provider -> the SDK it imports; an SDK that is not installed is an optional extra.
_PROVIDERS = {"anthropic": "anthropic", "openai": "openai", "groq": "groq", "mistral": "mistralai", "grok": "xai_sdk"}


@pytest.mark.parametrize("provider, package", sorted(_PROVIDERS.items()))
def test_an_installed_provider_sdk_is_recent_enough_for_inspect(provider, package):
    if importlib.util.find_spec(package) is None:
        pytest.skip(f"{package} is an optional extra and is not installed")
    get_model(f"{provider}/any-model", api_key="not-a-key", memoize=False)
