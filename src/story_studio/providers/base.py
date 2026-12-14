"""Provider-neutral AI adapter contracts and response models."""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, Field


class ModelCapabilities(BaseModel):
    provider_id: str
    model_id: str
    supports_text: bool = True
    supports_structured_output: bool = False
    supports_vision: bool = False
    supports_tool_calling: bool = False
    max_context_tokens: int = 8192
    max_output_tokens: int = 2048
    supports_idempotency_key: bool = False


class TokenUsage(BaseModel):
    input_tokens: int | None = None
    output_tokens: int | None = None
    is_estimate: bool = True


class CostInfo(BaseModel):
    amount: float | None = None
    currency: str = "USD"
    is_estimate: bool = True
    pricing_source: str | None = None


class RetryMetadata(BaseModel):
    attempts: int = 1
    errors: list[str] = Field(default_factory=list)


class TextGenerationRequest(BaseModel):
    model: str
    system_prompt: str = ""
    user_prompt: str
    operation: str = "generate_text"
    temperature: float = 0.7
    max_tokens: int | None = None
    idempotency_key: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class StructuredGenerationRequest(BaseModel):
    model: str
    system_prompt: str = ""
    user_prompt: str
    operation: str = "generate_structured"
    temperature: float = 0.3
    max_tokens: int | None = None
    idempotency_key: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class VisionAnalysisRequest(BaseModel):
    model: str
    image_path: str
    prompt: str
    operation: str = "analyze_image"
    max_tokens: int | None = 512


class GenerationResult(BaseModel):
    provider: str
    model: str
    content: str
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: int = 0
    finish_reason: str = "stop"
    cost: CostInfo = Field(default_factory=CostInfo)
    retry_metadata: RetryMetadata = Field(default_factory=RetryMetadata)


class StructuredResult(BaseModel):
    provider: str
    model: str
    payload: dict[str, Any]
    raw_text: str = ""
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: int = 0
    finish_reason: str = "stop"
    cost: CostInfo = Field(default_factory=CostInfo)
    retry_metadata: RetryMetadata = Field(default_factory=RetryMetadata)


class VisionResult(BaseModel):
    provider: str
    model: str
    observation: str
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: int = 0
    finish_reason: str = "stop"
    cost: CostInfo = Field(default_factory=CostInfo)


class TokenEstimate(BaseModel):
    provider: str
    model: str
    estimated_input_tokens: int
    is_estimate: bool = True
    method: str = "heuristic_chars_div_4"


class ProviderHealth(BaseModel):
    provider: str
    healthy: bool
    message: str = ""
    available_models: list[str] = Field(default_factory=list)


class AIProviderAdapter(Protocol):
    provider_id: str

    def capabilities(self, model: str) -> ModelCapabilities:
        ...

    def generate_text(self, request: TextGenerationRequest) -> GenerationResult:
        ...

    def generate_structured(
        self, request: StructuredGenerationRequest, schema: dict[str, Any]
    ) -> StructuredResult:
        ...

    def analyze_image(self, request: VisionAnalysisRequest) -> VisionResult:
        ...

    def count_tokens(self, model: str, messages: list[dict[str, Any]]) -> TokenEstimate:
        ...

    def health_check(self) -> ProviderHealth:
        ...
