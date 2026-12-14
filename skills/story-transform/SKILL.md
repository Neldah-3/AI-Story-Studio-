---
name: story-transform
description: Menghasilkan karya fiksi atau edukatif baru yang transformatif dari Global Story Map dengan gerbang konfirmasi hak cipta.
version: 0.3.0
---

# Story Transform Skill

## 1. Purpose
Menjalankan Workflow C (`story transform`): merencanakan transformasi sadar hak cipta, menyusun *outline* baru, menulis draf, dan mengevaluasi risiko parafrase dekat (*n-gram overlap*).

## 2. When to Use / When Not to Use
- **Use when:** Sumber sudah dianalisis (`story-source-analysis`) dan pengguna ingin karya baru atau penceritaan ulang berizin.
- **Do not use when:** Pengguna meminta salinan atau parafrase dekat karya berhak cipta pihak ketiga tanpa izin.

## 3. Inputs
### Required Inputs
- `project` (string), `source-id` (string).

### Optional Inputs
- `mode` (`thematic_inspiration|commentary|educational_retelling|authorized_adaptation`), `rights-confirmed` (bool), `chapters` (int).

## 4. Preconditions and Permissions
- Untuk `authorized_adaptation`, status hak sumber harus sah atau `--rights-confirmed` disetujui pengguna.

## 5. Step-by-Step Procedure
1. Jalankan `story-studio story transform --project <id> --source-id <src_id> --mode thematic_inspiration --json`.
2. Jika exit code `7` (`RIGHTS_CONFIRMATION_REQUIRED`), minta klarifikasi izin pengguna atau pilih `thematic_inspiration`.

## 6. Allowed Tools and Scripts
- `story-studio story transform`
- `story-studio export`

## 7. Expected Output Schema
Menyimpan `transformation_plan`, `story_outline`, `chapter_draft`, dan `quality_report` (termasuk `paraphrase_overlap_score`).

## 8. Error Handling and Fallback
- Exit code `7`: arahkan ke mode tematik tingkat tinggi atau konfirmasi izin eksplisit.

## 9. Budget Behavior
Menegakkan batas token dan panggilan model di setiap tahap.

## 10. Safety, Privacy, and Copyright Constraints
- Dilarang menyalin dialog khas, adegan demi adegan, atau melakukan parafrase dekat karya berhak cipta pihak ketiga.

## 11. Example Invocation
```bash
story-studio story transform --project demo-vid --source-id src-1234abcd --mode thematic_inspiration --json
```
