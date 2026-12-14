"""Provider adapter interfaces and implementations."""

from .base import AIProviderAdapter, ModelCapabilities
from .mock import MockProvider
from .openai_compatible import OpenAICompatibleAdapter
from .registry import build_provider, resolve_provider_and_model

__all__ = [
    "AIProviderAdapter",
    "ModelCapabilities",
    "MockProvider",
    "OpenAICompatibleAdapter",
    "build_provider",
    "resolve_provider_and_model",
]
