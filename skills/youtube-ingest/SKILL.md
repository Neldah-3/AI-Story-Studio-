---
name: youtube-ingest
description: Memvalidasi URL YouTube dan memeriksa ketersediaan metadata publik serta caption/transkrip secara sah tanpa mengunduh video.
version: 0.3.0
---

# YouTube Ingest Skill

## 1. Purpose
Memeriksa URL YouTube melalui endpoint publik yang diizinkan dan mengarahkan langkah lanjutan bila transkrip tidak tersedia.

## 2. When to Use / When Not to Use
- **Use when:** Pengguna memberikan URL YouTube untuk dianalisis.
- **Do not use when:** Pengguna sudah memiliki file `SRT`/`VTT`/`TXT`/`JSON` (`transcript-process`).

## 3. Inputs
### Required Inputs
- `url` (string): URL YouTube (`youtube.com/watch?v=...`, `youtu.be/...`, `shorts/...`).

### Optional Inputs
- `project` (string): ID proyek bila ingin langsung mencatat sumber unggahan.

## 4. Preconditions and Permissions
- Hanya mengakses metadata publik dan deteksi *caption* yang diizinkan.

## 5. Step-by-Step Procedure
1. Jalankan `story-studio youtube inspect --url "<url>" --json`.
2. Periksa `data.accessible` dan `data.transcript_available`.
3. Jika transkrip tidak tersedia, sampaikan `data.recommended_next_steps` kepada pengguna (minta unggahan transkrip/media berizin).

## 6. Allowed Tools and Scripts
- `story-studio youtube inspect`
- `story-studio source import`

## 7. Expected Output Schema
JSON berisi `video_id`, `accessible`, `title`, `creator`, `transcript_available`, `caption_languages`, dan `recommended_next_steps`.

## 8. Error Handling and Fallback
- Exit code `2` (`INVALID_YOUTUBE_URL`): periksa format URL.
- Exit code `3` (`SOURCE_NETWORK_ERROR` / privat): arahkan ke `source import` untuk transkrip milik pengguna.

## 9. Budget Behavior
Operasi inspeksi bersifat deterministik (0 panggilan model).

## 10. Safety, Privacy, and Copyright Constraints
- Jangan membypass DRM, video privat, atau *paywall*.
- Jangan mengunduh media video tanpa otorisasi dan suplai pengguna.

## 11. Example Invocation
```bash
story-studio youtube inspect --url "https://www.youtube.com/watch?v=dQw4w9WgXcQ" --json
```
