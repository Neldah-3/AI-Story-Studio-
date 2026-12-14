# Kontrak Provider Adapter & Manajemen Model — AI Story Studio

Dokumen ini mendefinisikan antarmuka netral penyedia AI (*provider-agnostic adapter contract*), penemuan kapabilitas (*capability discovery*), konfigurasi model lokal maupun *cloud*, kebijakan *routing*, penghitungan token/biaya, serta mekanisme *retry*.

> **Status:** Spesifikasi Kontrak Phase 0 (`PRD.md` Bagian 0.2, 6.3, 6.4, 9, dan 13.2). Implementasi adapter berada pada Phase 1 (`BaseAdapter` & `MockProvider`) dan fase-fase berikutnya.

---

## 1. Prinsip Desain Adapter

1. **Netral Penyedia & Model:** Mesin inti tidak boleh bergantung pada satu SDK komersial atau menanamkan logika khusus merek tertentu di alur orkestrasi.
2. **Jangan Menebak Kapabilitas dari Nama Model:** Tidak semua model lokal atau endpoint kompatibel OpenAI mendukung *vision*, *structured output* (JSON Schema), *tool calling*, atau *context window* besar. Semua kapabilitas harus dibaca dari deklarasi konfigurasi atau hasil *capability discovery*.
3. **Transparansi Pemakaian:** Nilai token pra-eksekusi selalu ditandai sebagai estimasi (`is_estimate: true`). Jika penyedia tidak mengembalikan jumlah token aktual, isi dengan `null`—**dilarang mengarang angka**.
4. **Tanpa Rahasia di Berkas Konfigurasi:** Kredensial hanya direferensikan melalui nama variabel lingkungan (`api_key_env`), tidak pernah ditulis langsung di YAML atau proyek.

---

## 2. Kontrak Antarmuka Provider Adapter

Mengacu pada `PRD.md` Bagian 6.3, setiap adapter wajib mengimplementasikan metode dasar berikut:

```python
from typing import Protocol, Any

class AIProviderAdapter(Protocol):
    provider_id: str

    def capabilities(self, model: str) -> ModelCapabilities:
        """Mengembalikan kapabilitas yang dideklarasikan/ditemukan untuk model."""
        ...

    def generate_text(self, request: TextGenerationRequest) -> GenerationResult:
        """Menghasilkan teks bebas (prosa, ringkasan, dialog)."""
        ...

    def generate_structured(
        self, request: StructuredGenerationRequest, schema: dict[str, Any]
    ) -> StructuredResult:
        """Menghasilkan payload terstruktur tervalidasi terhadap JSON Schema."""
        ...

    def analyze_image(self, request: VisionAnalysisRequest) -> VisionResult:
        """Menganalisis frame gambar + prompt untuk observasi visual."""
        ...

    def count_tokens(
        self, model: str, messages: list[dict[str, Any]]
    ) -> TokenEstimate:
        """Opsional: menghitung/mengestimasi token input sebelum panggilan."""
        ...

    def health_check(self) -> ProviderHealth:
        """Memeriksa keterjangkauan endpoint & kesiapan autentikasi."""
        ...
```

### 2.1 Struktur `ModelCapabilities`

```json
{
  "provider_id": "local",
  "model_id": "qwen2.5-14b-instruct",
  "supports_text": true,
  "supports_structured_output": true,
  "supports_vision": false,
  "supports_tool_calling": false,
  "max_context_tokens": 32768,
  "max_output_tokens": 8192,
  "supports_idempotency_key": false
}
```

### 2.2 Struktur `GenerationResult` / `StructuredResult` / `VisionResult`

Setiap hasil pemanggilan model wajib menyertakan metadata standar:

```json
{
  "provider": "local",
  "model": "qwen2.5-14b-instruct",
  "content": "Teks hasil generasi atau null jika structured",
  "structured_payload": null,
  "usage": {
    "input_tokens": 1240,
    "output_tokens": 410,
    "is_estimate": false
  },
  "latency_ms": 1850,
  "finish_reason": "stop",
  "cost": {
    "amount": 0.0,
    "currency": "USD",
    "is_estimate": false,
    "pricing_source": "local_zero_cost"
  },
  "retry_metadata": {
    "attempts": 1,
    "errors": []
  }
}
```

Aturan penting:
- Jika model tidak mendukung `structured_output` secara native, adapter boleh melakukan *JSON-mode + validasi Pydantic + perbaikan terarah* atau melaporkan `UNSUPPORTED_CAPABILITY`.
- Jika `analyze_image` dipanggil pada model dengan `supports_vision: false`, adapter harus gagal dengan error eksplisit `UNSUPPORTED_CAPABILITY` agar *orchestrator* dapat menjalankan *graceful fallback* (melewati analisis visual dan memberi penjelasan ke pengguna sesuai `VIS-010`).

---

## 3. Konfigurasi Model & Precedence Berlapis

Urutan prioritas konfigurasi (`PRD.md` Bagian 6.4):
1. Argumen CLI / parameter API eksplisit.
2. Konfigurasi tingkat *job*.
3. Konfigurasi proyek (`project.yaml`).
4. Konfigurasi pengguna.
5. Default sistem (`config/defaults.yaml` & `config/models.yaml`).

### Contoh `config/models.yaml`

```yaml
default_provider: local
default_text_model: local-model-name

providers:
  local:
    type: openai_compatible
    base_url: "${LOCAL_MODEL_BASE_URL}"
    api_key_env: LOCAL_MODEL_API_KEY
    timeout_seconds: 120
    models:
      local-model-name:
        max_context_tokens: 32768
        supports_structured_output: true
        supports_vision: false

  cloud_example:
    type: provider_adapter
    api_key_env: CLOUD_PROVIDER_API_KEY
    pricing_file: config/pricing.yaml

routing:
  chunk_analysis:
    preferred_capabilities: [text, structured_output]
    cost_preference: low
  planning:
    preferred_capabilities: [text, structured_output]
    cost_preference: balanced
  writing:
    preferred_capabilities: [text]
    cost_preference: quality
  vision:
    preferred_capabilities: [vision]
    fallback_policy: skip_with_notice
```

---

## 4. Strategi Routing & Substitusi Model

Mengacu pada `PRD.md` Bagian 9.3:

- **Tugas ringan / mekanis semantik** (*klasifikasi, ringkasan chunk, ekstraksi entitas*): arahkan ke model cepat dan berbiaya rendah jika tersedia.
- **Tugas penalaran kompleks** (*sintesis peta sumber global, outline, diagnosis kontinuitas*): arahkan ke model berkapabilitas penalaran lebih kuat.
- **Tugas penulisan prosa** (*drafting bab, dialog, naskah*): arahkan ke model dengan kualitas penulisan dan dukungan bahasa target (mis. Bahasa Indonesia) yang baik.
- **Tugas visual** (*observasi frame video*): arahkan ke model dengan `supports_vision: true`.
- **Tugas sensitif privasi / offline**: arahkan ke model lokal.

**Aturan Pinning & Substitusi:**
Jika pengguna menyematkan (*pin*) model tertentu pada suatu tahap dan model tersebut tidak tersedia, sistem **tidak boleh diam-diam menggantinya** dengan model lain yang dapat mengubah hasil secara material—sistem harus meminta persetujuan atau melaporkan kegagalan sesuai kebijakan *job*.

---

## 5. Jenis Adapter yang Direncanakan

### 5.1 OpenAI-Compatible / Local Model Adapter
- Melayani server lokal maupun endpoint standar (`/v1/chat/completions`, seperti Ollama, vLLM, LM Studio, llama.cpp server, atau gerbang API yang kompatibel).
- Untuk model lokal tanpa biaya API, catat biaya sebagai `0.0` (atau `unknown` jika dihitung mandiri) sambil tetap mencatat `input_tokens`, `output_tokens`, dan `latency_ms` (`TOK-009`).

### 5.2 Cloud Provider Adapter
- Menggunakan SDK resmi atau HTTP client `httpx` di balik antarmuka `AIProviderAdapter`.
- Memetakan kode status penyedia (*rate limit* `429`, *auth error* `401/403`, *context length exceeded*, *timeout*) ke kategori error standar AI Story Studio.

### 5.3 Mock Provider Adapter (Wajib di Phase 1)
- Berjalan sepenuhnya *offline* dan deterministik untuk CI, pengujian unit/integrasi, serta demonstrasi tanpa biaya.
- Mendukung simulasi kegagalan di tengah tahap (untuk menguji *checkpoint/resume*), simulasi *rate limit*, serta simulasi model tanpa *vision*.

---

## 6. Penghitungan Token & Data Harga (*Pricing*)

1. **Estimasi Pra-Jalan:** Gunakan `adapter.count_tokens()` bila tersedia; jika tidak tersedia, gunakan estimator heuristik lokal (berbasis karakter/kata) dan tandai eksplisit `is_estimate: true` (`TOK-001`).
2. **Data Harga Eksternal:** Perhitungan biaya harus membaca berkas konfigurasi harga yang memiliki **tanggal pembaruan (`updated_at`)** dan **mata uang (`currency`)**. **Jangan pernah menanamkan harga statis di dalam kode Python** (`PRD.md` Bagian 3.7).
3. **Jika Harga Tidak Dikonfigurasi:** Laporkan pemakaian token saja dan isi komponen biaya dengan `null` (bukan `$0.00` palsu untuk model berbayar).

---

## 7. Pemetaan Error & Kebijakan Retry

Mengacu pada `PRD.md` Bagian 13.1 & 13.2:

| Kategori Error | Dapat Diulang (*Retryable*)? | Kebijakan |
| :--- | :---: | :--- |
| `provider_rate_limited` / `transient_network` | Ya | *Bounded exponential backoff* + *jitter* sesuai batas konfigurasi |
| `provider_timeout` | Terbatas | Simpan status, gunakan `idempotency_key` bila didukung untuk mencegah panggilan ganda berbayar |
| `invalid_request` / `auth_failed` | Tidak | Berhenti segera, laporkan konfigurasi/argumen yang bermasalah |
| `unsupported_capability` | Tidak | Jalankan *fallback* yang terdokumentasi (mis. lewati *vision*) atau minta pilihan model lain |
| `context_overflow` | Tidak langsung | Perkecil ukuran *chunk* atau ringkas paket konteks lalu jadwalkan ulang tahap |
| `budget_exceeded` | Tidak | Hentikan panggilan berbayar dan minta otorisasi pengguna |
| `structured_output_invalid` | Terbatas (1–2x) | Ulangi dengan pesan kesalahan validasi skema sebelum gagal |

---

## 8. Daftar Periksa Menambah Adapter Baru

1. Implementasikan seluruh metode pada `AIProviderAdapter`.
2. Deklarasikan `ModelCapabilities` secara jujur (jangan aktifkan `supports_vision` atau `supports_structured_output` jika belum diuji).
3. Petakan semua pengecualian penyedia ke taksonomi error standar.
4. Pastikan tidak ada kunci API atau prompt sensitif yang tertulis di log.
5. Tambahkan pengujian unit (pemetaan error & skema hasil) dan pengujian integrasi (dengan *mock* di CI bila kredensial tidak tersedia).
