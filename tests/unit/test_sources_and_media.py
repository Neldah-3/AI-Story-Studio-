"""Unit tests for Phase 3–4: YouTube inspection, transcript parsing/chunking, frame sampling, & reconciliation."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from PIL import Image

from story_studio.analysis.source_pipeline import reconcile_transcript_and_visual
from story_studio.budgeting.manager import BudgetManager
from story_studio.core.exceptions import ValidationError
from story_studio.core.models import BudgetPolicy, ChunkAnalysis, VisualObservation
from story_studio.media.video import analyze_video_or_frames
from story_studio.providers.mock import MockProvider
from story_studio.sources.transcript import chunk_transcript, import_transcript_file, parse_transcript_text
from story_studio.sources.youtube import inspect_youtube_url, parse_youtube_video_id
from story_studio.storage.repository import WorkspaceRepository


def test_youtube_url_validation_and_inspection() -> None:
    assert parse_youtube_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert parse_youtube_video_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert parse_youtube_video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"

    with pytest.raises(ValidationError):
        parse_youtube_video_id("https://example.com/video/123")

    # Mocked transport: oEmbed 200 + watch page without captions
    def handler_no_captions(request: httpx.Request) -> httpx.Response:
        if "oembed" in str(request.url):
            return httpx.Response(200, json={"title": "Demo Video", "author_name": "Creator X"})
        return httpx.Response(200, text="<html><body>No captions here</body></html>")

    res_no_cap = inspect_youtube_url(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        transport=httpx.MockTransport(handler_no_captions),
    )
    assert res_no_cap.accessible is True
    assert res_no_cap.title == "Demo Video"
    assert res_no_cap.transcript_available is False
    assert any("source import" in step for step in res_no_cap.recommended_next_steps)

    # Mocked transport: watch page WITH captions
    def handler_with_captions(request: httpx.Request) -> httpx.Response:
        if "oembed" in str(request.url):
            return httpx.Response(200, json={"title": "Video Ber-Caption", "author_name": "Kanal ID"})
        return httpx.Response(
            200,
            text='{"captionTracks":[{"languageCode":"id"},{"languageCode":"en"}]}',
        )

    res_cap = inspect_youtube_url(
        "https://youtu.be/dQw4w9WgXcQ",
        transport=httpx.MockTransport(handler_with_captions),
    )
    assert res_cap.transcript_available is True
    assert res_cap.caption_languages == ["en", "id"]


def test_transcript_parsing_formats_and_semantic_chunking(tmp_path: Path) -> None:
    srt_cues = parse_transcript_text(Path("tests/fixtures/sample.srt").read_text(encoding="utf-8"), "srt")
    assert len(srt_cues) == 2
    assert srt_cues[0].start_time == 0.0
    assert srt_cues[1].end_time == 12.0

    vtt_cues = parse_transcript_text(Path("tests/fixtures/sample.vtt").read_text(encoding="utf-8"), "vtt")
    assert len(vtt_cues) == 2
    assert "<b>" not in vtt_cues[0].text

    txt_cues = parse_transcript_text("Paragraf satu.\n\nParagraf dua.", "txt")
    assert len(txt_cues) == 2

    json_cues = parse_transcript_text('{"cues": [{"start": 1.0, "end": 4.0, "text": "Halo"}]}', "json")
    assert len(json_cues) == 1 and json_cues[0].text == "Halo"

    # Semantic chunking with overlap
    repo = WorkspaceRepository(tmp_path / "ws")
    repo.create_project("src-proj")
    src, cues = import_transcript_file(
        repo,
        "src-proj",
        Path("examples/transcript_analysis_project/sample_talk.srt"),
        title="Ekspedisi Mercusuar",
    )
    assert src.transcript_available is True
    chunks = chunk_transcript(cues, source_id=src.source_id, max_chars=140, overlap_cues=1)
    assert len(chunks) >= 2
    assert chunks[0].start_time == 0.0
    assert len(chunks[0].source_spans) >= 1


def test_visual_analysis_fallback_and_reconciliation(tmp_path: Path) -> None:
    repo = WorkspaceRepository(tmp_path / "ws")
    repo.create_project("vis-proj")

    frames_dir = tmp_path / "frames"
    frames_dir.mkdir()
    for ts in (2, 12):
        img = Image.new("RGB", (64, 64), color=(10 * ts, 20, 40))
        img.save(frames_dir / f"scene_{ts}s.png")

    mgr = BudgetManager({})

    # 1. Model without vision skips gracefully (VIS-010)
    non_vision = MockProvider(models_config={"mock-story-v1": {"supports_vision": False}})
    skipped = analyze_video_or_frames(
        repo,
        "vis-proj",
        frames_dir,
        provider=non_vision,
        model="mock-story-v1",
        budget_manager=mgr,
        budget_policy=BudgetPolicy(),
    )
    assert skipped.status == "skipped_vision_unsupported"
    assert skipped.frames_sampled == 2
    assert skipped.fallback_reason is not None

    # 2. Model WITH vision analyzes sampled frames
    vision_prov = MockProvider(models_config={"mock-vision-v1": {"supports_vision": True}})
    ok_vis = analyze_video_or_frames(
        repo,
        "vis-proj",
        frames_dir,
        provider=vision_prov,
        model="mock-vision-v1",
        budget_manager=mgr,
        budget_policy=BudgetPolicy(max_vision_frames=5),
    )
    assert ok_vis.status == "completed"
    assert len(ok_vis.observations) == 2
    assert ok_vis.observations[0].timestamp == 2.0

    # 3. Conflict reconciliation retains both and flags conflict
    chunks = [
        ChunkAnalysis(
            chunk_id="chunk-0001",
            source_id="src-1",
            input_hash="h",
            start_time=0.0,
            end_time=20.0,
            summary="Narasumber menyebut suasana siang hari yang cerah.",
        )
    ]
    vis_obs = [
        VisualObservation(
            observation_id="vis-1",
            source_id="src-1",
            timestamp=5.0,
            frame_ref="f.png",
            observation="Lampu jalan menyala di tengah malam hari yang gelap.",
            observation_type="direct_observation",
        )
    ]
    conflicts = reconcile_transcript_and_visual(chunks, vis_obs)
    assert len(conflicts) == 1
    assert conflicts[0].needs_human_review is True
