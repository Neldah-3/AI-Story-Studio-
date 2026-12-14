---
name: story-rewrite
description: Menulis ulang atau memperluas draf cerita yang ada serta menjalankan evaluasi kualitas dan orisinalitas.
version: 0.3.0
---

# Story Rewrite Skill

## 1. Purpose
Menjalankan `story-studio rewrite` untuk merevisi draf bab yang ada sesuai instruksi pengguna, lalu menghasilkan `QualityReport`.

## 2. When to Use / When Not to Use
- **Use when:** Pengguna ingin memperbaiki, memperluas, atau menyesuaikan nada draf yang sudah ada.
- **Do not use when:** Ingin menulis bab baru dari nol (`story-write` / `story-continue`).

## 3. Inputs
### Required Inputs
- `project` (string).

### Optional Inputs
- `target` (artifact_id opsional; default ke draf terbaru), `instruction` (string).

## 4. Preconditions and Permissions
- Proyek memiliki minimal satu draf tersimpan.

## 5. Step-by-Step Procedure
1. Jalankan `story-studio rewrite --project <id> --instruction "..." --json`.
2. Laporkan versi baru draf dan ringkasan `quality_report`.

## 6. Allowed Tools and Scripts
- `story-studio rewrite`

## 7. Expected Output Schema
Artefak `chapter_draft` versi baru dan `quality_report` JSON.

## 8. Error Handling and Fallback
- Jika `No draft artifact found`, arahkan pengguna ke `story-create` terlebih dahulu.

## 9. Budget Behavior
Tunduk pada `BudgetManager` di setiap pemanggilan model.

## 10. Safety, Privacy, and Copyright Constraints
Dilarang meniru gaya khas penulis yang masih hidup.

## 11. Example Invocation
```bash
story-studio rewrite --project senja-01 --instruction "Perkuat ketegangan dialog pembuka." --json
```
