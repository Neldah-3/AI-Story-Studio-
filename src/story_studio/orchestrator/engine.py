"""Deterministic workflow engine with stage checkpointing and hash-verified resume."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from story_studio.budgeting.manager import BudgetManager
from story_studio.core.exceptions import BudgetExceededError, StoryStudioError, ValidationError
from story_studio.core.logging import get_logger
from story_studio.core.models import (
    BudgetPolicy,
    JobRecord,
    JobStageRecord,
    JobStatus,
    StageStatus,
    utc_now_iso,
)
from story_studio.providers.base import (
    AIProviderAdapter,
    GenerationResult,
    StructuredGenerationRequest,
    StructuredResult,
    TextGenerationRequest,
    TokenUsage,
)
from story_studio.storage.repository import WorkspaceRepository, sha256_text


@dataclass
class StageOutput:
    artifact_ids: list[str] = field(default_factory=list)
    checkpoint_data: dict[str, Any] = field(default_factory=dict)


@dataclass
class StageContext:
    project_id: str
    job: JobRecord
    stage: JobStageRecord
    repo: WorkspaceRepository
    provider: AIProviderAdapter
    model: str
    budget_manager: BudgetManager
    config: dict[str, Any]
    logger: logging.Logger
    warnings: list[str] = field(default_factory=list)
    stage_outputs: dict[str, dict[str, Any]] = field(default_factory=dict)
    cache_hits: int = 0

    def _compute_cache_key(
        self,
        *,
        operation: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema_or_format: str = "text",
        prompt_version: str = "1.0",
    ) -> str:
        canon_facts = [
            f.statement
            for f in self.repo.list_memory_facts(self.project_id)
            if f.status.value == "canon"
        ]
        raw = "|".join(
            [
                sha256_text(user_prompt),
                sha256_text(system_prompt),
                prompt_version,
                self.provider.provider_id,
                model,
                operation,
                sha256_text(schema_or_format),
                sha256_text("|".join(canon_facts)),
                "schema:1.0",
            ]
        )
        return sha256_text(raw)

    def _guard_and_record_before(self, operation: str, projected_tokens: int = 0) -> None:
        existing = self.repo.list_usage(self.project_id, job_id=self.job.job_id)
        check = self.budget_manager.check_before_call(
            self.job.budget_policy,
            existing,
            projected_additional_tokens=projected_tokens,
        )
        self.warnings.extend(check.warnings)

    def call_text(self, request: TextGenerationRequest, *, use_cache: bool = False) -> GenerationResult:
        cache_key = ""
        if use_cache:
            cache_key = self._compute_cache_key(
                operation=request.operation,
                model=request.model,
                system_prompt=request.system_prompt,
                user_prompt=request.user_prompt,
            )
            cached = self.repo.get_cached_response(self.project_id, cache_key)
            if cached is not None:
                self.cache_hits += 1
                return GenerationResult(
                    provider=self.provider.provider_id,
                    model=request.model,
                    content=str(cached["content"]),
                    usage=TokenUsage(input_tokens=0, output_tokens=0, is_estimate=False),
                    latency_ms=0,
                    finish_reason="cached",
                )

        est = self.provider.count_tokens(
            request.model,
            [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
        )
        self._guard_and_record_before(request.operation, projected_tokens=est.estimated_input_tokens)
        result = self.provider.generate_text(request)
        usage_rec = self.budget_manager.build_usage_record(
            project_id=self.project_id,
            job_id=self.job.job_id,
            stage_id=self.stage.stage_id,
            operation=request.operation,
            provider=result.provider,
            model=result.model,
            input_tokens=result.usage.input_tokens,
            output_tokens=result.usage.output_tokens,
            is_estimate=result.usage.is_estimate,
            latency_ms=result.latency_ms,
        )
        self.repo.record_usage(usage_rec)
        if use_cache and cache_key:
            self.repo.set_cached_response(
                self.project_id,
                cache_key=cache_key,
                operation=request.operation,
                provider=result.provider,
                model=result.model,
                payload={"content": result.content},
            )
        return result

    def call_structured(
        self,
        request: StructuredGenerationRequest,
        schema: dict[str, Any],
        *,
        use_cache: bool = False,
    ) -> StructuredResult:
        cache_key = ""
        if use_cache:
            cache_key = self._compute_cache_key(
                operation=request.operation,
                model=request.model,
                system_prompt=request.system_prompt,
                user_prompt=request.user_prompt,
                schema_or_format=str(sorted(schema.keys())),
            )
            cached = self.repo.get_cached_response(self.project_id, cache_key)
            if cached is not None:
                self.cache_hits += 1
                return StructuredResult(
                    provider=self.provider.provider_id,
                    model=request.model,
                    payload=cached["payload"],
                    raw_text=str(cached.get("raw_text", "")),
                    usage=TokenUsage(input_tokens=0, output_tokens=0, is_estimate=False),
                    latency_ms=0,
                    finish_reason="cached",
                )

        est = self.provider.count_tokens(
            request.model,
            [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
        )
        self._guard_and_record_before(request.operation, projected_tokens=est.estimated_input_tokens)
        result = self.provider.generate_structured(request, schema)
        usage_rec = self.budget_manager.build_usage_record(
            project_id=self.project_id,
            job_id=self.job.job_id,
            stage_id=self.stage.stage_id,
            operation=request.operation,
            provider=result.provider,
            model=result.model,
            input_tokens=result.usage.input_tokens,
            output_tokens=result.usage.output_tokens,
            is_estimate=result.usage.is_estimate,
            latency_ms=result.latency_ms,
        )
        self.repo.record_usage(usage_rec)
        if use_cache and cache_key:
            self.repo.set_cached_response(
                self.project_id,
                cache_key=cache_key,
                operation=request.operation,
                provider=result.provider,
                model=result.model,
                payload={"payload": result.payload, "raw_text": result.raw_text},
            )
        return result


StageHandler = Callable[[StageContext], StageOutput]


class WorkflowEngine:
    """Executes multi-stage workflows with checkpointing, budget guards, and resume."""

    def __init__(
        self,
        repo: WorkspaceRepository,
        provider: AIProviderAdapter,
        model: str,
        config: dict[str, Any],
    ) -> None:
        self.repo = repo
        self.provider = provider
        self.model = model
        self.config = config
        self.budget_manager = BudgetManager(config.get("pricing", {}))

    def create_job(
        self,
        *,
        project_id: str,
        workflow: str,
        stage_ids: list[str],
        params: dict[str, Any],
        budget_policy: BudgetPolicy | None = None,
    ) -> JobRecord:
        job_id = f"job-{uuid.uuid4().hex[:10]}"
        stages = [
            JobStageRecord(
                stage_id=sid,
                status=StageStatus.PENDING,
                input_hash=sha256_text(f"{workflow}:{sid}:{sorted(params.items())}"),
            )
            for sid in stage_ids
        ]
        job = JobRecord(
            job_id=job_id,
            project_id=project_id,
            workflow=workflow,
            status=JobStatus.PENDING,
            params=params,
            budget_policy=budget_policy or BudgetPolicy(),
            stages=stages,
        )
        return self.repo.save_job(job)

    def execute_job(
        self,
        job: JobRecord,
        handlers: dict[str, StageHandler],
    ) -> tuple[JobRecord, list[str]]:
        if job.status == JobStatus.CANCELLED:
            raise ValidationError(f"Job '{job.job_id}' has been cancelled and cannot run.")

        log_path = (
            self.repo.project_dir(job.project_id) / "jobs" / job.job_id / "logs" / "job.log"
        )
        logger = get_logger(
            f"story_studio.job.{job.job_id}",
            log_file=log_path,
            level=str((self.config.get("logging") or {}).get("level", "INFO")),
            log_to_stderr=bool((self.config.get("logging") or {}).get("log_to_stderr", True)),
        )

        job.status = JobStatus.RUNNING
        job.error = None
        self.repo.save_job(job)

        all_warnings: list[str] = []
        stage_outputs: dict[str, dict[str, Any]] = {}

        for stage in job.stages:
            if stage.status == StageStatus.COMPLETED:
                cp = self.repo.load_stage_checkpoint(job.project_id, job.job_id, stage.stage_id)
                artifacts_ok = all(
                    self.repo.verify_artifact_integrity(job.project_id, aid)
                    for aid in stage.artifact_ids
                )
                if cp is not None and artifacts_ok:
                    logger.info(
                        f"Skipping verified completed stage '{stage.stage_id}'",
                        extra={"structured": {"job_id": job.job_id, "stage_id": stage.stage_id}},
                    )
                    stage_outputs[stage.stage_id] = cp
                    continue
                logger.warning(
                    f"Stage '{stage.stage_id}' checkpoint/artifact integrity check failed; re-running.",
                )

            handler = handlers.get(stage.stage_id)
            if handler is None:
                raise ValidationError(f"No handler registered for stage '{stage.stage_id}'.")

            stage.started_at = utc_now_iso()
            stage.error = None
            ctx = StageContext(
                project_id=job.project_id,
                job=job,
                stage=stage,
                repo=self.repo,
                provider=self.provider,
                model=self.model,
                budget_manager=self.budget_manager,
                config=self.config,
                logger=logger,
                stage_outputs=stage_outputs,
            )

            try:
                out = handler(ctx)
                all_warnings.extend(ctx.warnings)
                stage.status = StageStatus.COMPLETED
                stage.artifact_ids = out.artifact_ids
                stage.completed_at = utc_now_iso()
                self.repo.save_stage_checkpoint(
                    job.project_id, job.job_id, stage.stage_id, out.checkpoint_data
                )
                stage_outputs[stage.stage_id] = out.checkpoint_data
                self.repo.save_job(job)
            except BudgetExceededError as exc:
                all_warnings.extend(ctx.warnings)
                stage.status = StageStatus.FAILED
                stage.error = exc.to_dict()
                job.status = JobStatus.PAUSED
                job.error = exc.to_dict()
                self.repo.save_job(job)
                logger.warning(f"Job '{job.job_id}' paused due to budget limit at '{stage.stage_id}'.")
                raise
            except StoryStudioError as exc:
                all_warnings.extend(ctx.warnings)
                stage.status = StageStatus.FAILED
                stage.error = exc.to_dict()
                job.status = JobStatus.FAILED
                job.error = exc.to_dict()
                self.repo.save_job(job)
                logger.error(f"Job '{job.job_id}' failed at '{stage.stage_id}': {exc.message}")
                raise
            except Exception as exc:
                stage.status = StageStatus.FAILED
                stage.error = {"code": "INTERNAL_ERROR", "message": str(exc)}
                job.status = JobStatus.FAILED
                job.error = stage.error
                self.repo.save_job(job)
                logger.exception(f"Unexpected error in job '{job.job_id}' at '{stage.stage_id}'.")
                raise

        job.status = JobStatus.COMPLETED
        self.repo.save_job(job)
        logger.info(f"Job '{job.job_id}' completed successfully.")
        return job, all_warnings
