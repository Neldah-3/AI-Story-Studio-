"""Deterministic offline MockProvider for tests, CI, and local demos."""

from __future__ import annotations

import json
import math
from typing import Any

from story_studio.core.exceptions import ProviderError, UnsupportedCapabilityError
from story_studio.providers.base import (
    CostInfo,
    GenerationResult,
    ModelCapabilities,
    ProviderHealth,
    StructuredGenerationRequest,
    StructuredResult,
    TextGenerationRequest,
    TokenEstimate,
    TokenUsage,
    VisionAnalysisRequest,
    VisionResult,
)


def estimate_tokens_heuristic(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


class MockProvider:
    """Offline deterministic AI provider supporting failure injection and call auditing."""

    provider_id = "mock"

    def __init__(
        self,
        *,
        models_config: dict[str, Any] | None = None,
        fail_on_operations: set[str] | None = None,
        fail_once_operations: set[str] | None = None,
    ) -> None:
        self.models_config = models_config or {}
        self.fail_on_operations = set(fail_on_operations or set())
        self.fail_once_operations = set(fail_once_operations or set())
        self.call_history: list[dict[str, Any]] = []

    def capabilities(self, model: str) -> ModelCapabilities:
        cfg = self.models_config.get(model, {})
        supports_vision = bool(cfg.get("supports_vision", "vision" in model.lower()))
        return ModelCapabilities(
            provider_id=self.provider_id,
            model_id=model,
            supports_text=bool(cfg.get("supports_text", True)),
            supports_structured_output=bool(cfg.get("supports_structured_output", True)),
            supports_vision=supports_vision,
            supports_tool_calling=bool(cfg.get("supports_tool_calling", False)),
            max_context_tokens=int(cfg.get("max_context_tokens", 32768)),
            max_output_tokens=int(cfg.get("max_output_tokens", 4096)),
            supports_idempotency_key=True,
        )

    def _maybe_inject_failure(self, operation: str) -> None:
        if operation in self.fail_once_operations:
            self.fail_once_operations.remove(operation)
            raise ProviderError(
                f"Simulated transient failure on operation '{operation}'.",
                code="SIMULATED_PROVIDER_FAILURE",
                retryable=True,
            )
        if operation in self.fail_on_operations:
            raise ProviderError(
                f"Simulated persistent failure on operation '{operation}'.",
                code="SIMULATED_PROVIDER_FAILURE",
                retryable=True,
            )

    def count_tokens(self, model: str, messages: list[dict[str, Any]]) -> TokenEstimate:
        combined = " ".join(str(m.get("content", "")) for m in messages)
        return TokenEstimate(
            provider=self.provider_id,
            model=model,
            estimated_input_tokens=estimate_tokens_heuristic(combined),
            is_estimate=True,
            method="mock_chars_div_4",
        )

    def generate_text(self, request: TextGenerationRequest) -> GenerationResult:
        self._maybe_inject_failure(request.operation)
        self.call_history.append(
            {"method": "generate_text", "operation": request.operation, "model": request.model}
        )

        lang = str(request.metadata.get("language", "id"))
        chapter_num = int(request.metadata.get("chapter_number", 1))
        title = str(request.metadata.get("chapter_title", f"Bab {chapter_num}"))
        premise = str(request.metadata.get("premise", "Sebuah perjalanan baru dimulai."))

        if lang.startswith("id"):
            content = (
                f"## {title}\n\n"
                f"Di tengah senja yang menggantung rendah, {premise} "
                f"Laras menatap catatan lama di mejanya, menyadari bahwa setiap pilihan "
                f"pada bab {chapter_num} akan menentukan arah langkah berikutnya. "
                f"Angin malam membawa gema percakapan dari pelabuhan, mengingatkan mereka "
                f"pada janji yang belum selesai ditepati.\n\n"
                f"\"Kita tidak bisa menunda lebih lama lagi,\" ujar Laras pelan sambil menutup buku hariannya. "
                f"Langkah kaki di lorong batu itu menjadi awal dari babak baru yang penuh teka-teki."
            )
        else:
            content = (
                f"## {title}\n\n"
                f"Under a low evening sky, {premise} "
                f"Laras studied the weathered note on her desk, knowing that every choice "
                f"in chapter {chapter_num} would shape the road ahead.\n\n"
                f"\"We cannot wait any longer,\" she said quietly, closing the journal as footsteps echoed down the stone corridor."
            )

        in_tok = estimate_tokens_heuristic(request.system_prompt + request.user_prompt)
        out_tok = estimate_tokens_heuristic(content)
        return GenerationResult(
            provider=self.provider_id,
            model=request.model,
            content=content,
            usage=TokenUsage(input_tokens=in_tok, output_tokens=out_tok, is_estimate=False),
            latency_ms=12,
            finish_reason="stop",
            cost=CostInfo(amount=0.0, currency="USD", is_estimate=False, pricing_source="mock"),
        )

    def generate_structured(
        self, request: StructuredGenerationRequest, schema: dict[str, Any]
    ) -> StructuredResult:
        self._maybe_inject_failure(request.operation)
        self.call_history.append(
            {"method": "generate_structured", "operation": request.operation, "model": request.model}
        )

        op = request.operation
        meta = request.metadata
        if op == "input_analysis":
            payload = {
                "premise": str(meta.get("prompt", "Kisah petualangan di kota pelabuhan tua."))[:240],
                "genre": str(meta.get("genre", "drama_misteri")),
                "tone": str(meta.get("tone", "hangat dan menegangkan")),
                "language": str(meta.get("language", "id")),
                "pov": str(meta.get("pov", "third_person_limited")),
                "output_format": str(meta.get("output_format", "short_story")),
                "target_words": int(meta.get("target_words", 1200)),
                "chapter_count": int(meta.get("chapter_count", 1)),
                "key_constraints": ["Jaga konsistensi karakter dan latar waktu"],
                "missing_info_defaults": ["POV default: third_person_limited"],
            }
        elif op == "outline_generation":
            ch_count = max(1, int(meta.get("chapter_count", 1)))
            chapters = [
                {
                    "chapter_number": i,
                    "title": f"Bab {i}: Jejak di Pelabuhan" if i == 1 else f"Bab {i}: Rahasia Menara",
                    "summary": f"Pengembangan konflik utama bagian {i} berdasarkan premis proyek.",
                    "key_events": [f"Peristiwa kunci bab {i}"],
                    "characters_present": ["Laras", "Bima"],
                }
                for i in range(1, ch_count + 1)
            ]
            payload = {
                "title": str(meta.get("title", "Pelabuhan Senja")),
                "logline": str(meta.get("premise", "Seorang arsiparis muda menelusuri surat misterius di kota pelabuhan.")),
                "setting": "Kota pelabuhan pesisir tahun 1998 dengan menara mercusuar tua.",
                "world_rules": [
                    "Arsip pelabuhan hanya boleh diakses dengan izin kepala syahbandar.",
                    "Kabut laut tebal selalu turun setiap lewat pukul sembilan malam.",
                ],
                "characters": [
                    {
                        "name": "Laras",
                        "role": "Protagonis / Arsiparis",
                        "traits": ["teliti", "keras kepala"],
                        "motivation": "Menemukan asal-usul surat tanpa nama milik keluarganya.",
                    },
                    {
                        "name": "Bima",
                        "role": "Penjaga Mercusuar",
                        "traits": ["pendiam", "setia"],
                        "motivation": "Melindungi catatan kapal karam dari pihak tak bertanggung jawab.",
                    },
                ],
                "chapters": chapters,
            }
        elif op == "continuity_check":
            chapter_num = int(meta.get("chapter_number", 1))
            draft_text = str(meta.get("draft_text", ""))
            canon_facts: list[str] = list(meta.get("canon_facts", []))
            issues: list[dict[str, Any]] = []
            for fact in canon_facts:
                if "cedera" in fact.lower() and "berlari cepat" in draft_text.lower():
                    issues.append(
                        {
                            "severity": "high",
                            "description": "Kemungkinan kontradiksi fisik tokoh dengan fakta kanon.",
                            "evidence": fact,
                        }
                    )
            payload = {
                "passed": len(issues) == 0,
                "issues": issues,
                "proposed_facts": [
                    {
                        "category": "plot",
                        "statement": f"Laras memulai penyelidikan aktif pada Bab {chapter_num}.",
                        "confidence": 0.9,
                        "first_seen_chapter": chapter_num,
                    }
                ],
                "summary": "Pemeriksaan kontinuitas selesai tanpa kontradiksi." if not issues else "Ditemukan potensi kontradiksi.",
            }
        elif op == "chunk_analysis":
            chunk_id = str(meta.get("chunk_id", "chunk-0001"))
            source_id = str(meta.get("source_id", "src-001"))
            start_t = float(meta.get("start_time", 0.0))
            end_t = float(meta.get("end_time", 60.0))
            payload = {
                "chunk_id": chunk_id,
                "source_id": source_id,
                "input_hash": str(meta.get("input_hash", "")),
                "start_time": start_t,
                "end_time": end_t,
                "summary": f"Ringkasan segmen {chunk_id} ({start_t:.1f}s–{end_t:.1f}s) berdasarkan transkrip.",
                "events": [
                    {
                        "timestamp": start_t,
                        "description": f"Peristiwa teramati pada segmen {chunk_id}.",
                    }
                ],
                "entities": ["Narasumber", "Lokasi Sumber"],
                "narrative_signals": {
                    "conflict": [f"Konflik awal pada {chunk_id}"],
                    "turning_points": [],
                    "unresolved_questions": [f"Konteks lanjutan setelah {end_t:.1f}s belum lengkap."],
                },
                "uncertainties": [],
                "source_spans": list(meta.get("source_spans", [])),
            }
        elif op == "global_story_map":
            source_id = str(meta.get("source_id", "src-001"))
            payload = {
                "source_id": source_id,
                "summary": "Peta cerita global hasil sintesis seluruh segmen transkrip yang terverifikasi.",
                "timeline": [
                    {"timestamp": 0.0, "event": "Pembukaan latar masalah pada sumber."},
                    {"timestamp": 30.0, "event": "Titik balik informasi utama."},
                ],
                "characters": [{"name": "Narasumber", "role": "Subjek utama"}],
                "settings": ["Ruang diskusi / lokasi yang disebut dalam sumber"],
                "conflicts": ["Tantangan utama yang dibahas dalam materi sumber"],
                "unresolved_questions": ["Beberapa detail di luar segmen transkrip tidak tersedia."],
                "visual_observations": list(meta.get("visual_observations", [])),
                "reconciliation_conflicts": list(meta.get("reconciliation_conflicts", [])),
                "uncertainties": ["Sebagian konteks visual atau off-screen tidak dapat diverifikasi dari teks saja."],
                "visual_analysis_status": str(meta.get("visual_analysis_status", "not_run")),
            }
        elif op == "transformation_plan":
            source_id = str(meta.get("source_id", "src-001"))
            mode = str(meta.get("mode", "thematic_inspiration"))
            rights_status = str(meta.get("rights_status", "unknown"))
            payload = {
                "source_id": source_id,
                "mode": mode,
                "rights_status": rights_status,
                "preserve_themes": list(meta.get("preserve_themes") or ["Ketekunan menghadapi ketidakpastian"]),
                "change_elements": ["Tokoh baru sepenuhnya", "Latar kota fiktif", "Alur dan dialog orisinal"],
                "new_premise": "Kisah fiksi orisinal yang terinspirasi tema ketekunan dan pencarian kebenaran dengan tokoh dan dunia baru.",
                "originality_notes": [
                    "Tidak menyalin dialog, urutan adegan, atau nama tokoh khas dari sumber."
                ],
            }
        elif op == "quality_check":
            draft_text = str(meta.get("draft_text", ""))
            word_count = len(draft_text.split())
            overlap = float(meta.get("paraphrase_overlap_score", 0.0))
            issues = []
            if overlap >= 0.45:
                issues.append(
                    {
                        "severity": "high",
                        "category": "close_paraphrase_risk",
                        "description": "Tingkat kemiripan frasa dengan materi sumber terlalu tinggi.",
                        "evidence": f"overlap_score={overlap:.2f}",
                    }
                )
            payload = {
                "passed": len(issues) == 0,
                "word_count": word_count,
                "paraphrase_overlap_score": overlap,
                "issues": issues,
                "summary": "Lolos pemeriksaan kualitas dan orisinalitas." if not issues else "Perlu revisi untuk menurunkan kemiripan.",
            }
        else:
            payload = {"status": "ok", "operation": op}

        raw_text = json.dumps(payload, ensure_ascii=False)
        in_tok = estimate_tokens_heuristic(request.system_prompt + request.user_prompt)
        out_tok = estimate_tokens_heuristic(raw_text)
        return StructuredResult(
            provider=self.provider_id,
            model=request.model,
            payload=payload,
            raw_text=raw_text,
            usage=TokenUsage(input_tokens=in_tok, output_tokens=out_tok, is_estimate=False),
            latency_ms=10,
            finish_reason="stop",
            cost=CostInfo(amount=0.0, currency="USD", is_estimate=False, pricing_source="mock"),
        )

    def analyze_image(self, request: VisionAnalysisRequest) -> VisionResult:
        caps = self.capabilities(request.model)
        if not caps.supports_vision:
            raise UnsupportedCapabilityError(
                f"Model '{request.model}' does not support vision analysis.",
                code="VISION_UNSUPPORTED",
                suggested_action="Switch to a vision-capable model or skip visual analysis.",
            )
        self._maybe_inject_failure(request.operation)
        self.call_history.append(
            {"method": "analyze_image", "operation": request.operation, "model": request.model}
        )
        obs = f"[Mock Vision Observation] Direct observation for frame '{request.image_path}'."
        return VisionResult(
            provider=self.provider_id,
            model=request.model,
            observation=obs,
            usage=TokenUsage(input_tokens=150, output_tokens=30, is_estimate=False),
            latency_ms=15,
            cost=CostInfo(amount=0.0, currency="USD", is_estimate=False, pricing_source="mock"),
        )

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider=self.provider_id,
            healthy=True,
            message="Mock provider is ready (offline).",
            available_models=list(self.models_config.keys()) or ["mock-story-v1", "mock-vision-v1"],
        )
