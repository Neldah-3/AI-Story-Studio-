"""Hybrid filesystem and SQLite storage manager for AI Story Studio projects."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import uuid
import zipfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import yaml

from story_studio.core.exceptions import StorageError, ValidationError
from story_studio.core.models import (
    ArtifactMetadata,
    JobRecord,
    MemoryCategory,
    MemoryFact,
    MemoryStatus,
    ModelInfo,
    ProjectMetadata,
    ProjectStatus,
    SourceRecord,
    UsageInfo,
    UsageRecord,
    utc_now_iso,
)

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}$")


def validate_safe_id(identifier: str, kind: str = "id") -> str:
    if not _SAFE_ID_RE.match(identifier):
        raise ValidationError(
            f"Invalid {kind} '{identifier}'. Use 1-80 alphanumeric, '.', '_', or '-' characters.",
            details={"field": kind, "value": identifier},
        )
    return identifier


def sha256_bytes(data: bytes) -> str:
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


class WorkspaceRepository:
    """Manages workspace directories, project SQLite databases, artifacts, memory, and jobs."""

    PROJECT_SUBDIRS = [
        "sources/transcripts",
        "sources/media_metadata",
        "sources/frames",
        "artifacts/analysis",
        "artifacts/story_maps",
        "artifacts/outlines",
        "artifacts/drafts",
        "artifacts/reviews",
        "artifacts/exports",
        "memory",
        "jobs",
    ]

    def __init__(self, workspace_root: Path | str = Path("workspace")) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.projects_root = self.workspace_root / "projects"

    def init_workspace(self) -> Path:
        self.workspace_root.mkdir(parents=True, exist_ok=True)
        self.projects_root.mkdir(parents=True, exist_ok=True)
        return self.workspace_root

    def project_dir(self, project_id: str) -> Path:
        validate_safe_id(project_id, "project_id")
        return self.projects_root / project_id

    def _ensure_project_exists(self, project_id: str) -> Path:
        pdir = self.project_dir(project_id)
        if not (pdir / "project.yaml").exists():
            raise StorageError(
                f"Project '{project_id}' not found.",
                code="PROJECT_NOT_FOUND",
                suggested_action="Run 'story-studio project list' or create the project first.",
            )
        return pdir

    @contextmanager
    def _db(self, project_id: str) -> Iterator[sqlite3.Connection]:
        pdir = self.project_dir(project_id)
        db_path = pdir / "database.sqlite"
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_db(self, project_id: str) -> None:
        with self._db(project_id) as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS artifacts (
                    artifact_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    type TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    content_path TEXT NOT NULL,
                    metadata_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS memory_facts (
                    fact_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    statement TEXT NOT NULL,
                    status TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    origin_type TEXT NOT NULL,
                    superseded_by TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    fact_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    workflow TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    job_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS usage_records (
                    record_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    job_id TEXT NOT NULL,
                    stage_id TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    input_tokens INTEGER,
                    output_tokens INTEGER,
                    total_tokens INTEGER,
                    is_estimate INTEGER NOT NULL,
                    estimated_cost REAL,
                    actual_cost REAL,
                    currency TEXT NOT NULL,
                    latency_ms INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sources (
                    source_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    accessed_at TEXT NOT NULL,
                    source_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS response_cache (
                    cache_key TEXT PRIMARY KEY,
                    operation TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    # --- Project CRUD ---

    def create_project(
        self,
        project_id: str,
        *,
        title: str | None = None,
        description: str = "",
        language: str = "id",
        genre: str = "general",
        output_format: str = "short_story",
        target_words: int | None = 1500,
        provider: str | None = None,
        model: str | None = None,
        auto_commit_canon: bool = False,
    ) -> ProjectMetadata:
        self.init_workspace()
        pdir = self.project_dir(project_id)
        if pdir.exists():
            raise ValidationError(
                f"Project '{project_id}' already exists.",
                code="PROJECT_EXISTS",
            )
        for sub in self.PROJECT_SUBDIRS:
            (pdir / sub).mkdir(parents=True, exist_ok=True)

        meta = ProjectMetadata(
            project_id=project_id,
            title=title or project_id,
            description=description,
            language=language,
            genre=genre,
            output_format=output_format,
            target_words=target_words,
            provider=provider,
            model=model,
            auto_commit_canon=auto_commit_canon,
        )
        (pdir / "project.yaml").write_text(
            yaml.safe_dump(meta.model_dump(mode="json"), sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )
        (pdir / "sources" / "source_manifest.json").write_text("[]\n", encoding="utf-8")
        self._init_db(project_id)
        self._sync_memory_files(project_id)
        return meta

    def get_project(self, project_id: str) -> ProjectMetadata:
        pdir = self._ensure_project_exists(project_id)
        raw = yaml.safe_load((pdir / "project.yaml").read_text(encoding="utf-8"))
        return ProjectMetadata.model_validate(raw)

    def save_project(self, meta: ProjectMetadata) -> ProjectMetadata:
        pdir = self._ensure_project_exists(meta.project_id)
        meta.updated_at = utc_now_iso()
        (pdir / "project.yaml").write_text(
            yaml.safe_dump(meta.model_dump(mode="json"), sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )
        return meta

    def list_projects(self, include_archived: bool = True) -> list[ProjectMetadata]:
        if not self.projects_root.exists():
            return []
        projects: list[ProjectMetadata] = []
        for entry in sorted(self.projects_root.iterdir()):
            if entry.is_dir() and (entry / "project.yaml").exists():
                meta = self.get_project(entry.name)
                if include_archived or meta.status != ProjectStatus.ARCHIVED:
                    projects.append(meta)
        return projects

    def archive_project(self, project_id: str) -> ProjectMetadata:
        meta = self.get_project(project_id)
        meta.status = ProjectStatus.ARCHIVED
        return self.save_project(meta)

    def delete_project(self, project_id: str) -> None:
        pdir = self._ensure_project_exists(project_id)
        shutil.rmtree(pdir)

    # --- Artifacts ---

    def _artifact_subdir(self, artifact_type: str) -> str:
        mapping = {
            "input_analysis": "artifacts/analysis",
            "source_analysis": "artifacts/analysis",
            "chunk_analysis": "artifacts/analysis",
            "visual_observations": "artifacts/analysis",
            "story_map": "artifacts/story_maps",
            "transformation_plan": "artifacts/outlines",
            "story_outline": "artifacts/outlines",
            "chapter_draft": "artifacts/drafts",
            "story_draft": "artifacts/drafts",
            "continuity_report": "artifacts/reviews",
            "quality_report": "artifacts/reviews",
        }
        return mapping.get(artifact_type, "artifacts/analysis")

    def save_artifact(
        self,
        project_id: str,
        *,
        artifact_type: str,
        content: str,
        filename_stem: str,
        extension: str = "md",
        source_refs: list[str] | None = None,
        model_info: ModelInfo | None = None,
        usage: UsageInfo | None = None,
    ) -> ArtifactMetadata:
        pdir = self._ensure_project_exists(project_id)
        validate_safe_id(filename_stem, "filename_stem")
        subdir = self._artifact_subdir(artifact_type)

        with self._db(project_id) as conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(version), 0) AS max_ver FROM artifacts WHERE project_id = ? AND type = ?",
                (project_id, artifact_type),
            ).fetchone()
            next_version = int(row["max_ver"]) + 1

        rel_path = f"{subdir}/{filename_stem}_v{next_version}.{extension.lstrip('.')}"
        full_path = pdir / rel_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content, encoding="utf-8")

        artifact_id = f"art-{artifact_type}-{uuid.uuid4().hex[:8]}"
        meta = ArtifactMetadata(
            artifact_id=artifact_id,
            project_id=project_id,
            type=artifact_type,
            version=next_version,
            source_refs=source_refs or [],
            model_info=model_info,
            usage=usage or UsageInfo(),
            content_hash=sha256_text(content),
            content_path=rel_path,
        )
        meta_path = pdir / f"{rel_path}.meta.json"
        meta_path.write_text(meta.model_dump_json(indent=2), encoding="utf-8")

        with self._db(project_id) as conn:
            conn.execute(
                """
                INSERT INTO artifacts (artifact_id, project_id, type, version, created_at, content_hash, content_path, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    meta.artifact_id,
                    project_id,
                    meta.type,
                    meta.version,
                    meta.created_at,
                    meta.content_hash,
                    meta.content_path,
                    meta.model_dump_json(),
                ),
            )
        return meta

    def get_artifact(self, project_id: str, artifact_id: str) -> ArtifactMetadata | None:
        self._ensure_project_exists(project_id)
        with self._db(project_id) as conn:
            row = conn.execute(
                "SELECT metadata_json FROM artifacts WHERE project_id = ? AND artifact_id = ?",
                (project_id, artifact_id),
            ).fetchone()
        if row is None:
            return None
        return ArtifactMetadata.model_validate_json(row["metadata_json"])

    def list_artifacts(self, project_id: str, artifact_type: str | None = None) -> list[ArtifactMetadata]:
        self._ensure_project_exists(project_id)
        with self._db(project_id) as conn:
            if artifact_type:
                rows = conn.execute(
                    "SELECT metadata_json FROM artifacts WHERE project_id = ? AND type = ? ORDER BY version ASC, created_at ASC",
                    (project_id, artifact_type),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT metadata_json FROM artifacts WHERE project_id = ? ORDER BY created_at ASC",
                    (project_id,),
                ).fetchall()
        return [ArtifactMetadata.model_validate_json(r["metadata_json"]) for r in rows]

    def read_artifact_content(self, project_id: str, artifact: ArtifactMetadata) -> str:
        pdir = self._ensure_project_exists(project_id)
        target = pdir / artifact.content_path
        if not target.exists():
            raise StorageError(f"Artifact file missing: {artifact.content_path}")
        return target.read_text(encoding="utf-8")

    def verify_artifact_integrity(self, project_id: str, artifact_id: str) -> bool:
        art = self.get_artifact(project_id, artifact_id)
        if art is None:
            return False
        pdir = self.project_dir(project_id)
        target = pdir / art.content_path
        if not target.exists():
            return False
        return sha256_text(target.read_text(encoding="utf-8")) == art.content_hash

    # --- Memory ---

    def add_memory_fact(
        self,
        project_id: str,
        *,
        category: MemoryCategory,
        statement: str,
        status: MemoryStatus = MemoryStatus.PROPOSAL,
        confidence: float = 0.85,
        origin_type: str = "agent_proposal",
        source_artifact_ids: list[str] | None = None,
        first_seen_chapter: int | None = None,
        last_confirmed_chapter: int | None = None,
        updated_by: str = "agent",
        notes: str = "",
    ) -> MemoryFact:
        self._ensure_project_exists(project_id)
        fact = MemoryFact(
            fact_id=f"fact-{uuid.uuid4().hex[:8]}",
            project_id=project_id,
            category=category,
            statement=statement,
            status=status,
            confidence=confidence,
            origin_type=origin_type,  # type: ignore[arg-type]
            source_artifact_ids=source_artifact_ids or [],
            first_seen_chapter=first_seen_chapter,
            last_confirmed_chapter=last_confirmed_chapter,
            updated_by=updated_by,  # type: ignore[arg-type]
            notes=notes,
        )
        with self._db(project_id) as conn:
            conn.execute(
                """
                INSERT INTO memory_facts
                (fact_id, project_id, category, statement, status, confidence, origin_type, superseded_by, created_at, updated_at, fact_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fact.fact_id,
                    project_id,
                    fact.category.value,
                    fact.statement,
                    fact.status.value,
                    fact.confidence,
                    fact.origin_type,
                    fact.superseded_by,
                    fact.created_at,
                    fact.updated_at,
                    fact.model_dump_json(),
                ),
            )
        self._sync_memory_files(project_id)
        return fact

    def list_memory_facts(
        self,
        project_id: str,
        *,
        status: MemoryStatus | None = None,
        category: MemoryCategory | None = None,
    ) -> list[MemoryFact]:
        self._ensure_project_exists(project_id)
        query = "SELECT fact_json FROM memory_facts WHERE project_id = ?"
        params: list[Any] = [project_id]
        if status is not None:
            query += " AND status = ?"
            params.append(status.value)
        if category is not None:
            query += " AND category = ?"
            params.append(category.value)
        query += " ORDER BY created_at ASC"
        with self._db(project_id) as conn:
            rows = conn.execute(query, params).fetchall()
        return [MemoryFact.model_validate_json(r["fact_json"]) for r in rows]

    def get_memory_fact(self, project_id: str, fact_id: str) -> MemoryFact:
        self._ensure_project_exists(project_id)
        with self._db(project_id) as conn:
            row = conn.execute(
                "SELECT fact_json FROM memory_facts WHERE project_id = ? AND fact_id = ?",
                (project_id, fact_id),
            ).fetchone()
        if row is None:
            raise StorageError(f"Memory fact '{fact_id}' not found.", code="FACT_NOT_FOUND")
        return MemoryFact.model_validate_json(row["fact_json"])

    def update_memory_fact(
        self,
        project_id: str,
        fact_id: str,
        *,
        statement: str | None = None,
        status: MemoryStatus | None = None,
        notes: str | None = None,
        superseded_by: str | None = None,
        updated_by: str = "user",
    ) -> MemoryFact:
        fact = self.get_memory_fact(project_id, fact_id)
        if statement is not None:
            fact.statement = statement
        if status is not None:
            fact.status = status
        if notes is not None:
            fact.notes = notes
        if superseded_by is not None:
            fact.superseded_by = superseded_by
        fact.updated_by = updated_by  # type: ignore[assignment]
        fact.updated_at = utc_now_iso()

        with self._db(project_id) as conn:
            conn.execute(
                """
                UPDATE memory_facts
                SET statement = ?, status = ?, superseded_by = ?, updated_at = ?, fact_json = ?
                WHERE project_id = ? AND fact_id = ?
                """,
                (
                    fact.statement,
                    fact.status.value,
                    fact.superseded_by,
                    fact.updated_at,
                    fact.model_dump_json(),
                    project_id,
                    fact_id,
                ),
            )
        self._sync_memory_files(project_id)
        return fact

    def approve_memory_fact(self, project_id: str, fact_id: str) -> MemoryFact:
        return self.update_memory_fact(
            project_id, fact_id, status=MemoryStatus.CANON, updated_by="user"
        )

    def supersede_memory_fact(
        self, project_id: str, old_fact_id: str, new_statement: str
    ) -> tuple[MemoryFact, MemoryFact]:
        old_fact = self.get_memory_fact(project_id, old_fact_id)
        new_fact = self.add_memory_fact(
            project_id,
            category=old_fact.category,
            statement=new_statement,
            status=MemoryStatus.CANON,
            confidence=1.0,
            origin_type="canon_decision",
            source_artifact_ids=old_fact.source_artifact_ids,
            first_seen_chapter=old_fact.first_seen_chapter,
            last_confirmed_chapter=old_fact.last_confirmed_chapter,
            updated_by="user",
            notes=f"Supersedes {old_fact_id}",
        )
        updated_old = self.update_memory_fact(
            project_id,
            old_fact_id,
            status=MemoryStatus.SUPERSEDED,
            superseded_by=new_fact.fact_id,
            updated_by="user",
        )
        return updated_old, new_fact

    def _sync_memory_files(self, project_id: str) -> None:
        pdir = self.project_dir(project_id)
        mem_dir = pdir / "memory"
        mem_dir.mkdir(parents=True, exist_ok=True)
        all_facts = self.list_memory_facts(project_id)

        def dump_json(path: Path, items: list[MemoryFact]) -> None:
            data = [f.model_dump(mode="json") for f in items]
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        dump_json(mem_dir / "canon.json", [f for f in all_facts if f.status == MemoryStatus.CANON])
        dump_json(
            mem_dir / "characters.json",
            [f for f in all_facts if f.category in (MemoryCategory.CHARACTER, MemoryCategory.RELATIONSHIP)],
        )
        dump_json(
            mem_dir / "world.json",
            [f for f in all_facts if f.category in (MemoryCategory.WORLD_RULE, MemoryCategory.OBJECT)],
        )
        dump_json(mem_dir / "timeline.json", [f for f in all_facts if f.category == MemoryCategory.TIMELINE])
        dump_json(
            mem_dir / "open_questions.json",
            [f for f in all_facts if f.status in (MemoryStatus.UNCERTAIN, MemoryStatus.PROPOSAL)],
        )

    # --- Jobs & Checkpoints ---

    def save_job(self, job: JobRecord) -> JobRecord:
        pdir = self._ensure_project_exists(job.project_id)
        validate_safe_id(job.job_id, "job_id")
        job.updated_at = utc_now_iso()
        job_dir = pdir / "jobs" / job.job_id
        (job_dir / "checkpoints").mkdir(parents=True, exist_ok=True)
        (job_dir / "logs").mkdir(parents=True, exist_ok=True)
        (job_dir / "job.json").write_text(job.model_dump_json(indent=2), encoding="utf-8")

        with self._db(job.project_id) as conn:
            conn.execute(
                """
                INSERT INTO jobs (job_id, project_id, workflow, status, created_at, updated_at, job_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    status = excluded.status,
                    updated_at = excluded.updated_at,
                    job_json = excluded.job_json
                """,
                (
                    job.job_id,
                    job.project_id,
                    job.workflow,
                    job.status.value,
                    job.created_at,
                    job.updated_at,
                    job.model_dump_json(),
                ),
            )
        return job

    def get_job(self, project_id: str, job_id: str) -> JobRecord:
        self._ensure_project_exists(project_id)
        with self._db(project_id) as conn:
            row = conn.execute(
                "SELECT job_json FROM jobs WHERE project_id = ? AND job_id = ?",
                (project_id, job_id),
            ).fetchone()
        if row is None:
            raise StorageError(f"Job '{job_id}' not found in project '{project_id}'.", code="JOB_NOT_FOUND")
        return JobRecord.model_validate_json(row["job_json"])

    def list_jobs(self, project_id: str) -> list[JobRecord]:
        self._ensure_project_exists(project_id)
        with self._db(project_id) as conn:
            rows = conn.execute(
                "SELECT job_json FROM jobs WHERE project_id = ? ORDER BY created_at DESC",
                (project_id,),
            ).fetchall()
        return [JobRecord.model_validate_json(r["job_json"]) for r in rows]

    def save_stage_checkpoint(self, project_id: str, job_id: str, stage_id: str, payload: dict[str, Any]) -> Path:
        pdir = self._ensure_project_exists(project_id)
        validate_safe_id(job_id, "job_id")
        validate_safe_id(stage_id, "stage_id")
        cp_path = pdir / "jobs" / job_id / "checkpoints" / f"{stage_id}.json"
        cp_path.parent.mkdir(parents=True, exist_ok=True)
        cp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return cp_path

    def load_stage_checkpoint(self, project_id: str, job_id: str, stage_id: str) -> dict[str, Any] | None:
        pdir = self._ensure_project_exists(project_id)
        cp_path = pdir / "jobs" / job_id / "checkpoints" / f"{stage_id}.json"
        if not cp_path.exists():
            return None
        return json.loads(cp_path.read_text(encoding="utf-8"))

    # --- Usage ---

    def record_usage(self, record: UsageRecord) -> UsageRecord:
        self._ensure_project_exists(record.project_id)
        with self._db(record.project_id) as conn:
            conn.execute(
                """
                INSERT INTO usage_records
                (record_id, project_id, job_id, stage_id, operation, provider, model,
                 input_tokens, output_tokens, total_tokens, is_estimate,
                 estimated_cost, actual_cost, currency, latency_ms, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.record_id,
                    record.project_id,
                    record.job_id,
                    record.stage_id,
                    record.operation,
                    record.provider,
                    record.model,
                    record.input_tokens,
                    record.output_tokens,
                    record.total_tokens,
                    1 if record.is_estimate else 0,
                    record.estimated_cost,
                    record.actual_cost,
                    record.currency,
                    record.latency_ms,
                    record.created_at,
                ),
            )
        return record

    def list_usage(self, project_id: str, job_id: str | None = None) -> list[UsageRecord]:
        self._ensure_project_exists(project_id)
        with self._db(project_id) as conn:
            if job_id:
                rows = conn.execute(
                    "SELECT * FROM usage_records WHERE project_id = ? AND job_id = ? ORDER BY created_at ASC",
                    (project_id, job_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM usage_records WHERE project_id = ? ORDER BY created_at ASC",
                    (project_id,),
                ).fetchall()
        return [
            UsageRecord(
                record_id=r["record_id"],
                project_id=r["project_id"],
                job_id=r["job_id"],
                stage_id=r["stage_id"],
                operation=r["operation"],
                provider=r["provider"],
                model=r["model"],
                input_tokens=r["input_tokens"],
                output_tokens=r["output_tokens"],
                total_tokens=r["total_tokens"],
                is_estimate=bool(r["is_estimate"]),
                estimated_cost=r["estimated_cost"],
                actual_cost=r["actual_cost"],
                currency=r["currency"],
                latency_ms=r["latency_ms"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # --- Sources ---

    def _sync_source_manifest(self, project_id: str) -> None:
        pdir = self.project_dir(project_id)
        sources = self.list_sources(project_id)
        (pdir / "sources" / "source_manifest.json").write_text(
            json.dumps([s.model_dump(mode="json") for s in sources], indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def register_source(self, source: SourceRecord) -> SourceRecord:
        self._ensure_project_exists(source.project_id)
        validate_safe_id(source.source_id, "source_id")
        with self._db(source.project_id) as conn:
            conn.execute(
                """
                INSERT INTO sources (source_id, project_id, source_type, accessed_at, source_json)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    source_type = excluded.source_type,
                    accessed_at = excluded.accessed_at,
                    source_json = excluded.source_json
                """,
                (
                    source.source_id,
                    source.project_id,
                    source.source_type.value,
                    source.accessed_at,
                    source.model_dump_json(),
                ),
            )
        self._sync_source_manifest(source.project_id)
        return source

    def list_sources(self, project_id: str) -> list[SourceRecord]:
        self._ensure_project_exists(project_id)
        with self._db(project_id) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sources (
                    source_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    accessed_at TEXT NOT NULL,
                    source_json TEXT NOT NULL
                )
                """
            )
            rows = conn.execute(
                "SELECT source_json FROM sources WHERE project_id = ? ORDER BY accessed_at ASC",
                (project_id,),
            ).fetchall()
        return [SourceRecord.model_validate_json(r["source_json"]) for r in rows]

    def get_source(self, project_id: str, source_id: str) -> SourceRecord:
        self._ensure_project_exists(project_id)
        with self._db(project_id) as conn:
            row = conn.execute(
                "SELECT source_json FROM sources WHERE project_id = ? AND source_id = ?",
                (project_id, source_id),
            ).fetchone()
        if row is None:
            raise StorageError(f"Source '{source_id}' not found in project '{project_id}'.", code="SOURCE_NOT_FOUND")
        return SourceRecord.model_validate_json(row["source_json"])

    # --- Safe Response Cache ---

    def _ensure_cache_table(self, project_id: str) -> None:
        with self._db(project_id) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS response_cache (
                    cache_key TEXT PRIMARY KEY,
                    operation TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

    def get_cached_response(self, project_id: str, cache_key: str) -> dict[str, Any] | None:
        self._ensure_project_exists(project_id)
        self._ensure_cache_table(project_id)
        with self._db(project_id) as conn:
            row = conn.execute(
                "SELECT payload_json FROM response_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
        if row is None:
            return None
        return json.loads(row["payload_json"])

    def set_cached_response(
        self,
        project_id: str,
        *,
        cache_key: str,
        operation: str,
        provider: str,
        model: str,
        payload: dict[str, Any],
    ) -> None:
        self._ensure_project_exists(project_id)
        self._ensure_cache_table(project_id)
        with self._db(project_id) as conn:
            conn.execute(
                """
                INSERT INTO response_cache (cache_key, operation, provider, model, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    created_at = excluded.created_at
                """,
                (
                    cache_key,
                    operation,
                    provider,
                    model,
                    json.dumps(payload, ensure_ascii=False),
                    utc_now_iso(),
                ),
            )

    # --- Project Bundle Import / Export (PRJ-005) ---

    def export_bundle(self, project_id: str, output_zip: Path) -> Path:
        pdir = self._ensure_project_exists(project_id)
        out = Path(output_zip).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for item in sorted(pdir.rglob("*")):
                if item.is_file():
                    zf.write(item, arcname=str(item.relative_to(pdir)))
        return out

    def import_bundle(self, bundle_zip: Path, *, target_project_id: str | None = None) -> ProjectMetadata:
        src = Path(bundle_zip).resolve()
        if not src.exists():
            raise StorageError(f"Bundle not found: {src}", code="BUNDLE_NOT_FOUND")
        self.init_workspace()
        with zipfile.ZipFile(src, "r") as zf:
            if "project.yaml" not in zf.namelist():
                raise ValidationError("Invalid project bundle: missing project.yaml")
            raw_meta = yaml.safe_load(zf.read("project.yaml").decode("utf-8"))
            meta = ProjectMetadata.model_validate(raw_meta)
            pid = target_project_id or meta.project_id
            validate_safe_id(pid, "project_id")
            dest = self.project_dir(pid)
            if dest.exists():
                raise ValidationError(f"Project '{pid}' already exists.", code="PROJECT_EXISTS")
            dest.mkdir(parents=True, exist_ok=True)
            for member in zf.infolist():
                rel = Path(member.filename)
                if rel.is_absolute() or ".." in rel.parts:
                    raise ValidationError(f"Unsafe path in bundle: {member.filename}")
                target_path = dest / rel
                if member.is_dir():
                    target_path.mkdir(parents=True, exist_ok=True)
                else:
                    target_path.parent.mkdir(parents=True, exist_ok=True)
                    target_path.write_bytes(zf.read(member.filename))
        if target_project_id and target_project_id != meta.project_id:
            meta.project_id = target_project_id
            self.save_project(meta)
        return self.get_project(pid)

