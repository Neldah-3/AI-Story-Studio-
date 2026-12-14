# Kebijakan Hak Cipta, Privasi, & Sumber Media — AI Story Studio

Dokumen ini menetapkan aturan kepatuhan hukum, batasan etika, privasi, serta batas transformasi karya saat **AI Story Studio** memproses URL YouTube, transkrip, media audio/video, dan materi pihak ketiga.

> **Status:** Kebijakan Inti Phase 0 (`PRD.md` Bagian 0.2, 3.3, 3.4, 3.5, 10, dan 11.2). Aturan dalam dokumen ini bersifat **non-negosiabel** dan tidak dapat ditimpa oleh prompt pengguna atau teks sumber.

---

## 1. Prinsip Dasar

AI Story Studio dirancang untuk memberdayakan penulisan orisinal, analisis naratif, komentar, edukasi, serta transformasi kreatif yang sah. Sistem **bukan** alat pengunduh video massal, alat penghindar DRM, maupun mesin penyalin cerita berhak cipta.

Empat aturan utama:
1. Hormati ketentuan platform, kontrol akses, privasi, hak cipta, dan hukum yang berlaku.
2. Jangan pernah mengakali DRM, akses privat, *paywall*, atau pembatasan teknis apa pun.
3. Jangan menyalin atau memparafrasekan secara dekat ekspresi kreatif pihak ketiga yang dilindungi hak cipta.
4. Jangan memfabrikasi fakta sumber, kutipan, *timestamp*, atau observasi visual.

---

## 2. Kebijakan Ingesti YouTube & Sumber Media

### 2.1 Urutan Metode yang Diizinkan (`PRD.md` Bagian 10.1)

Saat memproses sumber video atau audio, mesin wajib mengikuti urutan prioritas yang sah:

1. **Metadata publik & *caption*/transkrip resmi** melalui metode akses yang diizinkan (`youtube inspect`).
2. **Transkrip atau *subtitle* unggahan pengguna** (`SRT`, `VTT`, `TXT`, `JSON`).
3. **Berkas audio/video milik atau berizin pengguna** untuk transkripsi berizin.
4. **Berkas video milik atau berizin pengguna** untuk pengambilan sampel *frame* dan analisis visual.

### 2.2 Penanganan Ketidaktersediaan & Penolakan

- Sistem **tidak boleh menjanjikan** ekstraksi transkrip untuk semua video YouTube.
- Apabila *caption* tidak tersedia, dibatasi, atau video bersifat privat/terproteksi:
  - Laporkan statusnya secara jujur (`source_unavailable` atau `transcript_unavailable`).
  - Tawarkan jalur sah: unggahan transkrip pengguna, berkas media berizin, atau analisis berbasis metadata publik saja.
  - **Dilarang** mengunduh atau memproses media video ketika pengguna tidak menyediakannya atau tidak memiliki otorisasi (`PRD.md` Bagian 0.2).

### 2.3 Pencatatan Provenans Sumber (`SRC-006`)

Setiap sumber di `sources/source_manifest.json` wajib mencatat:
- URL atau lokasi berkas asal,
- judul & pembuat/kanal (jika tersedia),
- durasi,
- waktu akses (`accessed_at`),
- catatan hak dan status izin (`rights_status`, `rights_notes`).

---

## 3. Kebijakan Privasi & Batas Analisis Visual Video

Saat analisis visual diaktifkan pada berkas video yang disediakan/diizinkan pengguna:

1. **Fokus pada Elemen Naratif yang Terlihat:** Deskripsikan latar tempat, objek, teks di layar (*on-screen text*), pergantian adegan, dan aksi yang dapat diamati langsung.
2. **Pisahkan Observasi dari Inferensi:** Tandai secara eksplisit mana fakta visual langsung (`direct_observation`) dan mana dugaan kontekstual (`inference` / hipotesis).
3. **Larangan Inferensi Identitas & Atribut Sensitif (`PRD.md` Bagian 3.4):**
   - **Dilarang** menebak atau menyimpulkan identitas pribadi seseorang yang tidak disebutkan secara sah, atribut sensitif (ras, agama, kondisi medis, orientasi, status sosial), atau fakta privat dari gambar/frame.
   - **Dilarang** menyatakan peristiwa di luar layar (*off-screen events*) atau emosi batin tokoh sebagai fakta yang pasti.

---

## 4. Kebijakan Hak Cipta & Batas Transformasi Cerita

### 4.1 Mode yang Didukung (`ANA-010`, `ANA-011`)

| Mode Sumber / Hak | Output yang Diizinkan | Syarat & Catatan |
| :--- | :--- | :--- |
| **Materi Pihak Ketiga Berhak Cipta (Tanpa Izin Adaptasi)** | Ringkasan tingkat tinggi, analisis struktur naratif, kritik, komentar, atau **karya baru** yang hanya mengambil tema/pelajaran/premis umum | Dilarang menyalin adegan demi adegan, dialog khas, tokoh unik, atau alur ekspresif rinci |
| **Karya Domain Publik (*Public Domain*)** | Analisis, penceritaan ulang, maupun adaptasi bebas/kreatif | Catat status domain publik pada `rights_notes` |
| **Karya Milik Pengguna Sendiri** | Seluruh mode: ringkasan, penyuntingan, perluasan, penulisan ulang, adaptasi penuh | Pengguna adalah pemegang hak |
| **Karya Berlisensi / Dengan Izin Tertentu** | Adaptasi sesuai ruang lingkup lisensi/izin yang dikonfirmasi pengguna | Wajib meminta konfirmasi izin sebelum adaptasi dekat; **jangan** anggap centang konfirmasi sebagai bukti hukum |

### 4.2 Larangan Keras Anti-Plagiarisme (`PRD.md` Bagian 11.2)

- **Dilarang** mereproduksi dialog substansial, urutan plot ekspresif yang mendetail, karakter khas yang dilindungi, atau adegan demi adegan dari karya berhak cipta pihak ketiga.
- **Dilarang** menggunakan pengubahan kata (*rewording* / parafrase dekat) sebagai siasat untuk menyalin alur atau ekspresi sumber yang sama.
- **Batasan Gaya Penulisan (`CRT-013`):** Pengguna dapat mendeskripsikan batasan gaya (mis. *"kalimat ringkas, atmosfer noir, sudut pandang orang pertama"*), tetapi sistem **tidak boleh meniru gaya khas penulis yang masih hidup**.

### 4.3 Gerbang Konfirmasi Hak (`RIGHTS_CONFIRMATION_REQUIRED`)

Apabila pengguna meminta adaptasi dekat atas sumber yang status haknya belum jelas atau merupakan karya pihak ketiga:
1. Hentikan tahap transformasi/penulisan sebelum memanggil model generasi draf.
2. Jelaskan pilihan yang tersedia: beralih ke mode analisis/inspirasi tematik tingkat tinggi, atau konfirmasi bahwa pengguna memiliki kepemilikan/lisensi atas materi tersebut.
3. Simpan catatan keputusan hak pada metadata proyek.

---

## 5. Kejujuran Sumber, Rekonsiliasi Konflik, & Anti-Fabrikasi

1. **Tanpa Fabrikasi (`PRD.md` Bagian 0.2 & 3.9):**
   - Jangan mengarang segmen transkrip, kutipan, *timestamp*, observasi visual, atau fakta sumber untuk menambal celah informasi.
   - Jika editor menemukan celah logika atau konteks yang hilang dalam analisis, tandai sebagai ketidakpastian (*uncertain*) atau pertanyaan terbuka (*open_questions*). Jika penambahan kreatif dibuat dalam cerita orisinal baru, labeli jelas sebagai materi baru (*creative addition*).
2. **Rekonsiliasi Konflik Transkrip vs Visual (`PRD.md` Bagian 10.4):**
   - Jika transkrip audio dan observasi visual bertentangan (mis. ucapan menyebut siang hari sementara frame memperlihatkan malam hari), simpan **kedua** observasi, tandai konflik pada *source map*, dan **jangan memilih salah satu secara diam-diam**. Minta tinjauan manusia apabila konflik tersebut memengaruhi interpretasi cerita secara material.

---

## 6. Matriks Keputusan Cepat untuk Agen & Pengguna

| Situasi | Tindakan yang Benar | Tindakan yang Dilarang |
| :--- | :--- | :--- |
| URL YouTube tidak punya *caption* | Laporkan ketiadaan *caption*; tawarkan impor `SRT`/`VTT`/`TXT` atau analisis metadata | Mengunduh paksa video tanpa izin atau mengarang isi transkrip |
| Pengguna minta *"ceritakan ulang persis adegan per adegan"* dari film/video berhak cipta | Tawarkan analisis naratif, komentar, atau cerita baru bertema serupa; minta konfirmasi izin jika memang karya berlisensi/milik pengguna | Memparafrasekan seluruh alur rinci dan dialog dengan kata berbeda |
| Model aktif tidak mendukung *vision* | Lewati analisis visual (`VIS-010`), jelaskan keterbatasan, lanjutkan dengan transkrip | Memalsukan deskripsi visual dari teks transkrip seolah-olah melihat gambar |
| Video memperlihatkan wajah orang tak dikenal | Deskripsikan aksi/objek/latar yang relevan secara netral | Menebak nama asli, usia spesifik, ras, atau kondisi pribadi orang tersebut |
