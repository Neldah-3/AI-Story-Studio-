"""End-to-end integration tests for Phases 3–6: analyze, visual, transform, cache, DOCX/PDF/bundle, HTTP API, MCP."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from typer.testing import CliRunner

from story_studio.api.http import create_app
from story_studio.api.mcp_server import MCPToolDispatcher
from story_studio.cli.app import app
from story_studio.core.config import load_effective_config
from story_studio.exports.exporter import ProjectExporter
from story_studio.orchestrator.engine import WorkflowEngine
from story_studio.providers.mock import MockProvider
from story_studio.sources.transcript import import_transcript_file
from story_studio.storage.repository import WorkspaceRepository
from story_studio.workflows import ANALYZE_SOURCE_STAGES, get_workflow_handlers
from story_studio.workflows.story_transform import compute_ngram_overlap_score

runner = CliRunner()


def test_phase3_to_6_cli_analyze_transform_rights_gate_and_docx_pdf_bundle(tmp_path: Path) -> None:
    ws = str(tmp_path / "ws")

    # Create frame fixtures
    frames_dir = tmp_path / "frames_fixture"
    frames_dir.mkdir()
    Image.new("RGB", (64, 64), color=(20, 40, 80)).save(frames_dir / "frame_5s.jpg")

    assert runner.invoke(app, ["init", "--workspace", ws, "--json"]).exit_code == 0
    assert (
        runner.invoke(
            app,
            ["project", "create", "vid-proj", "--title", "Proyek Video", "--language", "id", "--workspace", ws, "--json"],
        ).exit_code
        == 0
    )

    # Import SRT transcript
    res_imp = runner.invoke(
        app,
        [
            "source",
            "import",
            "--project",
            "vid-proj",
            "--file",
            "examples/transcript_analysis_project/sample_talk.srt",
            "--workspace",
            ws,
            "--json",
        ],
    )
    assert res_imp.exit_code == 0, res_imp.output
    source_id = json.loads(res_imp.output)["data"]["source"]["source_id"]

    # Analyze source WITH visual frames using mock-vision-v1
    res_ana = runner.invoke(
        app,
        [
            "story",
            "analyze",
            "--project",
            "vid-proj",
            "--source-id",
            source_id,
            "--media",
            str(frames_dir),
            "--vision-model",
            "mock-vision-v1",
            "--workspace",
            ws,
            "--json",
        ],
    )
    assert res_ana.exit_code == 0, res_ana.output
    assert json.loads(res_ana.output)["status"] == "completed"

    # Transform with close adaptation WITHOUT rights confirmation -> Exit Code 7!
    res_blocked = runner.invoke(
        app,
        [
            "story",
            "transform",
            "--project",
            "vid-proj",
            "--source-id",
            source_id,
            "--mode",
            "authorized_adaptation",
            "--workspace",
            ws,
            "--json",
        ],
    )
    assert res_blocked.exit_code == 7, res_blocked.output
    assert json.loads(res_blocked.output)["error"]["code"] == "RIGHTS_CONFIRMATION_REQUIRED"

    # Transform with thematic_inspiration -> succeeds & runs quality/originality check
    res_trans = runner.invoke(
        app,
        [
            "story",
            "transform",
            "--project",
            "vid-proj",
            "--source-id",
            source_id,
            "--mode",
            "thematic_inspiration",
            "--workspace",
            ws,
            "--json",
        ],
    )
    assert res_trans.exit_code == 0, res_trans.output
    assert json.loads(res_trans.output)["status"] == "completed"

    # Standalone rewrite
    res_rw = runner.invoke(
        app,
        [
            "rewrite",
            "--project",
            "vid-proj",
            "--instruction",
            "Pertajam suasana pelabuhan malam.",
            "--workspace",
            ws,
            "--json",
        ],
    )
    assert res_rw.exit_code == 0, res_rw.output

    # Export DOCX, PDF, MD, JSON with Indonesian Unicode text
    res_exp = runner.invoke(
        app,
        [
            "export",
            "--project",
            "vid-proj",
            "--format",
            "docx,pdf,md,json",
            "--workspace",
            ws,
            "--json",
        ],
    )
    assert res_exp.exit_code == 0, res_exp.output
    exports = json.loads(res_exp.output)["data"]["exports"]
    assert len(exports) == 4
    for ex in exports:
        assert Path(ex["path"]).exists()
        assert ex["bytes"] > 100

    # Export and re-import ZIP project bundle (PRJ-005)
    bundle_path = tmp_path / "vid-proj-bundle.zip"
    res_bundle = runner.invoke(
        app,
        [
            "project",
            "export-bundle",
            "vid-proj",
            "--out",
            str(bundle_path),
            "--workspace",
            ws,
            "--json",
        ],
    )
    assert res_bundle.exit_code == 0
    assert bundle_path.exists()

    res_reimp = runner.invoke(
        app,
        [
            "project",
            "import-bundle",
            str(bundle_path),
            "--project-id",
            "vid-proj-copy",
            "--workspace",
            ws,
            "--json",
        ],
    )
    assert res_reimp.exit_code == 0
    assert json.loads(res_reimp.output)["project_id"] == "vid-proj-copy"


def test_ngram_paraphrase_detector_and_response_cache(tmp_path: Path) -> None:
    same = "Di tepi pelabuhan tua angin malam berhembus sangat kencang."
    assert compute_ngram_overlap_score(same, same) == 1.0
    different = "Sebuah pesawat ulang-alik meluncur menuju orbit Mars pada pagi hari."
    assert compute_ngram_overlap_score(same, different) == 0.0

    # Verify deterministic cache avoids duplicate chunk_analysis provider calls
    repo = WorkspaceRepository(tmp_path / "ws")
    repo.create_project("cache-proj")
    src, _ = import_transcript_file(repo, "cache-proj", Path("tests/fixtures/sample.srt"))
    cfg = load_effective_config()

    prov1 = MockProvider()
    eng1 = WorkflowEngine(repo, prov1, "mock-story-v1", cfg)
    job1 = eng1.create_job(
        project_id="cache-proj",
        workflow="analyze_source",
        stage_ids=ANALYZE_SOURCE_STAGES,
        params={"source_id": src.source_id, "visual_analysis": False, "use_cache": True},
    )
    eng1.execute_job(job1, get_workflow_handlers("analyze_source"))
    assert len(prov1.call_history) >= 2

    prov2 = MockProvider()
    eng2 = WorkflowEngine(repo, prov2, "mock-story-v1", cfg)
    job2 = eng2.create_job(
        project_id="cache-proj",
        workflow="analyze_source",
        stage_ids=ANALYZE_SOURCE_STAGES,
        params={"source_id": src.source_id, "visual_analysis": False, "use_cache": True},
    )
    eng2.execute_job(job2, get_workflow_handlers("analyze_source"))
    # All model calls in job2 hit the deterministic cache!
    assert len(prov2.call_history) == 0


def test_optional_http_api_and_mcp_server(tmp_path: Path) -> None:
    # 1. FastAPI HTTP API
    api = create_app(tmp_path / "api_ws")
    client = TestClient(api)
    assert client.get("/health").status_code == 200
    assert client.get("/capabilities").status_code == 200

    r_proj = client.post("/projects", json={"project_id": "api-story", "title": "API Story", "language": "id"})
    assert r_proj.status_code == 201

    r_job = client.post("/projects/api-story/jobs/story", json={"prompt": "Kisah kapal layar.", "chapters": 1})
    assert r_job.status_code == 202
    job_id = r_job.json()["job_id"]

    # BackgroundTasks runs after TestClient request completes
    r_status = client.get(f"/jobs/api-story/{job_id}")
    assert r_status.status_code == 200
    assert r_status.json()["job"]["status"] == "completed"

    r_exp = client.post("/projects/api-story/exports", json={"formats": ["md", "json"], "scope": "all"})
    assert r_exp.status_code == 200
    assert len(r_exp.json()["exports"]) == 2

    # 2. MCP Tool Dispatcher
    mcp = MCPToolDispatcher(tmp_path / "mcp_ws")
    assert len(mcp.list_tools()) == 11
    assert mcp.call_tool("story_project_create", {"project_id": "mcp-proj", "language": "id"})["ok"] is True
    est = mcp.call_tool("usage_estimate", {"project_id": "mcp-proj", "prompt": "Cerita pendek", "chapters": 1})
    assert est["ok"] is True and est["estimate"]["is_estimate"] is True
    created = mcp.call_tool("story_create", {"project_id": "mcp-proj", "prompt": "Misteri kereta malam."})
    assert created["ok"] is True
    assert created["job"]["status"] == "completed"
    exported = mcp.call_tool("story_export", {"project_id": "mcp-proj", "formats": ["md", "pdf"]})
    assert exported["ok"] is True
    assert len(exported["exports"]) == 2
