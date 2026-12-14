"""Permitted YouTube URL validation and public metadata/caption inspection."""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

import httpx
from pydantic import BaseModel, Field

from story_studio.core.exceptions import SourceUnavailableError, ValidationError
from story_studio.core.models import utc_now_iso

_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_CAPTION_HINT_RE = re.compile(r'"captionTracks"\s*:\s*\[(.*?)\]', re.DOTALL)
_LANG_CODE_RE = re.compile(r'"languageCode"\s*:\s*"([^"]+)"')


class YouTubeInspectionResult(BaseModel):
    url: str
    canonical_url: str
    video_id: str
    accessible: bool
    title: str = ""
    creator: str = ""
    transcript_available: bool = False
    caption_languages: list[str] = Field(default_factory=list)
    unavailable_reason: str | None = None
    recommended_next_steps: list[str] = Field(default_factory=list)
    accessed_at: str = Field(default_factory=utc_now_iso)


def parse_youtube_video_id(url: str) -> str:
    """Validate a YouTube URL and extract its 11-character video ID."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise ValidationError(
            f"Unsupported URL scheme '{parsed.scheme}' for YouTube URL.",
            code="INVALID_YOUTUBE_URL",
        )
    host = parsed.netloc.lower().lstrip("www.")
    video_id = ""
    if host == "youtu.be":
        video_id = parsed.path.strip("/").split("/")[0]
    elif host in ("youtube.com", "m.youtube.com", "music.youtube.com"):
        if parsed.path == "/watch":
            video_id = (parse_qs(parsed.query).get("v") or [""])[0]
        elif parsed.path.startswith(("/shorts/", "/embed/", "/live/")):
            parts = [p for p in parsed.path.split("/") if p]
            if len(parts) >= 2:
                video_id = parts[1]
    else:
        raise ValidationError(
            f"URL host '{parsed.netloc}' is not a recognized YouTube domain.",
            code="INVALID_YOUTUBE_URL",
        )

    if not _VIDEO_ID_RE.match(video_id):
        raise ValidationError(
            f"Could not extract a valid 11-character YouTube video ID from '{url}'.",
            code="INVALID_YOUTUBE_URL",
        )
    return video_id


def inspect_youtube_url(
    url: str,
    *,
    timeout_seconds: float = 10.0,
    transport: httpx.BaseTransport | None = None,
) -> YouTubeInspectionResult:
    """
    Inspect public YouTube metadata & caption availability via permitted public endpoints.
    Never downloads media, never bypasses DRM/private access/paywalls.
    """
    video_id = parse_youtube_video_id(url)
    canonical = f"https://www.youtube.com/watch?v={video_id}"
    oembed_url = f"https://www.youtube.com/oembed?url={canonical}&format=json"

    title = ""
    creator = ""
    accessible = False
    unavailable_reason: str | None = None
    caption_langs: list[str] = []

    try:
        with httpx.Client(timeout=timeout_seconds, transport=transport, follow_redirects=True) as client:
            resp = client.get(oembed_url)
            if resp.status_code == 200:
                accessible = True
                meta = resp.json()
                title = str(meta.get("title", ""))
                creator = str(meta.get("author_name", ""))
            elif resp.status_code in (401, 403, 404):
                unavailable_reason = f"Public metadata unavailable (HTTP {resp.status_code}); video may be private, removed, or restricted."
            else:
                unavailable_reason = f"Public metadata endpoint returned HTTP {resp.status_code}."

            if accessible:
                watch_resp = client.get(canonical)
                if watch_resp.status_code == 200:
                    m = _CAPTION_HINT_RE.search(watch_resp.text)
                    if m:
                        caption_langs = sorted(set(_LANG_CODE_RE.findall(m.group(1))))
    except httpx.HTTPError as exc:
        raise SourceUnavailableError(
            f"Unable to reach public YouTube metadata endpoint: {exc}",
            code="SOURCE_NETWORK_ERROR",
            suggested_action="Check internet connectivity or import a user-provided transcript file (SRT/VTT/TXT/JSON).",
        ) from exc

    transcript_available = len(caption_langs) > 0
    next_steps: list[str] = []
    if not accessible:
        next_steps.append("Video tidak tersedia secara publik. Gunakan transkrip/media milik sendiri jika berizin.")
    elif not transcript_available:
        next_steps.extend(
            [
                "Caption/transkrip publik tidak terdeteksi.",
                "Unggah berkas transkrip/subtitle (SRT, VTT, TXT, JSON) melalui 'story-studio source import'.",
                "Atau gunakan media milik/berizin pengguna atau analisis metadata saja.",
            ]
        )
    else:
        next_steps.append(
            f"Caption terdeteksi ({', '.join(caption_langs)}). Impor transkrip resmi/berizin untuk dianalisis."
        )

    return YouTubeInspectionResult(
        url=url,
        canonical_url=canonical,
        video_id=video_id,
        accessible=accessible,
        title=title,
        creator=creator,
        transcript_available=transcript_available,
        caption_languages=caption_langs,
        unavailable_reason=unavailable_reason,
        recommended_next_steps=next_steps,
    )
