---
name: document-export
description: Mengekspor outline, naskah cerita, dan memori proyek ke format Markdown, TXT, HTML, atau JSON (serta DOCX/PDF bila ekstra terpasang).
version: 0.2.0
---

# Document Export Skill

## 1. Purpose
Menghasilkan dokumen siap baca atau bundel terstruktur dari artefak tersimpan tanpa perlu memanggil model AI lagi.

## 2. When to Use / When Not to Use
- **Use when:** Cerita, *outline*, atau memori proyek sudah tersimpan dan pengguna menginginkan file hasil di `artifacts/exports/` atau direktori tujuan.
- **Do not use when:** Draf cerita belum dibuat (`story-create`).

## 3. Inputs
### Required Inputs
- `project` (string): ID proyek.

### Optional Inputs
- `format` (string, default: `md`): Daftar dipisah koma (`md,txt,json,html,docx,pdf`).
- `scope` (`all|story|outline|memory`, default: `all`).
- `out` (path): Direktori keluaran kustom.

## 4. Preconditions and Permissions
- Proyek memiliki artefak atau fakta memori yang tersimpan.
- Format `docx` dan `pdf` memerlukan paket ekstra `[export]` (`python-docx`, `reportlab`).

## 5. Step-by-Step Procedure
1. Jalankan `story-studio export --project <id> --format md,txt,json --json`.
2. Verifikasi path dan ukuran berkas pada `data.exports`.
3. Sampaikan lokasi berkas hasil ekspor ke pengguna.

## 6. Allowed Tools and Scripts
- `story-studio export`

## 7. Expected Output Schema
JSON berisi daftar `exports` dengan `format`, `path`, dan `bytes`.

## 8. Error Handling and Fallback
Jika `EXPORT_DEPENDENCY_MISSING` muncul untuk `docx` atau `pdf`, tawarkan ekspor `md`/`html`/`txt` atau instruksikan pemasangan `pip install -e ".[export]"`.

## 9. Budget Behavior
Operasi ekspor sepenuhnya deterministik (0 panggilan model, biaya 0).

## 10. Safety, Privacy, and Copyright Constraints
Pastikan teks Bahasa Indonesia dan karakter Unicode terekspor utuh dengan encoding UTF-8.

## 11. Example Invocation
```bash
story-studio export --project pelabuhan-senja --format md,txt,json --json
```
