"""Budget estimation, pricing calculation, and threshold enforcement."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, Field

from story_studio.core.exceptions import BudgetExceededError
from story_studio.core.models import BudgetPolicy, UsageRecord
from story_studio.providers.mock import estimate_tokens_heuristic


class JobEstimate(BaseModel):
    estimated_input_tokens: int
    estimated_output_tokens: int
    estimated_total_tokens: int
    estimated_model_calls: int
    estimated_cost: float | None = None
    currency: str = "USD"
    pricing_updated_at: str | None = None
    is_estimate: bool = True
    uncertainty_range: str = "±25%"
    optional_cost_drivers: list[str] = Field(default_factory=list)


class BudgetCheckResult(BaseModel):
    allowed: bool = True
    warnings: list[str] = Field(default_factory=list)
    used_tokens: int = 0
    used_cost: float = 0.0
    used_calls: int = 0


class BudgetManager:
    """Enforces per-job and per-project token, call, and cost budgets."""

    def __init__(self, pricing_config: dict[str, Any] | None = None) -> None:
        self.pricing_config = pricing_config or {}

    def calculate_cost(
        self,
        provider: str,
        model: str,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> tuple[float | None, str]:
        currency = str(self.pricing_config.get("currency", "USD"))
        providers_map = self.pricing_config.get("providers", {})
        model_pricing = (providers_map.get(provider) or {}).get(model)
        if not model_pricing or input_tokens is None or output_tokens is None:
            return None, currency

        in_rate = float(model_pricing.get("input_per_1k_tokens", 0.0))
        out_rate = float(model_pricing.get("output_per_1k_tokens", 0.0))
        cost = ((input_tokens / 1000.0) * in_rate) + ((output_tokens / 1000.0) * out_rate)
        return round(cost, 6), currency

    def estimate_workflow(
        self,
        *,
        workflow: str,
        prompt_text: str,
        provider: str,
        model: str,
        chapter_count: int = 1,
        target_words: int = 1500,
        include_visual: bool = False,
    ) -> JobEstimate:
        prompt_tokens = estimate_tokens_heuristic(prompt_text)
        # Approximate tokens per stage (system overhead + context + planned output)
        if workflow in ("create_story", "continue_story"):
            planned_calls = 3 + max(1, chapter_count)
            est_in = (prompt_tokens + 600) * planned_calls
            est_out = max(400, int(target_words * 1.4)) + 900
            drivers = []
        else:
            planned_calls = 4
            est_in = (prompt_tokens + 800) * planned_calls
            est_out = 1200
            drivers = ["video_visual_analysis"] if include_visual else []

        est_cost, currency = self.calculate_cost(provider, model, est_in, est_out)
        return JobEstimate(
            estimated_input_tokens=est_in,
            estimated_output_tokens=est_out,
            estimated_total_tokens=est_in + est_out,
            estimated_model_calls=planned_calls,
            estimated_cost=est_cost,
            currency=currency,
            pricing_updated_at=self.pricing_config.get("updated_at"),
            is_estimate=True,
            optional_cost_drivers=drivers,
        )

    def check_before_call(
        self,
        policy: BudgetPolicy,
        existing_usage: list[UsageRecord],
        *,
        projected_additional_tokens: int = 0,
        projected_additional_cost: float = 0.0,
    ) -> BudgetCheckResult:
        used_tokens = sum((r.total_tokens or 0) for r in existing_usage)
        used_cost = sum((r.actual_cost if r.actual_cost is not None else (r.estimated_cost or 0.0)) for r in existing_usage)
        used_calls = len(existing_usage)

        warnings: list[str] = []

        def evaluate_limit(current: float, projected: float, limit: float | None, label: str) -> None:
            if limit is None or limit <= 0:
                return
            next_val = current + projected
            pct_current = (current / limit) * 100.0
            pct_next = (next_val / limit) * 100.0
            if current >= limit or pct_next > policy.hard_stop_percent:
                raise BudgetExceededError(
                    f"Budget limit reached for {label}: current={current}, projected={next_val}, limit={limit}.",
                    code="BUDGET_EXCEEDED",
                    suggested_action="Increase budget limit or authorize continuation before making more model calls.",
                    details={
                        "metric": label,
                        "current": current,
                        "projected": next_val,
                        "limit": limit,
                        "on_limit": policy.on_limit.value,
                    },
                )
            if pct_current >= policy.strong_warning_percent or pct_next >= policy.strong_warning_percent:
                warnings.append(
                    f"Strong budget warning: {label} is at {pct_next:.1f}% of limit ({next_val}/{limit}). Consider reducing scope."
                )
            elif pct_current >= policy.warning_percent or pct_next >= policy.warning_percent:
                warnings.append(
                    f"Budget warning: {label} is at {pct_next:.1f}% of limit ({next_val}/{limit})."
                )

        evaluate_limit(used_calls, 1, policy.max_model_calls, "max_model_calls")
        evaluate_limit(used_tokens, projected_additional_tokens, policy.max_total_tokens, "max_total_tokens")
        if policy.max_cost is not None:
            evaluate_limit(used_cost, projected_additional_cost, policy.max_cost, "max_cost")

        return BudgetCheckResult(
            allowed=True,
            warnings=warnings,
            used_tokens=used_tokens,
            used_cost=round(used_cost, 6),
            used_calls=used_calls,
        )

    def build_usage_record(
        self,
        *,
        project_id: str,
        job_id: str,
        stage_id: str,
        operation: str,
        provider: str,
        model: str,
        input_tokens: int | None,
        output_tokens: int | None,
        is_estimate: bool,
        latency_ms: int,
    ) -> UsageRecord:
        total = (
            (input_tokens or 0) + (output_tokens or 0)
            if (input_tokens is not None or output_tokens is not None)
            else None
        )
        cost, currency = self.calculate_cost(provider, model, input_tokens, output_tokens)
        return UsageRecord(
            record_id=f"usg-{uuid.uuid4().hex[:10]}",
            project_id=project_id,
            job_id=job_id,
            stage_id=stage_id,
            operation=operation,
            provider=provider,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total,
            is_estimate=is_estimate,
            estimated_cost=cost if is_estimate else None,
            actual_cost=None if is_estimate else cost,
            currency=currency,
            latency_ms=latency_ms,
        )

    @staticmethod
    def summarize_usage(records: list[UsageRecord]) -> dict[str, Any]:
        total_in = sum(r.input_tokens or 0 for r in records)
        total_out = sum(r.output_tokens or 0 for r in records)
        total_tok = sum(r.total_tokens or 0 for r in records)
        known_costs = [
            r.actual_cost if r.actual_cost is not None else r.estimated_cost
            for r in records
            if (r.actual_cost is not None or r.estimated_cost is not None)
        ]
        total_cost = round(sum(c for c in known_costs if c is not None), 6) if known_costs else None
        has_estimates = any(r.is_estimate for r in records)
        currency = records[0].currency if records else "USD"
        return {
            "model_calls": len(records),
            "input_tokens": total_in,
            "output_tokens": total_out,
            "total_tokens": total_tok,
            "total_cost": total_cost,
            "currency": currency,
            "contains_estimates": has_estimates,
        }
