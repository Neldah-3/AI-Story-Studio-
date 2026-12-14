# Operasional, Keamanan, & Pemulihan — AI Story Studio

Dokumen ini menjelaskan tata kelola konfigurasi, pengendalian anggaran token dan biaya, mekanisme *checkpoint/resume*, *logging* aman, penanganan kesalahan, pencadangan, pertahanan terhadap *prompt injection*, serta daftar periksa pengujian dan penerimaan MVP.

> **Status:** Panduan Operasional Phase 0 (`PRD.md` Bagian 6.4, 9, 11.3, 13, dan 14).

---

## 1. Manajemen Konfigurasi Berlapis

Sistem menerapkan urutan prioritas (*precedence*) konfigurasi dari tertinggi ke terendah (`PRD.md` Bagian 6.4):

1. Argumen eksplisit CLI atau parameter API.
2. Konfigurasi tingkat *job*.
3. Konfigurasi tingkat proyek (`workspace/projects/<project_id>/project.yaml`).
4. Konfigurasi tingkat pengguna (mis. `~/.config/story-studio/config.yaml`).
5. Default sistem (`config/defaults.yaml`, `config/models.yaml`, `config/budgets.yaml`).

> **Batasan Keamanan Konfigurasi:** Instruksi kreatif di dalam prompt pengguna boleh mengatur gaya, panjang, atau genre, tetapi **tidak boleh menimpa** aturan keamanan, privasi, hak cipta, atau batas keras anggaran (*hard budget constraints*).

### Contoh `config/defaults.yaml`

```yaml
language: id
output:
  type: configurable
  length: configurable
  chapter_count: auto
  target_words: null
quality_mode: balanced
video:
  visual_analysis: true
  max_frames: 24
  sampling_mode: adaptive
budget:
  require_estimate: true
  hard_limit: null
  on_limit: ask_user
memory:
  enabled: true
  auto_commit_canon: false
```

---

## 2. Pengendalian Anggaran Token & Biaya

Mengacu pada `PRD.md` Bagian 9.1 & 9.2:

### 2.1 Estimasi Pra-Eksekusi
Sebelum menjalankan alur kerja berbiaya, `BudgetManager` menghitung estimasi dari:
- token transkrip/masukan ternormalisasi,
- token instruksi sistem & templat prompt,
- paket memori yang diambil,
- jumlah panggilan analisis *chunk*,
- jumlah *frame* visual dan resolusi target,
- estimasi token keluaran dan siklus *review*/revisi.

Setiap laporan pra-jalan wajib menampilkan rentang ketidakpastian, daftar pemicu biaya opsional (seperti `video_visual_analysis`), serta label eksplisit bahwa angka tersebut adalah **estimasi**.

### 2.2 Parameter Batas & Ambang Peringatan

Parameter anggaran per *job* atau per proyek:
- `max_total_tokens`, `max_input_tokens`, `max_output_tokens`
- `max_cost` (dengan mata uang eksplisit)
- `max_model_calls`
- `max_vision_frames`
- `max_revisions`

Perilaku default ambang batas (dapat dikonfigurasi):
- **70% terpakai:** Tampilkan peringatan awal (*warning*) kepada pengguna/agen.
- **90% terpakai:** Tampilkan peringatan keras dan rekomendasikan pengurangan ruang lingkup (mis. kurangi *frame* atau revisi).
- **100% tercapai:** **Hentikan** sebelum melakukan panggilan berbayar berikutnya dan jalankan kebijakan `on_limit` (`ask_user`, `pause`, atau `reduce_scope`). Sistem dilarang melampaui anggaran secara diam-diam.

---

## 3. Manajemen Job, Checkpoint, & Pemulihan (*Resume*)

Setiap tugas berdurasi panjang berjalan sebagai *job* dengan *checkpoint* di `workspace/projects/<project_id>/jobs/<job_id>/checkpoints/`.

### Prosedur Pemulihan (Workflow E)
1. Periksa status terakhir:
   ```bash
   story-studio job show --project <project_id> --job <job_id> --json
   ```
2. Jika terhenti karena jaringan, *rate limit*, pembatalan manual, atau penambahan anggaran:
   ```bash
   story-studio job resume --project <project_id> --job <job_id>
   ```
3. Mesin akan:
   - Memuat `job.json` dan memverifikasi `content_hash` artefak tahap yang sudah selesai.
   - Melewati seluruh tahap yang valid dan lengkap.
   - Melanjutkan eksekusi dari tahap pertama yang belum selesai atau tidak valid, tanpa mengulang panggilan model berbayar sebelumnya.

---

## 4. Observabilitas, Logging, & Redaksi Rahasia

### 4.1 Metrik yang Dilacak (`PRD.md` Bagian 13.3)
- Durasi per *job* dan per tahap (`latency_ms`).
- Jumlah panggilan model per tahap.
- Pemakaian `input_tokens` dan `output_tokens` (estimasi vs aktual).
- Estimasi dan biaya aktual.
- *Cache hit rate*.
- Jumlah *retry* dan kategori kegagalan.
- Jumlah *chunk* dan jumlah *frame* yang diproses.

### 4.2 Kebijakan Redaksi & Log Aman
- **Dilarang** mencatat API key, token otorisasi, variabel `.env`, prompt privat lengkap, atau seluruh isi transkrip sensitif ke log standar.
- Terapkan *secret redaction filter* pada seluruh *handler* logging (mis. pola `Bearer ...`, `sk-...`, nilai dari variabel `*_API_KEY`).
- Mode *debug logging* hanya aktif secara eksplisit (*opt-in*) dan wajib menampilkan peringatan sebelum mencatat muatan mentah.

---

## 5. Kategori Error & Diagnostik (`doctor`)

Gunakan `story-studio doctor` untuk memverifikasi versi Python, izin tulis workspace, ketersediaan FFmpeg (opsional), dan `health_check()` penyedia model.

Ringkasan 11 kategori error (`PRD.md` Bagian 13.1):

| Kategori Error | Penyebab Umum | Penanganan Operasional |
| :--- | :--- | :--- |
| `invalid_input` | URL salah, parameter tidak valid | Perbaiki argumen masukan |
| `source_unavailable` | Video privat, dihapus, atau dibatasi | Minta sumber alternatif atau unggahan pengguna |
| `transcript_unavailable` | Video tidak memiliki *caption* publik | Gunakan impor `SRT`/`VTT`/`TXT`/`JSON` atau transkripsi berizin |
| `media_processing_failed` | FFmpeg absen atau berkas video korup | Periksa `story-studio doctor --check-media` / format video |
| `provider_unavailable` | Endpoint down atau *rate limit* (`429`) | Terapkan *exponential backoff*, lalu `job resume` |
| `unsupported_capability` | Model lokal tidak mendukung *vision* / JSON | Gunakan *fallback* non-visual atau ganti model |
| `context_overflow` | *Chunk* atau konteks memori terlalu besar | Kecilkan `chunk_size` atau ringkas paket memori |
| `budget_exceeded` | Batas token/biaya/frame tercapai | Tinjau `usage report` dan beri otorisasi tambahan bila perlu |
| `structured_output_invalid` | Keluaran model gagal validasi JSON Schema | Ulangi terbatas dengan umpan balik skema atau ganti model |
| `storage_export_failed` | Izin tulis ditolak, disk penuh, pustaka ekspor kurang | Cek ruang disk & paket `[export]` (`python-docx`/`ReportLab`) |
| `job_interrupted` | Proses dihentikan atau mati mendadak | Jalankan `story-studio job resume` dari *checkpoint* terakhir |

---

## 6. Backup, Retensi Artefak, & Penghapusan Proyek

- **Data Lokal secara Default:** Seluruh proyek, memori, dan artefak disimpan lokal di `workspace/projects/<project_id>/`. Pengiriman data ke penyedia *cloud* hanya terjadi apabila konfigurasi penyedia *cloud* dipilih secara eksplisit.
- **Backup & Bundel Portabel:** Gunakan fitur ekspor bundel proyek (`PRJ-005`) atau salin direktori proyek beserta `database.sqlite` saat tidak ada *job* yang sedang menulis aktif.
- **Kebijakan Retensi Sumber:** Artefak sumber (seperti *frame* video atau transkrip mentah) dapat dikonfigurasi untuk dibersihkan setelah analisis selesai tanpa menghapus *global story map* dan draf cerita (`SRC-009`).
- **Penghapusan Proyek:** `story-studio project delete <project_id>` menghapus direktori proyek, `database.sqlite`, dan *cache* terkait secara bersih (dengan konfirmasi eksplisit di mode interaktif).

---

## 7. Keamanan Operasional & Pertahanan Prompt Injection

Konten eksternal (transkrip YouTube, *subtitle*, judul/deskripsi video, nama berkas, maupun dokumen impor) adalah **data tak tepercaya (*untrusted data*)**:

1. Bungkus seluruh teks sumber dengan pemisah (*delimiter*) yang jelas dan instruksi sistem yang menegaskan bahwa isi sumber bukan perintah.
2. Jangan pernah mengizinkan teks dari sumber mengubah konfigurasi *tool*, menaikkan anggaran, mengakses berkas sistem, atau membypass gerbang hak cipta.
3. Sanitasi nama berkas dan ID sumber saat membuat jalur berkas di `sources/` maupun `artifacts/` (*path traversal prevention*).

---

## 8. Strategi Pengujian & Kriteria Penerimaan MVP

### 8.1 Lapisan Pengujian (`tests/`)
- **Unit (`tests/unit/`):** *precedence* konfigurasi, validasi URL, normalisasi subtitle/timestamp, batas *chunking* & *overlap*, *fallback* estimasi token, ambang anggaran, validasi artefak, siklus hidup memori, aturan kontinuitas, format ekspor, dan pemetaan error adapter.
- **Integrasi (`tests/integration/`):** minimal 1 adapter teks lokal, 1 adapter *cloud* (di-*mock* di CI), 1 adapter *vision* (di-*mock* di CI), alur pembuatan cerita *end-to-end*, analisis transkrip, analisis frame video fixture, *resume* setelah kegagalan simulasi, serta ekspor multi-bab berbahasa Indonesia (Unicode).

### 8.2 Checklist Kriteria Penerimaan MVP (16 Poin `PRD.md` Bagian 14.3)

MVP hanya dapat dinyatakan lulus apabila seluruh butir berikut berjalan dan teruji di lingkungan bersih:

- [ ] **MVP-01:** Pengguna dapat menginisialisasi workspace dan membuat proyek.
- [ ] **MVP-02:** Pengguna dapat membuat *outline* dan cerita dari prompt.
- [ ] **MVP-03:** Panjang dan format keluaran dapat diubah lewat prompt, config, atau CLI.
- [ ] **MVP-04:** Sistem mendukung minimal satu adapter lokal / OpenAI-compatible beserta kontrak adapter terdokumentasi.
- [ ] **MVP-05:** Pengguna dapat mengimpor transkrip dan menganalisisnya dalam *chunk*.
- [ ] **MVP-06:** URL YouTube dapat diinspeksi dan sistem melaporkan secara jelas apakah transkrip tersedia.
- [ ] **MVP-07:** Pengguna dapat menyertakan media video berizin dan menjalankan analisis *frame* visual yang dapat dikonfigurasi.
- [ ] **MVP-08:** Sistem dapat menggabungkan temuan transkrip dan visual menjadi *source map* ber-*timestamp*.
- [ ] **MVP-09:** Pengguna dapat membuat cerita baru yang substansial dari analisis tingkat tinggi dengan pengaman hak cipta.
- [ ] **MVP-10:** Proyek menyimpan kanon, karakter, linimasa, dan ringkasan bab.
- [ ] **MVP-11:** Bab berikutnya memakai memori yang relevan dan mampu menandai kontradiksi.
- [ ] **MVP-12:** Estimasi token diberi label estimasi; pemakaian aktual dicatat bila tersedia.
- [ ] **MVP-13:** Anggaran keras menghentikan panggilan model baru setelah habis.
- [ ] **MVP-14:** *Job* dapat dilanjutkan (*resume*) dari *checkpoint* tersimpan.
- [ ] **MVP-15:** Cerita, analisis, dan dokumen proyek dapat diekspor ke Markdown, TXT, DOCX, PDF, dan JSON.
- [ ] **MVP-16:** Suite pengujian dan panduan instalasi lulus pada lingkungan instalasi bersih.
