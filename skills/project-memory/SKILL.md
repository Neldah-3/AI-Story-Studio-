---
name: project-memory
description: Menginspeksi, mengusulkan, menyetujui, menyunting, dan mengganti (supersede) fakta memori kanon proyek cerita.
version: 0.2.0
---

# Project Memory Skill

## 1. Purpose
Menjaga kontinuitas cerita di luar *context window* model dengan memisahkan fakta `canon`, `proposal`, `uncertain`, dan `superseded`.

## 2. When to Use / When Not to Use
- **Use when:** Pengguna ingin meninjau fakta cerita yang diekstrak agen, menyetujui usulan menjadi kanon, atau memperbarui/mengganti fakta lama.
- **Do not use when:** Pengguna ingin menulis bab baru (`story-create`).

## 3. Inputs
### Required Inputs
- `project` (string): ID proyek.

### Optional Inputs
- `fact-id` (string): ID fakta untuk `approve` atau `edit`.
- `status` (`canon|proposal|uncertain|superseded`) dan `category` (`character|world_rule|timeline|relationship|object|plot`).

## 4. Preconditions and Permissions
- Proyek sudah ada; pengguna adalah otoritas akhir atas kanon fiksi.

## 5. Step-by-Step Procedure
1. Tampilkan daftar fakta: `story-studio memory show --project <id> --json`.
2. Untuk menyetujui usulan agen: `story-studio memory approve --project <id> --fact-id <fact_id> --json`.
3. Untuk mengganti fakta kanon lama tanpa menghilangkan riwayat: `story-studio memory edit --project <id> --fact-id <fact_id> --statement "..." --supersede --json`.

## 6. Allowed Tools and Scripts
- `story-studio memory show|propose|approve|edit`

## 7. Expected Output Schema
JSON berisi daftar atau objek `MemoryFact` lengkap dengan `status`, `origin_type`, dan `superseded_by`.

## 8. Error Handling and Fallback
- `FACT_NOT_FOUND`: jalankan `memory show` untuk memverifikasi `fact_id`.

## 9. Budget Behavior
Operasi memori bersifat deterministik (0 panggilan model, biaya 0).

## 10. Safety, Privacy, and Copyright Constraints
Jangan menyetujui fakta sensitif pribadi atau klaim tak berdasar dari sumber sebagai fakta historis; tandai asal fakta dengan jujur.

## 11. Example Invocation
```bash
story-studio memory show --project pelabuhan-senja --status proposal --json
story-studio memory approve --project pelabuhan-senja --fact-id fact-1234abcd --json
```
