"""Authorized media validation, FFmpeg frame sampling, and vision analysis with graceful fallback."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from story_studio.budgeting.manager import BudgetManager
from story_studio.core.exceptions import (
    BudgetExceededError,
    StorageError,
    UnsupportedCapabilityError,
    ValidationError,
)
from story_studio.core.models import (
    BudgetPolicy,
    ModelInfo,
    RightsStatus,
    SourceRecord,
    SourceType,
    UsageInfo,
    VisualObservation,
)
from story_studio.providers.base import AIProviderAdapter, VisionAnalysisRequest
from story_studio.storage.repository import WorkspaceRepository, sha256_bytes

SUPPORTED_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
SUPPORTED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
_TIMESTAMP_IN_NAME_RE = re.compile(r"(\d+(?:\.\d+)?)s")


class SampledFrame(BaseModel):
    frame_index: int
    timestamp: float
    frame_path: str
    rel_path: str


class VideoAnalysisOutput(BaseModel):
    source_id: str
    status: Literal["completed", "skipped_vision_unsupported"]
    fallback_reason: str | None = None
    frames_sampled: int = 0
    observations: list[VisualObservation] = Field(default_factory=list)
    artifact_id: str | None = None


def _probe_duration_ffprobe(video_path: Path) -> float | None:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    proc = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    try:
        return float(proc.stdout.strip())
    except ValueError:
        return None


def sample_frames(
    repo: WorkspaceRepository,
    project_id: str,
    media_path: Path,
    *,
    source_id: str,
    sampling_mode: Literal["fixed_interval", "scene_change", "timestamps"] = "fixed_interval",
    interval_seconds: float = 10.0,
    timestamps: list[float] | None = None,
    max_frames: int = 12,
    resize_width: int = 768,
) -> list[SampledFrame]:
    """
    Extract representative frames from a user-provided video (via FFmpeg)
    or ingest a directory/list of pre-extracted image frames (for fixtures/manual sampling).
    """
    src = Path(media_path).resolve()
    if not src.exists():
        raise ValidationError(f"Media path does not exist: {src}", code="MEDIA_NOT_FOUND")
    if max_frames <= 0:
        raise ValidationError("max_frames must be > 0.")

    pdir = repo.project_dir(project_id)
    frames_dir = pdir / "sources" / "frames" / source_id
    frames_dir.mkdir(parents=True, exist_ok=True)

    # Case 1: Directory of pre-extracted image frames (or single image frame)
    if src.is_dir() or src.suffix.lower() in SUPPORTED_IMAGE_EXTS:
        candidates = (
            sorted(
                (p for p in src.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_IMAGE_EXTS),
                key=lambda p: (
                    float(m.group(1)) if (m := _TIMESTAMP_IN_NAME_RE.search(p.stem)) else float("inf"),
                    p.name,
                ),
            )
            if src.is_dir()
            else [src]
        )
        if not candidates:
            raise ValidationError(f"No image frames found in directory: {src}", code="NO_FRAMES_FOUND")

        selected = candidates[:max_frames]
        sampled: list[SampledFrame] = []
        for idx, img in enumerate(selected, start=1):
            m = _TIMESTAMP_IN_NAME_RE.search(img.stem)
            ts = float(m.group(1)) if m else float((idx - 1) * interval_seconds)
            dest = frames_dir / f"frame_{idx:04d}_{ts:.1f}s{img.suffix.lower()}"
            shutil.copy2(img, dest)
            sampled.append(
                SampledFrame(
                    frame_index=idx,
                    timestamp=ts,
                    frame_path=str(dest),
                    rel_path=str(dest.relative_to(pdir)),
                )
            )
        return sampled

    # Case 2: Video file requiring FFmpeg
    if src.suffix.lower() not in SUPPORTED_VIDEO_EXTS:
        raise ValidationError(
            f"Unsupported media file extension '{src.suffix}'.",
            code="UNSUPPORTED_MEDIA_FORMAT",
        )

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise StorageError(
            "FFmpeg is not installed on this system; cannot sample frames from raw video file. "
            "Install FFmpeg or supply a directory of pre-extracted frame images.",
            code="MEDIA_PROCESSING_FAILED",
            category="media_processing_failed",
        )

    sampled_frames: list[SampledFrame] = []
    if sampling_mode == "timestamps" and timestamps:
        for idx, ts in enumerate(timestamps[:max_frames], start=1):
            dest = frames_dir / f"frame_{idx:04d}_{ts:.1f}s.jpg"
            proc = subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-ss",
                    str(ts),
                    "-i",
                    str(src),
                    "-frames:v",
                    "1",
                    "-vf",
                    f"scale={resize_width}:-1",
                    str(dest),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode == 0 and dest.exists():
                sampled_frames.append(
                    SampledFrame(
                        frame_index=idx,
                        timestamp=float(ts),
                        frame_path=str(dest),
                        rel_path=str(dest.relative_to(pdir)),
                    )
                )
    else:
        pattern = frames_dir / "raw_%04d.jpg"
        vf = (
            f"select='gt(scene,0.35)',scale={resize_width}:-1"
            if sampling_mode == "scene_change"
            else f"fps=1/{max(1.0, interval_seconds)},scale={resize_width}:-1"
        )
        cmd = [ffmpeg, "-y", "-i", str(src), "-vf", vf]
        if sampling_mode == "scene_change":
            cmd.extend(["-vsync", "vfr"])
        cmd.extend(["-frames:v", str(max_frames), str(pattern)])
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise StorageError(
                f"FFmpeg frame extraction failed: {proc.stderr[:300]}",
                code="MEDIA_PROCESSING_FAILED",
                category="media_processing_failed",
            )
        for idx, img in enumerate(sorted(frames_dir.glob("raw_*.jpg"))[:max_frames], start=1):
            ts = round((idx - 1) * interval_seconds, 2)
            dest = frames_dir / f"frame_{idx:04d}_{ts:.1f}s.jpg"
            img.rename(dest)
            sampled_frames.append(
                SampledFrame(
                    frame_index=idx,
                    timestamp=ts,
                    frame_path=str(dest),
                    rel_path=str(dest.relative_to(pdir)),
                )
            )

    if not sampled_frames:
        raise StorageError("No frames could be extracted from media.", code="MEDIA_PROCESSING_FAILED")
    return sampled_frames


def analyze_video_or_frames(
    repo: WorkspaceRepository,
    project_id: str,
    media_path: Path,
    *,
    provider: AIProviderAdapter,
    model: str,
    budget_manager: BudgetManager,
    budget_policy: BudgetPolicy,
    job_id: str = "manual-video",
    stage_id: str = "visual_analysis",
    sampling_mode: Literal["fixed_interval", "scene_change", "timestamps"] = "fixed_interval",
    interval_seconds: float = 10.0,
    timestamps: list[float] | None = None,
    max_frames: int | None = None,
    rights_status: RightsStatus = RightsStatus.USER_OWNED,
    rights_notes: str = "User-provided authorized media.",
) -> VideoAnalysisOutput:
    """Sample frames from authorized media and analyze with a vision-capable model (or skip gracefully)."""
    project = repo.get_project(project_id)
    effective_max = min(
        max_frames or budget_policy.max_vision_frames,
        budget_policy.max_vision_frames,
    )
    if effective_max <= 0:
        raise BudgetExceededError("max_vision_frames budget is 0.", code="VISION_BUDGET_EXCEEDED")

    source_id = f"src-media-{uuid.uuid4().hex[:8]}"
    src_path = Path(media_path).resolve()
    frames = sample_frames(
        repo,
        project_id,
        src_path,
        source_id=source_id,
        sampling_mode=sampling_mode,
        interval_seconds=interval_seconds,
        timestamps=timestamps,
        max_frames=effective_max,
    )

    duration = _probe_duration_ffprobe(src_path) if src_path.is_file() else None
    content_hash = sha256_bytes(src_path.read_bytes()) if src_path.is_file() else ""
    repo.register_source(
        SourceRecord(
            source_id=source_id,
            project_id=project_id,
            source_type=SourceType.MEDIA_FILE,
            url_or_path=src_path.name,
            title=src_path.stem,
            duration_seconds=duration,
            rights_status=rights_status,
            rights_notes=rights_notes,
            transcript_available=False,
            content_hash=content_hash,
        )
    )

    caps = provider.capabilities(model)
    if not caps.supports_vision:
        reason = (
            f"Visual analysis skipped: selected model '{model}' on provider '{provider.provider_id}' "
            f"does not support vision capabilities (VIS-010 fallback)."
        )
        return VideoAnalysisOutput(
            source_id=source_id,
            status="skipped_vision_unsupported",
            fallback_reason=reason,
            frames_sampled=len(frames),
            observations=[],
            artifact_id=None,
        )

    observations: list[VisualObservation] = []
    prompt = (
        f"Describe ONLY visible setting, objects, on-screen text, scene changes, and observable actions "
        f"relevant to narrative structure (language: {project.language}). "
        f"Do NOT infer private identities or sensitive personal attributes. "
        f"Mark uncertain interpretations clearly."
    )

    for frame in frames:
        existing_usage = repo.list_usage(project_id, job_id=job_id)
        budget_manager.check_before_call(budget_policy, existing_usage, projected_additional_tokens=250)
        try:
            res = provider.analyze_image(
                VisionAnalysisRequest(
                    model=model,
                    image_path=frame.frame_path,
                    prompt=prompt,
                    operation="visual_frame_analysis",
                )
            )
        except UnsupportedCapabilityError as exc:
            return VideoAnalysisOutput(
                source_id=source_id,
                status="skipped_vision_unsupported",
                fallback_reason=exc.message,
                frames_sampled=len(frames),
                observations=observations,
                artifact_id=None,
            )

        rec = budget_manager.build_usage_record(
            project_id=project_id,
            job_id=job_id,
            stage_id=stage_id,
            operation="visual_frame_analysis",
            provider=res.provider,
            model=res.model,
            input_tokens=res.usage.input_tokens,
            output_tokens=res.usage.output_tokens,
            is_estimate=res.usage.is_estimate,
            latency_ms=res.latency_ms,
        )
        repo.record_usage(rec)

        observations.append(
            VisualObservation(
                observation_id=f"vis-{frame.frame_index:04d}",
                source_id=source_id,
                timestamp=frame.timestamp,
                frame_ref=frame.rel_path,
                observation=res.observation,
                observation_type="direct_observation",
                confidence=0.85,
            )
        )

    art = repo.save_artifact(
        project_id,
        artifact_type="visual_observations",
        content=json.dumps([o.model_dump(mode="json") for o in observations], indent=2, ensure_ascii=False) + "\n",
        filename_stem=f"visual_{source_id}",
        extension="json",
        source_refs=[source_id],
        model_info=ModelInfo(provider=provider.provider_id, model=model),
        usage=UsageInfo(is_estimate=False),
    )

    return VideoAnalysisOutput(
        source_id=source_id,
        status="completed",
        frames_sampled=len(frames),
        observations=observations,
        artifact_id=art.artifact_id,
    )
