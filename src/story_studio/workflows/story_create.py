"""Workflow A (Create Story) & Workflow D (Continue Story with Memory)."""

from __future__ import annotations

import json
from typing import Any

from story_studio.core.models import (
    ContinuityReport,
    MemoryCategory,
    MemoryStatus,
    ModelInfo,
    StoryInputAnalysis,
    StoryOutline,
    UsageInfo,
)
from story_studio.orchestrator.engine import StageContext, StageHandler, StageOutput
from story_studio.providers.base import StructuredGenerationRequest, TextGenerationRequest

CREATE_STORY_STAGES = [
    "input_analysis",
    "outline_generation",
    "draft_generation",
    "continuity_check",
]

CONTINUE_STORY_STAGES = [
    "draft_generation",
    "continuity_check",
]


def _render_outline_markdown(outline: StoryOutline) -> str:
    lines = [
        f"# {outline.title}",
        "",
        f"**Logline:** {outline.logline}",
        "",
        f"**Latar:** {outline.setting}",
        "",
        "## Aturan Dunia",
    ]
    for rule in outline.world_rules:
        lines.append(f"- {rule}")
    lines.extend(["", "## Karakter"])
    for ch in outline.characters:
        traits = ", ".join(ch.traits)
        lines.append(f"- **{ch.name}** ({ch.role}) — {traits}. Motivasi: {ch.motivation}")
    lines.extend(["", "## Rencana Bab"])
    for chap in outline.chapters:
        lines.extend(
            [
                f"### Bab {chap.chapter_number}: {chap.title}",
                chap.summary,
                "",
            ]
        )
    return "\n".join(lines).strip() + "\n"


def _stage_input_analysis(ctx: StageContext) -> StageOutput:
    params = ctx.job.params
    project = ctx.repo.get_project(ctx.project_id)
    prompt = str(params.get("prompt", ""))
    language = str(params.get("language") or project.language or "id")
    genre = str(params.get("genre") or project.genre or "general")
    output_format = str(params.get("output_format") or project.output_format or "short_story")
    target_words = int(params.get("target_words") or project.target_words or 1500)
    chapter_count = int(params.get("chapter_count") or 1)

    req = StructuredGenerationRequest(
        model=ctx.model,
        operation="input_analysis",
        system_prompt="Analyze the user's story prompt and extract structured writing constraints.",
        user_prompt=prompt,
        metadata={
            "prompt": prompt,
            "language": language,
            "genre": genre,
            "output_format": output_format,
            "target_words": target_words,
            "chapter_count": chapter_count,
        },
    )
    res = ctx.call_structured(req, StoryInputAnalysis.model_json_schema())
    analysis = StoryInputAnalysis.model_validate(res.payload)
    art = ctx.repo.save_artifact(
        ctx.project_id,
        artifact_type="input_analysis",
        content=analysis.model_dump_json(indent=2),
        filename_stem="input_analysis",
        extension="json",
        model_info=ModelInfo(provider=res.provider, model=res.model),
        usage=UsageInfo(
            input_tokens=res.usage.input_tokens,
            output_tokens=res.usage.output_tokens,
            is_estimate=res.usage.is_estimate,
        ),
    )
    return StageOutput(
        artifact_ids=[art.artifact_id],
        checkpoint_data={"analysis": analysis.model_dump(mode="json")},
    )


def _stage_outline_generation(ctx: StageContext) -> StageOutput:
    project = ctx.repo.get_project(ctx.project_id)
    analysis_data = (ctx.stage_outputs.get("input_analysis") or {}).get("analysis", {})
    premise = str(analysis_data.get("premise") or ctx.job.params.get("prompt") or project.title)
    chapter_count = int(analysis_data.get("chapter_count") or ctx.job.params.get("chapter_count") or 1)

    req = StructuredGenerationRequest(
        model=ctx.model,
        operation="outline_generation",
        system_prompt="Design a coherent story outline, characters, and world rules.",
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
        filename_stem="outline",
        extension="md",
        model_info=ModelInfo(provider=res.provider, model=res.model),
        usage=UsageInfo(
            input_tokens=res.usage.input_tokens,
            output_tokens=res.usage.output_tokens,
            is_estimate=res.usage.is_estimate,
        ),
    )

    target_status = MemoryStatus.CANON if project.auto_commit_canon else MemoryStatus.PROPOSAL
    origin = "canon_decision" if project.auto_commit_canon else "agent_proposal"
    for ch in outline.characters:
        ctx.repo.add_memory_fact(
            ctx.project_id,
            category=MemoryCategory.CHARACTER,
            statement=f"{ch.name} ({ch.role}): {', '.join(ch.traits)}. Motivasi: {ch.motivation}",
            status=target_status,
            origin_type=origin,
            source_artifact_ids=[md_art.artifact_id],
            first_seen_chapter=1,
        )
    for rule in outline.world_rules:
        ctx.repo.add_memory_fact(
            ctx.project_id,
            category=MemoryCategory.WORLD_RULE,
            statement=rule,
            status=target_status,
            origin_type=origin,
            source_artifact_ids=[md_art.artifact_id],
            first_seen_chapter=1,
        )

    return StageOutput(
        artifact_ids=[md_art.artifact_id],
        checkpoint_data={
            "outline": outline.model_dump(mode="json"),
            "outline_artifact_id": md_art.artifact_id,
        },
    )


def _stage_draft_generation(ctx: StageContext) -> StageOutput:
    project = ctx.repo.get_project(ctx.project_id)
    params = ctx.job.params
    canon_facts = ctx.repo.list_memory_facts(ctx.project_id, status=MemoryStatus.CANON)
    canon_lines = [f"- [{f.category.value}] {f.statement}" for f in canon_facts]

    outline_cp = ctx.stage_outputs.get("outline_generation") or {}
    outline_data = outline_cp.get("outline")
    premise = str(
        (ctx.stage_outputs.get("input_analysis") or {}).get("analysis", {}).get("premise")
        or params.get("prompt")
        or params.get("instruction")
        or project.description
        or project.title
    )

    artifact_ids: list[str] = []
    drafts_summary: list[dict[str, Any]] = []

    if ctx.job.workflow == "continue_story":
        existing_drafts = ctx.repo.list_artifacts(ctx.project_id, artifact_type="chapter_draft")
        chapter_num = int(params.get("chapter_number") or (len(existing_drafts) + 1))
        chapter_title = str(params.get("chapter_title") or f"Bab {chapter_num}")
        instruction = str(params.get("instruction") or "Lanjutkan alur cerita secara konsisten.")
        chapters_to_write = [
            {
                "chapter_number": chapter_num,
                "title": chapter_title,
                "summary": instruction,
            }
        ]
    else:
        chapters_to_write = (outline_data or {}).get("chapters") or [
            {"chapter_number": 1, "title": "Bab 1", "summary": premise}
        ]

    for chap in chapters_to_write:
        c_num = int(chap.get("chapter_number", 1))
        c_title = str(chap.get("title", f"Bab {c_num}"))
        c_sum = str(chap.get("summary", premise))

        context_block = "\n".join(canon_lines) if canon_lines else "(Belum ada fakta kanon terkunci)"
        req = TextGenerationRequest(
            model=ctx.model,
            operation="draft_generation",
            system_prompt=(
                f"Write narrative prose in language '{project.language}'. "
                f"Respect canonical project memory:\n{context_block}"
            ),
            user_prompt=f"Chapter {c_num}: {c_title}\nPlan: {c_sum}\nPremise: {premise}",
            metadata={
                "language": project.language,
                "chapter_number": c_num,
                "chapter_title": c_title,
                "premise": premise,
            },
        )
        res = ctx.call_text(req)
        art = ctx.repo.save_artifact(
            ctx.project_id,
            artifact_type="chapter_draft",
            content=res.content.strip() + "\n",
            filename_stem=f"chapter_{c_num:02d}",
            extension="md",
            source_refs=[outline_cp["outline_artifact_id"]] if "outline_artifact_id" in outline_cp else [],
            model_info=ModelInfo(provider=res.provider, model=res.model),
            usage=UsageInfo(
                input_tokens=res.usage.input_tokens,
                output_tokens=res.usage.output_tokens,
                is_estimate=res.usage.is_estimate,
            ),
        )
        artifact_ids.append(art.artifact_id)
        drafts_summary.append(
            {
                "chapter_number": c_num,
                "artifact_id": art.artifact_id,
                "content": res.content,
            }
        )

    return StageOutput(
        artifact_ids=artifact_ids,
        checkpoint_data={"drafts": drafts_summary},
    )


def _stage_continuity_check(ctx: StageContext) -> StageOutput:
    project = ctx.repo.get_project(ctx.project_id)
    canon_facts = ctx.repo.list_memory_facts(ctx.project_id, status=MemoryStatus.CANON)
    canon_statements = [f.statement for f in canon_facts]

    draft_cp = ctx.stage_outputs.get("draft_generation") or {}
    drafts = draft_cp.get("drafts") or []
    combined_text = "\n\n".join(str(d.get("content", "")) for d in drafts)
    last_chapter = int(drafts[-1]["chapter_number"]) if drafts else 1
    draft_artifact_ids = [str(d["artifact_id"]) for d in drafts if "artifact_id" in d]

    req = StructuredGenerationRequest(
        model=ctx.model,
        operation="continuity_check",
        system_prompt="Check the draft against canonical facts and propose new story facts.",
        user_prompt=(
            f"Canon facts:\n{json.dumps(canon_statements, ensure_ascii=False)}\n\n"
            f"Draft excerpt:\n{combined_text[:4000]}"
        ),
        metadata={
            "chapter_number": last_chapter,
            "draft_text": combined_text,
            "canon_facts": canon_statements,
        },
    )
    res = ctx.call_structured(req, ContinuityReport.model_json_schema())
    report = ContinuityReport.model_validate(res.payload)

    art = ctx.repo.save_artifact(
        ctx.project_id,
        artifact_type="continuity_report",
        content=report.model_dump_json(indent=2),
        filename_stem=f"continuity_ch_{last_chapter:02d}",
        extension="json",
        source_refs=draft_artifact_ids,
        model_info=ModelInfo(provider=res.provider, model=res.model),
        usage=UsageInfo(
            input_tokens=res.usage.input_tokens,
            output_tokens=res.usage.output_tokens,
            is_estimate=res.usage.is_estimate,
        ),
    )

    target_status = MemoryStatus.CANON if project.auto_commit_canon else MemoryStatus.PROPOSAL
    origin = "canon_decision" if project.auto_commit_canon else "agent_proposal"
    for item in report.proposed_facts:
        stmt = str(item.get("statement", "")).strip()
        if not stmt:
            continue
        cat_raw = str(item.get("category", "plot"))
        try:
            cat = MemoryCategory(cat_raw)
        except ValueError:
            cat = MemoryCategory.PLOT
        ctx.repo.add_memory_fact(
            ctx.project_id,
            category=cat,
            statement=stmt,
            status=target_status,
            confidence=float(item.get("confidence", 0.85)),
            origin_type=origin,
            source_artifact_ids=[art.artifact_id, *draft_artifact_ids],
            first_seen_chapter=item.get("first_seen_chapter", last_chapter),
        )

    return StageOutput(
        artifact_ids=[art.artifact_id],
        checkpoint_data={"report": report.model_dump(mode="json")},
    )


def get_workflow_handlers(workflow_name: str) -> dict[str, StageHandler]:
    if workflow_name == "create_story":
        return {
            "input_analysis": _stage_input_analysis,
            "outline_generation": _stage_outline_generation,
            "draft_generation": _stage_draft_generation,
            "continuity_check": _stage_continuity_check,
        }
    if workflow_name == "continue_story":
        return {
            "draft_generation": _stage_draft_generation,
            "continuity_check": _stage_continuity_check,
        }
    raise ValueError(f"Unknown workflow '{workflow_name}'.")
