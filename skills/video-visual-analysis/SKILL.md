---
name: video-visual-analysis
description: Mengambil sampel frame dari media video/gambar berizin dan menganalisis elemen visual ber-timestamp secara aman.
version: 0.3.0
---

# Video Visual Analysis Skill

## 1. Purpose
Mengekstrak *frame* representatif dari media milik/berizin pengguna dan menghasilkan observasi visual ber-*timestamp* dengan degradasi anggun bila model *vision* tidak tersedia.

## 2. When to Use / When Not to Use
- **Use when:** Pengguna menyediakan berkas video berizin atau direktori *frame* untuk memperkaya analisis naratif.
- **Do not use when:** Tidak ada media lokal berizin atau pengguna menonaktifkan analisis visual.

## 3. Inputs
### Required Inputs
- `project` (string), `media` (path video atau direktori gambar frame).

### Optional Inputs
- `sampling-mode` (`fixed_interval|scene_change|timestamps`), `max-frames`, `interval`, `model`.

## 4. Preconditions and Permissions
- Media disediakan/diizinkan oleh pengguna.
- FFmpeg diperlukan untuk berkas video mentah (tidak diperlukan untuk direktori frame gambar).

## 5. Step-by-Step Procedure
1. Jalankan `story-studio video analyze --project <id> --media <path> --json`.
2. Periksa `status` (`completed` atau `skipped_vision_unsupported`).

## 6. Allowed Tools and Scripts
- `story-studio video analyze`

## 7. Expected Output Schema
JSON berisi `status`, `frames_sampled`, dan daftar `observations` (`timestamp`, `frame_ref`, `observation`, `observation_type`).

## 8. Error Handling and Fallback
- Jika model tidak mendukung *vision*: `status == "skipped_vision_unsupported"` tanpa membatalkan analisis teks (`VIS-010`).
- Jika FFmpeg absen pada video mentah: terima direktori gambar frame atau instal FFmpeg.

## 9. Budget Behavior
Dibatasi oleh `max_vision_frames` pada kebijakan anggaran proyek.

## 10. Safety, Privacy, and Copyright Constraints
- Jangan menyimpulkan identitas pribadi atau atribut sensitif seseorang dari gambar.
- Pisahkan observasi langsung (`direct_observation`) dari inferensi.

## 11. Example Invocation
```bash
story-studio video analyze --project demo-vid --media ./frames_dir --model mock-vision-v1 --json
```
