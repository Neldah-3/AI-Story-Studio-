# Model Data, Skema Artefak, & Kebijakan Migrasi — AI Story Studio

Dokumen ini mendefinisikan struktur penyimpanan proyek, entitas domain inti, kontrak skema JSON untuk artefak dan memori, kunci *cache*, serta kebijakan migrasi skema.

> **Status:** Spesifikasi Skema Phase 0 (`PRD.md` Bagian 7, 8.2, 9.4, dan 10.3). Berkas skema JSON/Pydantic formal akan ditempatkan di `schemas/` dan `src/story_studio/core/` pada Phase 1.

---

## 1. Arsitektur Penyimpanan Hybrid

AI Story Studio menggunakan pendekatan penyimpanan **hybrid** yang dapat diinspeksi manusia sekaligus cepat diindeks:

1. **Sistem Berkas Lokal (*Inspectable Artifacts*):** Konfigurasi proyek (`project.yaml`), transkrip ternormalisasi, *frame*, hasil analisis, *outline*, draf bab, dan berkas ekspor disimpan sebagai file berstruktur yang mudah dibaca, disunting, dan diarsipkan.
2. **Database SQLite (`database.sqlite`) untuk MVP:** Menyimpan indeks proyek, status *job* dan *stage*, *checkpoint*, fakta memori terstruktur, catatan pemakaian (*usage*), dan riwayat revisi.
3. **Storage Adapter:** Mengabstraksikan akses berkas dan basis data agar dapat diperluas ke PostgreSQL atau penyimpanan terenkripsi (P2) di masa depan.

---

## 2. Struktur Direktori Proyek

Sesuai `PRD.md` Bagian 7.1:

```text
workspace/
└── projects/
    └── <project_id>/
        ├── project.yaml               # Konfigurasi & metadata proyek
        ├── database.sqlite            # Indeks lokal, job, memory, usage
        ├── sources/
        │   ├── source_manifest.json   # Daftar sumber, URL, hash, catatan hak cipta
        │   ├── transcripts/           # Transkrip mentah & ternormalisasi + chunks
        │   ├── media_metadata/        # Metadata video/audio publik atau lokal
        │   └── frames/                # Frame sampel (jika analisis visual aktif)
        ├── artifacts/
        │   ├── analysis/              # Analisis chunk & laporan sumber
        │   ├── story_maps/            # Global story map & rekonsiliasi
        │   ├── outlines/              # Premis, struktur plot, outline
        │   ├── drafts/                # Bab, adegan, naskah berversi
        │   ├── reviews/               # Laporan kontinuitas & kualitas
        │   └── exports/               # Keluaran MD, TXT, DOCX, PDF, HTML, JSON
        ├── memory/
        │   ├── canon.json             # Fakta kanon terkonfirmasi
        │   ├── characters.json        # Profil karakter & relasi
        │   ├── world.json             # Lokasi, objek, aturan dunia, terminologi
        │   ├── timeline.json          # Linimasa peristiwa penting
        │   └── open_questions.json    # Detail yang belum terjawab/belum pasti
        └── jobs/
            └── <job_id>/
                ├── job.json           # Definisi job, anggaran, status tahap
                ├── checkpoints/       # State & hash artefak per stage
                └── logs/              # Log terstruktur aman (rahasia teredaksi)
```

---

## 3. Daftar Entitas Inti

Sesuai `PRD.md` Bagian 7.2, setiap entitas memiliki `id` stabil, `created_at` (ISO-8601 UTC), `updated_at`, dan `project_id` jika terikat proyek:

1. `Project` — identitas proyek, bahasa, genre, templat, konfigurasi anggaran, status (`active|archived`).
2. `Source` — asal masukan (`youtube_url|transcript_file|media_file|prompt_notes`), URL/path, durasi, waktu akses, hash, dan catatan hak cipta (`rights_status`, `rights_notes`).
3. `Job` — unit eksekusi alur kerja (`workflow_type`, `status`, konfigurasi anggaran, `schema_version`).
4. `JobStage` — tahap individual dalam *job* (`stage_id`, `status`, `input_hash`, `output_artifact_ids`, `error`).
5. `Artifact` — berkas hasil generasi/analisis dengan metadata lengkap dan nomor versi.
6. `Story` — metadata karya naratif (judul, *logline*, premis, format, target panjang).
7. `Chapter` — unit bab/episode beserta ringkasan dan perubahan status naratif.
8. `Scene` — adegan di dalam bab, lokasi, karakter terlibat, tujuan adegan.
9. `Character` — profil karakter, sifat, motivasi, pengetahuan saat ini, dan relasi.
10. `Location` — latar tempat dan atribut fisiknya.
11. `WorldRule` — aturan dunia, sistem sihir/teknologi, hukum sosial, dan terminologi.
12. `TimelineEvent` — peristiwa berurutan beserta penanda waktu cerita (`story_time`) dan referensi bab.
13. `MemoryFact` — butir fakta atomik yang dikelola oleh sistem kontinuitas.
14. `ModelCall` — catatan setiap panggilan ke adapter AI (`task_id`, `stage_id`, `provider`, `model`, `latency_ms`, `idempotency_key`).
15. `UsageRecord` — catatan token input/output, estimasi vs aktual, dan biaya berdasarkan konfigurasi harga.
16. `Export` — catatan berkas ekspor (`format`, `scope`, `output_path`, `source_artifact_ids`).

---

## 4. Kontrak Skema Utama

### 4.1 Metadata Artefak (`Artifact`)

Setiap artefak yang dihasilkan wajib disertai metadata (`PRD.md` Bagian 7.3). Nilai pemakaian yang tidak diketahui **wajib diisi `null`**, tidak boleh dipalsukan.

```json
{
  "schema_version": "1.0",
  "artifact_id": "art-outline-0001",
  "project_id": "cerita-senja",
  "type": "story_outline",
  "version": 1,
  "created_at": "2026-12-14T10:30:00Z",
  "source_refs": ["src-001"],
  "model_info": {
    "provider": "local",
    "model": "qwen2.5-14b-instruct"
  },
  "usage": {
    "input_tokens": null,
    "output_tokens": null,
    "is_estimate": true
  },
  "content_hash": "sha256:...",
  "content_path": "artifacts/outlines/outline_v1.md"
}
```

### 4.2 Fakta Memori Proyek (`MemoryFact`)

Mengacu pada `PRD.md` Bagian 3.6 dan 7.4:

```json
{
  "fact_id": "fact-0042",
  "category": "character",
  "statement": "Raka mengalami cedera lutut kiri saat ekspedisi utara sebelum Bab 1.",
  "status": "canon",
  "confidence": 0.95,
  "origin_type": "canon_decision",
  "source_artifact_ids": ["art-outline-0001"],
  "first_seen_chapter": 1,
  "last_confirmed_chapter": 3,
  "superseded_by": null,
  "updated_by": "user",
  "notes": "Penting untuk adegan pendakian di Bab 4."
}
```

**Siklus Hidup Status Memori (`status`):**
- `canon`: fakta resmi yang dikonfirmasi dalam cerita (pengguna adalah otoritas tertinggi).
- `proposal`: saran fakta baru dari agen yang belum disetujui pengguna (`auto_commit_canon: false` secara default).
- `uncertain`: detail belum terverifikasi atau pertanyaan terbuka (*open questions*).
- `superseded`: fakta lama yang telah digantikan oleh keputusan terbaru pengguna (disimpan untuk riwayat revisi, tidak diinjeksikan sebagai fakta aktif).

### 4.3 Analisis Chunk Transkrip (`ChunkAnalysis`)

Mengacu pada `PRD.md` Bagian 8.2:

```json
{
  "chunk_id": "chunk-0001",
  "source_id": "src-yt-001",
  "input_hash": "sha256:...",
  "start_time": 0.0,
  "end_time": 600.0,
  "summary": "Ringkasan peristiwa utama pada segmen 10 menit pertama.",
  "events": [
    {
      "timestamp": 142.5,
      "description": "Tokoh utama menemukan peta tua di loteng."
    }
  ],
  "entities": ["Tokoh A", "Loteng Rumah Lama"],
  "narrative_signals": {
    "conflict": ["Ketegangan antara Tokoh A dan B mengenai isi peta"],
    "turning_points": [],
    "unresolved_questions": ["Siapa penulis asli peta tersebut?"]
  },
  "uncertainties": ["Audio samar pada 05:12–05:18."],
  "source_spans": [
    { "cue_index": 12, "start_time": 140.0, "end_time": 148.2 }
  ]
}
```

### 4.4 Bukti Observasi Visual (`VisualObservation`)

Mengacu pada `PRD.md` Bagian 10.3:

```json
{
  "observation_id": "vis-0007",
  "source_id": "src-video-001",
  "timestamp": 245.0,
  "frame_ref": "sources/frames/frame_0007_245s.jpg",
  "observation": "Terdapat papan nama bertuliskan 'Stasiun Lama' dan lampu jalan menyala saat hujan.",
  "observation_type": "direct_observation",
  "confidence": 0.9,
  "uncertainty_note": null
}
```

> **Aturan:** Nilai `observation_type` membedakan `direct_observation` (terlihat langsung pada *frame*) dari `inference` (dugaan kontekstual). Konflik antara visual dan transkrip dicatat pada *source map* tanpa memilih salah satu secara diam-diam.

### 4.5 Job & Checkpoint (`job.json`)

```json
{
  "schema_version": "1.0",
  "job_id": "job-20261214-001",
  "project_id": "cerita-senja",
  "workflow": "create_story",
  "status": "running",
  "budget_policy": {
    "max_total_tokens": 100000,
    "max_cost": 1.0,
    "currency": "USD",
    "on_limit": "ask_user"
  },
  "stages": [
    {
      "stage_id": "input_analysis",
      "status": "completed",
      "input_hash": "sha256:...",
      "artifact_ids": ["art-brief-0001"]
    },
    {
      "stage_id": "outline",
      "status": "pending",
      "input_hash": "sha256:...",
      "artifact_ids": []
    }
  ]
}
```

---

## 5. Strategi Caching & Reproduksibilitas

Mengacu pada `PRD.md` Bagian 9.4, *cache* hasil panggilan model hanya boleh digunakan apabila kunci *cache* mencakup seluruh komponen berikut:

```text
cache_key = sha256(
  normalized_input_hash +
  prompt_template_version +
  provider_id +
  model_id +
  relevant_config_hash +
  relevant_memory_hash +
  schema_version
)
```

Jika sumber, prompt, konfigurasi model, atau fakta kanon yang relevan berubah, hasil *cache* lama otomatis tidak berlaku.

---

## 6. Kebijakan Migrasi Skema & Portabilitas Proyek

1. **Semantic Schema Versioning:** Setiap berkas manifest (`project.yaml`, `job.json`, `Artifact`, file memori JSON) dan tabel SQLite menyertakan `schema_version` (mis. `"1.0"`).
2. **Migrasi Terkendali & Idempoten:** Perubahan skema yang tidak kompatibel ke belakang harus menaikkan versi mayor dan menyediakan skrip migrasi otomatis dengan pencadangan (*backup*) pra-migrasi sebelum memodifikasi `database.sqlite` atau berkas JSON.
3. **Ekspor Independen Implementasi:** Proyek harus dapat diekspor sebagai bundel portabel (ZIP/direktori berisi konfigurasi, artefak Markdown/JSON, dan memori) sehingga tidak pernah terkunci di dalam format biner internal SQLite semata.
