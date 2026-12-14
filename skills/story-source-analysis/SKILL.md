---
name: story-source-analysis
description: Menjalankan analisis bertahap atas transkrip (dan visual opsional) menjadi Global Story Map dan laporan sumber ber-provenans.
version: 0.3.0
---

# Story Source Analysis Skill

## 1. Purpose
Menjalankan Workflow B (`story analyze`): *chunking* transkrip → analisis per *chunk* → analisis visual opsional → sintesis `GlobalStoryMap`, rekonsiliasi konflik, dan laporan analisis sumber.

## 2. When to Use / When Not to Use
- **Use when:** Sumber transkrip sudah diimpor dan pengguna menginginkan ringkasan, linimasa, peta tokoh/konflik, dan laporan ketidakpastian.
- **Do not use when:** Pengguna langsung ingin menulis karya baru tanpa mengimpor sumber (`story-create`).

## 3. Inputs
### Required Inputs
- `project` (string), `source-id` (string).

### Optional Inputs
- `media` (path opsional), `--visual/--no-visual`, `max-chunk-chars`, `vision-model`.

## 4. Preconditions and Permissions
- `source-id` sudah terdaftar lewat `source import`.

## 5. Step-by-Step Procedure
1. Jalankan `story-studio story analyze --project <id> --source-id <src_id> --json`.
2. Periksa `story_map` dan konflik rekonsiliasi bila ada media visual.

## 6. Allowed Tools and Scripts
- `story-studio story analyze`
- `story-studio export --scope analysis`

## 7. Expected Output Schema
Menyimpan artefak `chunk_analysis`, `story_map` (JSON), dan `source_analysis` (Markdown).

## 8. Error Handling and Fallback
- Jika gagal di tengah *chunk*: gunakan `story-studio job resume --project <id> --job <job_id> --json`.

## 9. Budget Behavior
Memanfaatkan *cache* deterministik untuk *chunk* yang identik dan menjaga batas anggaran sebelum setiap panggilan.

## 10. Safety, Privacy, and Copyright Constraints
- Jangan memfabrikasi fakta atau *timestamp*.
- Konflik transkrip vs visual dipertahankan keduanya dan ditandai untuk tinjauan manusia.

## 11. Example Invocation
```bash
story-studio story analyze --project demo-vid --source-id src-1234abcd --no-visual --json
```
