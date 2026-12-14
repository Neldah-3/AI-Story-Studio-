"""Workflow C (Rights-aware Story Transformation) & Rewrite/Quality Pipeline."""

from __future__ import annotations

import json
import re

from story_studio.core.exceptions import RightsConfirmationError, ValidationError
from story_studio.core.models import (
    GlobalStoryMap,
    ModelInfo,
    QualityReport,
    RightsStatus,
    StoryOutline,
    TransformationMode,
    TransformationPlan,
    UsageInfo,
)
from story_studio.orchestrator.engine import StageContext, StageHandler, StageOutput
from story_studio.providers.base import StructuredGenerationRequest, TextGenerationRequest
from story_studio.sources.transcript import load_normalized_cues
from story_studio.workflows.story_create import (
    _render_outline_markdown,
    _stage_draft_generation,
)

TRANSFORM_STORY_STAGES = [
    "transformation_planning",
    "outline_generation",
    "draft_generation",
    "originality_and_quality_check",
]

REWRITE_STORY_STAGES = [
    "rewrite_draft",
    "originality_and_quality_check",
]

PERMITTED_CLOSE_ADAPTATION_RIGHTS = {
    RightsStatus.PUBLIC_DOMAIN,
    RightsStatus.USER_OWNED,
    RightsStatus.LICENSED,
    RightsStatus.PERMISSION_CONFIRMED,
}


def compute_ngram_overlap_score(source_text: str, generated_text: str, n: int = 4) -> float:
    """Compute Jaccard/containment overlap ratio of word n-grams to flag close paraphrase."""
    def ngrams(txt: str) -> set[tuple[str, ...]]:
        tokens = re.findall(r"\w+", txt.lower())
        if len(tokens) < n:
            return set()
        return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}

    src_ng = ngrams(source_text)
    gen_ng = ngrams(generated_text)
    if not src_ng or not gen_ng:
        return 0.0
    return round(len(src_ng & gen_ng) / len(gen_ng), 4)


def verify_transformation_rights(
    *,
    mode: TransformationMode,
    rights_status: RightsStatus,
    rights_confirmed: bool,
) -> None:
    """Enforce copyright & rights gate before running transformation/adaptation."""
    if mode == TransformationMode.AUTHORIZED_ADAPTATION:
        if not rights_confirmed and rights_status not in PERMITTED_CLOSE_ADAPTATION_RIGHTS:
            raise RightsConfirmationError(
                "Close adaptation requires confirmed ownership, license, public-domain status, or explicit user permission.",
                code="RIGHTS_CONFIRMATION_REQUIRED",
                suggested_action=(
                    "Use '--mode thematic_inspiration' (or commentary/educational_retelling), "
                    "or pass '--rights-confirmed' if you own or have permission to adapt the source."
                ),
            )


def _stage_transformation_planning(ctx: StageContext) -> StageOutput:
    params = ctx.job.params
    source_id = str(params.get("source_id", ""))
    if not source_id:
        raise ValidationError("source_id is required for transform_story workflow.")

    src = ctx.repo.get_source(ctx.project_id, source_id)
    mode = TransformationMode(str(params.get("mode", TransformationMode.THEMATIC_INSPIRATION.value)))
    rights_confirmed = bool(params.get("rights_confirmed", False))
    effective_rights = (
        RightsStatus.PERMISSION_CONFIRMED if rights_confirmed and src.rights_status == RightsStatus.UNKNOWN else src.rights_status
    )

    verify_transformation_rights(
        mode=mode,
        rights_status=effective_rights,
        rights_confirmed=rights_confirmed,
    )

    story_maps = ctx.repo.list_artifacts(ctx.project_id, artifact_type="story_map")
    source_maps = [m for m in story_maps if source_id in m.source_refs]
    map_summary = ""
    if source_maps:
        map_data = GlobalStoryMap.model_validate_json(
            ctx.repo.read_artifact_content(ctx.project_id, source_maps[-1])
        )
        map_summary = map_data.summary

    preserve_themes = list(params.get("preserve_themes") or [])
    req = StructuredGenerationRequest(
        model=ctx.model,
        operation="transformation_plan",
        system_prompt=(
            "Create a transformative new story plan based only on high-level themes and structure. "
            "Do not copy protected dialogue, characters, or scene-by-scene sequences unless explicitly authorized."
        ),
        user_prompt=json.dumps(
            {
                "source_id": source_id,
                "mode": mode.value,
                "source_summary": map_summary,
                "preserve_themes": preserve_themes,
            },
            ensure_ascii=False,
        ),
        metadata={
            "source_id": source_id,
            "mode": mode.value,
            "rights_status": effective_rights.value,
            "preserve_themes": preserve_themes,
        },
    )
    res = ctx.call_structured(req, TransformationPlan.model_json_schema())
    plan = TransformationPlan.model_validate(res.payload)

    art = ctx.repo.save_artifact(
        ctx.project_id,
        artifact_type="transformation_plan",
        content=plan.model_dump_json(indent=2),
        filename_stem=f"transform_plan_{source_id}",
        extension="json",
        source_refs=[source_id],
        model_info=ModelInfo(provider=res.provider, model=res.model),
        usage=UsageInfo(
            input_tokens=res.usage.input_tokens,
            output_tokens=res.usage.output_tokens,
            is_estimate=res.usage.is_estimate,
        ),
    )

    # Seed input_analysis checkpoint key so shared outline_generation stage picks up the new premise
    ctx.stage_outputs["input_analysis"] = {
        "analysis": {
            "premise": plan.new_premise,
            "chapter_count": int(params.get("chapter_count", 1)),
        }
    }

    return StageOutput(
        artifact_ids=[art.artifact_id],
        checkpoint_data={
            "source_id": source_id,
            "plan": plan.model_dump(mode="json"),
            "premise": plan.new_premise,
        },
    )


def _stage_transform_outline(ctx: StageContext) -> StageOutput:
    project = ctx.repo.get_project(ctx.project_id)
    plan_cp = ctx.stage_outputs.get("transformation_planning") or {}
    premise = str(plan_cp.get("premise") or ctx.job.params.get("prompt") or project.title)
    chapter_count = int(ctx.job.params.get("chapter_count", 1))
    source_id = str(plan_cp.get("source_id") or ctx.job.params.get("source_id", ""))

    req = StructuredGenerationRequest(
        model=ctx.model,
        operation="outline_generation",
        system_prompt="Design an original outline from the transformative premise.",
        user_prompt=f"Premise: {premise}\nChapters: {chapter_count}\nLanguage: {project.language}",
        metadata={
            "title": project.title,
            "premise": premise,
            "chapter_count": chapter_count,
            "language": project.language,
        },
    )
    res = ctx.call_structured(req, StoryOutline.model_json_schema())
    outline = StoryOutline.model_validate(res.payload)
    md_art = ctx.repo.save_artifact(
        ctx.project_id,
        artifact_type="story_outline",
        content=_render_outline_markdown(outline),
        filename_stem="outline_transformed",
        extension="md",
        source_refs=[source_id] if source_id else [],
        model_info=ModelInfo(provider=res.provider, model=res.model),
        usage=UsageInfo(
            input_tokens=res.usage.input_tokens,
            output_tokens=res.usage.output_tokens,
            is_estimate=res.usage.is_estimate,
        ),
    )
    return StageOutput(
        artifact_ids=[md_art.artifact_id],
        checkpoint_data={
            "outline": outline.model_dump(mode="json"),
            "outline_artifact_id": md_art.artifact_id,
        },
    )


def _stage_rewrite_draft(ctx: StageContext) -> StageOutput:
    project = ctx.repo.get_project(ctx.project_id)
    params = ctx.job.params
    target_artifact_id = params.get("target_artifact_id")
    instruction = str(params.get("instruction", "Perbaiki alur, kejelasan, dan gaya narasi."))
    source_text = str(params.get("source_text", ""))

    if target_artifact_id:
        art = ctx.repo.get_artifact(ctx.project_id, str(target_artifact_id))
        if art is None:
            raise ValidationError(f"Target artifact '{target_artifact_id}' not found.")
        source_text = ctx.repo.read_artifact_content(ctx.project_id, art)

    if not source_text.strip():
        drafts = ctx.repo.list_artifacts(ctx.project_id, artifact_type="chapter_draft")
        if not drafts:
            raise ValidationError("No draft artifact or text found to rewrite.")
        source_text = ctx.repo.read_artifact_content(ctx.project_id, drafts[-1])

    req = TextGenerationRequest(
        model=ctx.model,
        operation="rewrite",
        system_prompt=(
            f"Rewrite or expand the user draft in language '{project.language}' following the instruction. "
            f"Do not imitate a living author's distinctive style."
        ),
        user_prompt=f"Instruction: {instruction}\n\nDraft:\n{source_text}",
        metadata={
            "language": project.language,
            "chapter_number": 1,
            "chapter_title": "Revisi Draf",
            "premise": instruction,
        },
    )
    res = ctx.call_text(req)
    art = ctx.repo.save_artifact(
        ctx.project_id,
        artifact_type="chapter_draft",
        content=res.content.strip() + "\n",
        filename_stem="chapter_rewritten",
        extension="md",
        source_refs=[str(target_artifact_id)] if target_artifact_id else [],
        model_info=ModelInfo(provider=res.provider, model=res.model),
        usage=UsageInfo(
            input_tokens=res.usage.input_tokens,
            output_tokens=res.usage.output_tokens,
            is_estimate=res.usage.is_estimate,
        ),
    )
    return StageOutput(
        artifact_ids=[art.artifact_id],
        checkpoint_data={"drafts": [{"chapter_number": 1, "artifact_id": art.artifact_id, "content": res.content}]},
    )


def _stage_originality_and_quality_check(ctx: StageContext) -> StageOutput:
    draft_cp = ctx.stage_outputs.get("draft_generation") or ctx.stage_outputs.get("rewrite_draft") or {}
    drafts = draft_cp.get("drafts") or []
    combined_draft = "\n\n".join(str(d.get("content", "")) for d in drafts)
    draft_ids = [str(d["artifact_id"]) for d in drafts if "artifact_id" in d]

    source_id = str(ctx.job.params.get("source_id", ""))
    overlap_score = 0.0
    if source_id:
        try:
            cues = load_normalized_cues(ctx.repo, ctx.project_id, source_id)
            source_full = " ".join(c.text for c in cues)
            overlap_score = compute_ngram_overlap_score(source_full, combined_draft)
        except Exception:
            overlap_score = 0.0

    req = StructuredGenerationRequest(
        model=ctx.model,
        operation="quality_check",
        system_prompt="Evaluate prose quality, formatting, constraints, and close-paraphrase risk.",
        user_prompt=combined_draft[:4000],
        metadata={
            "draft_text": combined_draft,
            "paraphrase_overlap_score": overlap_score,
        },
    )
    res = ctx.call_structured(req, QualityReport.model_json_schema())
    report = QualityReport.model_validate(res.payload)

    art = ctx.repo.save_artifact(
        ctx.project_id,
        artifact_type="quality_report",
        content=report.model_dump_json(indent=2),
        filename_stem="quality_report",
        extension="json",
        source_refs=draft_ids,
        model_info=ModelInfo(provider=res.provider, model=res.model),
        usage=UsageInfo(
            input_tokens=res.usage.input_tokens,
            output_tokens=res.usage.output_tokens,
            is_estimate=res.usage.is_estimate,
        ),
    )
    return StageOutput(
        artifact_ids=[art.artifact_id],
        checkpoint_data={"quality_report": report.model_dump(mode="json")},
    )


def get_transform_handlers() -> dict[str, StageHandler]:
    return {
        "transformation_planning": _stage_transformation_planning,
        "outline_generation": _stage_transform_outline,
        "draft_generation": _stage_draft_generation,
        "originality_and_quality_check": _stage_originality_and_quality_check,
    }


def get_rewrite_handlers() -> dict[str, StageHandler]:
    return {
        "rewrite_draft": _stage_rewrite_draft,
        "originality_and_quality_check": _stage_originality_and_quality_check,
    }
