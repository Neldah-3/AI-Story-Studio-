---
name: story-outline
description: Menyusun outline cerita terstruktur, usulan karakter, dan aturan dunia tanpa langsung menulis bab penuh.
version: 0.3.0
---

# Story Outline Skill

## 1. Purpose
Membuat rancangan *outline*, karakter, dan aturan dunia agar pengguna dapat meninjau atau menyunting struktur sebelum penulisan bab.

## 2. When to Use / When Not to Use
- **Use when:** Pengguna ingin merancang atau menyetujui *outline* terlebih dahulu.
- **Do not use when:** Pengguna langsung meminta draf lengkap satu kali jalan (`story-create`).

## 3. Inputs
### Required Inputs
- `project` (string), `prompt` (string).

### Optional Inputs
- `chapters` (int, default `1`), `provider`, `model`.

## 4. Preconditions and Permissions
- Proyek sudah diinisialisasi via `project create`.

## 5. Step-by-Step Procedure
1. Jalankan `story-studio outline --project <id> --prompt "..." --chapters <n> --json`.
2. Tampilkan *outline* dan usulan fakta memori (`memory show --status proposal`).

## 6. Allowed Tools and Scripts
- `story-studio outline`
- `story-studio memory show|approve`

## 7. Expected Output Schema
Artefak `story_outline` (Markdown) dan `input_analysis` (JSON).

## 8. Error Handling and Fallback
- Jika terhenti, gunakan `story-studio job resume --project <id> --job <job_id>`.

## 9. Budget Behavior
Menjalankan hanya 2 tahap awal (`input_analysis`, `outline_generation`).

## 10. Safety, Privacy, and Copyright Constraints
Jangan meniru gaya khas penulis yang masih hidup atau menyalin plot dilindungi.

## 11. Example Invocation
```bash
story-studio outline --project senja-01 --prompt "Misteri surat tua di mercusuar." --chapters 3 --json
```
