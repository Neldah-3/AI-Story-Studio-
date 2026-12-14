"""Transcript import, subtitle normalization (SRT/VTT/TXT/JSON), and semantic chunking."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

from story_studio.core.exceptions import ValidationError
from story_studio.core.models import (
    RightsStatus,
    SourceRecord,
    SourceType,
    TranscriptChunk,
    TranscriptCue,
)
from story_studio.storage.repository import WorkspaceRepository, sha256_text

_TIME_RE = re.compile(
    r"(?:(\d{1,2}):)?(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})[,.](\d{3})"
)
_TAG_RE = re.compile(r"<[^>]+>")


def _to_seconds(h: str | None, m: str, s: str, ms: str) -> float:
    hours = int(h) if h else 0
    return round(hours * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0, 3)


def _clean_caption_text(raw: str) -> str:
    text = _TAG_RE.sub("", raw)
    return " ".join(line.strip() for line in text.splitlines() if line.strip()).strip()


def parse_transcript_text(raw_text: str, fmt: str) -> list[TranscriptCue]:
    """Parse SRT, VTT, TXT, or JSON transcript into normalized cues with timestamps."""
    fmt_norm = fmt.strip().lower().lstrip(".")
    cues: list[TranscriptCue] = []

    if fmt_norm in ("srt", "vtt"):
        blocks = re.split(r"\r?\n\s*\r?\n", raw_text.strip())
        idx = 1
        for block in blocks:
            lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
            if not lines:
                continue
            if lines[0].upper().startswith("WEBVTT"):
                continue
            time_line_idx = -1
            match = None
            for i, ln in enumerate(lines):
                m = _TIME_RE.search(ln)
                if m:
                    time_line_idx = i
                    match = m
                    break
            if match is None:
                continue
            start_s = _to_seconds(match.group(1), match.group(2), match.group(3), match.group(4))
            end_s = _to_seconds(match.group(5), match.group(6), match.group(7), match.group(8))
            body = _clean_caption_text("\n".join(lines[time_line_idx + 1 :]))
            if body:
                cues.append(TranscriptCue(cue_index=idx, start_time=start_s, end_time=end_s, text=body))
                idx += 1
        if not cues:
            raise ValidationError(f"No valid subtitle cues found in {fmt_norm.upper()} content.")
        return cues

    if fmt_norm == "json":
        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ValidationError(f"Invalid JSON transcript: {exc}") from exc
        items = data.get("cues", data) if isinstance(data, dict) else data
        if not isinstance(items, list):
            raise ValidationError("JSON transcript must be a list of cue objects or {'cues': [...]}.")
        for i, item in enumerate(items, start=1):
            if not isinstance(item, dict) or "text" not in item:
                continue
            start_s = float(item.get("start_time", item.get("start", 0.0)))
            dur = float(item.get("duration", 0.0))
            end_s = float(item.get("end_time", item.get("end", start_s + dur)))
            text = _clean_caption_text(str(item["text"]))
            if text:
                cues.append(
                    TranscriptCue(
                        cue_index=int(item.get("cue_index", i)),
                        start_time=start_s,
                        end_time=end_s,
                        text=text,
                        speaker=item.get("speaker"),
                    )
                )
        if not cues:
            raise ValidationError("No cues extracted from JSON transcript.")
        return cues

    if fmt_norm == "txt":
        paragraphs = [p.strip() for p in re.split(r"\r?\n\s*\r?\n|\r?\n", raw_text.strip()) if p.strip()]
        if not paragraphs:
            raise ValidationError("TXT transcript is empty.")
        # Preserve sequential ordering with estimated 0.0 timestamps when source lacks timecodes
        for i, para in enumerate(paragraphs, start=1):
            cues.append(TranscriptCue(cue_index=i, start_time=0.0, end_time=0.0, text=para))
        return cues

    raise ValidationError(
        f"Unsupported transcript format '{fmt}'. Supported formats: srt, vtt, txt, json.",
        code="UNSUPPORTED_TRANSCRIPT_FORMAT",
    )


def import_transcript_file(
    repo: WorkspaceRepository,
    project_id: str,
    file_path: Path,
    *,
    title: str = "",
    creator: str = "",
    source_url: str = "",
    rights_status: RightsStatus = RightsStatus.UNKNOWN,
    rights_notes: str = "",
    language: str | None = None,
) -> tuple[SourceRecord, list[TranscriptCue]]:
    """Import, normalize, persist, and register a user-supplied transcript file."""
    src_path = Path(file_path).resolve()
    if not src_path.exists():
        raise ValidationError(f"Transcript file not found: {src_path}", code="SOURCE_FILE_NOT_FOUND")

    raw_text = src_path.read_text(encoding="utf-8")
    fmt = src_path.suffix.lstrip(".").lower() or "txt"
    cues = parse_transcript_text(raw_text, fmt)

    source_id = f"src-{uuid.uuid4().hex[:8]}"
    pdir = repo.project_dir(project_id)
    norm_rel = f"sources/transcripts/{source_id}_normalized.json"
    norm_path = pdir / norm_rel
    norm_path.parent.mkdir(parents=True, exist_ok=True)
    norm_payload = {
        "source_id": source_id,
        "original_filename": src_path.name,
        "format": fmt,
        "cues": [c.model_dump(mode="json") for c in cues],
    }
    norm_json = json.dumps(norm_payload, indent=2, ensure_ascii=False) + "\n"
    norm_path.write_text(norm_json, encoding="utf-8")

    duration = max((c.end_time for c in cues), default=0.0) or None
    record = SourceRecord(
        source_id=source_id,
        project_id=project_id,
        source_type=SourceType.TRANSCRIPT_FILE,
        url_or_path=source_url or str(src_path.name),
        title=title or src_path.stem,
        creator=creator,
        duration_seconds=duration,
        rights_status=rights_status,
        rights_notes=rights_notes,
        transcript_available=True,
        transcript_language=language,
        normalized_path=norm_rel,
        content_hash=sha256_text(raw_text),
    )
    repo.register_source(record)
    return record, cues


def load_normalized_cues(repo: WorkspaceRepository, project_id: str, source_id: str) -> list[TranscriptCue]:
    src = repo.get_source(project_id, source_id)
    if not src.normalized_path:
        raise ValidationError(f"Source '{source_id}' has no normalized transcript.")
    path = repo.project_dir(project_id) / src.normalized_path
    data = json.loads(path.read_text(encoding="utf-8"))
    return [TranscriptCue.model_validate(c) for c in data.get("cues", [])]


def chunk_transcript(
    cues: list[TranscriptCue],
    *,
    source_id: str,
    max_chars: int = 2400,
    overlap_cues: int = 1,
) -> list[TranscriptChunk]:
    """Split normalized transcript cues at semantic cue boundaries with optional overlap."""
    if not cues:
        return []
    if max_chars < 100:
        raise ValidationError("max_chars must be >= 100.")
    if overlap_cues < 0:
        raise ValidationError("overlap_cues must be >= 0.")

    chunks: list[TranscriptChunk] = []
    start_idx = 0
    chunk_num = 1

    while start_idx < len(cues):
        current_cues: list[TranscriptCue] = []
        char_count = 0
        idx = start_idx

        while idx < len(cues):
            cue = cues[idx]
            line = f"[{cue.start_time:.1f}s-{cue.end_time:.1f}s] {cue.text}"
            if current_cues and (char_count + len(line) + 1) > max_chars:
                break
            current_cues.append(cue)
            char_count += len(line) + 1
            idx += 1

        chunk_text = "\n".join(
            f"[{c.start_time:.1f}s-{c.end_time:.1f}s] {c.text}" for c in current_cues
        )
        chunks.append(
            TranscriptChunk(
                chunk_id=f"chunk-{chunk_num:04d}",
                source_id=source_id,
                input_hash=sha256_text(chunk_text),
                start_time=current_cues[0].start_time,
                end_time=current_cues[-1].end_time,
                text=chunk_text,
                source_spans=[
                    {
                        "cue_index": c.cue_index,
                        "start_time": c.start_time,
                        "end_time": c.end_time,
                    }
                    for c in current_cues
                ],
            )
        )
        chunk_num += 1
        if idx >= len(cues):
            break
        advance = max(1, len(current_cues) - overlap_cues)
        start_idx += advance

    return chunks
