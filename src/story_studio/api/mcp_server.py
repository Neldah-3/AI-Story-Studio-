"""Optional MCP Server adapter exposing narrowly-scoped tools over JSON-RPC stdio."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from story_studio.analysis.source_pipeline import ANALYZE_SOURCE_STAGES
from story_studio.budgeting.manager import BudgetManager
from story_studio.core.config import load_effective_config
from story_studio.core.exceptions import StoryStudioError, ValidationError
from story_studio.core.models import MemoryStatus, RightsStatus, TransformationMode
from story_studio.exports.exporter import ProjectExporter
from story_studio.orchestrator.engine import WorkflowEngine
from story_studio.providers.registry import build_provider, resolve_provider_and_model
from story_studio.sources.transcript import import_transcript_file
from story_studio.sources.youtube import inspect_youtube_url
from story_studio.storage.repository import WorkspaceRepository
from story_studio.workflows import (
    CONTINUE_STORY_STAGES,
    CREATE_STORY_STAGES,
    TRANSFORM_STORY_STAGES,
    get_workflow_handlers,
)


MCP_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {"name": "story_project_create", "description": "Create a new AI Story Studio project."},
    {"name": "story_create", "description": "Create an outline, draft, and continuity check from a prompt."},
    {"name": "youtube_inspect", "description": "Inspect a YouTube URL for public metadata and captions."},
    {"name": "source_import", "description": "Import a transcript file (SRT, VTT, TXT, JSON) into a project."},
    {"name": "story_analyze", "description": "Analyze a source transcript (and optional authorized media) in chunks."},
    {"name": "story_transform", "description": "Create a rights-aware transformative story from an analyzed source."},
    {"name": "story_continue", "description": "Continue an existing story using canonical project memory."},
    {"name": "memory_get", "description": "Retrieve project memory facts (canon, proposal, uncertain, superseded)."},
    {"name": "usage_estimate", "description": "Estimate tokens and cost before executing a job."},
    {"name": "job_status", "description": "Inspect job progress, stage checkpoints, and errors."},
    {"name": "story_export", "description": "Export project artifacts into md, txt, html, json, docx, or pdf."},
]


class MCPToolDispatcher:
    """Executes the 11 MCP tools using the same validation, budget, and rights gates as CLI/API."""

    def __init__(self, workspace: Path | str = Path("workspace")) -> None:
        self.repo = WorkspaceRepository(workspace)
        self.repo.init_workspace()

    @staticmethod
    def list_tools() -> list[dict[str, Any]]:
        return MCP_TOOL_DEFINITIONS

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        args = arguments or {}
        try:
            if name == "story_project_create":
                meta = self.repo.create_project(
                    str(args["project_id"]),
                    title=args.get("title"),
                    language=str(args.get("language", "id")),
                    genre=str(args.get("genre", "general")),
                )
                return {"ok": True, "project": meta.model_dump(mode="json")}

            if name == "youtube_inspect":
                res = inspect_youtube_url(str(args["url"]))
                return {"ok": True, "inspection": res.model_dump(mode="json")}

            if name == "source_import":
                src, cues = import_transcript_file(
                    self.repo,
                    str(args["project_id"]),
                    Path(str(args["file_path"])),
                    title=str(args.get("title", "")),
                    rights_status=RightsStatus(str(args.get("rights_status", "unknown"))),
                    rights_notes=str(args.get("rights_notes", "")),
                )
                return {"ok": True, "source": src.model_dump(mode="json"), "cue_count": len(cues)}

            if name == "memory_get":
                status_val = args.get("status")
                status_enum = MemoryStatus(status_val) if status_val else None
                facts = self.repo.list_memory_facts(str(args["project_id"]), status=status_enum)
                return {"ok": True, "facts": [f.model_dump(mode="json") for f in facts]}

            if name == "usage_estimate":
                proj = self.repo.get_project(str(args["project_id"]))
                cfg = load_effective_config(project_config=proj.model_dump(mode="json"))
                prov_id, mod_id = resolve_provider_and_model(cfg, provider_override=proj.provider, model_override=proj.model)
                mgr = BudgetManager(cfg.get("pricing", {}))
                est = mgr.estimate_workflow(
                    workflow=str(args.get("workflow", "create_story")),
                    prompt_text=str(args.get("prompt", "")),
                    provider=prov_id,
                    model=mod_id,
                    chapter_count=int(args.get("chapters", 1)),
                    target_words=int(args.get("target_words", proj.target_words or 1500)),
                )
                return {"ok": True, "estimate": est.model_dump(mode="json")}

            if name == "job_status":
                job = self.repo.get_job(str(args["project_id"]), str(args["job_id"]))
                return {"ok": True, "job": job.model_dump(mode="json")}

            if name == "story_export":
                exporter = ProjectExporter(self.repo)
                fmts = list(args.get("formats") or ["md"])
                outputs = exporter.export(
                    str(args["project_id"]),
                    formats=fmts,
                    scope=str(args.get("scope", "all")),
                )
                return {"ok": True, "exports": outputs}

            if name in ("story_create", "story_analyze", "story_transform", "story_continue"):
                project_id = str(args["project_id"])
                proj = self.repo.get_project(project_id)
                cfg = load_effective_config(project_config=proj.model_dump(mode="json"))
                prov_id, mod_id = resolve_provider_and_model(
                    cfg, provider_override=proj.provider, model_override=proj.model
                )
                engine = WorkflowEngine(self.repo, build_provider(prov_id, cfg), mod_id, cfg)

                if name == "story_create":
                    wf, stages = "create_story", CREATE_STORY_STAGES
                    params = {"prompt": str(args["prompt"]), "chapter_count": int(args.get("chapters", 1))}
                elif name == "story_continue":
                    wf, stages = "continue_story", CONTINUE_STORY_STAGES
                    params = {"instruction": str(args.get("instruction", "Lanjutkan cerita."))}
                elif name == "story_analyze":
                    wf, stages = "analyze_source", ANALYZE_SOURCE_STAGES
                    params = {
                        "source_id": str(args["source_id"]),
                        "visual_analysis": bool(args.get("visual_analysis", False)),
                        "media_path": args.get("media_path"),
                    }
                else:
                    wf, stages = "transform_story", TRANSFORM_STORY_STAGES
                    params = {
                        "source_id": str(args["source_id"]),
                        "mode": str(args.get("mode", TransformationMode.THEMATIC_INSPIRATION.value)),
                        "rights_confirmed": bool(args.get("rights_confirmed", False)),
                        "chapter_count": int(args.get("chapters", 1)),
                    }

                job = engine.create_job(
                    project_id=project_id,
                    workflow=wf,
                    stage_ids=stages,
                    params=params,
                    budget_policy=proj.budget,
                )
                done, warnings = engine.execute_job(job, get_workflow_handlers(wf))
                return {"ok": True, "job": done.model_dump(mode="json"), "warnings": warnings}

            raise ValidationError(f"Unknown MCP tool '{name}'.", code="UNKNOWN_MCP_TOOL")
        except StoryStudioError as exc:
            return {"ok": False, "error": exc.to_dict()}
        except KeyError as exc:
            return {"ok": False, "error": {"code": "INVALID_INPUT", "message": f"Missing required argument: {exc}"}}

    def serve_stdio(self) -> None:
        """Simple newline-delimited JSON-RPC stdio loop compatible with MCP tool calls."""
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            req = json.loads(line)
            req_id = req.get("id")
            method = req.get("method")
            params = req.get("params") or {}
            if method == "tools/list":
                result: Any = {"tools": self.list_tools()}
            elif method == "tools/call":
                tool_name = str(params.get("name", ""))
                tool_args = params.get("arguments") or {}
                result = {"content": [{"type": "text", "text": json.dumps(self.call_tool(tool_name, tool_args), ensure_ascii=False)}]}
            else:
                result = {"error": f"Unsupported method '{method}'"}
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": req_id, "result": result}, ensure_ascii=False) + "\n")
            sys.stdout.flush()
