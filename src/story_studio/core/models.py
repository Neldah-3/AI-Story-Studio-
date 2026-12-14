"""Core domain models and artifact/memory schemas for AI Story Studio."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ProjectStatus(str, Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class MemoryStatus(str, Enum):
    CANON = "canon"
    PROPOSAL = "proposal"
    UNCERTAIN = "uncertain"
    SUPERSEDED = "superseded"


class MemoryCategory(str, Enum):
    CHARACTER = "character"
    WORLD_RULE = "world_rule"
    TIMELINE = "timeline"
    RELATIONSHIP = "relationship"
    OBJECT = "object"
    PLOT = "plot"


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    FAILED = "failed"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class StageStatus(str, Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class BudgetOnLimit(str, Enum):
    ASK_USER = "ask_user"
    PAUSE = "pause"
    REDUCE_SCOPE = "reduce_scope"


class BudgetPolicy(BaseModel):
    max_total_tokens: int | None = 100_000
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    max_cost: float | None = None
    currency: str = "USD"
    max_model_calls: int | None = 25
    max_vision_frames: int = 24
    max_revisions: int = 3
    warning_percent: int = 70
    strong_warning_percent: int = 90
    hard_stop_percent: int = 100
    on_limit: BudgetOnLimit = BudgetOnLimit.ASK_USER


class ProjectMetadata(BaseModel):
    schema_version: str = "1.0"
    project_id: str
    title: str
    description: str = ""
    language: str = "id"
    genre: str = "general"
    output_format: str = "short_story"
    target_words: int | None = 1500
    status: ProjectStatus = ProjectStatus.ACTIVE
    provider: str | None = None
    model: str | None = None
    budget: BudgetPolicy = Field(default_factory=BudgetPolicy)
    auto_commit_canon: bool = False
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class UsageInfo(BaseModel):
    input_tokens: int | None = None
    output_tokens: int | None = None
    is_estimate: bool = True


class ModelInfo(BaseModel):
    provider: str
    model: str


class ArtifactMetadata(BaseModel):
    schema_version: str = "1.0"
    artifact_id: str
    project_id: str
    type: str
    version: int = 1
    created_at: str = Field(default_factory=utc_now_iso)
    source_refs: list[str] = Field(default_factory=list)
    model_info: ModelInfo | None = None
    usage: UsageInfo = Field(default_factory=UsageInfo)
    content_hash: str
    content_path: str


class MemoryFact(BaseModel):
    schema_version: str = "1.0"
    fact_id: str
    project_id: str
    category: MemoryCategory
    statement: str
    status: MemoryStatus = MemoryStatus.PROPOSAL
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)
    origin_type: Literal["canon_decision", "agent_proposal", "source_observation"] = "agent_proposal"
    source_artifact_ids: list[str] = Field(default_factory=list)
    first_seen_chapter: int | None = None
    last_confirmed_chapter: int | None = None
    superseded_by: str | None = None
    updated_by: Literal["user", "agent"] = "agent"
    notes: str = ""
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class UsageRecord(BaseModel):
    record_id: str
    project_id: str
    job_id: str
    stage_id: str
    operation: str
    provider: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    is_estimate: bool = False
    estimated_cost: float | None = None
    actual_cost: float | None = None
    currency: str = "USD"
    latency_ms: int = 0
    created_at: str = Field(default_factory=utc_now_iso)


class JobStageRecord(BaseModel):
    stage_id: str
    status: StageStatus = StageStatus.PENDING
    input_hash: str = ""
    artifact_ids: list[str] = Field(default_factory=list)
    error: dict[str, Any] | None = None
    started_at: str | None = None
    completed_at: str | None = None


class JobRecord(BaseModel):
    schema_version: str = "1.0"
    job_id: str
    project_id: str
    workflow: str
    status: JobStatus = JobStatus.PENDING
    params: dict[str, Any] = Field(default_factory=dict)
    budget_policy: BudgetPolicy = Field(default_factory=BudgetPolicy)
    stages: list[JobStageRecord] = Field(default_factory=list)
    error: dict[str, Any] | None = None
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


# --- Story Creation Structured Schemas ---

class StoryInputAnalysis(BaseModel):
    premise: str
    genre: str
    tone: str
    language: str
    pov: str = "third_person_limited"
    output_format: str = "short_story"
    target_words: int = 1500
    chapter_count: int = 1
    key_constraints: list[str] = Field(default_factory=list)
    missing_info_defaults: list[str] = Field(default_factory=list)


class CharacterProposal(BaseModel):
    name: str
    role: str
    traits: list[str] = Field(default_factory=list)
    motivation: str = ""


class ChapterPlan(BaseModel):
    chapter_number: int
    title: str
    summary: str
    key_events: list[str] = Field(default_factory=list)
    characters_present: list[str] = Field(default_factory=list)


class StoryOutline(BaseModel):
    title: str
    logline: str
    setting: str
    world_rules: list[str] = Field(default_factory=list)
    characters: list[CharacterProposal] = Field(default_factory=list)
    chapters: list[ChapterPlan] = Field(default_factory=list)


class ContinuityIssue(BaseModel):
    severity: Literal["low", "medium", "high"] = "medium"
    description: str
    evidence: str = ""


class ContinuityReport(BaseModel):
    passed: bool
    issues: list[ContinuityIssue] = Field(default_factory=list)
    proposed_facts: list[dict[str, Any]] = Field(default_factory=list)
    summary: str = ""


# --- Phase 3–5: Sources, Transcript, Visual, Analysis, Transformation, & Quality ---

class SourceType(str, Enum):
    YOUTUBE_URL = "youtube_url"
    TRANSCRIPT_FILE = "transcript_file"
    MEDIA_FILE = "media_file"
    PROMPT_NOTES = "prompt_notes"


class RightsStatus(str, Enum):
    UNKNOWN = "unknown"
    THIRD_PARTY_COPYRIGHTED = "third_party_copyrighted"
    PUBLIC_DOMAIN = "public_domain"
    USER_OWNED = "user_owned"
    LICENSED = "licensed"
    PERMISSION_CONFIRMED = "permission_confirmed"


class SourceRecord(BaseModel):
    schema_version: str = "1.0"
    source_id: str
    project_id: str
    source_type: SourceType
    url_or_path: str
    title: str = ""
    creator: str = ""
    duration_seconds: float | None = None
    accessed_at: str = Field(default_factory=utc_now_iso)
    rights_status: RightsStatus = RightsStatus.UNKNOWN
    rights_notes: str = ""
    transcript_available: bool = False
    transcript_language: str | None = None
    normalized_path: str | None = None
    content_hash: str = ""


class TranscriptCue(BaseModel):
    cue_index: int
    start_time: float
    end_time: float
    text: str
    speaker: str | None = None


class TranscriptChunk(BaseModel):
    chunk_id: str
    source_id: str
    input_hash: str
    start_time: float
    end_time: float
    text: str
    source_spans: list[dict[str, Any]] = Field(default_factory=list)


class ChunkAnalysis(BaseModel):
    chunk_id: str
    source_id: str
    input_hash: str
    start_time: float
    end_time: float
    summary: str
    events: list[dict[str, Any]] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)
    narrative_signals: dict[str, list[str]] = Field(
        default_factory=lambda: {"conflict": [], "turning_points": [], "unresolved_questions": []}
    )
    uncertainties: list[str] = Field(default_factory=list)
    source_spans: list[dict[str, Any]] = Field(default_factory=list)


class VisualObservation(BaseModel):
    observation_id: str
    source_id: str
    timestamp: float
    frame_ref: str
    observation: str
    observation_type: Literal["direct_observation", "inference"] = "direct_observation"
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)
    uncertainty_note: str | None = None


class ReconciliationConflict(BaseModel):
    timestamp: float
    transcript_claim: str
    visual_observation: str
    note: str
    needs_human_review: bool = True


class GlobalStoryMap(BaseModel):
    source_id: str
    summary: str
    timeline: list[dict[str, Any]] = Field(default_factory=list)
    characters: list[dict[str, Any]] = Field(default_factory=list)
    settings: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    visual_observations: list[VisualObservation] = Field(default_factory=list)
    reconciliation_conflicts: list[ReconciliationConflict] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    visual_analysis_status: str = "not_run"


class TransformationMode(str, Enum):
    THEMATIC_INSPIRATION = "thematic_inspiration"
    COMMENTARY = "commentary"
    EDUCATIONAL_RETELLING = "educational_retelling"
    AUTHORIZED_ADAPTATION = "authorized_adaptation"


class TransformationPlan(BaseModel):
    source_id: str
    mode: TransformationMode
    rights_status: RightsStatus
    preserve_themes: list[str] = Field(default_factory=list)
    change_elements: list[str] = Field(default_factory=list)
    new_premise: str
    originality_notes: list[str] = Field(default_factory=list)


class QualityIssue(BaseModel):
    severity: Literal["low", "medium", "high"] = "medium"
    category: str
    description: str
    evidence: str = ""


class QualityReport(BaseModel):
    passed: bool
    word_count: int = 0
    paraphrase_overlap_score: float = 0.0
    issues: list[QualityIssue] = Field(default_factory=list)
    summary: str = ""

