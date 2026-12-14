---
name: continuity-check
description: Memeriksa kontradiksi draf terhadap memori kanon, karakter, linimasa, dan aturan dunia proyek.
version: 0.3.0
---

# Continuity Check Skill

## 1. Purpose
Memastikan draf baru tidak bertentangan dengan fakta `canon` yang telah dikunci oleh pengguna serta menandai temuan dengan bukti dan tingkat keparahan.

## 2. When to Use / When Not to Use
- **Use when:** Draf baru atau lanjutan dihasilkan lewat `create`, `write`, atau `continue`.
- **Do not use when:** Memeriksa hak cipta sumber eksternal (`story-transform`).

## 3. Inputs
### Required Inputs
- `project` (string).

### Optional Inputs
- `status` (`canon`) untuk meninjau kanon aktif sebelum penulisan.

## 4. Preconditions and Permissions
- Proyek memiliki memori kanon dan/atau draf bab.

## 5. Step-by-Step Procedure
1. Kontinuitas dijalankan otomatis sebagai tahap akhir pada `create`, `write`, dan `continue`.
2. Tinjau `artifacts/reviews/continuity_*` dan putuskan fakta usulan lewat `memory approve` atau `memory edit --supersede`.

## 6. Allowed Tools and Scripts
- `story-studio memory show|approve|edit`
- `story-studio write|continue`

## 7. Expected Output Schema
`ContinuityReport` JSON dengan `passed`, daftar `issues` (`severity`, `description`, `evidence`), dan `proposed_facts`.

## 8. Error Handling and Fallback
Jangan menimpa kanon secara diam-diam saat menemukan konflik; laporkan ke pengguna.

## 9. Budget Behavior
Pengambilan memori terfilter hanya pada fakta kanon relevan.

## 10. Safety, Privacy, and Copyright Constraints
Jangan mengarang fakta sumber untuk menambal celah kontinuitas; tandai penambahan kreatif secara jujur.

## 11. Example Invocation
```bash
story-studio memory show --project senja-01 --status canon --json
```
