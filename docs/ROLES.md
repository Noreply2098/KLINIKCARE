# Role dan Hak Akses

Hak akses diperiksa di **lapisan service pada setiap operasi** (`core/permissions.py` + pemeriksaan kepemilikan data), bukan hanya dengan menyembunyikan menu. Tes `tests/test_permissions.py` memanggil service langsung dengan akun yang tidak berwenang dan memastikan `PermissionDenied`.

| Fitur | Admin | Resepsionis | Dokter |
|---|:--:|:--:|:--:|
| Dashboard (isi berbeda per role) | ✔ | ✔ (administrasi) | ✔ (dokter) |
| Manajemen pengguna / akun | ✔ | – | – |
| Data pasien (tambah/ubah/nonaktif) | ✔ | ✔ | – |
| Pasien yang ditugaskan (hanya baca) | – | – | ✔ (hanya pasien yang pernah ditugaskan kepadanya) |
| Data dokter | ✔ | – | – |
| Jadwal dokter | ✔ kelola | ✔ lihat | ✔ jadwal sendiri |
| Pendaftaran & pembatalan kunjungan | ✔ | ✔ | – |
| Antrean | ✔ semua | ✔ semua | ✔ hanya antrean sendiri |
| Pemeriksaan & rekam medis (isi/ubah) | – | – | ✔ hanya kunjungan miliknya |
| Rekam medis (lihat) | ✔ hanya baca | – (diagnosis tidak terlihat) | ✔ hanya miliknya |
| Resep (buat) | – | – | ✔ |
| Obat: data & stok | ✔ kelola | ✔ lihat | ✔ lihat |
| Penyerahan obat | – | ✔ | – |
| Tagihan & pembayaran, bukti PDF | – | ✔ | – |
| Laporan + ekspor CSV/PDF | ✔ | – | – |
| Pengaturan, backup, pemulihan, audit log | ✔ | – | – |
| Ubah password sendiri | ✔ | ✔ | ✔ |

## Keputusan desain
- Resepsionis tidak dapat mengubah diagnosis maupun catatan medis (`exam_service` hanya untuk dokter pemilik kunjungan).
- Admin tidak memiliki hak pembayaran/penyerahan obat; ia melihat pendapatan melalui dashboard dan laporan.
- Sesi diverifikasi ulang dari database pada setiap perpindahan halaman: akun yang dinonaktifkan atau database yang dipulihkan otomatis mengeluarkan pengguna.
- Akun nonaktif tidak dapat login. Admin aktif terakhir tidak dapat dinonaktifkan atau diubah rolenya.
- Perubahan penting (pasien, dokter, jadwal, rekam medis, obat/stok, penyerahan, pembayaran, pengaturan, backup/restore, login) dicatat di `audit_logs`; password tidak pernah ditulis ke log.
