"""Optional FastAPI HTTP service adapter for AI Story Studio."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from story_studio import __version__
from story_studio.analysis.source_pipeline import ANALYZE_SOURCE_STAGES
from story_studio.budgeting.manager import BudgetManager
from story_studio.core.config import load_effective_config
from story_studio.core.exceptions import StoryStudioError
from story_studio.core.models import JobStatus, MemoryStatus, RightsStatus, TransformationMode
from story_studio.exports.exporter import ProjectExporter
from story_studio.orchestrator.engine import WorkflowEngine
from story_studio.providers.registry import build_provider, resolve_provider_and_model
from story_studio.sources.transcript import import_transcript_file
from story_studio.sources.youtube import inspect_youtube_url
from story_studio.storage.repository import WorkspaceRepository
from story_studio.workflows import (
    CREATE_STORY_STAGES,
    TRANSFORM_STORY_STAGES,
    get_workflow_handlers,
)


class CreateProjectBody(BaseModel):
    project_id: str
    title: str | None = None
    language: str = "id"
    genre: str = "general"
    output_format: str = "short_story"
    target_words: int = 1500


class StartStoryJobBody(BaseModel):
    prompt: str
    chapters: int = 1
    target_words: int | None = None
    max_total_tokens: int | None = None


class StartAnalyzeJobBody(BaseModel):
    source_id: str
    visual_analysis: bool = False
    media_path: str | None = None


class StartTransformJobBody(BaseModel):
    source_id: str
    mode: TransformationMode = TransformationMode.THEMATIC_INSPIRATION
    rights_confirmed: bool = False
    preserve_themes: list[str] = Field(default_factory=list)
    chapters: int = 1


class ImportTranscriptBody(BaseModel):
    file_path: str
    title: str = ""
    rights_status: RightsStatus = RightsStatus.UNKNOWN
    rights_notes: str = ""


class ExportBody(BaseModel):
    formats: list[str] = Field(default_factory=lambda: ["md"])
    scope: str = "all"


class MemoryPatchBody(BaseModel):
    status: MemoryStatus | None = None
    statement: str | None = None


def create_app(workspace: Path | str | None = None) -> FastAPI:
    ws_path = Path(workspace or os.environ.get("STORY_STUDIO_WORKSPACE", "workspace"))
    repo = WorkspaceRepository(ws_path)
    repo.init_workspace()

    api = FastAPI(title="AI Story Studio API", version=__version__)

    def _run_job_bg(project_id: str, job_id: str) -> None:
        proj = repo.get_project(project_id)
        cfg = load_effective_config(project_config=proj.model_dump(mode="json"))
        prov_id, mod_id = resolve_provider_and_model(
            cfg, provider_override=proj.provider, model_override=proj.model
        )
        adapter = build_provider(prov_id, cfg)
        engine = WorkflowEngine(repo, adapter, mod_id, cfg)
        job = repo.get_job(project_id, job_id)
        try:
            engine.execute_job(job, get_workflow_handlers(job.workflow))
        except Exception:
            # Job state & error details are already persisted by WorkflowEngine
            pass

    @api.get("/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "version": __version__, "workspace": str(repo.workspace_root)}

    @api.get("/capabilities")
    def capabilities() -> dict[str, Any]:
        cfg = load_effective_config()
        providers_cfg = (cfg.get("models") or {}).get("providers", {})
        details = []
        for pid in providers_cfg:
            adapter = build_provider(pid, cfg)
            details.append(adapter.health_check().model_dump(mode="json"))
        return {"ok": True, "providers": details, "export_formats": sorted(ProjectExporter.SUPPORTED_FORMATS)}

    @api.post("/projects", status_code=201)
    def create_project(body: CreateProjectBody) -> dict[str, Any]:
        try:
            meta = repo.create_project(
                body.project_id,
                title=body.title,
                language=body.language,
                genre=body.genre,
                output_format=body.output_format,
                target_words=body.target_words,
            )
            return {"ok": True, "project": meta.model_dump(mode="json")}
        except StoryStudioError as exc:
            raise HTTPException(status_code=400, detail=exc.to_dict()) from exc

    @api.get("/projects")
    def list_projects() -> dict[str, Any]:
        return {"ok": True, "projects": [p.model_dump(mode="json") for p in repo.list_projects()]}

    @api.get("/projects/{project_id}")
    def get_project(project_id: str) -> dict[str, Any]:
        try:
            return {"ok": True, "project": repo.get_project(project_id).model_dump(mode="json")}
        except StoryStudioError as exc:
            raise HTTPException(status_code=404, detail=exc.to_dict()) from exc

    @api.delete("/projects/{project_id}")
    def delete_project(project_id: str) -> dict[str, Any]:
        try:
            repo.delete_project(project_id)
            return {"ok": True, "deleted": True}
        except StoryStudioError as exc:
            raise HTTPException(status_code=404, detail=exc.to_dict()) from exc

    @api.post("/projects/{project_id}/sources/youtube-inspect")
    def youtube_inspect(project_id: str, url: str) -> dict[str, Any]:
        try:
            repo.get_project(project_id)
            res = inspect_youtube_url(url)
            return {"ok": True, "inspection": res.model_dump(mode="json")}
        except StoryStudioError as exc:
            raise HTTPException(status_code=400, detail=exc.to_dict()) from exc

    @api.post("/projects/{project_id}/sources/import-transcript")
    def import_transcript(project_id: str, body: ImportTranscriptBody) -> dict[str, Any]:
        try:
            src, cues = import_transcript_file(
                repo,
                project_id,
                Path(body.file_path),
                title=body.title,
                rights_status=body.rights_status,
                rights_notes=body.rights_notes,
            )
            return {"ok": True, "source": src.model_dump(mode="json"), "cue_count": len(cues)}
        except StoryStudioError as exc:
            raise HTTPException(status_code=400, detail=exc.to_dict()) from exc

    @api.post("/projects/{project_id}/jobs/story", status_code=202)
    def start_story_job(
        project_id: str, body: StartStoryJobBody, bg: BackgroundTasks
    ) -> dict[str, Any]:
        try:
            proj = repo.get_project(project_id)
            cfg = load_effective_config(project_config=proj.model_dump(mode="json"))
            prov_id, mod_id = resolve_provider_and_model(cfg, provider_override=proj.provider, model_override=proj.model)
            engine = WorkflowEngine(repo, build_provider(prov_id, cfg), mod_id, cfg)
            policy = proj.budget.model_copy()
            if body.max_total_tokens is not None:
                policy.max_total_tokens = body.max_total_tokens
            job = engine.create_job(
                project_id=project_id,
                workflow="create_story",
                stage_ids=CREATE_STORY_STAGES,
                params={
                    "prompt": body.prompt,
                    "chapter_count": body.chapters,
                    "target_words": body.target_words or proj.target_words,
                },
                budget_policy=policy,
            )
            bg.add_task(_run_job_bg, project_id, job.job_id)
            return {"ok": True, "job_id": job.job_id, "status": job.status.value}
        except StoryStudioError as exc:
            raise HTTPException(status_code=400, detail=exc.to_dict()) from exc

    @api.post("/projects/{project_id}/jobs/analyze", status_code=202)
    def start_analyze_job(
        project_id: str, body: StartAnalyzeJobBody, bg: BackgroundTasks
    ) -> dict[str, Any]:
        try:
            proj = repo.get_project(project_id)
            cfg = load_effective_config(project_config=proj.model_dump(mode="json"))
            prov_id, mod_id = resolve_provider_and_model(cfg, provider_override=proj.provider, model_override=proj.model)
            engine = WorkflowEngine(repo, build_provider(prov_id, cfg), mod_id, cfg)
            job = engine.create_job(
                project_id=project_id,
                workflow="analyze_source",
                stage_ids=ANALYZE_SOURCE_STAGES,
                params={
                    "source_id": body.source_id,
                    "visual_analysis": body.visual_analysis,
                    "media_path": body.media_path,
                },
                budget_policy=proj.budget,
            )
            bg.add_task(_run_job_bg, project_id, job.job_id)
            return {"ok": True, "job_id": job.job_id, "status": job.status.value}
        except StoryStudioError as exc:
            raise HTTPException(status_code=400, detail=exc.to_dict()) from exc

    @api.post("/projects/{project_id}/jobs/transform", status_code=202)
    def start_transform_job(
        project_id: str, body: StartTransformJobBody, bg: BackgroundTasks
    ) -> dict[str, Any]:
        try:
            proj = repo.get_project(project_id)
            cfg = load_effective_config(project_config=proj.model_dump(mode="json"))
            prov_id, mod_id = resolve_provider_and_model(cfg, provider_override=proj.provider, model_override=proj.model)
            engine = WorkflowEngine(repo, build_provider(prov_id, cfg), mod_id, cfg)
            job = engine.create_job(
                project_id=project_id,
                workflow="transform_story",
                stage_ids=TRANSFORM_STORY_STAGES,
                params={
                    "source_id": body.source_id,
                    "mode": body.mode.value,
                    "rights_confirmed": body.rights_confirmed,
                    "preserve_themes": body.preserve_themes,
                    "chapter_count": body.chapters,
                },
                budget_policy=proj.budget,
            )
            bg.add_task(_run_job_bg, project_id, job.job_id)
            return {"ok": True, "job_id": job.job_id, "status": job.status.value}
        except StoryStudioError as exc:
            raise HTTPException(status_code=400, detail=exc.to_dict()) from exc

    @api.get("/jobs/{project_id}/{job_id}")
    def get_job(project_id: str, job_id: str) -> dict[str, Any]:
        try:
            return {"ok": True, "job": repo.get_job(project_id, job_id).model_dump(mode="json")}
        except StoryStudioError as exc:
            raise HTTPException(status_code=404, detail=exc.to_dict()) from exc

    @api.post("/jobs/{project_id}/{job_id}/resume", status_code=202)
    def resume_job(project_id: str, job_id: str, bg: BackgroundTasks) -> dict[str, Any]:
        try:
            job = repo.get_job(project_id, job_id)
            bg.add_task(_run_job_bg, project_id, job.job_id)
            return {"ok": True, "job_id": job.job_id, "status": "resuming"}
        except StoryStudioError as exc:
            raise HTTPException(status_code=404, detail=exc.to_dict()) from exc

    @api.post("/jobs/{project_id}/{job_id}/cancel")
    def cancel_job(project_id: str, job_id: str) -> dict[str, Any]:
        try:
            job = repo.get_job(project_id, job_id)
            job.status = JobStatus.CANCELLED
            repo.save_job(job)
            return {"ok": True, "job": job.model_dump(mode="json")}
        except StoryStudioError as exc:
            raise HTTPException(status_code=404, detail=exc.to_dict()) from exc

    @api.get("/projects/{project_id}/memory")
    def get_memory(project_id: str) -> dict[str, Any]:
        try:
            facts = repo.list_memory_facts(project_id)
            return {"ok": True, "facts": [f.model_dump(mode="json") for f in facts]}
        except StoryStudioError as exc:
            raise HTTPException(status_code=404, detail=exc.to_dict()) from exc

    @api.patch("/projects/{project_id}/memory/{fact_id}")
    def patch_memory(project_id: str, fact_id: str, body: MemoryPatchBody) -> dict[str, Any]:
        try:
            fact = repo.update_memory_fact(
                project_id,
                fact_id,
                status=body.status,
                statement=body.statement,
                updated_by="user",
            )
            return {"ok": True, "fact": fact.model_dump(mode="json")}
        except StoryStudioError as exc:
            raise HTTPException(status_code=404, detail=exc.to_dict()) from exc

    @api.get("/projects/{project_id}/usage")
    def get_usage(project_id: str) -> dict[str, Any]:
        try:
            records = repo.list_usage(project_id)
            return {
                "ok": True,
                "summary": BudgetManager.summarize_usage(records),
                "records": [r.model_dump(mode="json") for r in records],
            }
        except StoryStudioError as exc:
            raise HTTPException(status_code=404, detail=exc.to_dict()) from exc

    @api.post("/projects/{project_id}/exports")
    def create_export(project_id: str, body: ExportBody) -> dict[str, Any]:
        try:
            exporter = ProjectExporter(repo)
            outputs = exporter.export(project_id, formats=body.formats, scope=body.scope)
            return {"ok": True, "exports": outputs}
        except StoryStudioError as exc:
            raise HTTPException(status_code=400, detail=exc.to_dict()) from exc

    @api.get("/exports/{project_id}/{filename}")
    def download_export(project_id: str, filename: str) -> FileResponse:
        target = (repo.project_dir(project_id) / "artifacts" / "exports" / Path(filename).name).resolve()
        if not target.exists():
            raise HTTPException(status_code=404, detail="Export file not found.")
        return FileResponse(path=str(target), filename=target.name)

    return api
