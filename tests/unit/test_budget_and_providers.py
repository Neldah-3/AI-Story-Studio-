"""Unit tests for BudgetManager, MockProvider, and OpenAICompatibleAdapter."""

from __future__ import annotations

import json

import httpx
import pytest

from story_studio.budgeting.manager import BudgetManager
from story_studio.core.exceptions import (
    BudgetExceededError,
    ProviderError,
    UnsupportedCapabilityError,
)
from story_studio.core.models import BudgetPolicy, UsageRecord
from story_studio.providers.base import TextGenerationRequest, VisionAnalysisRequest
from story_studio.providers.mock import MockProvider
from story_studio.providers.openai_compatible import OpenAICompatibleAdapter


def test_budget_thresholds_warning_and_hard_stop() -> None:
    pricing = {
        "updated_at": "2026-12-14",
        "currency": "USD",
        "providers": {
            "cloud": {
                "m1": {"input_per_1k_tokens": 0.01, "output_per_1k_tokens": 0.02}
            }
        },
    }
    mgr = BudgetManager(pricing)
    est = mgr.estimate_workflow(
        workflow="create_story",
        prompt_text="Cerita singkat tentang mercusuar.",
        provider="cloud",
        model="m1",
        chapter_count=1,
        target_words=1000,
    )
    assert est.is_estimate is True
    assert est.estimated_cost is not None and est.estimated_cost > 0

    policy = BudgetPolicy(max_total_tokens=1000, max_model_calls=10, warning_percent=70, strong_warning_percent=90)
    used_750 = [
        UsageRecord(
            record_id="u1",
            project_id="p1",
            job_id="j1",
            stage_id="s1",
            operation="op1",
            provider="mock",
            model="mock-story-v1",
            input_tokens=500,
            output_tokens=250,
            total_tokens=750,
        )
    ]
    res_warn = mgr.check_before_call(policy, used_750, projected_additional_tokens=10)
    assert res_warn.allowed is True
    assert any("Budget warning" in w for w in res_warn.warnings)

    res_strong = mgr.check_before_call(policy, used_750, projected_additional_tokens=200)
    assert any("Strong budget warning" in w for w in res_strong.warnings)

    with pytest.raises(BudgetExceededError) as exc_info:
        mgr.check_before_call(policy, used_750, projected_additional_tokens=300)
    assert exc_info.value.exit_code == 4


def test_mock_provider_vision_capability_fallback_signal() -> None:
    provider = MockProvider(
        models_config={
            "mock-story-v1": {"supports_vision": False},
            "mock-vision-v1": {"supports_vision": True},
        }
    )
    with pytest.raises(UnsupportedCapabilityError) as exc_info:
        provider.analyze_image(
            VisionAnalysisRequest(model="mock-story-v1", image_path="f.jpg", prompt="Describe")
        )
    assert exc_info.value.exit_code == 5

    ok_res = provider.analyze_image(
        VisionAnalysisRequest(model="mock-vision-v1", image_path="f.jpg", prompt="Describe")
    )
    assert "Direct observation" in ok_res.observation


def test_openai_compatible_adapter_retry_and_auth_error(monkeypatch) -> None:
    monkeypatch.setenv("TEST_LOCAL_KEY", "secret-key-abc-999")
    attempts = {"count": 0}

    def handler_retry(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(429, json={"error": "rate limit"})
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "Halo dunia cerita."}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 5},
            },
        )

    adapter = OpenAICompatibleAdapter(
        provider_id="local",
        base_url="http://mock-local/v1",
        api_key_env="TEST_LOCAL_KEY",
        backoff_seconds=0.0,
        max_retries=2,
        transport=httpx.MockTransport(handler_retry),
    )
    res = adapter.generate_text(
        TextGenerationRequest(model="local-model", user_prompt="Tulis salam", idempotency_key="idem-1")
    )
    assert res.content == "Halo dunia cerita."
    assert res.retry_metadata.attempts == 2
    assert res.usage.input_tokens == 12
    assert res.usage.is_estimate is False

    def handler_auth(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "invalid secret-key-abc-999"})

    auth_adapter = OpenAICompatibleAdapter(
        provider_id="local",
        base_url="http://mock-local/v1",
        api_key_env="TEST_LOCAL_KEY",
        backoff_seconds=0.0,
        transport=httpx.MockTransport(handler_auth),
    )
    with pytest.raises(ProviderError) as err:
        auth_adapter.generate_text(TextGenerationRequest(model="local-model", user_prompt="Test"))
    assert err.value.code == "PROVIDER_AUTH_FAILED"
    assert err.value.retryable is False
    assert "secret-key-abc-999" not in str(err.value)
