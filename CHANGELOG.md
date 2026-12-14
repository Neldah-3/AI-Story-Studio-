# Changelog

Semua perubahan penting pada proyek **AI Story Studio** dicatat dalam berkas ini.

Format mengacu pada [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) dan proyek ini mengikuti [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [0.6.0] - 2026-12-14

### Added (Phase 3–6 — Source/YouTube, Visual Analysis, Transformation, Exports, API, & MCP)

- **Phase 3 (Sources & Analysis):**
  - `src/story_studio/sources/youtube.py`: Validasi URL YouTube (`youtube.com/watch`, `youtu.be`, `shorts`, `embed`) dan inspeksi metadata publik serta deteksi *caption* (`youtube inspect`).
  - `src/story_studio/sources/transcript.py`: Impor & normalisasi `SRT`, `VTT`, `TXT`, `JSON` (`source import`, `transcript normalize`) dan *chunking* semantik ber-*overlap* (`transcript chunk`).
  - `src/story_studio/analysis/source_pipeline.py`: Workflow B (`analyze_source`), analisis *chunk* ber-provenans, sintesis `GlobalStoryMap`, dan rekonsiliasi konflik transkrip vs visual.
- **Phase 4 (Visual Analysis):**
  - `src/story_studio/media/video.py`: Sampling *frame* terkonfigurasi (FFmpeg untuk video mentah atau direktori gambar *frame*), kontrol anggaran `max_vision_frames`, dan degradasi anggun `VIS-010` (`skipped_vision_unsupported`).
- **Phase 5 (Transformation & Quality):**
  - `src/story_studio/workflows/story_transform.py`: Workflow C (`transform_story`), gerbang konfirmasi hak (`RIGHTS_CONFIRMATION_REQUIRED`, exit code `7`), detektor kemiripan *n-gram* anti-parafrase-dekat, serta `outline`, `write`, dan `rewrite`.
- **Phase 6 (Caching, Exports, Bundles, HTTP API, MCP, & Skills):**
  - Cache deterministik berbasis hash di `WorkspaceRepository` & `WorkflowEngine`.
  - Ekspor `docx` (`python-docx`), `pdf` (`ReportLab` + font Unicode `DejaVuSans` bila tersedia), serta ekspor/impor bundel proyek `.zip` (`project export-bundle`, `project import-bundle`).
  - `src/story_studio/api/http.py` (FastAPI `serve-api`) dan `src/story_studio/api/mcp_server.py` (11 tool MCP `serve-mcp`).
  - 10 berkas `SKILL.md` tambahan (`youtube-ingest`, `transcript-process`, `video-visual-analysis`, `story-source-analysis`, `story-transform`, `continuity-check`, `story-outline`, `story-write`, `story-continue`, `story-rewrite`) dan contoh `examples/transcript_analysis_project/sample_talk.srt`.
  - Pengujian baru di `tests/unit/test_sources_and_media.py` dan `tests/integration/test_phase3_to_6_e2e.py` (total 18 pengujian `pytest` lulus).

## [0.2.0] - 2026-12-14

### Added (Phase 1 Core Engine + Phase 2 Original Story Vertical Slice)

- `pyproject.toml`, `.gitignore`, `.env.example`, `workspace/.gitkeep`, dan `config/` (`defaults.yaml`, `models.yaml`, `budgets.yaml`, `pricing.yaml`).
- `schemas/`: Skema JSON Schema v1.0 untuk `project`, `artifact`, `memory_fact`, `job`, dan `usage_record`.
- `src/story_studio/core/`: `exceptions.py` (kode keluar stabil 0–7), `logging.py` (*structured JSON logging* dengan redaksi rahasia), `models.py` (entitas domain Pydantic v2), dan `config.py` (konfigurasi berlapis 5 tingkat).
- `src/story_studio/storage/repository.py`: Penyimpanan *hybrid* direktori proyek + `database.sqlite`, verifikasi hash SHA-256 artefak, siklus hidup memori (`proposal`/`canon`/`uncertain`/`superseded`), *checkpoint* job, dan pencatatan pemakaian.
- `src/story_studio/providers/`: Kontrak `AIProviderAdapter`, `MockProvider` (offline deterministik + injeksi kegagalan untuk pengujian), `OpenAICompatibleAdapter` (`httpx` + *retry backoff*), dan `registry.py`.
- `src/story_studio/budgeting/manager.py`: Estimator pra-jalan berlabel estimasi, kalkulasi biaya dari `config/pricing.yaml`, dan gerbang ambang batas `70%`/`90%`/`100%`.
- `src/story_studio/orchestrator/engine.py`: `WorkflowEngine` deterministik dengan *checkpoint* per tahap dan *resume* terverifikasi hash tanpa mengulang panggilan model pada tahap yang sudah selesai.
- `src/story_studio/workflows/story_create.py`: Implementasi Workflow A (`create_story`) dan Workflow D (`continue_story`).
- `src/story_studio/exports/exporter.py`: Ekspor UTF-8 ke `md`, `txt`, `html`, dan `json` (serta dukungan opsional `docx`/`pdf` bila ekstra `[export]` terpasang).
- `src/story_studio/cli/app.py`: CLI `story-studio` dengan mode `--json` (`init`, `project`, `create`, `continue`, `memory`, `usage`, `job`, `export`, `doctor`).
- `skills/` (5 skill inti: `story-studio`, `story-create`, `project-memory`, `token-budget`, `document-export`) & `examples/original_story_project/brief.md`.
- `tests/unit/` dan `tests/integration/`: 12 pengujian `pytest` lulus (termasuk simulasi gagal & *resume* serta kontrol anggaran).

## [0.1.0] - 2026-12-14

### Added (Phase 0 — Spesifikasi & Dokumentasi)

- `PRD.md` v1.0: Spesifikasi produk dan rekayasa lengkap untuk AI Story Studio (*Portable, Agent-Agnostic Story & Video-to-Story Engine*).
- `README.md`: Ringkasan produk, status Phase 0, kapabilitas target, struktur repositori, rencana instalasi, dan peta jalan Phase 0–6.
- `docs/ARCHITECTURE.md`: Desain arsitektur berlapis, peran agen logis, alur kerja A–E, strategi *long-context/chunking*, rencana dependensi ringan, dan ADR awal Phase 0.
- `docs/AGENT_INTEGRATION.md`: Spesifikasi integrasi lintas host (`SKILL.md`, CLI `story-studio`, kontrak JSON, HTTP API opsional, MCP server opsional, serta matriks kompatibilitas).
- `docs/SKILL_AUTHORING.md`: Standar penulisan 17 berkas `SKILL.md`, struktur wajib, aturan portabilitas frontmatter, templat lengkap, dan daftar periksa pengujian.
- `docs/PROVIDER_ADAPTERS.md`: Kontrak antarmuka penyedia AI netral (`generate_text`, `generate_structured`, `analyze_image`, `count_tokens`, `health_check`), *capability discovery*, *routing*, dan kebijakan *retry*.
- `docs/DATA_MODEL.md`: Tata letak ruang kerja proyek, 16 entitas inti, skema artefak, skema memori kanon (*canon/proposal/uncertain/superseded*), *checkpoint* job, strategi *cache*, dan kebijakan migrasi skema.
- `docs/OPERATIONS.md`: Precedence konfigurasi berlapis, manajemen anggaran token/biaya (ambang `70%`/`90%`/`100%`), *resume* job gagal, *structured logging* dengan redaksi rahasia, kategori error, keamanan *prompt injection*, dan daftar periksa penerimaan MVP.
- `docs/COPYRIGHT_AND_SOURCE_POLICY.md`: Kebijakan ingesti YouTube/media berizin, batasan observasi visual vs inferensi, pagar anti-plagiarisme/anti-parafrase-dekat, provenans, dan pencegahan fabrikasi fakta.

### Notes

- Belum ada implementasi kode sumber yang dirilis pada tahap ini; seluruh dokumentasi merepresentasikan kontrak desain Phase 0 yang menjadi dasar Phase 1 dan seterusnya.
