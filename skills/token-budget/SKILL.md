---
name: token-budget
description: Mengestimasi kebutuhan token/biaya sebelum eksekusi dan melaporkan pemakaian aktual per proyek atau job.
version: 0.2.0
---

# Token & Cost Budget Skill

## 1. Purpose
Memberikan transparansi estimasi pra-eksekusi dan pelaporan pemakaian aktual agar eksekusi tidak melampaui anggaran pengguna secara diam-diam.

## 2. When to Use / When Not to Use
- **Use when:** Pengguna menanyakan perkiraan biaya/token sebelum menjalankan cerita, atau ingin mengaudit pemakaian proyek/job.
- **Do not use when:** Pengguna langsung meminta ekspor dokumen (`document-export`).

## 3. Inputs
### Required Inputs
- `project` (string): ID proyek.

### Optional Inputs
- `prompt` (string), `chapters` (int), `target-words` (int) untuk `usage estimate`.
- `job` (string) untuk memfilter `usage report`.

## 4. Preconditions and Permissions
- Proyek telah dibuat di workspace.

## 5. Step-by-Step Procedure
1. Jalankan `story-studio usage estimate --project <id> --chapters <n> --json`.
2. Sampaikan bahwa angka pra-jalan adalah **estimasi** (`is_estimate: true`) beserta rentang ketidakpastian.
3. Setelah pekerjaan berjalan/selesai, tampilkan audit dengan `story-studio usage report --project <id> --json`.

## 6. Allowed Tools and Scripts
- `story-studio usage estimate`
- `story-studio usage report`

## 7. Expected Output Schema
JSON berisi `estimated_input_tokens`, `estimated_output_tokens`, `estimated_model_calls`, `estimated_cost`, `is_estimate`, atau ringkasan `summary` + `records`.

## 8. Error Handling and Fallback
Jika konfigurasi harga untuk model belum tersedia, `estimated_cost` bernilai `null` dan token tetap dilaporkan.

## 9. Budget Behavior
Skill ini sendiri deterministik (0 panggilan model).

## 10. Safety, Privacy, and Copyright Constraints
Jangan pernah mengarang angka token atau harga apabila penyedia tidak mengembalikannya; laporkan `null` dan tandai sebagai estimasi.

## 11. Example Invocation
```bash
story-studio usage estimate --project pelabuhan-senja --chapters 2 --json
story-studio usage report --project pelabuhan-senja --json
```
