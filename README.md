# KlinikCare - Sistem Informasi Manajemen Klinik Umum

Aplikasi **desktop** (GUI Python **PySide6/Qt**) dengan database **SQLite** untuk klinik umum rawat jalan.
Proyek tugas kuliah; seluruh data demo bersifat **fiktif**. Antarmuka berbahasa Indonesia, zona waktu Asia/Jakarta, mata uang Rupiah.

Fitur: autentikasi (Argon2) + role-based access (Admin, Resepsionis, Dokter), dashboard per role, pasien, dokter, jadwal,
pendaftaran & antrean, pemeriksaan & rekam medis, obat & stok, resep & penyerahan (termasuk sebagian), tagihan & pembayaran
(tunai/transfer/QRIS, sebagian/lunas, bukti PDF), laporan (CSV/PDF), pengaturan, backup/pemulihan database, audit log.

## Instalasi

Butuh **Python 3.10+** (diuji pada 3.12).

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate        macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
```

## Menjalankan

```bash
python app.py
```

Pada peluncuran pertama database `data/klinikcare.db` dibuat/dimigrasi otomatis. Paket ini sudah menyertakan database demo; bila file
tersebut dihapus, aplikasi membuatnya kembali beserta data demo. Data yang sudah ada **tidak pernah dihapus atau ditimpa** saat aplikasi dijalankan.
Untuk memakai lokasi lain: `KLINIKCARE_DB=/path/klinik.db python app.py`.

## Kredensial demo (fiktif)

| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `Admin#2026` |
| Resepsionis | `resepsionis` | `Resepsi#2026` |
| Dokter (umum) | `dr.andi` | `Dokter#2026` |
| Dokter (anak) | `dr.sari` | `Dokter#2026` |

Segera ganti password lewat menu **Akun Saya** bila dipakai di luar demo. Password bawaan dapat diubah sebelum database pertama kali dibuat
dengan variabel lingkungan `KLINIKCARE_ADMIN_PASSWORD`, `KLINIKCARE_RECEPTIONIST_PASSWORD`, `KLINIKCARE_DOCTOR_PASSWORD`.

Data demo: 24 pasien, 12 obat (termasuk contoh stok menipis, hampir/sudah kedaluwarsa), jadwal 2 dokter, ±80 kunjungan 14 hari terakhir
dan hari ini (berbagai status), resep, penyerahan obat, tagihan lunas/sebagian/belum dibayar, pembayaran tunai/transfer/QRIS.
Tanggal data demo dibuat relatif terhadap hari pertama database dibuat.

## Alur singkat untuk demonstrasi

1. **Resepsionis** → *Pendaftaran & Antrean* → daftarkan pasien (lama/baru) ke dokter pada tanggal praktik → nomor antrean otomatis.
2. **Dokter** → *Antrean Saya* → *Mulai Pemeriksaan* → isi tanda vital, diagnosis, tindakan → buat resep → *Selesaikan Pemeriksaan* (tagihan otomatis).
3. **Resepsionis** → *Penyerahan Obat* (penuh/sebagian; stok baru berkurang di sini, harga disimpan sebagai snapshot) → *Pembayaran* (tunai/transfer/QRIS, cetak bukti PDF).
4. **Admin** → *Dashboard*, *Laporan* (filter tanggal/dokter, ekspor CSV/PDF), *Pengaturan* (identitas, tarif, backup, pemulihan, audit log).

## Struktur proyek

```
app.py  config.py  requirements.txt  README.md  pytest.ini
database/      connection.py (koneksi, transaksi), schema.py (skema + migrasi), seed.py (data demo)
core/          errors, security (Argon2), permissions (RBAC), schemas (validasi Pydantic)
repositories/  akses SQL (parameterized) per tabel
services/      aturan bisnis, transaksi, otorisasi, audit, laporan, backup
modules/       halaman GUI (login, dashboard, pasien, dokter, jadwal, pendaftaran, pemeriksaan, obat, penyerahan, pembayaran, laporan, pengguna, pengaturan, akun)
components/    tema (QSS), ikon Lucide, tabel/form/grafik/dialog bersama
utils/         waktu Asia/Jakarta, format Rupiah, PDF (ReportLab)
assets/        ikon Lucide (SVG)         data/   database SQLite + backups/
tests/         Pytest (139 tes)          docs/   dokumentasi          samples/ contoh PDF & CSV
```

Pemisahan: UI (`modules`, `components`) hanya memanggil `services`; `services` memegang aturan bisnis, transaksi, dan otorisasi;
`repositories` hanya SQL; validasi di `core/schemas.py`.

## Aturan bisnis penting (ringkas)

- No. rekam medis otomatis & unik (`RM-000001`); antrean per dokter+tanggal (nomor dibatalkan tidak dipakai ulang).
- Jadwal dokter tidak boleh bertabrakan; pendaftaran divalidasi terhadap jadwal, tanggal, dokter/pasien aktif, dan duplikasi.
- Pemeriksaan wajib diagnosis sebelum diselesaikan; resep harus berasal dari pemeriksaan; dokter hanya mengakses kunjungannya sendiri.
- Stok hanya berkurang saat obat diserahkan, tidak pernah negatif, dan tidak melebihi sisa resep; obat kedaluwarsa tidak dapat diserahkan.
- Tagihan = jumlah rincian item (harga obat = snapshot saat penyerahan); pembayaran tidak boleh melebihi sisa; tagihan lunas menolak pembayaran baru.
- Status kunjungan dan tagihan terpisah. Kunjungan menjadi *completed* bila tagihan lunas **dan** semua resep sudah diserahkan.
  Bila obat diserahkan setelah tagihan lunas, tagihan bertambah dan kembali berstatus *sebagian* sampai dilunasi.
- Data historis tidak dihapus lewat UI (hanya dinonaktifkan/dibatalkan); koreksi rekam medis dan perubahan penting tercatat di audit log.

## Pengujian

```bash
python -m pytest
```

139 tes (layanan, hak akses, transaksi, laporan, backup/restore, persistensi, dan GUI offscreen) memakai database sementara.
Rincian: [docs/TESTING.md](docs/TESTING.md). Dokumentasi lain: [docs/DATABASE.md](docs/DATABASE.md), [docs/ROLES.md](docs/ROLES.md).

## Keamanan

Password di-hash Argon2id; seluruh SQL berparameter; input divalidasi (Pydantic + CHECK/UNIQUE/FK di database); otorisasi di setiap operasi service;
password tidak masuk log; backup memakai SQLite backup API; tidak ada secret di source code (kredensial demo hanya untuk akun fiktif dan dapat diganti lewat variabel lingkungan).

## Catatan

- Font **Inter** dipakai bila terpasang; jika tidak, aplikasi memakai font sans-serif sistem.
- Tidak ada integrasi payment gateway (sesuai PRD): transfer/QRIS dicatat manual dengan nomor referensi.
- Aplikasi dirancang untuk penggunaan lokal satu pengguna pada satu waktu.
