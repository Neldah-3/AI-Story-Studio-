---
name: story-write
description: Menulis satu bab atau adegan cerita dengan mengacu pada outline dan memori kanon proyek.
version: 0.3.0
---

# Story Write Skill

## 1. Purpose
Menulis bab/adegan spesifik (`write`) sambil otomatis menjalankan pemeriksaan kontinuitas terhadap fakta kanon proyek.

## 2. When to Use / When Not to Use
- **Use when:** Pengguna sudah memiliki *outline* atau instruksi bab spesifik untuk ditulis.
- **Do not use when:** Ingin menulis ulang draf lama (`story-rewrite`).

## 3. Inputs
### Required Inputs
- `project` (string).

### Optional Inputs
- `instruction` (string), `chapter` (int, default `1`).

## 4. Preconditions and Permissions
- Proyek sudah dibuat; fakta kanon relevan telah disetujui bila ada.

## 5. Step-by-Step Procedure
1. Jalankan `story-studio write --project <id> --chapter <n> --instruction "..." --json`.
2. Tinjau `continuity_report` yang dihasilkan.

## 6. Allowed Tools and Scripts
- `story-studio write`

## 7. Expected Output Schema
Artefak `chapter_draft` (Markdown) dan `continuity_report` (JSON).

## 8. Error Handling and Fallback
- Gunakan `job resume` apabila terjadi kegagalan jaringan penyedia.

## 9. Budget Behavior
Memeriksa batas token/biaya sebelum memanggil model.

## 10. Safety, Privacy, and Copyright Constraints
Jangan mengarang fakta sumber bila menulis proyek berbasis sumber faktual.

## 11. Example Invocation
```bash
story-studio write --project senja-01 --chapter 1 --instruction "Laras memeriksa arsip lama." --json
```
