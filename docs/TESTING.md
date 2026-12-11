# Dokumentasi Pengujian

Framework: **Pytest** (+ PySide6 mode `offscreen` untuk tes GUI). Setiap tes memakai **database sementara** (`tmp_path`) dan folder backup sementara sehingga database demo `data/klinikcare.db` tidak pernah tersentuh.

Menjalankan:

```bash
python -m pytest            # seluruh tes
python -m pytest -v tests/test_pharmacy_billing.py
```

## Hasil eksekusi terakhir

`139 passed in 4.88s`

| Berkas | Lulus | Gagal |
|---|---:|---:|


Log lengkap eksekusi ada di `docs/hasil_pengujian.txt`.

## Pemetaan terhadap kebutuhan pengujian (PRD bagian K)

| # | Kebutuhan | Tes |
|---|---|---|
| 1-2 | Login valid / tidak valid | `test_auth.py::test_login_valid`, `test_login_invalid`, `test_inactive_account_cannot_login`; GUI: `test_login_window` |
| 3-5 | Hak akses admin / resepsionis / dokter | `test_permissions.py` (semua), GUI `test_doctor_menu_has_no_forbidden_pages` |
| 6 | CRUD pasien | `test_master_data.py` (create, duplikat, validasi, update, cari/filter, nonaktif); GUI `test_patient_add_dialog_saves` |
| 7 | CRUD dokter | `test_master_data.py::test_doctor_*` |
| 8 | Jadwal dokter | `test_master_data.py::test_schedule_*`, `test_weekly_grid_and_own_schedule` |
| 9 | Pendaftaran | `test_visits_exam.py::test_register_*`; GUI `test_registration_*` |
| 10 | Nomor antrean | `test_register_existing_patient_and_queue_numbers`, `test_queue_number_per_date_and_not_reused_after_cancel` |
| 11 | Pemeriksaan | `test_full_exam_flow_creates_invoice`, `test_diagnosis_required_to_finalize`, `test_correction_after_final_is_audited`; GUI `test_doctor_exam_flow_in_gui` |
| 12 | Pembuatan resep | `test_pharmacy_billing.py::test_create_prescription_rules`, `test_prescription_requires_medical_record` |
| 13 | Penyerahan obat (penuh & sebagian) | `test_full_dispense_*`, `test_partial_dispense_history_and_status`, `test_stock_unchanged_until_dispensed`; GUI `test_dispense_page` |
| 14 | Stok tidak mencukupi | `test_insufficient_stock_blocks_dispense_and_rolls_back`, `test_stock_cannot_go_negative_at_db_level` |
| 15-17 | Pembayaran tunai / transfer / QRIS | `test_payment_methods_full[cash/transfer/qris]`, `test_transfer_and_qris_require_reference` |
| 18-19 | Pembayaran sebagian / lunas | `test_partial_then_full_payment`, `test_visit_completes_only_after_paid_and_dispensed` |
| 20 | Pencegahan pembayaran berlebih | `test_overpayment_prevented`, `test_paid_invoice_rejects_new_payment`; GUI `test_billing_overpayment_shows_error` |
| 21 | Laporan | `test_reports_backup.py::test_every_report_generates[8 jenis]`, `test_income_report_matches_database`, filter tanggal/dokter |
| 22 | Ekspor CSV | `test_csv_content_is_valid`; GUI `test_reports_export_files` |
| 23 | Ekspor PDF | `test_every_report_generates` (header `%PDF`), `test_receipt_pdf` |
| 24 | Backup database | `test_backup_creates_valid_database`; GUI `test_settings_backup_button` |
| 25 | Pemulihan database | `test_restore_reverts_changes`, `test_restore_from_uploaded_bytes`, `test_restore_rejects_invalid_files` |
| 26 | Persistensi setelah restart | `test_database_persistence.py::test_data_persists_after_restart` |

Tambahan: integritas skema (15 tabel, FK, PK integer), migrasi idempoten / berhasil / rollback saat gagal, rollback transaksi, konsistensi data demo (total tagihan = jumlah item, stok = jumlah mutasi, tanpa stok negatif), dan semua halaman GUI dapat dibuka untuk setiap role.

## Batas pengujian (jujur)
- Tes GUI berjalan di mode `offscreen` (tanpa layar fisik): memverifikasi halaman terbuka, tombol/formulir menyimpan ke SQLite, dan tampilan diperiksa lewat tangkapan layar. Dialog pesan di-*patch* agar tidak memblokir; dialog pemilih berkas (simpan PDF/CSV) disimulasikan.
- Aplikasi belum diuji pada Windows/macOS fisik; rendering font dapat sedikit berbeda (font Inter dipakai bila terpasang, selain itu font sans-serif sistem).
- Tidak ada pengujian beban/konkurensi; aplikasi dirancang untuk penggunaan lokal satu pengguna.
