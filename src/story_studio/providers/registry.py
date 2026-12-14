"""Provider adapter registry and resolution from layered config."""

from __future__ import annotations

from typing import Any

from story_studio.core.exceptions import ValidationError
from story_studio.providers.base import AIProviderAdapter
from story_studio.providers.mock import MockProvider
from story_studio.providers.openai_compatible import OpenAICompatibleAdapter


def build_provider(
    provider_id: str,
    config: dict[str, Any],
    *,
    mock_override: MockProvider | None = None,
) -> AIProviderAdapter:
    if provider_id == "mock" and mock_override is not None:
        return mock_override

    models_root = config.get("models", {})
    providers_cfg = models_root.get("providers", {})
    if provider_id not in providers_cfg:
        raise ValidationError(
            f"Unknown provider '{provider_id}'.",
            code="UNKNOWN_PROVIDER",
            details={"available_providers": list(providers_cfg.keys())},
        )

    pcfg = providers_cfg[provider_id]
    ptype = pcfg.get("type", "mock")
    models_map = pcfg.get("models", {})

    if ptype == "mock":
        return MockProvider(models_config=models_map)

    if ptype == "openai_compatible":
        return OpenAICompatibleAdapter(
            provider_id=provider_id,
            base_url=str(pcfg.get("base_url", "")),
            api_key_env=str(pcfg.get("api_key_env", "LOCAL_MODEL_API_KEY")),
            models_config=models_map,
            timeout_seconds=float(pcfg.get("timeout_seconds", 120.0)),
        )

    raise ValidationError(
        f"Unsupported provider adapter type '{ptype}' for '{provider_id}'.",
        code="UNSUPPORTED_PROVIDER_TYPE",
    )


def resolve_provider_and_model(
    config: dict[str, Any],
    *,
    provider_override: str | None = None,
    model_override: str | None = None,
) -> tuple[str, str]:
    models_root = config.get("models", {})
    provider_id = provider_override or models_root.get("default_provider") or "mock"
    model_id = model_override or models_root.get("default_text_model") or "mock-story-v1"
    return provider_id, model_id
