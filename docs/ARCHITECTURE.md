# Arsitektur Sistem — AI Story Studio

Dokumen ini menjelaskan arsitektur teknis, lapisan portabilitas, alur kerja utama, peran agen logis, strategi pemrosesan konteks panjang, rencana dependensi, dan keputusan arsitektur (*Architecture Decision Records*) untuk **AI Story Studio**.

> **Status:** Spesifikasi Arsitektur Phase 0 (mengacu pada `PRD.md` v1.0). Modul di `src/story_studio/` belum diimplementasikan.

---

## 1. Filosofi & Prinsip Arsitektur

AI Story Studio dirancang sebagai **mesin alur kerja deterministik dengan kemampuan AI yang dapat dipasang-lepas (*pluggable*)**, bukan sebagai satu *mega-agent* otonom yang memegang seluruh *state* di dalam riwayat obrolan.

Prinsip inti arsitektur:

1. **Pemisahan Deterministik vs Semantik:**
   - Pekerjaan mekanis (*chunking*, validasi skema, estimasi token, manajemen berkas, *checkpoint*, penghitungan biaya, ekspor dokumen) dijalankan oleh kode Python deterministik.
   - Pekerjaan semantik (analisis sumber, perencanaan alur, penulisan prosa, evaluasi kontinuitas, kritik kualitas) dijalankan oleh model AI melalui *adapter* netral.
2. **Portabilitas Lintas Penyedia & Host:**
   - Tidak ada keterikatan pada satu penyedia model (*cloud* maupun lokal) atau satu kerangka kerja agen tertentu.
   - Host agen cukup memanggil CLI, HTTP API, MCP, atau membaca `SKILL.md` tanpa mengetahui detail modul internal.
3. **Resumabilitas & Artefak Terstruktur:**
   - Antar-tahap bertukar artefak terstruktur di penyimpanan lokal (bukan riwayat obrolan panjang).
   - Setiap tahap menyimpan *checkpoint* dan metadata sehingga *job* dapat dilanjutkan tanpa mengulang panggilan berbayar.
4. **Degradasi Anggun (*Graceful Degradation*):**
   - Pembuatan cerita inti bekerja tanpa akses YouTube.
   - Analisis transkrip bekerja tanpa model *vision*.
   - Fitur opsional (FFmpeg, embeddings, API HTTP, MCP) bersifat aditif.

---

## 2. Diagram Arsitektur Sistem

```text
+-------------------------------------------------------------------+
|               Agent Host / Human User / Automation                |
+-------------------------------------------------------------------+
       |                          |                        |
       v                          v                        v
+--------------+      +-----------------------+     +---------------+
|  SKILL.md    |      |   CLI (story-studio)  |     |  HTTP API /   |
| Instructions |      |   JSON / Human Mode   |     |  Optional MCP |
+--------------+      +-----------------------+     +---------------+
                                  |                        |
                                  +-----------+------------+
                                              |
                                              v
+-------------------------------------------------------------------+
|                        Core Orchestrator                          |
+-------------------------------------------------------------------+
         |                        |                        |
         v                        v                        v
+-----------------+    +--------------------+    +------------------+
| Workflow Engine |    |   Budget Manager   |    | Project Manager  |
| (Stages & DAG)  |    | (Estimate & Guard) |    | (Memory & State) |
+-----------------+    +--------------------+    +------------------+
         |                        |                        |
         +------------------------+------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                      Capability Interfaces                        |
+-----------+-------------+-------------+-------------+-------------+
|   Chat/   |   Vision    | Transcript/ |   Storage   |   Export    |
| Structured|   Adapter   | Media Adapt.|   Adapter   |   Adapter   |
+-----------+-------------+-------------+-------------+-------------+
      |            |             |             |             |
      v            v             v             v             v
Cloud/Local   Vision LLMs   YouTube Meta,   SQLite +      MD, TXT,
LLMs, Mock    (Optional)    SRT/VTT, FFmpeg Filesystem   DOCX, PDF,
Provider                                                 HTML, JSON
```

---

## 3. Lapisan Portabilitas (*Portability Layers*)

| Lapisan | Tanggung Jawab | Ketergantungan Penyedia/Host |
| :--- | :--- | :--- |
| **Skills (`skills/*/SKILL.md`)** | Instruksi portabel dan alur kerja tingkat tinggi bagi agen | Pengemasan *frontmatter* dapat disesuaikan per host |
| **CLI (`story-studio`)** | Antarmuka perintah stabil dengan *exit code* & keluaran JSON | Hanya runtime Python |
| **API / MCP (Opsional)** | Antarmuka layanan jarak jauh (FastAPI) & pemaparan tool MCP | FastAPI / SDK MCP (opsional) |
| **Core Orchestrator** | Orkestrasi alur kerja, *checkpoint*, kebijakan anggaran, manajemen proyek | Tidak ada (*pure domain logic*) |
| **AI Adapter** | Pemanggilan chat, keluaran terstruktur, *vision*, estimasi token | Implementasi spesifik penyedia (OpenAI-compatible, lokal, dll.) |
| **Media Adapter** | Pengambilan metadata publik, normalisasi transkrip, *frame sampling* | Sumber media, pustaka subtitle, FFmpeg (opsional) |
| **Storage Adapter** | Persistensi proyek, artefak, memori kanon, catatan pemakaian | SQLite + sistem berkas lokal (PostgreSQL opsional) |
| **Export Adapter** | Render keluaran ke dokumen siap pakai | `python-docx`, ReportLab, Markdown, templat HTML |

---

## 4. Peran Agen Logis & Kebijakan Orkestrasi

Peran berikut adalah **kapabilitas logis**, bukan kewajiban menjalankan model atau proses terpisah untuk setiap peran. Satu model atau *orchestrator* dapat menjalankan beberapa peran bila memadai.

| Peran (`Role`) | Tanggung Jawab Utama |
| :--- | :--- |
| `Orchestrator` | Merencanakan alur kerja, memanggil adapter/skrip, menegakkan batas & anggaran |
| `Input Analyst` | Mengekstrak niat tugas, parameter kreatif, batasan panjang/bahasa, dan info yang kurang |
| `Source/YouTube Analyst` | Menginspeksi URL, mengambil metadata/caption resmi, memvalidasi berkas sumber |
| `Visual Analyst` | Mendeskripsikan *frame* sampel dengan bukti ber-*timestamp* tanpa inferensi identitas sensitif |
| `Story Analyst` | Mengekstrak struktur naratif, peristiwa, entitas, konflik, dan ketidakpastian dari sumber |
| `Plot Architect` | Merancang premis baru, rencana transformasi sadar hak cipta, dan *outline* |
| `Character/World Builder` | Menyusun profil karakter, relasi, lokasi, dan aturan dunia sebagai usulan kanon |
| `Writer` | Menulis bab, adegan, dialog, narasi, atau skrip sesuai templat keluaran |
| `Continuity Editor` | Membandingkan draf dengan memori kanon dan linimasa proyek |
| `Quality Editor` | Mengevaluasi alur logika, repetisi, transisi, bahasa, format, dan toleransi panjang |
| `Budget Manager` | Mengestimasi pemakaian sebelum eksekusi dan menghentikan eksekusi bila anggaran habis |
| `Export Manager` | Menghasilkan dokumen ekspor tunggal maupun bundel proyek lengkap |

### Kebijakan Orkestrasi

- Gunakan jumlah panggilan model sesedikit mungkin untuk mencapai kualitas yang diminta.
- Jangan memanggil seluruh peran jika tugas tidak memerlukannya (misalnya penulisan cerita pendek sederhana tidak memanggil `Visual Analyst`).
- Prioritaskan skrip deterministik untuk tugas mekanis.
- Jalankan analisis *chunk* secara paralel hanya bila independen dan anggaran mengizinkan.
- Gunakan tahap sintesis untuk merekonsiliasi konflik (terutama antara transkrip dan bukti visual).
- Setiap panggilan model wajib mencatat `task_id`, `stage_id`, `model_id`, alokasi anggaran, dan `artifact_path` keluaran.

---

## 5. Alur Kerja Utama (*Core Workflows*)

### 5.1 Workflow A — Membuat Cerita dari Ide

1. Inisialisasi proyek atau sesi *one-off*.
2. `Input Analyst` memetakan prompt/brief dan mendeteksi informasi esensial yang kurang; *default* diterapkan untuk parameter non-esensial.
3. Estimasi anggaran ditampilkan sebelum panggilan model berbiaya besar.
4. `Plot Architect` dan `Character/World Builder` menghasilkan *outline* serta usulan karakter/dunia.
5. Pengguna dapat meninjau, menyunting, atau menyetujui *outline*.
6. `Writer` menghasilkan bagian demi bagian (bab/adegan) sesuai format target.
7. `Continuity Editor` memeriksa keselarasan dengan memori proyek; `Quality Editor` mengevaluasi prosa dan batasan.
8. Artefak disimpan, usulan pembaruan memori diajukan untuk persetujuan pengguna, dan hasil siap diekspor.

### 5.2 Workflow B — Menganalisis Video YouTube atau Media Sumber

1. Validasi URL YouTube dan ambil metadata publik melalui metode yang diizinkan.
2. Cek ketersediaan *caption*/transkrip. Jika tidak tersedia, tawarkan unggahan pengguna, transkripsi berizin, atau analisis metadata saja.
3. Normalisasi transkrip dengan mempertahankan *timestamp*.
4. Estimasi anggaran token teks dan (opsional) *vision* sebelum eksekusi.
5. Pengguna menentukan kedalaman analisis dan opsi analisis visual.
6. Pecah transkrip menjadi *chunk* dan analisis setiap *chunk*.
7. Jika visual diaktifkan dan diizinkan: ekstrak *frame* sampel (maksimum `max_frames`), kirim ke `Vision Adapter`.
8. Rekonsiliasi bukti transkrip dan observasi visual ke dalam *source map* (konflik dicatat eksplisit, tidak diselesaikan diam-diam).
9. Hasilkan ringkasan global, linimasa peristiwa, peta entitas/karakter, dan laporan ketidakpastian.

### 5.3 Workflow C — Membuat Karya Baru dari Hasil Analisis Video

1. Selesaikan Workflow B terlebih dahulu.
2. Minta pengguna memilih tujuan transformasi yang sah: inspirasi tematik tingkat tinggi, komentar/kritik, penceritaan ulang edukatif, atau adaptasi karya milik sendiri/berlisensi.
3. `Plot Architect` membuat premis baru dan rencana transformasi.
4. Jalankan pemeriksaan anti-parafrase-dekat agar tidak meniru ekspresi yang dilindungi hak cipta.
5. Buat *outline*, minta persetujuan pengguna, tulis bab/adegan, jalankan pemeriksaan kontinuitas & kualitas, lalu simpan dan ekspor.

### 5.4 Workflow D — Melanjutkan Proyek Cerita Jangka Panjang

1. Muat konfigurasi proyek dan *canon facts* yang relevan dari `Memory`.
2. Ambil ringkasan bab terbaru serta peristiwa lama yang relevan dengan adegan berikutnya.
3. Susun *compact context package* agar sesuai batas konteks model.
4. Tulis bagian lanjutan, jalankan *continuity check*, ajukan pembaruan memori (`proposal`), lalu komit perubahan yang disetujui ke versi baru.

### 5.5 Workflow E — Melanjutkan Job yang Gagal (*Resume*)

1. Muat `job.json` dan daftar artefak tahap yang sudah selesai.
2. Validasi hash artefak dan rantai dependensi.
3. Lewati tahap yang sudah selesai dan valid.
4. Lanjutkan eksekusi tepat dari tahap pertama yang belum selesai atau tidak valid tanpa mengulang panggilan model berbayar sebelumnya.

---

## 6. Strategi Konteks Panjang (*Long-Context & Chunking*)

Agar dapat memproses transkrip atau naskah panjang dengan aman di berbagai model:

1. **Jangan menebak ukuran konteks dari nama model:** baca dari kapabilitas/konfigurasi *adapter*.
2. **Alokasi Margin Konteks:** sisihkan ruang untuk *system prompt*, instruksi tugas, memori relevan, keluaran target, dan *safety margin*.
3. **Chunking Semantik:** pecah berdasarkan batas *subtitle cue*, jeda paragraf, adegan, atau bab—bukan sekadar potong karakter mentah.
4. **Preservasi Offset & Overlap:** simpan `start_time`, `end_time`, `source_spans`, `chunk_id`, dan hash masukan; gunakan *overlap* secukupnya untuk menjaga konteks perbatasan.
5. **Sintesis Hierarkis:**

```text
Raw Source
  -> Normalized Transcript + Sampled Frames
  -> Local Chunk Analyses (JSON terstruktur per chunk)
  -> Global Source Map (ringkasan, entitas, linimasa, konflik)
  -> Analysis Report / Transformation Plan
  -> Outline
  -> Chapter / Scene Drafts
  -> Continuity & Quality Review
```

---

## 7. Rencana Stack Teknologi & Dependensi Ringan

Sesuai prinsip Phase 0 (`PRD.md` Bagian 6.1 & 19.7), inti sistem harus tetap ringan dengan dependensi opsional terpisah:

| Komponen | Pilihan Default (Rencana) | Sifat | Alasan |
| :--- | :--- | :--- | :--- |
| **Runtime** | Python 3.11+ | Inti (Wajib) | Ekosistem CLI, typing, validasi, & dokumen yang matang |
| **Packaging** | `pyproject.toml` | Inti (Wajib) | Standar modern Python dengan *optional extras* |
| **CLI** | `Typer` | Inti (Wajib) | Ergonomis, dukungan `--help` & subcommand yang bersih |
| **Validasi Data** | `Pydantic v2` | Inti (Wajib) | Kontrak skema ketat & serialisasi JSON konsisten |
| **Config & YAML** | `PyYAML` | Inti (Wajib) | Pembacaan konfigurasi berlapis yang mudah dibaca manusia |
| **Database MVP** | `sqlite3` (stdlib) | Inti (Wajib) | Tanpa instalasi server tambahan, portabel per proyek |
| **HTTP Client** | `httpx` | Inti (Wajib) | Mendukung sync/async untuk OpenAI-compatible & API provider |
| **Export DOCX/PDF** | `python-docx`, `ReportLab` | Extra `[export]` | Menjaga inti tetap ringan bila hanya butuh MD/TXT/JSON |
| **Media / Frames** | `FFmpeg` (CLI sistem) | Opsional | Diperlukan hanya untuk ekstraksi *frame* video lokal |
| **HTTP API** | `FastAPI` + `uvicorn` | Extra `[api]` | Layanan HTTP opsional |
| **MCP Server** | SDK MCP Python | Extra `[mcp]` | Integrasi opsional untuk host MCP |
| **Testing** | `pytest` | Dev `[dev]` | Pengujian unit, integrasi, dan *acceptance* |

---

## 8. Architecture Decision Records (ADR Phase 0)

### ADR-001: Mesin Alur Kerja Deterministik vs Mega-Agent Tunggal
- **Keputusan:** Menggunakan *workflow engine* deterministik dengan pemanggilan AI per tahap melalui artefak terstruktur.
- **Alasan:** Menjamin *resumability*, kontrol anggaran sebelum panggilan mahal, reproduktifitas *chunking*, dan kemudahan audit dibanding membiarkan satu agen menyimpan semua konteks di memori percakapan.
- **Trade-off:** Membutuhkan perancangan skema artefak dan transisi tahap di awal, namun jauh lebih hemat token dan tahan gagal.

### ADR-002: Penyimpanan Hybrid (Filesystem Artifacts + SQLite) untuk MVP
- **Keputusan:** Setiap proyek menyimpan artefak yang dapat diinspeksi langsung (Markdown/JSON/YAML) sekaligus indeks terstruktur di `database.sqlite`.
- **Alasan:** Pengguna dan agen dapat membaca/mengedit draf atau memori dengan editor biasa, sementara kueri status *job*, penggunaan token, dan pencarian fakta tetap cepat tanpa server database eksternal.
- **Trade-off:** Perlu sinkronisasi yang konsisten antara file artefak dan metadata SQLite; opsi PostgreSQL disiapkan di belakang `StorageAdapter` untuk skala produksi.

### ADR-003: Provider-Neutral Adapter & Capability Discovery
- **Keputusan:** Seluruh interaksi LLM dan *vision* melewati interface abstrak (`generate_text`, `generate_structured`, `analyze_image`, `count_tokens`, `health_check`) dengan penemuan kapabilitas eksplisit.
- **Alasan:** Model lokal sering tidak memiliki *vision*, *tool calling*, atau *structured output* bawaan. Sistem dapat melakukan *fallback* atau menolak tahap tertentu secara eksplisit alih-alih gagal di tengah eksekusi.
- **Trade-off:** *Adapter* perlu menerjemahkan respons dan penghitungan token yang berbeda-beda antar penyedia.

### ADR-004: Kebijakan Anggaran Keras & Isolasi Data Sumber Tak Tepercaya
- **Keputusan:** Penegakan anggaran (`BudgetManager`) dan validasi hak/keamanan berada di *core engine*, terpisah dari instruksi kreatif pengguna atau teks sumber.
- **Alasan:** Mencegah *prompt injection* dari transkrip/subtitle pihak ketiga mengubah batas biaya, izin alat, atau memicu penyalinan karya berhak cipta.

---

## 9. Peta Modul Target (`src/story_studio/`)

Rencana organisasi paket sumber saat implementasi Phase 1–6 dimulai:

- `core/`: model domain, konfigurasi berlapis, *logging* aman, pengecualian (*exceptions*).
- `orchestrator/`: eksekutor *job* dan *stage*, *checkpoint*, mekanisme *resume*.
- `workflows/`: definisi alur Workflow A–E.
- `agents/`: peran logis (*input analyst*, *plot architect*, *writer*, *continuity/quality editor*).
- `providers/`: kontrak adapter AI, implementasi OpenAI-compatible/lokal, *cloud adapter*, *mock provider*.
- `sources/`: inspeksi URL YouTube, pengambil metadata/caption resmi, parser `SRT`/`VTT`/`TXT`/`JSON`.
- `media/`: validasi media lokal, pembungkus FFmpeg, *frame sampler*, pengatur resolusi.
- `analysis/`: *chunker* semantik, *chunk analyzer*, *global story map synthesizer*, rekonsiliasi transkrip-visual.
- `memory/`: penyimpanan fakta kanon, penemuan kontradiksi, pengambilan memori relevan.
- `budgeting/`: estimator pra-eksekusi, pencatat pemakaian aktual, penegak ambang batas, *pricing registry*.
- `storage/`: repositori SQLite dan manajer artefak berkas.
- `exports/`: generator Markdown, TXT, DOCX, PDF, HTML, JSON, dan bundel proyek.
- `cli/`: perintah Typer dan pemformat keluaran `--json`.
- `api/`: server FastAPI opsional dan adapter MCP opsional.
