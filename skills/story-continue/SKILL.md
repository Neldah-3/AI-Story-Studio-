---
name: story-continue
description: Melanjutkan proyek cerita berseri ke bab berikutnya dengan menjaga konsistensi memori kanon dan linimasa.
version: 0.3.0
---

# Story Continue Skill

## 1. Purpose
Menulis kelanjutan bab pada proyek jangka panjang menggunakan fakta kanon aktif dan pemeriksaan kontinuitas otomatis.

## 2. When to Use / When Not to Use
- **Use when:** Proyek sudah memiliki bab atau memori kanon sebelumnya.
- **Do not use when:** Proyek masih kosong tanpa konsep (`story-create`).

## 3. Inputs
### Required Inputs
- `project` (string).

### Optional Inputs
- `chapter` (int), `instruction` (string).

## 4. Preconditions and Permissions
- Proyek sudah ada; pengguna meninjau/menyetujui usulan memori penting sebelum lanjut.

## 5. Step-by-Step Procedure
1. Periksa kanon aktif (`story-studio memory show --project <id> --status canon --json`).
2. Jalankan `story-studio continue --project <id> --instruction "..." --json`.

## 6. Allowed Tools and Scripts
- `story-studio continue`
- `story-studio memory show|approve`

## 7. Expected Output Schema
Artefak `chapter_draft` baru dan `continuity_report` beserta usulan fakta baru.

## 8. Error Handling and Fallback
- Jika kontradiksi terdeteksi di `continuity_report`, laporkan ke pengguna sebelum menyetujui fakta.

## 9. Budget Behavior
Hanya mengambil kanon aktif yang relevan untuk menghemat token konteks.

## 10. Safety, Privacy, and Copyright Constraints
Pengguna memegang otoritas tertinggi atas kanon cerita.

## 11. Example Invocation
```bash
story-studio continue --project senja-01 --chapter 2 --instruction "Laras dan Bima membuka peti kayu." --json
```
