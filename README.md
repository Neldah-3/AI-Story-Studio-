# AI Story Studio

**Portable, Agent-Agnostic Story & Video-to-Story Engine**

AI Story Studio adalah mesin penulisan cerita dan kecerdasan naratif (*story-intelligence engine*) yang portabel, modular, dan netral terhadap penyedia AI maupun host agen. Sistem ini dirancang untuk digunakan langsung oleh manusia melalui CLI, dipanggil oleh agen AI melalui `SKILL.md` / CLI / HTTP API / MCP, atau diintegrasikan ke dalam alur otomasi yang lebih besar.

> **Status Repositori Saat Ini: v0.6.0 — Implementasi Lengkap Phase 0 s.d. Phase 6 (MVP Baseline Teruji)**
>
> - **Sudah diimplementasikan & teruji (`18/18 pytest` lulus):**
>   - **Phase 0–1 (Core Engine):** konfigurasi berlapis 5 tingkat (`config/`), skema JSON (`schemas/`), penyimpanan *hybrid* SQLite + berkas (`storage/`), bundel proyek `.zip`, kontrak `AIProviderAdapter` (`MockProvider` & `OpenAICompatibleAdapter`), `BudgetManager` (`70%`/`90%`/`100%`), *cache* deterministik, serta `WorkflowEngine` dengan *checkpoint/resume* terverifikasi hash.
>   - **Phase 2 (Original Story):** `create`, `outline`, `write`, `continue`, `rewrite`, memori kanon (`proposal`/`canon`/`uncertain`/`superseded`), dan pemeriksaan kontinuitas.
>   - **Phase 3 (Source & YouTube):** `youtube inspect` (validasi URL & metadata/caption publik), `source import` (`SRT`/`VTT`/`TXT`/`JSON`), normalisasi & *chunking* semantik, analisis *chunk*, dan sintesis `GlobalStoryMap`.
>   - **Phase 4 (Visual Analysis):** `video analyze` (sampling *frame* FFmpeg atau direktori gambar fixture, dukungan *vision*, degradasi anggun `VIS-010` saat model tidak mendukung *vision*, dan rekonsiliasi konflik transkrip vs visual).
>   - **Phase 5 (Transformation & Quality):** `story transform` dengan gerbang konfirmasi hak cipta (`RIGHTS_CONFIRMATION_REQUIRED`, exit code `7`) dan detektor kemiripan *n-gram* anti-parafrase-dekat (`QualityReport`).
>   - **Phase 6 (Export, API, MCP, Skills):** ekspor `md`, `txt`, `html`, `json`, `docx`, `pdf` (dengan dukungan UTF-8 Bahasa Indonesia), FastAPI HTTP API (`serve-api`), MCP JSON-RPC server (`serve-mcp`), serta 15 berkas `SKILL.md` portabel di `skills/`.
> - **Catatan Lingkungan:** Ekstraksi *frame* dari berkas video mentah memerlukan `ffmpeg` terpasang di OS (direktori gambar *frame* sudah dapat diproses langsung tanpa FFmpeg). Koneksi model *cloud* berbayar bersifat opsional melalui adapter/env terkonfigurasi.

---

## Ringkasan Kemampuan

Berdasarkan `PRD.md`, AI Story Studio memiliki dua pintu masuk utama dan tujuh kapabilitas inti:

1. **Pembuatan Cerita Orisinal (*Create*)**
   - Menghasilkan konsep, *logline*, premis, sinopsis, *outline*, profil karakter, aturan dunia (*world rules*), hingga bab, adegan, dialog, narasi, dan naskah.
   - Mendukung panjang, bahasa (termasuk Bahasa Indonesia dan Unicode), genre, nada, sudut pandang (POV), serta format keluaran yang dapat dikonfigurasi (novel, cerita pendek, skenario, narasi video, naskah podcast, *outline* komik).
   - Melanjutkan proyek cerita yang sudah ada dan menulis ulang/memperluas draf pengguna.

2. **Analisis & Transformasi Sumber Video/Transkrip (*Analyze & Transform*)**
   - Menginspeksi URL YouTube melalui metode yang diizinkan (metadata publik dan *caption*/transkrip jika tersedia) serta menerima unggahan transkrip/subtitle (`SRT`, `VTT`, `TXT`, `JSON`) atau media milik/berizin pengguna.
   - Memecah transkrip panjang menjadi *chunk* berbatas semantik dengan preservasi *timestamp*, lalu menyintesis peta cerita global (*global story map*), linimasa, entitas, konflik, serta laporan ketidakpastian.
   - Menghasilkan ringkasan, komentar, analisis naratif, atau karya baru yang transformatif secara sah tanpa menyalin ekspresi berhak cipta.

3. **Analisis Visual Video (Opsional & Berbatas Anggaran)**
   - Mengekstrak *frame* representatif dari berkas video yang disediakan atau diizinkan pengguna (*fixed interval*, *scene-change*, atau daftar *timestamp*).
   - Mengirimkan *frame* ke model *vision* untuk mencatat observasi faktual ber-*timestamp* dan merekonsiliasinya dengan analisis transkrip.
   - Otomatis melewati tahap visual (*graceful fallback*) jika model yang dipilih tidak mendukung *vision*.

4. **Memori Proyek & Konsistensi Kontinuitas**
   - Menyimpan memori proyek secara persisten di luar *context window* model, membedakan **fakta kanon**, **draf usulan**, **observasi sumber**, **pertanyaan terbuka**, dan **fakta yang digantikan (*superseded*)**.
   - Mengambil hanya memori yang relevan untuk tiap tugas penulisan dan mendeteksi kontradiksi terhadap linimasa, karakter, atau aturan dunia.

5. **Manajemen Token, Model, & Anggaran Biaya**
   - Memberikan estimasi token dan perkiraan biaya sebelum eksekusi (dengan label eksplisit sebagai estimasi) serta mencatat pemakaian aktual dari penyedia model.
   - Mendukung batas anggaran per *job* dan per proyek dengan ambang peringatan (`70%`, `90%`) dan penghentian aman (`100%`).

6. **Eksekusi Tangguh & Dapat Dilanjutkan (*Resumable*)**
   - Menyimpan artefak perantara dan *checkpoint* per tahap sehingga *job* yang terhenti atau gagal dapat dilanjutkan tanpa mengulang panggilan model berbayar yang sudah berhasil.

7. **Ekspor Dokumen Multi-Format**
   - Mengekspor cerita, analisis sumber, linimasa, *character bible*, *outline*, dan paket proyek ke format **Markdown**, **TXT**, **DOCX**, **PDF**, **JSON**, dan **HTML**.

---

## Prinsip Arsitektur

AI Story Studio **bukan** satu *mega-agent* otonom yang mengandalkan satu prompt raksasa, melainkan **mesin alur kerja deterministik** dengan kemampuan AI khusus yang dipanggil saat dibutuhkan:

- **Deterministik untuk pekerjaan mekanis:** *chunking*, manajemen berkas, validasi skema, estimasi token, persistensi, *checkpoint*, dan ekspor ditangani oleh kode biasa.
- **AI di balik antarmuka netral:** tugas semantik (analisis, perencanaan, penulisan, kritik) berjalan melalui *provider adapter* yang mendukung model *cloud* maupun lokal.
- **Portabel lintas host agen:** agen (Claude Code, Codex, Cursor, OpenClaw, host MCP, atau skrip khusus) berinteraksi lewat `SKILL.md`, CLI, HTTP API, atau MCP tanpa perlu memahami detail internal modul Python.

---

## Rencana Struktur Repositori

Struktur target repositori sesuai `PRD.md` Bagian 16:

```text
ai-story-studio/
├── README.md                  # Gambaran umum, instalasi, quick start
├── PRD.md                     # Dokumen spesifikasi produk & rekayasa utama
├── CHANGELOG.md               # Riwayat perubahan berversi
├── pyproject.toml             # Konfigurasi paket Python (direncanakan)
├── .env.example               # Contoh variabel lingkungan (direncanakan)
├── config/                    # Konfigurasi default, model, anggaran (direncanakan)
├── docs/                      # Dokumentasi teknis, integrasi, & kebijakan
│   ├── ARCHITECTURE.md
│   ├── AGENT_INTEGRATION.md
│   ├── SKILL_AUTHORING.md
│   ├── PROVIDER_ADAPTERS.md
│   ├── DATA_MODEL.md
│   ├── OPERATIONS.md
│   └── COPYRIGHT_AND_SOURCE_POLICY.md
├── skills/                    # 15 SKILL.md portabel (lintas workflow Phase 1–6)
├── src/story_studio/          # Core engine, sources, media, analysis, memory, exports, CLI, API, MCP
├── schemas/                   # Skema JSON Schema v1.0 untuk entitas utama
├── tests/                     # Unit, integration, & fixture tests (pytest)
├── examples/                  # Contoh brief cerita & transkrip analisis
└── workspace/                 # Ruang kerja lokal proyek pengguna
```

---

## Instalasi & Quick Start

### Prasyarat

- **Python:** 3.11 atau lebih baru
- **FFmpeg:** opsional (hanya diperlukan untuk sampling *frame* langsung dari berkas video mentah; direktori gambar *frame* bekerja tanpa FFmpeg)
- **Penyedia AI:** sudah tersedia `MockProvider` bawaan untuk pengujian *offline*, atau endpoint lokal kompatibel OpenAI (`LOCAL_MODEL_BASE_URL`)

### Langkah Instalasi & Pengujian

```bash
# 1. Buat virtual environment & instal paket beserta ekstra export & api
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[export,api,dev]"

# 2. (Opsional) Salin contoh konfigurasi environment variables
cp .env.example .env

# 3. Periksa kesiapan lingkungan, optional exports, FFmpeg, & penyedia model
story-studio doctor --json

# 4. Jalankan seluruh pengujian unit & integrasi
pytest -v
```

### Contoh Alur Perintah CLI

```bash
# 1. Buat proyek & cerita orisinal
story-studio init
story-studio project create pelabuhan-senja --title "Pelabuhan Senja" --language id
story-studio create --project pelabuhan-senja --prompt-file examples/original_story_project/brief.md --dry-run --json
story-studio create --project pelabuhan-senja --prompt-file examples/original_story_project/brief.md --json
story-studio memory show --project pelabuhan-senja --status proposal --json
story-studio continue --project pelabuhan-senja --chapter 2 --instruction "Laras membuka peti kayu di mercusuar." --json
story-studio export --project pelabuhan-senja --format md,txt,html,json,docx,pdf --json

# 2. Inspeksi YouTube, impor transkrip, analisis sumber, & transformasi sadar hak cipta
story-studio youtube inspect --url "https://www.youtube.com/watch?v=dQw4w9WgXcQ" --json
story-studio source import --project video-demo --file examples/transcript_analysis_project/sample_talk.srt --json
story-studio story analyze --project video-demo --source-id <source_id> --no-visual --json
story-studio story transform --project video-demo --source-id <source_id> --mode thematic_inspiration --json

# 3. Opsional: Jalankan HTTP API atau MCP Server
story-studio serve-api --host 0.0.0.0 --port 8000
story-studio serve-mcp
```

---

## Indeks Dokumentasi

Seluruh dokumentasi proyek ini mengacu pada `PRD.md` sebagai sumber kebenaran (*source of truth*):

| Dokumen | Deskripsi |
| :--- | :--- |
| [`PRD.md`](PRD.md) | Spesifikasi kebutuhan produk, aturan rekayasa non-negosiabel, persyaratan modul P0–P2, dan kriteria penerimaan MVP. |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Desain komponen, lapisan portabilitas, peran agen, strategi *long-context/chunking*, rencana dependensi, dan ADR Phase 0. |
| [`docs/AGENT_INTEGRATION.md`](docs/AGENT_INTEGRATION.md) | Panduan integrasi untuk host agen melalui `SKILL.md`, CLI, kontrak JSON, HTTP API opsional, dan MCP server opsional. |
| [`docs/SKILL_AUTHORING.md`](docs/SKILL_AUTHORING.md) | Standar pembuatan, struktur wajib, templat, dan pengujian berkas `SKILL.md` yang portabel lintas agen. |
| [`docs/PROVIDER_ADAPTERS.md`](docs/PROVIDER_ADAPTERS.md) | Kontrak antarmuka penyedia AI (teks, terstruktur, *vision*, hitung token, *health check*), *routing*, dan cara menambah model lokal/cloud. |
| [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md) | Tata letak proyek lokal, entitas inti, skema artefak, skema memori kanon, *checkpoint* job, dan kebijakan migrasi. |
| [`docs/OPERATIONS.md`](docs/OPERATIONS.md) | Manajemen konfigurasi berlapis, kontrol anggaran token/biaya, pemulihan job (*resume*), logging aman, error handling, dan checklist QA/MVP. |
| [`docs/COPYRIGHT_AND_SOURCE_POLICY.md`](docs/COPYRIGHT_AND_SOURCE_POLICY.md) | Kebijakan hak cipta, batas transformasi karya, aturan ingesti YouTube/media berizin, privasi analisis visual, dan pencegahan fabrikasi. |
| [`CHANGELOG.md`](CHANGELOG.md) | Catatan perubahan berversi untuk spesifikasi, dokumentasi, dan rilis mendatang. |

---

## Peta Jalan Pengembangan

Pengembangan dibagi menjadi fase bertahap dengan *vertical slice* kecil (lihat `PRD.md` Bagian 15 & 19):

- **Phase 0 — Architecture & Contracts (Saat Ini):** Penyusunan struktur target, ADR, skema data, kontrak adapter, spesifikasi CLI, rencana pengujian, dan paket dokumentasi lengkap.
- **Phase 1 — Core Engine:** *Project manager*, *job/stage engine*, *checkpoint/resume*, lapisan penyimpanan, kerangka CLI, *structured logging*, kontrak adapter, dan *mock provider*.
- **Phase 2 — Original Story Pipeline:** *Input analyzer*, generator *outline*, pembangun karakter/dunia, penulis, pemeriksa kontinuitas, editor kualitas, memori proyek, dan ekspor Markdown/TXT.
- **Phase 3 — Source & YouTube Pipeline:** Inspeksi URL, adapter metadata, impor/ekstraksi transkrip, normalisasi subtitle, *chunker*, analisis *chunk*, peta cerita global, dan provenans.
- **Phase 4 — Visual Analysis:** Validasi media, integrasi FFmpeg, *frame sampler*, adapter *vision*, observasi ber-*timestamp*, rekonsiliasi transkrip-visual, dan kontrol anggaran *frame*.
- **Phase 5 — Transformation & Advanced Writing:** Perencana transformasi sadar hak cipta, *outline* dan penulisan dari peta sumber, serta tinjauan orisinalitas (*anti-close-paraphrase*).
- **Phase 6 — Budgeting, Export, Integrations, Hardening:** Laporan token/biaya, *model routing*, *caching*, ekspor DOCX/PDF/HTML/JSON, API/MCP opsional, pengemasan *skill* per host, dan pengujian akhir.

---

## Prinsip Panduan & Definition of Done

Sebuah fitur tidak dianggap selesai hanya karena adanya skrip atau berkas `SKILL.md`. Fitur baru dinyatakan selesai apabila kode dapat dijalankan, kontrak terdokumentasi, kegagalan serta kapabilitas opsional tertangani anggun, pengujian lulus (jalur normal dan gagal), tidak ada kredensial yang tersimpan di repositori, pelacakan anggaran terintegrasi, artefak tersimpan persisten, dan pengaturan di lingkungan bersih telah teruji.
