"""Unit tests for WorkspaceRepository storage, artifacts, and memory lifecycle."""

from __future__ import annotations

from pathlib import Path

from story_studio.core.models import MemoryCategory, MemoryStatus
from story_studio.storage.repository import WorkspaceRepository


def test_project_crud_and_artifact_integrity(tmp_path: Path) -> None:
    repo = WorkspaceRepository(tmp_path / "ws")
    meta = repo.create_project("cerita-1", title="Cerita Pertama", language="id")
    assert meta.project_id == "cerita-1"
    assert (tmp_path / "ws" / "projects" / "cerita-1" / "database.sqlite").exists()

    art1 = repo.save_artifact(
        "cerita-1",
        artifact_type="story_outline",
        content="# Outline v1\nKonten Bahasa Indonesia — élan.",
        filename_stem="outline",
    )
    assert art1.version == 1
    assert repo.verify_artifact_integrity("cerita-1", art1.artifact_id) is True

    # Tampering breaks integrity check
    art_file = repo.project_dir("cerita-1") / art1.content_path
    art_file.write_text("# Tampered", encoding="utf-8")
    assert repo.verify_artifact_integrity("cerita-1", art1.artifact_id) is False

    repo.archive_project("cerita-1")
    assert len(repo.list_projects(include_archived=False)) == 0
    assert len(repo.list_projects(include_archived=True)) == 1

    repo.delete_project("cerita-1")
    assert not repo.project_dir("cerita-1").exists()


def test_memory_lifecycle_proposal_canon_superseded(tmp_path: Path) -> None:
    repo = WorkspaceRepository(tmp_path / "ws")
    repo.create_project("mem-proj")

    fact = repo.add_memory_fact(
        "mem-proj",
        category=MemoryCategory.CHARACTER,
        statement="Raka memakai kacamata baca.",
        status=MemoryStatus.PROPOSAL,
    )
    assert fact.status == MemoryStatus.PROPOSAL

    approved = repo.approve_memory_fact("mem-proj", fact.fact_id)
    assert approved.status == MemoryStatus.CANON

    old_f, new_f = repo.supersede_memory_fact(
        "mem-proj", fact.fact_id, "Raka sudah operasi mata dan tidak lagi memakai kacamata."
    )
    assert old_f.status == MemoryStatus.SUPERSEDED
    assert old_f.superseded_by == new_f.fact_id
    assert new_f.status == MemoryStatus.CANON

    canon_file = (repo.project_dir("mem-proj") / "memory" / "canon.json").read_text(encoding="utf-8")
    assert "tidak lagi memakai kacamata" in canon_file
    assert "Raka memakai kacamata baca." not in canon_file
