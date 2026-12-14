"""Typer CLI implementation for AI Story Studio with stable JSON output & exit codes."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

import typer

from story_studio import __version__
from story_studio.budgeting.manager import BudgetManager
from story_studio.core.config import load_effective_config
from story_studio.core.exceptions import StoryStudioError, ValidationError
from story_studio.core.models import (
    BudgetPolicy,
    JobStatus,
    MemoryCategory,
    MemoryStatus,
    RightsStatus,
    TransformationMode,
)
from story_studio.exports.exporter import ProjectExporter
from story_studio.media.video import analyze_video_or_frames
from story_studio.orchestrator.engine import WorkflowEngine
from story_studio.providers.registry import build_provider, resolve_provider_and_model
from story_studio.sources.transcript import (
    chunk_transcript,
    import_transcript_file,
    load_normalized_cues,
    parse_transcript_text,
)
from story_studio.sources.youtube import inspect_youtube_url
from story_studio.storage.repository import WorkspaceRepository
from story_studio.workflows import (
    ANALYZE_SOURCE_STAGES,
    CONTINUE_STORY_STAGES,
    CREATE_STORY_STAGES,
    REWRITE_STORY_STAGES,
    TRANSFORM_STORY_STAGES,
    get_workflow_handlers,
)

app = typer.Typer(
    name="story-studio",
    help="AI Story Studio — Portable, agent-agnostic story & video-to-story engine.",
    no_args_is_help=True,
)
project_app = typer.Typer(help="Manage story projects.")
memory_app = typer.Typer(help="Inspect and manage project memory & canon facts.")
usage_app = typer.Typer(help="Estimate and report token/cost usage.")
job_app = typer.Typer(help="Inspect, resume, or cancel workflow jobs.")
youtube_app = typer.Typer(help="Inspect YouTube URLs via permitted metadata endpoints.")
source_app = typer.Typer(help="Import and manage project sources.")
transcript_app = typer.Typer(help="Normalize and chunk transcript files.")
video_app = typer.Typer(help="Sample frames and analyze authorized video media.")
story_app = typer.Typer(help="Analyze sources and run rights-aware transformations.")

app.add_typer(project_app, name="project")
app.add_typer(memory_app, name="memory")
app.add_typer(usage_app, name="usage")
app.add_typer(job_app, name="job")
app.add_typer(youtube_app, name="youtube")
app.add_typer(source_app, name="source")
app.add_typer(transcript_app, name="transcript")
app.add_typer(video_app, name="video")
app.add_typer(story_app, name="story")


def _default_workspace() -> Path:
    return Path(os.environ.get("STORY_STUDIO_WORKSPACE", "workspace"))


def _emit_success(
    *,
    command: str,
    data: Any,
    as_json: bool,
    project_id: str | None = None,
    job_id: str | None = None,
    status: str = "ok",
    warnings: list[str] | None = None,
    human_text: str | None = None,
) -> None:
    if as_json:
        envelope: dict[str, Any] = {
            "ok": True,
            "command": command,
            "status": status,
            "data": data,
            "warnings": warnings or [],
        }
        if project_id is not None:
            envelope["project_id"] = project_id
        if job_id is not None:
            envelope["job_id"] = job_id
        typer.echo(json.dumps(envelope, indent=2, ensure_ascii=False))
    else:
        if human_text is not None:
            typer.echo(human_text)
        else:
            typer.echo(json.dumps(data, indent=2, ensure_ascii=False))
        for w in warnings or []:
            typer.echo(f"[WARNING] {w}", err=True)


def _handle_error(
    exc: Exception,
    *,
    command: str,
    as_json: bool,
    project_id: str | None = None,
    job_id: str | None = None,
) -> None:
    if isinstance(exc, StoryStudioError):
        exit_code = exc.exit_code
        err_dict = exc.to_dict()
        status = "paused_for_confirmation" if exit_code in (4, 7) else "error"
    else:
        exit_code = 1
        err_dict = {
            "code": "INTERNAL_ERROR",
            "category": "internal_error",
            "message": str(exc),
            "retryable": False,
            "suggested_action": None,
            "details": {},
        }
        status = "error"

    if as_json:
        envelope: dict[str, Any] = {
            "ok": False,
            "command": command,
            "status": status,
            "error": err_dict,
        }
        if project_id is not None:
            envelope["project_id"] = project_id
        if job_id is not None:
            envelope["job_id"] = job_id
        if project_id and job_id:
            envelope["resume_command"] = f"story-studio job resume --project {project_id} --job {job_id}"
        typer.echo(json.dumps(envelope, indent=2, ensure_ascii=False))
    else:
        typer.echo(f"Error [{err_dict['code']}]: {err_dict['message']}", err=True)
        if err_dict.get("suggested_action"):
            typer.echo(f"Hint: {err_dict['suggested_action']}", err=True)

    raise typer.Exit(code=exit_code)


@app.command("init")
def init_cmd(
    workspace: Path = typer.Option(_default_workspace(), "--workspace", help="Workspace directory path."),
    json_out: bool = typer.Option(False, "--json", help="Emit machine-readable JSON output."),
) -> None:
    """Initialize a local AI Story Studio workspace."""
    try:
        repo = WorkspaceRepository(workspace)
        root = repo.init_workspace()
        _emit_success(
            command="init",
            data={"workspace": str(root), "projects_dir": str(repo.projects_root)},
            as_json=json_out,
            human_text=f"Initialized workspace at {root}",
        )
    except Exception as exc:
        _handle_error(exc, command="init", as_json=json_out)


# --- Project commands ---

@project_app.command("create")
def project_create(
    project_id: str = typer.Argument(..., help="Unique project identifier (slug)."),
    title: str | None = typer.Option(None, "--title", help="Display title."),
    language: str = typer.Option("id", "--language", help="Target story language (e.g. id, en)."),
    genre: str = typer.Option("general", "--genre", help="Primary genre."),
    output_format: str = typer.Option("short_story", "--format", help="Output format template."),
    target_words: int = typer.Option(1500, "--target-words", help="Target word count."),
    provider: str | None = typer.Option(None, "--provider", help="Preferred AI provider."),
    model: str | None = typer.Option(None, "--model", help="Preferred AI model."),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Create a new story project."""
    try:
        repo = WorkspaceRepository(workspace)
        meta = repo.create_project(
            project_id,
            title=title,
            language=language,
            genre=genre,
            output_format=output_format,
            target_words=target_words,
            provider=provider,
            model=model,
        )
        _emit_success(
            command="project.create",
            project_id=project_id,
            data=meta.model_dump(mode="json"),
            as_json=json_out,
            human_text=f"Created project '{meta.project_id}' ({meta.title})",
        )
    except Exception as exc:
        _handle_error(exc, command="project.create", as_json=json_out, project_id=project_id)


@project_app.command("list")
def project_list(
    include_archived: bool = typer.Option(False, "--all", help="Include archived projects."),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """List workspace projects."""
    try:
        repo = WorkspaceRepository(workspace)
        items = repo.list_projects(include_archived=include_archived)
        lines = [f"- {p.project_id} [{p.status.value}] ({p.language}): {p.title}" for p in items]
        _emit_success(
            command="project.list",
            data=[p.model_dump(mode="json") for p in items],
            as_json=json_out,
            human_text="\n".join(lines) if lines else "No projects found.",
        )
    except Exception as exc:
        _handle_error(exc, command="project.list", as_json=json_out)


@project_app.command("show")
def project_show(
    project_id: str = typer.Argument(...),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Show project metadata and summary counts."""
    try:
        repo = WorkspaceRepository(workspace)
        meta = repo.get_project(project_id)
        artifacts = repo.list_artifacts(project_id)
        facts = repo.list_memory_facts(project_id)
        jobs = repo.list_jobs(project_id)
        payload = {
            "project": meta.model_dump(mode="json"),
            "counts": {
                "artifacts": len(artifacts),
                "memory_facts": len(facts),
                "jobs": len(jobs),
            },
        }
        _emit_success(command="project.show", project_id=project_id, data=payload, as_json=json_out)
    except Exception as exc:
        _handle_error(exc, command="project.show", as_json=json_out, project_id=project_id)


@project_app.command("archive")
def project_archive(
    project_id: str = typer.Argument(...),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Archive a project."""
    try:
        repo = WorkspaceRepository(workspace)
        meta = repo.archive_project(project_id)
        _emit_success(
            command="project.archive",
            project_id=project_id,
            data=meta.model_dump(mode="json"),
            as_json=json_out,
            human_text=f"Archived project '{project_id}'.",
        )
    except Exception as exc:
        _handle_error(exc, command="project.archive", as_json=json_out, project_id=project_id)


@project_app.command("delete")
def project_delete(
    project_id: str = typer.Argument(...),
    yes: bool = typer.Option(False, "--yes", "-y", help="Confirm permanent deletion."),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Delete a project permanently."""
    try:
        if not yes:
            raise ValidationError(
                "Deletion requires '--yes' confirmation flag.",
                code="CONFIRMATION_REQUIRED",
            )
        repo = WorkspaceRepository(workspace)
        repo.delete_project(project_id)
        _emit_success(
            command="project.delete",
            project_id=project_id,
            data={"deleted": True, "project_id": project_id},
            as_json=json_out,
            human_text=f"Deleted project '{project_id}'.",
        )
    except Exception as exc:
        _handle_error(exc, command="project.delete", as_json=json_out, project_id=project_id)


# --- Story Creation & Continuation ---

@app.command("create")
def create_story_cmd(
    project: str = typer.Option(..., "--project", help="Project ID."),
    prompt: str | None = typer.Option(None, "--prompt", help="Story prompt/concept."),
    prompt_file: Path | None = typer.Option(None, "--prompt-file", help="Path to Markdown/text brief."),
    chapters: int = typer.Option(1, "--chapters", help="Number of chapters to plan and draft."),
    target_words: int | None = typer.Option(None, "--target-words"),
    language: str | None = typer.Option(None, "--language"),
    provider: str | None = typer.Option(None, "--provider"),
    model: str | None = typer.Option(None, "--model"),
    max_tokens: int | None = typer.Option(None, "--max-total-tokens", help="Hard token budget cap for this job."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Estimate budget without executing model calls."),
    config_file: Path | None = typer.Option(None, "--config"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Run Workflow A: create outline, story draft, and continuity review from a prompt."""
    job_id: str | None = None
    try:
        if not prompt and not prompt_file:
            raise ValidationError("Provide either '--prompt' or '--prompt-file'.")
        prompt_text = prompt_file.read_text(encoding="utf-8") if prompt_file else str(prompt)

        repo = WorkspaceRepository(workspace)
        proj_meta = repo.get_project(project)
        eff_cfg = load_effective_config(
            project_config=proj_meta.model_dump(mode="json"),
            explicit_config_path=config_file,
            cli_overrides={"logging": {"log_to_stderr": not json_out}},
        )
        prov_id, mod_id = resolve_provider_and_model(
            eff_cfg,
            provider_override=provider or proj_meta.provider,
            model_override=model or proj_meta.model,
        )

        budget_mgr = BudgetManager(eff_cfg.get("pricing", {}))
        estimate = budget_mgr.estimate_workflow(
            workflow="create_story",
            prompt_text=prompt_text,
            provider=prov_id,
            model=mod_id,
            chapter_count=chapters,
            target_words=target_words or proj_meta.target_words or 1500,
        )
        if dry_run:
            _emit_success(
                command="create",
                project_id=project,
                status="estimated",
                data=estimate.model_dump(mode="json"),
                as_json=json_out,
            )
            return

        adapter = build_provider(prov_id, eff_cfg)
        engine = WorkflowEngine(repo, adapter, mod_id, eff_cfg)
        policy = proj_meta.budget.model_copy()
        if max_tokens is not None:
            policy.max_total_tokens = max_tokens

        job = engine.create_job(
            project_id=project,
            workflow="create_story",
            stage_ids=CREATE_STORY_STAGES,
            params={
                "prompt": prompt_text,
                "chapter_count": chapters,
                "target_words": target_words or proj_meta.target_words,
                "language": language or proj_meta.language,
                "genre": proj_meta.genre,
                "output_format": proj_meta.output_format,
            },
            budget_policy=policy,
        )
        job_id = job.job_id
        completed_job, warnings = engine.execute_job(job, get_workflow_handlers("create_story"))
        usage_summary = BudgetManager.summarize_usage(repo.list_usage(project, job_id=job.job_id))

        _emit_success(
            command="create",
            project_id=project,
            job_id=completed_job.job_id,
            status=completed_job.status.value,
            data={
                "job": completed_job.model_dump(mode="json"),
                "estimate": estimate.model_dump(mode="json"),
                "usage": usage_summary,
            },
            warnings=warnings,
            as_json=json_out,
            human_text=f"Story creation completed (job={completed_job.job_id}, tokens={usage_summary['total_tokens']}).",
        )
    except Exception as exc:
        _handle_error(exc, command="create", as_json=json_out, project_id=project, job_id=job_id)


@app.command("continue")
def continue_story_cmd(
    project: str = typer.Option(..., "--project"),
    instruction: str = typer.Option("Lanjutkan alur cerita secara konsisten.", "--instruction"),
    chapter: int | None = typer.Option(None, "--chapter"),
    provider: str | None = typer.Option(None, "--provider"),
    model: str | None = typer.Option(None, "--model"),
    config_file: Path | None = typer.Option(None, "--config"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Run Workflow D: continue an existing story using project memory."""
    job_id: str | None = None
    try:
        repo = WorkspaceRepository(workspace)
        proj_meta = repo.get_project(project)
        eff_cfg = load_effective_config(
            project_config=proj_meta.model_dump(mode="json"),
            explicit_config_path=config_file,
            cli_overrides={"logging": {"log_to_stderr": not json_out}},
        )
        prov_id, mod_id = resolve_provider_and_model(
            eff_cfg,
            provider_override=provider or proj_meta.provider,
            model_override=model or proj_meta.model,
        )
        adapter = build_provider(prov_id, eff_cfg)
        engine = WorkflowEngine(repo, adapter, mod_id, eff_cfg)

        params: dict[str, Any] = {"instruction": instruction}
        if chapter is not None:
            params["chapter_number"] = chapter

        job = engine.create_job(
            project_id=project,
            workflow="continue_story",
            stage_ids=CONTINUE_STORY_STAGES,
            params=params,
            budget_policy=proj_meta.budget,
        )
        job_id = job.job_id
        completed_job, warnings = engine.execute_job(job, get_workflow_handlers("continue_story"))
        usage_summary = BudgetManager.summarize_usage(repo.list_usage(project, job_id=job.job_id))

        _emit_success(
            command="continue",
            project_id=project,
            job_id=completed_job.job_id,
            status=completed_job.status.value,
            data={"job": completed_job.model_dump(mode="json"), "usage": usage_summary},
            warnings=warnings,
            as_json=json_out,
            human_text=f"Story continuation completed (job={completed_job.job_id}).",
        )
    except Exception as exc:
        _handle_error(exc, command="continue", as_json=json_out, project_id=project, job_id=job_id)


# --- Memory commands ---

@memory_app.command("show")
def memory_show(
    project: str = typer.Option(..., "--project"),
    status: MemoryStatus | None = typer.Option(None, "--status"),
    category: MemoryCategory | None = typer.Option(None, "--category"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """List project memory facts."""
    try:
        repo = WorkspaceRepository(workspace)
        facts = repo.list_memory_facts(project, status=status, category=category)
        lines = [f"- {f.fact_id} [{f.status.value}] ({f.category.value}): {f.statement}" for f in facts]
        _emit_success(
            command="memory.show",
            project_id=project,
            data=[f.model_dump(mode="json") for f in facts],
            as_json=json_out,
            human_text="\n".join(lines) if lines else "No memory facts found.",
        )
    except Exception as exc:
        _handle_error(exc, command="memory.show", as_json=json_out, project_id=project)


@memory_app.command("propose")
def memory_propose(
    project: str = typer.Option(..., "--project"),
    category: MemoryCategory = typer.Option(MemoryCategory.PLOT, "--category"),
    statement: str = typer.Option(..., "--statement"),
    canon: bool = typer.Option(False, "--canon", help="Commit directly as canon fact."),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Add a new memory proposal or canon fact."""
    try:
        repo = WorkspaceRepository(workspace)
        fact = repo.add_memory_fact(
            project,
            category=category,
            statement=statement,
            status=MemoryStatus.CANON if canon else MemoryStatus.PROPOSAL,
            origin_type="canon_decision" if canon else "agent_proposal",
            updated_by="user" if canon else "agent",
        )
        _emit_success(
            command="memory.propose",
            project_id=project,
            data=fact.model_dump(mode="json"),
            as_json=json_out,
            human_text=f"Added memory fact {fact.fact_id} [{fact.status.value}]",
        )
    except Exception as exc:
        _handle_error(exc, command="memory.propose", as_json=json_out, project_id=project)


@memory_app.command("approve")
def memory_approve(
    project: str = typer.Option(..., "--project"),
    fact_id: str = typer.Option(..., "--fact-id"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Promote a proposed memory fact to canon."""
    try:
        repo = WorkspaceRepository(workspace)
        fact = repo.approve_memory_fact(project, fact_id)
        _emit_success(
            command="memory.approve",
            project_id=project,
            data=fact.model_dump(mode="json"),
            as_json=json_out,
            human_text=f"Approved {fact.fact_id} as CANON.",
        )
    except Exception as exc:
        _handle_error(exc, command="memory.approve", as_json=json_out, project_id=project)


@memory_app.command("edit")
def memory_edit(
    project: str = typer.Option(..., "--project"),
    fact_id: str = typer.Option(..., "--fact-id"),
    statement: str = typer.Option(..., "--statement"),
    supersede: bool = typer.Option(False, "--supersede", help="Keep old fact as superseded and create new canon fact."),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Edit or supersede an existing memory fact."""
    try:
        repo = WorkspaceRepository(workspace)
        if supersede:
            old_f, new_f = repo.supersede_memory_fact(project, fact_id, statement)
            data = {"superseded": old_f.model_dump(mode="json"), "new_canon": new_f.model_dump(mode="json")}
            msg = f"Superseded {old_f.fact_id} with {new_f.fact_id}."
        else:
            fact = repo.update_memory_fact(project, fact_id, statement=statement, updated_by="user")
            data = fact.model_dump(mode="json")
            msg = f"Updated {fact.fact_id}."
        _emit_success(command="memory.edit", project_id=project, data=data, as_json=json_out, human_text=msg)
    except Exception as exc:
        _handle_error(exc, command="memory.edit", as_json=json_out, project_id=project)


# --- Usage commands ---

@usage_app.command("estimate")
def usage_estimate(
    project: str = typer.Option(..., "--project"),
    prompt: str = typer.Option("", "--prompt"),
    chapters: int = typer.Option(1, "--chapters"),
    target_words: int = typer.Option(1500, "--target-words"),
    provider: str | None = typer.Option(None, "--provider"),
    model: str | None = typer.Option(None, "--model"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Estimate tokens and cost before running a story job."""
    try:
        repo = WorkspaceRepository(workspace)
        proj_meta = repo.get_project(project)
        eff_cfg = load_effective_config(project_config=proj_meta.model_dump(mode="json"))
        prov_id, mod_id = resolve_provider_and_model(
            eff_cfg,
            provider_override=provider or proj_meta.provider,
            model_override=model or proj_meta.model,
        )
        mgr = BudgetManager(eff_cfg.get("pricing", {}))
        est = mgr.estimate_workflow(
            workflow="create_story",
            prompt_text=prompt,
            provider=prov_id,
            model=mod_id,
            chapter_count=chapters,
            target_words=target_words,
        )
        _emit_success(
            command="usage.estimate",
            project_id=project,
            status="estimated",
            data=est.model_dump(mode="json"),
            as_json=json_out,
        )
    except Exception as exc:
        _handle_error(exc, command="usage.estimate", as_json=json_out, project_id=project)


@usage_app.command("report")
def usage_report(
    project: str = typer.Option(..., "--project"),
    job_id: str | None = typer.Option(None, "--job"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Report recorded token and cost usage for a project or job."""
    try:
        repo = WorkspaceRepository(workspace)
        records = repo.list_usage(project, job_id=job_id)
        summary = BudgetManager.summarize_usage(records)
        _emit_success(
            command="usage.report",
            project_id=project,
            job_id=job_id,
            data={"summary": summary, "records": [r.model_dump(mode="json") for r in records]},
            as_json=json_out,
        )
    except Exception as exc:
        _handle_error(exc, command="usage.report", as_json=json_out, project_id=project, job_id=job_id)


# --- Job commands ---

@job_app.command("show")
def job_show(
    project: str = typer.Option(..., "--project"),
    job_id: str = typer.Option(..., "--job"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Show job status and stage checkpoints."""
    try:
        repo = WorkspaceRepository(workspace)
        job = repo.get_job(project, job_id)
        _emit_success(
            command="job.show",
            project_id=project,
            job_id=job_id,
            status=job.status.value,
            data=job.model_dump(mode="json"),
            as_json=json_out,
        )
    except Exception as exc:
        _handle_error(exc, command="job.show", as_json=json_out, project_id=project, job_id=job_id)


@job_app.command("resume")
def job_resume(
    project: str = typer.Option(..., "--project"),
    job_id: str = typer.Option(..., "--job"),
    max_tokens: int | None = typer.Option(None, "--max-total-tokens", help="Optionally raise token budget before resuming."),
    provider: str | None = typer.Option(None, "--provider"),
    model: str | None = typer.Option(None, "--model"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Resume a paused or failed job from its last valid checkpoint."""
    try:
        repo = WorkspaceRepository(workspace)
        proj_meta = repo.get_project(project)
        job = repo.get_job(project, job_id)
        if max_tokens is not None:
            job.budget_policy.max_total_tokens = max_tokens
            repo.save_job(job)

        eff_cfg = load_effective_config(
            project_config=proj_meta.model_dump(mode="json"),
            cli_overrides={"logging": {"log_to_stderr": not json_out}},
        )
        prov_id, mod_id = resolve_provider_and_model(
            eff_cfg,
            provider_override=provider or proj_meta.provider,
            model_override=model or proj_meta.model,
        )
        adapter = build_provider(prov_id, eff_cfg)
        engine = WorkflowEngine(repo, adapter, mod_id, eff_cfg)
        completed_job, warnings = engine.execute_job(job, get_workflow_handlers(job.workflow))
        _emit_success(
            command="job.resume",
            project_id=project,
            job_id=completed_job.job_id,
            status=completed_job.status.value,
            data=completed_job.model_dump(mode="json"),
            warnings=warnings,
            as_json=json_out,
            human_text=f"Resumed and completed job '{completed_job.job_id}'.",
        )
    except Exception as exc:
        _handle_error(exc, command="job.resume", as_json=json_out, project_id=project, job_id=job_id)


@job_app.command("cancel")
def job_cancel(
    project: str = typer.Option(..., "--project"),
    job_id: str = typer.Option(..., "--job"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Cancel a pending, paused, or failed job."""
    try:
        repo = WorkspaceRepository(workspace)
        job = repo.get_job(project, job_id)
        job.status = JobStatus.CANCELLED
        repo.save_job(job)
        _emit_success(
            command="job.cancel",
            project_id=project,
            job_id=job_id,
            status=job.status.value,
            data=job.model_dump(mode="json"),
            as_json=json_out,
            human_text=f"Cancelled job '{job_id}'.",
        )
    except Exception as exc:
        _handle_error(exc, command="job.cancel", as_json=json_out, project_id=project, job_id=job_id)


# --- Export & Doctor ---

@app.command("export")
def export_cmd(
    project: str = typer.Option(..., "--project"),
    formats: str = typer.Option("md", "--format", help="Comma-separated formats: md,txt,json,html,docx,pdf"),
    scope: str = typer.Option("all", "--scope", help="all|story|outline|memory|analysis|story_map"),
    out: Path | None = typer.Option(None, "--out", help="Optional custom output directory."),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Export story artifacts and project memory."""
    try:
        repo = WorkspaceRepository(workspace)
        exporter = ProjectExporter(repo)
        fmt_list = [f.strip() for f in formats.split(",") if f.strip()]
        outputs = exporter.export(project, formats=fmt_list, scope=scope, out_dir=out)
        lines = [f"- {o['format']}: {o['path']} ({o['bytes']} bytes)" for o in outputs]
        _emit_success(
            command="export",
            project_id=project,
            data={"exports": outputs},
            as_json=json_out,
            human_text="\n".join(lines),
        )
    except Exception as exc:
        _handle_error(exc, command="export", as_json=json_out, project_id=project)


# --- Project Bundles (PRJ-005) ---

@project_app.command("export-bundle")
def project_export_bundle(
    project_id: str = typer.Argument(...),
    out: Path = typer.Option(..., "--out", help="Output .zip bundle path."),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Export a complete portable project ZIP bundle."""
    try:
        repo = WorkspaceRepository(workspace)
        zip_path = repo.export_bundle(project_id, out)
        _emit_success(
            command="project.export-bundle",
            project_id=project_id,
            data={"bundle_path": str(zip_path), "bytes": zip_path.stat().st_size},
            as_json=json_out,
            human_text=f"Exported project bundle to {zip_path}",
        )
    except Exception as exc:
        _handle_error(exc, command="project.export-bundle", as_json=json_out, project_id=project_id)


@project_app.command("import-bundle")
def project_import_bundle(
    bundle: Path = typer.Argument(..., help="Path to .zip project bundle."),
    project_id: str | None = typer.Option(None, "--project-id", help="Optional new project ID."),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Import a portable project ZIP bundle into workspace."""
    try:
        repo = WorkspaceRepository(workspace)
        meta = repo.import_bundle(bundle, target_project_id=project_id)
        _emit_success(
            command="project.import-bundle",
            project_id=meta.project_id,
            data=meta.model_dump(mode="json"),
            as_json=json_out,
            human_text=f"Imported project '{meta.project_id}'.",
        )
    except Exception as exc:
        _handle_error(exc, command="project.import-bundle", as_json=json_out, project_id=project_id)


# --- Standalone Outline, Write, & Rewrite ---

@app.command("outline")
def outline_cmd(
    project: str = typer.Option(..., "--project"),
    prompt: str = typer.Option(..., "--prompt"),
    chapters: int = typer.Option(1, "--chapters"),
    provider: str | None = typer.Option(None, "--provider"),
    model: str | None = typer.Option(None, "--model"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Generate a story outline without immediately drafting chapters."""
    try:
        repo = WorkspaceRepository(workspace)
        proj = repo.get_project(project)
        eff_cfg = load_effective_config(
            project_config=proj.model_dump(mode="json"),
            cli_overrides={"logging": {"log_to_stderr": not json_out}},
        )
        prov_id, mod_id = resolve_provider_and_model(
            eff_cfg, provider_override=provider or proj.provider, model_override=model or proj.model
        )
        engine = WorkflowEngine(repo, build_provider(prov_id, eff_cfg), mod_id, eff_cfg)
        job = engine.create_job(
            project_id=project,
            workflow="create_story",
            stage_ids=["input_analysis", "outline_generation"],
            params={"prompt": prompt, "chapter_count": chapters},
            budget_policy=proj.budget,
        )
        done, warnings = engine.execute_job(job, get_workflow_handlers("create_story"))
        _emit_success(
            command="outline",
            project_id=project,
            job_id=done.job_id,
            status=done.status.value,
            data=done.model_dump(mode="json"),
            warnings=warnings,
            as_json=json_out,
        )
    except Exception as exc:
        _handle_error(exc, command="outline", as_json=json_out, project_id=project)


@app.command("write")
def write_cmd(
    project: str = typer.Option(..., "--project"),
    instruction: str = typer.Option("Tulis adegan/bab sesuai outline proyek.", "--instruction"),
    chapter: int = typer.Option(1, "--chapter"),
    provider: str | None = typer.Option(None, "--provider"),
    model: str | None = typer.Option(None, "--model"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Draft a chapter using project memory and outline context."""
    try:
        repo = WorkspaceRepository(workspace)
        proj = repo.get_project(project)
        eff_cfg = load_effective_config(
            project_config=proj.model_dump(mode="json"),
            cli_overrides={"logging": {"log_to_stderr": not json_out}},
        )
        prov_id, mod_id = resolve_provider_and_model(
            eff_cfg, provider_override=provider or proj.provider, model_override=model or proj.model
        )
        engine = WorkflowEngine(repo, build_provider(prov_id, eff_cfg), mod_id, eff_cfg)
        job = engine.create_job(
            project_id=project,
            workflow="continue_story",
            stage_ids=CONTINUE_STORY_STAGES,
            params={"instruction": instruction, "chapter_number": chapter},
            budget_policy=proj.budget,
        )
        done, warnings = engine.execute_job(job, get_workflow_handlers("continue_story"))
        _emit_success(
            command="write",
            project_id=project,
            job_id=done.job_id,
            status=done.status.value,
            data=done.model_dump(mode="json"),
            warnings=warnings,
            as_json=json_out,
        )
    except Exception as exc:
        _handle_error(exc, command="write", as_json=json_out, project_id=project)


@app.command("rewrite")
def rewrite_cmd(
    project: str = typer.Option(..., "--project"),
    target: str | None = typer.Option(None, "--target", help="Artifact ID to rewrite (defaults to latest draft)."),
    instruction: str = typer.Option("Perbaiki alur, dialog, dan keterbacaan draf.", "--instruction"),
    provider: str | None = typer.Option(None, "--provider"),
    model: str | None = typer.Option(None, "--model"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Rewrite or expand an existing story draft and run quality checks."""
    try:
        repo = WorkspaceRepository(workspace)
        proj = repo.get_project(project)
        eff_cfg = load_effective_config(
            project_config=proj.model_dump(mode="json"),
            cli_overrides={"logging": {"log_to_stderr": not json_out}},
        )
        prov_id, mod_id = resolve_provider_and_model(
            eff_cfg, provider_override=provider or proj.provider, model_override=model or proj.model
        )
        engine = WorkflowEngine(repo, build_provider(prov_id, eff_cfg), mod_id, eff_cfg)
        job = engine.create_job(
            project_id=project,
            workflow="rewrite_story",
            stage_ids=REWRITE_STORY_STAGES,
            params={"target_artifact_id": target, "instruction": instruction},
            budget_policy=proj.budget,
        )
        done, warnings = engine.execute_job(job, get_workflow_handlers("rewrite_story"))
        _emit_success(
            command="rewrite",
            project_id=project,
            job_id=done.job_id,
            status=done.status.value,
            data=done.model_dump(mode="json"),
            warnings=warnings,
            as_json=json_out,
        )
    except Exception as exc:
        _handle_error(exc, command="rewrite", as_json=json_out, project_id=project)


# --- Phase 3: YouTube, Source, & Transcript ---

@youtube_app.command("inspect")
def youtube_inspect_cmd(
    url: str = typer.Option(..., "--url", help="YouTube video URL."),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Validate a YouTube URL and inspect public metadata & caption availability."""
    try:
        res = inspect_youtube_url(url)
        _emit_success(
            command="youtube.inspect",
            data=res.model_dump(mode="json"),
            as_json=json_out,
            human_text=f"Video {res.video_id} | accessible={res.accessible} | transcript_available={res.transcript_available}",
        )
    except Exception as exc:
        _handle_error(exc, command="youtube.inspect", as_json=json_out)


@source_app.command("import")
def source_import_cmd(
    project: str = typer.Option(..., "--project"),
    file: Path = typer.Option(..., "--file", help="Path to SRT, VTT, TXT, or JSON transcript."),
    title: str = typer.Option("", "--title"),
    creator: str = typer.Option("", "--creator"),
    source_url: str = typer.Option("", "--source-url"),
    rights_status: RightsStatus = typer.Option(RightsStatus.UNKNOWN, "--rights-status"),
    rights_notes: str = typer.Option("", "--rights-notes"),
    language: str | None = typer.Option(None, "--language"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Import and normalize a transcript/subtitle file into a project."""
    try:
        repo = WorkspaceRepository(workspace)
        src, cues = import_transcript_file(
            repo,
            project,
            file,
            title=title,
            creator=creator,
            source_url=source_url,
            rights_status=rights_status,
            rights_notes=rights_notes,
            language=language,
        )
        _emit_success(
            command="source.import",
            project_id=project,
            data={"source": src.model_dump(mode="json"), "cue_count": len(cues)},
            as_json=json_out,
            human_text=f"Imported source {src.source_id} ({len(cues)} cues).",
        )
    except Exception as exc:
        _handle_error(exc, command="source.import", as_json=json_out, project_id=project)


@transcript_app.command("normalize")
def transcript_normalize_cmd(
    file: Path = typer.Option(..., "--file"),
    fmt: str | None = typer.Option(None, "--format", help="srt|vtt|txt|json"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Normalize a transcript file and print timestamped cues."""
    try:
        if not file.exists():
            raise ValidationError(f"File not found: {file}")
        detected = fmt or file.suffix.lstrip(".") or "txt"
        cues = parse_transcript_text(file.read_text(encoding="utf-8"), detected)
        _emit_success(
            command="transcript.normalize",
            data={"cue_count": len(cues), "cues": [c.model_dump(mode="json") for c in cues]},
            as_json=json_out,
        )
    except Exception as exc:
        _handle_error(exc, command="transcript.normalize", as_json=json_out)


@transcript_app.command("chunk")
def transcript_chunk_cmd(
    project: str = typer.Option(..., "--project"),
    source_id: str = typer.Option(..., "--source-id"),
    max_chars: int = typer.Option(2400, "--max-chars"),
    overlap_cues: int = typer.Option(1, "--overlap-cues"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Split an imported project transcript into semantic chunks."""
    try:
        repo = WorkspaceRepository(workspace)
        cues = load_normalized_cues(repo, project, source_id)
        chunks = chunk_transcript(cues, source_id=source_id, max_chars=max_chars, overlap_cues=overlap_cues)
        _emit_success(
            command="transcript.chunk",
            project_id=project,
            data={"chunk_count": len(chunks), "chunks": [c.model_dump(mode="json") for c in chunks]},
            as_json=json_out,
        )
    except Exception as exc:
        _handle_error(exc, command="transcript.chunk", as_json=json_out, project_id=project)


# --- Phase 4: Video Visual Analysis ---

@video_app.command("analyze")
def video_analyze_cmd(
    project: str = typer.Option(..., "--project"),
    media: Path = typer.Option(..., "--media", help="Authorized video file or directory of sampled frames."),
    sampling_mode: str = typer.Option("fixed_interval", "--sampling-mode", help="fixed_interval|scene_change|timestamps"),
    interval_seconds: float = typer.Option(10.0, "--interval"),
    max_frames: int = typer.Option(12, "--max-frames"),
    provider: str | None = typer.Option(None, "--provider"),
    model: str | None = typer.Option(None, "--model"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Sample frames from authorized media and analyze with a vision model (or fall back gracefully)."""
    try:
        repo = WorkspaceRepository(workspace)
        proj = repo.get_project(project)
        eff_cfg = load_effective_config(project_config=proj.model_dump(mode="json"))
        prov_id, mod_id = resolve_provider_and_model(
            eff_cfg, provider_override=provider or proj.provider, model_override=model or proj.model
        )
        adapter = build_provider(prov_id, eff_cfg)
        mgr = BudgetManager(eff_cfg.get("pricing", {}))
        out = analyze_video_or_frames(
            repo,
            project,
            media,
            provider=adapter,
            model=mod_id,
            budget_manager=mgr,
            budget_policy=proj.budget,
            sampling_mode=sampling_mode,  # type: ignore[arg-type]
            interval_seconds=interval_seconds,
            max_frames=max_frames,
        )
        warnings = [out.fallback_reason] if out.fallback_reason else []
        _emit_success(
            command="video.analyze",
            project_id=project,
            status=out.status,
            data=out.model_dump(mode="json"),
            warnings=warnings,
            as_json=json_out,
        )
    except Exception as exc:
        _handle_error(exc, command="video.analyze", as_json=json_out, project_id=project)


# --- Phase 3 & 5: Story Analyze & Transform ---

@story_app.command("analyze")
def story_analyze_cmd(
    project: str = typer.Option(..., "--project"),
    source_id: str = typer.Option(..., "--source-id"),
    media: Path | None = typer.Option(None, "--media", help="Optional authorized video or frame directory."),
    visual_analysis: bool = typer.Option(True, "--visual/--no-visual"),
    max_chunk_chars: int = typer.Option(2400, "--max-chunk-chars"),
    provider: str | None = typer.Option(None, "--provider"),
    model: str | None = typer.Option(None, "--model"),
    vision_model: str | None = typer.Option(None, "--vision-model"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Analyze a source transcript (and optional visual media) into a Global Story Map."""
    job_id: str | None = None
    try:
        repo = WorkspaceRepository(workspace)
        proj = repo.get_project(project)
        eff_cfg = load_effective_config(
            project_config=proj.model_dump(mode="json"),
            cli_overrides={"logging": {"log_to_stderr": not json_out}},
        )
        prov_id, mod_id = resolve_provider_and_model(
            eff_cfg, provider_override=provider or proj.provider, model_override=model or proj.model
        )
        engine = WorkflowEngine(repo, build_provider(prov_id, eff_cfg), mod_id, eff_cfg)
        job = engine.create_job(
            project_id=project,
            workflow="analyze_source",
            stage_ids=ANALYZE_SOURCE_STAGES,
            params={
                "source_id": source_id,
                "media_path": str(media) if media else None,
                "visual_analysis": visual_analysis and (media is not None),
                "max_chunk_chars": max_chunk_chars,
                "vision_model": vision_model or mod_id,
            },
            budget_policy=proj.budget,
        )
        job_id = job.job_id
        done, warnings = engine.execute_job(job, get_workflow_handlers("analyze_source"))
        usage_summary = BudgetManager.summarize_usage(repo.list_usage(project, job_id=done.job_id))
        _emit_success(
            command="story.analyze",
            project_id=project,
            job_id=done.job_id,
            status=done.status.value,
            data={"job": done.model_dump(mode="json"), "usage": usage_summary},
            warnings=warnings,
            as_json=json_out,
        )
    except Exception as exc:
        _handle_error(exc, command="story.analyze", as_json=json_out, project_id=project, job_id=job_id)


@story_app.command("transform")
def story_transform_cmd(
    project: str = typer.Option(..., "--project"),
    source_id: str = typer.Option(..., "--source-id"),
    mode: TransformationMode = typer.Option(TransformationMode.THEMATIC_INSPIRATION, "--mode"),
    rights_confirmed: bool = typer.Option(False, "--rights-confirmed", help="Confirm ownership/license for close adaptation."),
    chapters: int = typer.Option(1, "--chapters"),
    provider: str | None = typer.Option(None, "--provider"),
    model: str | None = typer.Option(None, "--model"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Create a rights-aware transformative story from an analyzed source."""
    job_id: str | None = None
    try:
        repo = WorkspaceRepository(workspace)
        proj = repo.get_project(project)
        eff_cfg = load_effective_config(
            project_config=proj.model_dump(mode="json"),
            cli_overrides={"logging": {"log_to_stderr": not json_out}},
        )
        prov_id, mod_id = resolve_provider_and_model(
            eff_cfg, provider_override=provider or proj.provider, model_override=model or proj.model
        )
        engine = WorkflowEngine(repo, build_provider(prov_id, eff_cfg), mod_id, eff_cfg)
        job = engine.create_job(
            project_id=project,
            workflow="transform_story",
            stage_ids=TRANSFORM_STORY_STAGES,
            params={
                "source_id": source_id,
                "mode": mode.value,
                "rights_confirmed": rights_confirmed,
                "chapter_count": chapters,
            },
            budget_policy=proj.budget,
        )
        job_id = job.job_id
        done, warnings = engine.execute_job(job, get_workflow_handlers("transform_story"))
        usage_summary = BudgetManager.summarize_usage(repo.list_usage(project, job_id=done.job_id))
        _emit_success(
            command="story.transform",
            project_id=project,
            job_id=done.job_id,
            status=done.status.value,
            data={"job": done.model_dump(mode="json"), "usage": usage_summary},
            warnings=warnings,
            as_json=json_out,
        )
    except Exception as exc:
        _handle_error(exc, command="story.transform", as_json=json_out, project_id=project, job_id=job_id)


# --- Phase 6: Optional API & MCP Launchers ---

@app.command("serve-api")
def serve_api_cmd(
    host: str = typer.Option("0.0.0.0", "--host"),
    port: int = typer.Option(8000, "--port"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
) -> None:
    """Start the optional FastAPI HTTP server."""
    import uvicorn

    from story_studio.api.http import create_app

    api = create_app(workspace)
    uvicorn.run(api, host=host, port=port)


@app.command("serve-mcp")
def serve_mcp_cmd(
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
) -> None:
    """Run the optional MCP JSON-RPC stdio server."""
    from story_studio.api.mcp_server import MCPToolDispatcher

    dispatcher = MCPToolDispatcher(workspace)
    dispatcher.serve_stdio()


@app.command("doctor")
def doctor_cmd(
    check_providers: bool = typer.Option(True, "--check-providers/--no-check-providers"),
    workspace: Path = typer.Option(_default_workspace(), "--workspace"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Inspect runtime dependencies, optional media tools, and provider health."""
    try:
        eff_cfg = load_effective_config()
        provider_statuses: list[dict[str, Any]] = []
        if check_providers:
            providers_cfg = (eff_cfg.get("models") or {}).get("providers", {})
            for pid in providers_cfg:
                adapter = build_provider(pid, eff_cfg)
                provider_statuses.append(adapter.health_check().model_dump(mode="json"))

        report = {
            "version": __version__,
            "python_version": sys.version.split()[0],
            "workspace": str(Path(workspace).resolve()),
            "ffmpeg_available": shutil.which("ffmpeg") is not None,
            "optional_exports": {
                "python_docx": _module_available("docx"),
                "reportlab": _module_available("reportlab"),
            },
            "providers": provider_statuses,
        }
        _emit_success(command="doctor", data=report, as_json=json_out)
    except Exception as exc:
        _handle_error(exc, command="doctor", as_json=json_out)


def _module_available(module_name: str) -> bool:
    try:
        __import__(module_name)
        return True
    except ImportError:
        return False


def main() -> None:
    app()


if __name__ == "__main__":
    main()
