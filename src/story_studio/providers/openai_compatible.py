"""OpenAI-compatible adapter for local servers (Ollama/vLLM/LM Studio) or compatible endpoints."""

from __future__ import annotations

import json
import os
import time
from typing import Any

import httpx

from story_studio.core.exceptions import (
    ProviderError,
    UnsupportedCapabilityError,
    ValidationError,
)
from story_studio.core.logging import redact_secrets
from story_studio.providers.base import (
    CostInfo,
    GenerationResult,
    ModelCapabilities,
    ProviderHealth,
    RetryMetadata,
    StructuredGenerationRequest,
    StructuredResult,
    TextGenerationRequest,
    TokenEstimate,
    TokenUsage,
    VisionAnalysisRequest,
    VisionResult,
)
from story_studio.providers.mock import estimate_tokens_heuristic


class OpenAICompatibleAdapter:
    """Adapter communicating with /v1/chat/completions endpoints without leaking secrets."""

    def __init__(
        self,
        *,
        provider_id: str = "local",
        base_url: str,
        api_key_env: str = "LOCAL_MODEL_API_KEY",
        models_config: dict[str, Any] | None = None,
        timeout_seconds: float = 120.0,
        max_retries: int = 2,
        backoff_seconds: float = 1.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.provider_id = provider_id
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        self.models_config = models_config or {}
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self._transport = transport

    def _get_api_key(self) -> str:
        return os.environ.get(self.api_key_env, "")

    def _headers(self, idempotency_key: str | None = None) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        api_key = self._get_api_key()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    def capabilities(self, model: str) -> ModelCapabilities:
        cfg = self.models_config.get(model, {})
        return ModelCapabilities(
            provider_id=self.provider_id,
            model_id=model,
            supports_text=bool(cfg.get("supports_text", True)),
            supports_structured_output=bool(cfg.get("supports_structured_output", False)),
            supports_vision=bool(cfg.get("supports_vision", False)),
            supports_tool_calling=bool(cfg.get("supports_tool_calling", False)),
            max_context_tokens=int(cfg.get("max_context_tokens", 8192)),
            max_output_tokens=int(cfg.get("max_output_tokens", 2048)),
            supports_idempotency_key=bool(cfg.get("supports_idempotency_key", False)),
        )

    def _post_chat_completions(
        self, payload: dict[str, Any], idempotency_key: str | None = None
    ) -> tuple[dict[str, Any], int, RetryMetadata]:
        if not self.base_url:
            raise ProviderError(
                f"Provider '{self.provider_id}' base_url is not configured.",
                code="PROVIDER_NOT_CONFIGURED",
                retryable=False,
            )

        url = f"{self.base_url}/chat/completions"
        errors: list[str] = []
        attempts = 0
        start = time.monotonic()

        with httpx.Client(timeout=self.timeout_seconds, transport=self._transport) as client:
            while attempts <= self.max_retries:
                attempts += 1
                try:
                    resp = client.post(url, json=payload, headers=self._headers(idempotency_key))
                    if resp.status_code == 200:
                        latency = int((time.monotonic() - start) * 1000)
                        return resp.json(), latency, RetryMetadata(attempts=attempts, errors=errors)

                    if resp.status_code in (401, 403):
                        raise ProviderError(
                            f"Authentication failed for provider '{self.provider_id}'.",
                            code="PROVIDER_AUTH_FAILED",
                            retryable=False,
                        )
                    if resp.status_code == 400:
                        raise ValidationError(
                            f"Provider rejected request: {redact_secrets(resp.text[:300])}",
                            code="PROVIDER_BAD_REQUEST",
                        )
                    if resp.status_code in (429, 500, 502, 503, 504):
                        errors.append(f"HTTP {resp.status_code}")
                        if attempts > self.max_retries:
                            raise ProviderError(
                                f"Provider '{self.provider_id}' returned HTTP {resp.status_code} after {attempts} attempts.",
                                code="PROVIDER_RATE_LIMITED" if resp.status_code == 429 else "PROVIDER_UNAVAILABLE",
                                retryable=True,
                            )
                        time.sleep(self.backoff_seconds * (2 ** (attempts - 1)))
                        continue

                    raise ProviderError(
                        f"Unexpected HTTP {resp.status_code} from provider '{self.provider_id}'.",
                        code="PROVIDER_HTTP_ERROR",
                        retryable=False,
                    )
                except httpx.TimeoutException as exc:
                    errors.append("timeout")
                    if attempts > self.max_retries:
                        raise ProviderError(
                            f"Request to '{self.provider_id}' timed out.",
                            code="PROVIDER_TIMEOUT",
                            retryable=True,
                        ) from exc
                    time.sleep(self.backoff_seconds * (2 ** (attempts - 1)))
                except httpx.HTTPError as exc:
                    errors.append(redact_secrets(str(exc)))
                    if attempts > self.max_retries:
                        raise ProviderError(
                            f"Network error contacting '{self.provider_id}': {redact_secrets(str(exc))}",
                            code="PROVIDER_NETWORK_ERROR",
                            retryable=True,
                        ) from exc
                    time.sleep(self.backoff_seconds * (2 ** (attempts - 1)))

        raise ProviderError("Exhausted retries.", retryable=True)

    def count_tokens(self, model: str, messages: list[dict[str, Any]]) -> TokenEstimate:
        combined = " ".join(str(m.get("content", "")) for m in messages)
        return TokenEstimate(
            provider=self.provider_id,
            model=model,
            estimated_input_tokens=estimate_tokens_heuristic(combined),
            is_estimate=True,
        )

    def generate_text(self, request: TextGenerationRequest) -> GenerationResult:
        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.user_prompt})

        body: dict[str, Any] = {
            "model": request.model,
            "messages": messages,
            "temperature": request.temperature,
        }
        if request.max_tokens is not None:
            body["max_tokens"] = request.max_tokens

        data, latency_ms, retry_meta = self._post_chat_completions(body, request.idempotency_key)
        choice = (data.get("choices") or [{}])[0]
        content = (choice.get("message") or {}).get("content") or ""
        usage_raw = data.get("usage") or {}
        has_usage = "prompt_tokens" in usage_raw or "completion_tokens" in usage_raw
        return GenerationResult(
            provider=self.provider_id,
            model=request.model,
            content=content,
            usage=TokenUsage(
                input_tokens=usage_raw.get("prompt_tokens"),
                output_tokens=usage_raw.get("completion_tokens"),
                is_estimate=not has_usage,
            ),
            latency_ms=latency_ms,
            finish_reason=choice.get("finish_reason") or "stop",
            cost=CostInfo(amount=None, currency="USD", is_estimate=True),
            retry_metadata=retry_meta,
        )

    def generate_structured(
        self, request: StructuredGenerationRequest, schema: dict[str, Any]
    ) -> StructuredResult:
        caps = self.capabilities(request.model)
        schema_hint = json.dumps(schema, ensure_ascii=False)
        system = (
            f"{request.system_prompt}\n"
            f"Respond ONLY with valid JSON matching this JSON schema:\n{schema_hint}"
        ).strip()
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": request.user_prompt},
        ]
        body: dict[str, Any] = {
            "model": request.model,
            "messages": messages,
            "temperature": request.temperature,
        }
        if request.max_tokens is not None:
            body["max_tokens"] = request.max_tokens
        if caps.supports_structured_output:
            body["response_format"] = {"type": "json_object"}

        data, latency_ms, retry_meta = self._post_chat_completions(body, request.idempotency_key)
        choice = (data.get("choices") or [{}])[0]
        raw_text = (choice.get("message") or {}).get("content") or ""

        try:
            payload = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ProviderError(
                f"Model '{request.model}' returned invalid JSON for structured request.",
                code="STRUCTURED_OUTPUT_INVALID",
                category="structured_output_invalid",
                retryable=False,
            ) from exc

        usage_raw = data.get("usage") or {}
        has_usage = "prompt_tokens" in usage_raw or "completion_tokens" in usage_raw
        return StructuredResult(
            provider=self.provider_id,
            model=request.model,
            payload=payload,
            raw_text=raw_text,
            usage=TokenUsage(
                input_tokens=usage_raw.get("prompt_tokens"),
                output_tokens=usage_raw.get("completion_tokens"),
                is_estimate=not has_usage,
            ),
            latency_ms=latency_ms,
            finish_reason=choice.get("finish_reason") or "stop",
            cost=CostInfo(amount=None, currency="USD", is_estimate=True),
            retry_metadata=retry_meta,
        )

    def analyze_image(self, request: VisionAnalysisRequest) -> VisionResult:
        caps = self.capabilities(request.model)
        if not caps.supports_vision:
            raise UnsupportedCapabilityError(
                f"Model '{request.model}' on provider '{self.provider_id}' does not support vision.",
                code="VISION_UNSUPPORTED",
                suggested_action="Skip visual analysis or select a vision-capable model.",
            )
        raise UnsupportedCapabilityError(
            "Vision media encoding for OpenAI-compatible remote endpoints is scheduled for Phase 4.",
            code="VISION_PHASE4_PENDING",
        )

    def health_check(self) -> ProviderHealth:
        if not self.base_url:
            return ProviderHealth(
                provider=self.provider_id,
                healthy=False,
                message="base_url is empty (set environment variable e.g. LOCAL_MODEL_BASE_URL).",
            )
        try:
            with httpx.Client(timeout=5.0, transport=self._transport) as client:
                resp = client.get(f"{self.base_url}/models", headers=self._headers())
            if resp.status_code == 200:
                models = [m.get("id", "") for m in (resp.json().get("data") or []) if m.get("id")]
                return ProviderHealth(
                    provider=self.provider_id,
                    healthy=True,
                    message="Endpoint reachable.",
                    available_models=models,
                )
            return ProviderHealth(
                provider=self.provider_id,
                healthy=False,
                message=f"HTTP {resp.status_code} from {self.base_url}/models",
            )
        except httpx.HTTPError as exc:
            return ProviderHealth(
                provider=self.provider_id,
                healthy=False,
                message=redact_secrets(str(exc)),
            )
