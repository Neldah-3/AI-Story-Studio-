"""Integration tests: workflow execution, checkpoint/resume, budget pause, export, and CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from story_studio.cli.app import app
from story_studio.core.config import load_effective_config
from story_studio.core.exceptions import BudgetExceededError, ProviderError
from story_studio.core.models import BudgetPolicy, JobStatus, MemoryCategory, MemoryStatus, StageStatus
from story_studio.exports.exporter import ProjectExporter
from story_studio.orchestrator.engine import WorkflowEngine
from story_studio.providers.mock import MockProvider
from story_studio.storage.repository import WorkspaceRepository
from story_studio.workflows.story_create import CREATE_STORY_STAGES, get_workflow_handlers

runner = CliRunner()


def test_workflow_fail_and_resume_skips_completed_stages(tmp_path: Path) -> None:
    repo = WorkspaceRepository(tmp_path / "ws")
    repo.create_project("resumable-story", title="Pelabuhan Senja", language="id")
    cfg = load_effective_config()

    failing_provider = MockProvider(fail_once_operations={"draft_generation"})
    engine1 = WorkflowEngine(repo, failing_provider, "mock-story-v1", cfg)
    job = engine1.create_job(
        project_id="resumable-story",
        workflow="create_story",
        stage_ids=CREATE_STORY_STAGES,
        params={"prompt": "Misteri di pelabuhan tua.", "chapter_count": 1},
    )

    with pytest.raises(ProviderError):
        engine1.execute_job(job, get_workflow_handlers("create_story"))

    failed_job = repo.get_job("resumable-story", job.job_id)
    assert failed_job.status == JobStatus.FAILED
    stage_map = {s.stage_id: s.status for s in failed_job.stages}
    assert stage_map["input_analysis"] == StageStatus.COMPLETED
    assert stage_map["outline_generation"] == StageStatus.COMPLETED
    assert stage_map["draft_generation"] == StageStatus.FAILED
    assert stage_map["continuity_check"] == StageStatus.PENDING

    # Resume with a fresh provider and verify completed stages are NOT re-called
    resume_provider = MockProvider()
    engine2 = WorkflowEngine(repo, resume_provider, "mock-story-v1", cfg)
    resumed_job, _ = engine2.execute_job(failed_job, get_workflow_handlers("create_story"))

    assert resumed_job.status == JobStatus.COMPLETED
    called_ops = [c["operation"] for c in resume_provider.call_history]
    assert "input_analysis" not in called_ops
    assert "outline_generation" not in called_ops
    assert called_ops == ["draft_generation", "continuity_check"]


def test_budget_pause_and_resume_after_authorization(tmp_path: Path) -> None:
    repo = WorkspaceRepository(tmp_path / "ws")
    repo.create_project("budget-proj", language="id")
    cfg = load_effective_config()
    provider = MockProvider()
    engine = WorkflowEngine(repo, provider, "mock-story-v1", cfg)

    # Tight budget: allow only 2 model calls initially
    job = engine.create_job(
        project_id="budget-proj",
        workflow="create_story",
        stage_ids=CREATE_STORY_STAGES,
        params={"prompt": "Cerita singkat", "chapter_count": 1},
        budget_policy=BudgetPolicy(max_model_calls=2, max_total_tokens=100_000),
    )

    with pytest.raises(BudgetExceededError):
        engine.execute_job(job, get_workflow_handlers("create_story"))

    paused = repo.get_job("budget-proj", job.job_id)
    assert paused.status == JobStatus.PAUSED
    # Verify exactly 2 calls were made before budget guard stopped the 3rd
    assert len(provider.call_history) == 2

    # User authorizes higher call limit and resumes
    paused.budget_policy.max_model_calls = 10
    repo.save_job(paused)
    completed, _ = engine.execute_job(paused, get_workflow_handlers("create_story"))
    assert completed.status == JobStatus.COMPLETED


def test_end_to_end_cli_create_memory_continue_and_export_indonesian(tmp_path: Path) -> None:
    ws = str(tmp_path / "cli_ws")

    res_init = runner.invoke(app, ["init", "--workspace", ws, "--json"])
    assert res_init.exit_code == 0, res_init.output
    assert json.loads(res_init.output)["ok"] is True

    res_proj = runner.invoke(
        app,
        [
            "project",
            "create",
            "senja-01",
            "--title",
            "Pelabuhan Senja",
            "--language",
            "id",
            "--workspace",
            ws,
            "--json",
        ],
    )
    assert res_proj.exit_code == 0, res_proj.output

    # Dry-run estimate first
    res_dry = runner.invoke(
        app,
        [
            "create",
            "--project",
            "senja-01",
            "--prompt",
            "Seorang arsiparis menemukan surat misterius di pelabuhan tua.",
            "--dry-run",
            "--workspace",
            ws,
            "--json",
        ],
    )
    assert res_dry.exit_code == 0, res_dry.output
    dry_data = json.loads(res_dry.output)
    assert dry_data["data"]["is_estimate"] is True

    # Full create
    res_create = runner.invoke(
        app,
        [
            "create",
            "--project",
            "senja-01",
            "--prompt",
            "Seorang arsiparis menemukan surat misterius di pelabuhan tua.",
            "--workspace",
            ws,
            "--json",
        ],
    )
    assert res_create.exit_code == 0, res_create.output
    create_json = json.loads(res_create.output)
    assert create_json["status"] == "completed"

    # Check proposed memory and approve one
    res_mem = runner.invoke(
        app,
        ["memory", "show", "--project", "senja-01", "--status", "proposal", "--workspace", ws, "--json"],
    )
    assert res_mem.exit_code == 0
    facts = json.loads(res_mem.output)["data"]
    assert len(facts) >= 1
    first_fact_id = facts[0]["fact_id"]

    res_approve = runner.invoke(
        app,
        ["memory", "approve", "--project", "senja-01", "--fact-id", first_fact_id, "--workspace", ws, "--json"],
    )
    assert res_approve.exit_code == 0
    assert json.loads(res_approve.output)["data"]["status"] == "canon"

    # Continue story into chapter 2
    res_cont = runner.invoke(
        app,
        [
            "continue",
            "--project",
            "senja-01",
            "--chapter",
            "2",
            "--instruction",
            "Laras membuka peti kayu di mercusuar.",
            "--workspace",
            ws,
            "--json",
        ],
    )
    assert res_cont.exit_code == 0, res_cont.output

    # Export MD, TXT, HTML, JSON
    res_exp = runner.invoke(
        app,
        [
            "export",
            "--project",
            "senja-01",
            "--format",
            "md,txt,html,json",
            "--workspace",
            ws,
            "--json",
        ],
    )
    assert res_exp.exit_code == 0, res_exp.output
    exports = json.loads(res_exp.output)["data"]["exports"]
    assert len(exports) == 4
    for exp in exports:
        p = Path(exp["path"])
        assert p.exists()
        text = p.read_text(encoding="utf-8")
        assert "Pelabuhan Senja" in text
        assert "Laras" in text

    # Usage report check
    res_usage = runner.invoke(
        app,
        ["usage", "report", "--project", "senja-01", "--workspace", ws, "--json"],
    )
    assert res_usage.exit_code == 0
    usage_data = json.loads(res_usage.output)["data"]
    assert usage_data["summary"]["model_calls"] >= 6


def test_cli_budget_exceeded_exit_code_and_resume(tmp_path: Path) -> None:
    ws = str(tmp_path / "cli_budget_ws")
    assert runner.invoke(app, ["init", "--workspace", ws, "--json"]).exit_code == 0
    assert (
        runner.invoke(
            app,
            ["project", "create", "b-proj", "--workspace", ws, "--json"],
        ).exit_code
        == 0
    )

    # Very small max-total-tokens triggers exit code 4 before finishing all stages
    res_create = runner.invoke(
        app,
        [
            "create",
            "--project",
            "b-proj",
            "--prompt",
            "Cerita pendek tentang kota hujan.",
            "--max-total-tokens",
            "150",
            "--workspace",
            ws,
            "--json",
        ],
    )
    assert res_create.exit_code == 4, res_create.output
    err_payload = json.loads(res_create.output)
    assert err_payload["ok"] is False
    assert err_payload["error"]["code"] == "BUDGET_EXCEEDED"
    job_id = err_payload["job_id"]

    res_resume = runner.invoke(
        app,
        [
            "job",
            "resume",
            "--project",
            "b-proj",
            "--job",
            job_id,
            "--max-total-tokens",
            "50000",
            "--workspace",
            ws,
            "--json",
        ],
    )
    assert res_resume.exit_code == 0, res_resume.output
    assert json.loads(res_resume.output)["status"] == "completed"

