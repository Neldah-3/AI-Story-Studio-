"""Deterministic exporter for Markdown, TXT, HTML, JSON, DOCX, and PDF."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

from story_studio.core.exceptions import StorageError, ValidationError
from story_studio.core.models import utc_now_iso
from story_studio.storage.repository import WorkspaceRepository


def _strip_markdown(md_text: str) -> str:
    text = re.sub(r"^#{1,6}\s+", "", md_text, flags=re.MULTILINE)
    text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
    text = re.sub(r"\*(.*?)\*", r"\1", text)
    return text.strip() + "\n"


def _register_unicode_font() -> str:
    from reportlab.pdfbase import pdfmetrics  # type: ignore[import-not-found]
    from reportlab.pdfbase.ttfonts import TTFont  # type: ignore[import-not-found]

    candidates = [
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/TTF/DejaVuSans.ttf"),
    ]
    for font_path in candidates:
        if font_path.exists():
            if "DejaVuSans" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("DejaVuSans", str(font_path)))
            return "DejaVuSans"
    return "Helvetica"


class ProjectExporter:
    """Exports story drafts, outlines, source analyses, memory, and usage into portable files."""

    SUPPORTED_FORMATS = {"md", "txt", "json", "html", "docx", "pdf"}
    SUPPORTED_SCOPES = {"all", "story", "outline", "memory", "analysis", "source_analysis", "story_map"}

    def __init__(self, repo: WorkspaceRepository) -> None:
        self.repo = repo

    def export(
        self,
        project_id: str,
        *,
        formats: list[str],
        scope: str = "all",
        out_dir: Path | None = None,
    ) -> list[dict[str, Any]]:
        if scope not in self.SUPPORTED_SCOPES:
            raise ValidationError(
                f"Unsupported export scope '{scope}'.",
                code="UNSUPPORTED_EXPORT_SCOPE",
                details={"supported_scopes": sorted(self.SUPPORTED_SCOPES)},
            )

        project = self.repo.get_project(project_id)
        pdir = self.repo.project_dir(project_id)
        target_dir = Path(out_dir).resolve() if out_dir else (pdir / "artifacts" / "exports")
        target_dir.mkdir(parents=True, exist_ok=True)

        outlines = self.repo.list_artifacts(project_id, artifact_type="story_outline")
        drafts = self.repo.list_artifacts(project_id, artifact_type="chapter_draft")
        reviews = self.repo.list_artifacts(project_id, artifact_type="continuity_report")
        quality_reports = self.repo.list_artifacts(project_id, artifact_type="quality_report")
        source_reports = self.repo.list_artifacts(project_id, artifact_type="source_analysis")
        story_maps = self.repo.list_artifacts(project_id, artifact_type="story_map")
        memory_facts = self.repo.list_memory_facts(project_id)
        usage_records = self.repo.list_usage(project_id)

        sections_md: list[str] = [
            f"# {project.title}",
            "",
            f"- **Project ID:** `{project.project_id}`",
            f"- **Language:** `{project.language}`",
            f"- **Genre:** `{project.genre}`",
            f"- **Exported At:** `{utc_now_iso()}`",
            "",
        ]

        if scope in ("all", "analysis", "source_analysis") and source_reports:
            md_reports = [r for r in source_reports if r.content_path.endswith(".md")]
            if md_reports:
                sections_md.extend(
                    [
                        "---",
                        "",
                        self.repo.read_artifact_content(project_id, md_reports[-1]).strip(),
                        "",
                    ]
                )

        if scope in ("story_map",) and story_maps:
            sections_md.extend(
                [
                    "---",
                    "",
                    "## Global Story Map",
                    "",
                    "```json",
                    self.repo.read_artifact_content(project_id, story_maps[-1]).strip(),
                    "```",
                    "",
                ]
            )

        if scope in ("all", "outline") and outlines:
            latest_outline = outlines[-1]
            sections_md.extend(
                [
                    "---",
                    "",
                    "## Outline Terbaru",
                    "",
                    self.repo.read_artifact_content(project_id, latest_outline).strip(),
                    "",
                ]
            )

        if scope in ("all", "story") and drafts:
            sections_md.extend(["---", "", "## Naskah Cerita", ""])
            for art in drafts:
                sections_md.append(self.repo.read_artifact_content(project_id, art).strip())
                sections_md.append("")

        if scope in ("all", "memory") and memory_facts:
            sections_md.extend(["---", "", "## Memori Proyek", ""])
            for f in memory_facts:
                sections_md.append(f"- [{f.status.value.upper()}] ({f.category.value}) {f.statement}")
            sections_md.append("")

        full_md = "\n".join(sections_md).strip() + "\n"
        results: list[dict[str, Any]] = []

        for fmt in formats:
            fmt_clean = fmt.strip().lower()
            if fmt_clean not in self.SUPPORTED_FORMATS:
                raise ValidationError(
                    f"Unsupported export format '{fmt_clean}'.",
                    code="UNSUPPORTED_EXPORT_FORMAT",
                    details={"supported": sorted(self.SUPPORTED_FORMATS)},
                )

            filename = f"{project.project_id}_{scope}.{fmt_clean}"
            out_path = target_dir / filename

            if fmt_clean == "md":
                out_path.write_text(full_md, encoding="utf-8")
            elif fmt_clean == "txt":
                out_path.write_text(_strip_markdown(full_md), encoding="utf-8")
            elif fmt_clean == "html":
                escaped = html.escape(full_md)
                html_doc = (
                    "<!DOCTYPE html>\n<html lang=\"id\">\n<head>\n"
                    "<meta charset=\"utf-8\">\n"
                    f"<title>{html.escape(project.title)}</title>\n"
                    "<style>body{font-family:system-ui,sans-serif;max-width:820px;margin:2rem auto;line-height:1.6;padding:0 1rem;}pre{white-space:pre-wrap;font-family:inherit;}</style>\n"
                    "</head>\n<body>\n"
                    f"<pre>{escaped}</pre>\n"
                    "</body>\n</html>\n"
                )
                out_path.write_text(html_doc, encoding="utf-8")
            elif fmt_clean == "json":
                payload = {
                    "schema_version": "1.0",
                    "exported_at": utc_now_iso(),
                    "project": project.model_dump(mode="json"),
                    "source_reports": [
                        {
                            "meta": a.model_dump(mode="json"),
                            "content": self.repo.read_artifact_content(project_id, a),
                        }
                        for a in source_reports
                    ],
                    "story_maps": [
                        {
                            "meta": a.model_dump(mode="json"),
                            "content": self.repo.read_artifact_content(project_id, a),
                        }
                        for a in story_maps
                    ],
                    "outlines": [
                        {
                            "meta": a.model_dump(mode="json"),
                            "content": self.repo.read_artifact_content(project_id, a),
                        }
                        for a in outlines
                    ],
                    "drafts": [
                        {
                            "meta": a.model_dump(mode="json"),
                            "content": self.repo.read_artifact_content(project_id, a),
                        }
                        for a in drafts
                    ],
                    "reviews": [
                        {
                            "meta": a.model_dump(mode="json"),
                            "content": self.repo.read_artifact_content(project_id, a),
                        }
                        for a in [*reviews, *quality_reports]
                    ],
                    "memory_facts": [f.model_dump(mode="json") for f in memory_facts],
                    "usage_records": [u.model_dump(mode="json") for u in usage_records],
                }
                out_path.write_text(
                    json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
                )
            elif fmt_clean == "docx":
                try:
                    import docx  # type: ignore[import-not-found]
                except ImportError as exc:
                    raise StorageError(
                        "DOCX export requires optional dependency 'python-docx'. Install with: pip install -e \".[export]\"",
                        code="EXPORT_DEPENDENCY_MISSING",
                    ) from exc
                doc = docx.Document()
                for line in full_md.splitlines():
                    stripped = line.strip()
                    if not stripped:
                        continue
                    if stripped.startswith("# "):
                        doc.add_heading(stripped[2:], level=1)
                    elif stripped.startswith("## "):
                        doc.add_heading(stripped[3:], level=2)
                    elif stripped.startswith("### "):
                        doc.add_heading(stripped[4:], level=3)
                    elif stripped.startswith("- "):
                        doc.add_paragraph(re.sub(r"\*\*(.*?)\*\*", r"\1", stripped[2:]), style="List Bullet")
                    elif stripped == "---":
                        continue
                    else:
                        doc.add_paragraph(re.sub(r"\*\*(.*?)\*\*", r"\1", stripped))
                doc.save(str(out_path))
            elif fmt_clean == "pdf":
                try:
                    from reportlab.lib.pagesizes import A4  # type: ignore[import-not-found]
                    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # type: ignore[import-not-found]
                    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer  # type: ignore[import-not-found]
                except ImportError as exc:
                    raise StorageError(
                        "PDF export requires optional dependency 'reportlab'. Install with: pip install -e \".[export]\"",
                        code="EXPORT_DEPENDENCY_MISSING",
                    ) from exc
                font_name = _register_unicode_font()
                styles = getSampleStyleSheet()
                body_style = ParagraphStyle(
                    "StoryBody",
                    parent=styles["Normal"],
                    fontName=font_name,
                    fontSize=10.5,
                    leading=15,
                )
                heading_style = ParagraphStyle(
                    "StoryHeading",
                    parent=styles["Heading2"],
                    fontName=font_name,
                    fontSize=13,
                    leading=17,
                )
                pdf_doc = SimpleDocTemplate(str(out_path), pagesize=A4)
                story_flow = []
                for line in full_md.splitlines():
                    stripped = line.strip()
                    if not stripped or stripped == "---":
                        story_flow.append(Spacer(1, 6))
                        continue
                    clean_line = html.escape(re.sub(r"\*\*(.*?)\*\*", r"\1", stripped))
                    if stripped.startswith("#"):
                        story_flow.append(Paragraph(clean_line.lstrip("# "), heading_style))
                        story_flow.append(Spacer(1, 4))
                    else:
                        story_flow.append(Paragraph(clean_line, body_style))
                if not story_flow:
                    story_flow.append(Paragraph(html.escape(project.title), body_style))
                pdf_doc.build(story_flow)

            results.append(
                {
                    "format": fmt_clean,
                    "path": str(out_path),
                    "bytes": out_path.stat().st_size,
                }
            )
        return results
