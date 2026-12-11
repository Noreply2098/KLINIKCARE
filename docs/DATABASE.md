# Dokumentasi Struktur Database KlinikCare

SQLite, 15 tabel utama, foreign key aktif (`PRAGMA foreign_keys=ON` pada setiap koneksi). Versi skema dikelola dengan `PRAGMA user_version` (lihat `database/schema.py`); migrasi baru cukup ditambahkan sebagai entri `MIGRATIONS[n]` dan hanya dijalankan sekali tanpa menghapus data.

Ketentuan: primary key INTEGER, nominal uang INTEGER (Rupiah), tanggal/waktu ISO 8601 (`YYYY-MM-DD`, `YYYY-MM-DDTHH:MM:SS`, zona Asia/Jakarta), semua query memakai parameter (parameterized SQL).

## Relasi utama

```
users 1-0..1 doctors 1-* schedules
patients 1-* visits *-1 doctors
visits 1-0..1 medical_records
visits 1-* prescriptions (dari medical_records) 1-* prescription_details *-1 medicines
visits 1-0..1 invoices 1-* invoice_items
invoices 1-* payments
medicines 1-* medicine_movements
users 1-* audit_logs, clinic_settings (key-value)
```

## users

Akun pengguna (admin, resepsionis, dokter). Password disimpan sebagai hash Argon2id.

| Kolom | Tipe | Keterangan |
|---|---|---|
| id | INTEGER | PK |
| username | TEXT | NOT NULL |
| password_hash | TEXT | NOT NULL |
| full_name | TEXT | NOT NULL |
| role | TEXT | NOT NULL |
| is_active | INTEGER | NOT NULL, default 1 |
| last_login | TEXT |  |
| created_at | TEXT | NOT NULL |
| updated_at | TEXT | NOT NULL |

Batasan (CHECK/UNIQUE):

- `username TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (length(trim(username)) >= 3)`
- `full_name TEXT NOT NULL CHECK (length(trim(full_name)) > 0)`
- `role TEXT NOT NULL CHECK (role IN ('admin','receptionist','doctor'))`
- `is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))`

## patients

Data pasien. Nomor rekam medis (RM-000001, ...) otomatis dan unik.

| Kolom | Tipe | Keterangan |
|---|---|---|
| id | INTEGER | PK |
| medical_record_no | TEXT | NOT NULL |
| full_name | TEXT | NOT NULL |
| gender | TEXT | NOT NULL |
| birth_date | TEXT | NOT NULL |
| phone | TEXT | NOT NULL |
| address | TEXT | NOT NULL |
| blood_type | TEXT |  |
| allergies | TEXT |  |
| emergency_contact | TEXT |  |
| is_active | INTEGER | NOT NULL, default 1 |
| created_at | TEXT | NOT NULL |
| updated_at | TEXT | NOT NULL |

Batasan (CHECK/UNIQUE):

- `medical_record_no TEXT NOT NULL UNIQUE`
- `full_name TEXT NOT NULL CHECK (length(trim(full_name)) > 0)`
- `gender TEXT NOT NULL CHECK (gender IN ('L','P'))`
- `blood_type TEXT CHECK (blood_type IS NULL OR blood_type IN ('A','B','AB','O'))`
- `is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))`

Indeks: `idx_patients_phone`, `idx_patients_name`

## doctors

Data dokter; user_id menautkan ke akun login dokter.

| Kolom | Tipe | Keterangan |
|---|---|---|
| id | INTEGER | PK |
| user_id | INTEGER | FK -> users.id |
| full_name | TEXT | NOT NULL |
| specialization | TEXT | NOT NULL |
| license_no | TEXT | NOT NULL |
| phone | TEXT | NOT NULL |
| is_active | INTEGER | NOT NULL, default 1 |
| created_at | TEXT | NOT NULL |
| updated_at | TEXT | NOT NULL |

Batasan (CHECK/UNIQUE):

- `user_id INTEGER UNIQUE REFERENCES users(id)`
- `full_name TEXT NOT NULL CHECK (length(trim(full_name)) > 0)`
- `license_no TEXT NOT NULL UNIQUE`
- `is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))`

Indeks: `idx_doctors_name`

## schedules

Jadwal praktik mingguan dokter (0=Senin ... 6=Minggu). Tidak boleh bertabrakan untuk dokter dan hari yang sama.

| Kolom | Tipe | Keterangan |
|---|---|---|
| id | INTEGER | PK |
| doctor_id | INTEGER | NOT NULL, FK -> doctors.id |
| day_of_week | INTEGER | NOT NULL |
| start_time | TEXT | NOT NULL |
| end_time | TEXT | NOT NULL |
| is_active | INTEGER | NOT NULL, default 1 |
| created_at | TEXT | NOT NULL |
| updated_at | TEXT | NOT NULL |

Batasan (CHECK/UNIQUE):

- `day_of_week INTEGER NOT NULL CHECK (day_of_week BETWEEN 0 AND 6)`
- `start_time TEXT NOT NULL CHECK (start_time GLOB '[0-2][0-9]:[0-5][0-9]')`
- `end_time TEXT NOT NULL CHECK (end_time GLOB '[0-2][0-9]:[0-5][0-9]')`
- `is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))`
- `CHECK (start_time < end_time)`

Indeks: `idx_schedules_doctor_day`

## visits

Kunjungan/pendaftaran. Antrean unik per dokter dan tanggal. Status: waiting, in_progress, examined, completed, cancelled.

| Kolom | Tipe | Keterangan |
|---|---|---|
| id | INTEGER | PK |
| patient_id | INTEGER | NOT NULL, FK -> patients.id |
| doctor_id | INTEGER | NOT NULL, FK -> doctors.id |
| visit_date | TEXT | NOT NULL |
| queue_no | INTEGER | NOT NULL |
| complaint | TEXT | NOT NULL |
| status | TEXT | NOT NULL, default 'waiting' |
| cancel_reason | TEXT |  |
| created_by | INTEGER | FK -> users.id |
| created_at | TEXT | NOT NULL |
| updated_at | TEXT | NOT NULL |

Batasan (CHECK/UNIQUE):

- `queue_no INTEGER NOT NULL CHECK (queue_no > 0)`
- `complaint TEXT NOT NULL CHECK (length(trim(complaint)) > 0)`
- `CHECK (status IN ('waiting','in_progress','examined','completed','cancelled'))`
- `UNIQUE (doctor_id, visit_date, queue_no)`

Indeks: `idx_visits_doctor_date`, `idx_visits_patient`, `idx_visits_date`

## medical_records

Rekam medis satu kunjungan (tanda vital, diagnosis, tindakan, catatan). is_final=1 hanya jika diagnosis terisi.

| Kolom | Tipe | Keterangan |
|---|---|---|
| id | INTEGER | PK |
| visit_id | INTEGER | NOT NULL, FK -> visits.id |
| complaint | TEXT |  |
| systolic | INTEGER |  |
| diastolic | INTEGER |  |
| temperature | REAL |  |
| weight_kg | REAL |  |
| height_cm | REAL |  |
| diagnosis | TEXT | NOT NULL, default '' |
| procedure_name | TEXT |  |
| procedure_fee | INTEGER | NOT NULL, default 0 |
| doctor_notes | TEXT |  |
| is_final | INTEGER | NOT NULL, default 0 |
| created_at | TEXT | NOT NULL |
| updated_at | TEXT | NOT NULL |
| updated_by | INTEGER | FK -> users.id |

Batasan (CHECK/UNIQUE):

- `visit_id INTEGER NOT NULL UNIQUE REFERENCES visits(id)`
- `systolic INTEGER CHECK (systolic IS NULL OR systolic BETWEEN 50 AND 300)`
- `diastolic INTEGER CHECK (diastolic IS NULL OR diastolic BETWEEN 30 AND 200)`
- `temperature REAL CHECK (temperature IS NULL OR temperature BETWEEN 30 AND 45)`
- `weight_kg REAL CHECK (weight_kg IS NULL OR weight_kg BETWEEN 1 AND 400)`
- `height_cm REAL CHECK (height_cm IS NULL OR height_cm BETWEEN 30 AND 260)`
- `procedure_fee INTEGER NOT NULL DEFAULT 0 CHECK (procedure_fee >= 0)`
- `is_final INTEGER NOT NULL DEFAULT 0 CHECK (is_final IN (0,1))`
- `CHECK (is_final = 0 OR length(trim(diagnosis)) > 0)`

## medicines

Master obat, harga, stok, stok minimum, kedaluwarsa. Stok tidak boleh negatif (CHECK).

| Kolom | Tipe | Keterangan |
|---|---|---|
| id | INTEGER | PK |
| code | TEXT | NOT NULL |
| name | TEXT | NOT NULL |
| category | TEXT | NOT NULL |
| unit | TEXT | NOT NULL |
| price | INTEGER | NOT NULL |
| stock | INTEGER | NOT NULL, default 0 |
| min_stock | INTEGER | NOT NULL, default 0 |
| expiry_date | TEXT |  |
| is_active | INTEGER | NOT NULL, default 1 |
| created_at | TEXT | NOT NULL |
| updated_at | TEXT | NOT NULL |

Batasan (CHECK/UNIQUE):

- `code TEXT NOT NULL UNIQUE COLLATE NOCASE`
- `name TEXT NOT NULL CHECK (length(trim(name)) > 0)`
- `price INTEGER NOT NULL CHECK (price >= 0)`
- `stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0)`
- `min_stock INTEGER NOT NULL DEFAULT 0 CHECK (min_stock >= 0)`
- `is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))`

Indeks: `idx_medicines_expiry`, `idx_medicines_name`

## medicine_movements

Riwayat stok masuk/keluar; juga menjadi riwayat penyerahan obat (reference_type='prescription_detail').

| Kolom | Tipe | Keterangan |
|---|---|---|
| id | INTEGER | PK |
| medicine_id | INTEGER | NOT NULL, FK -> medicines.id |
| movement_type | TEXT | NOT NULL |
| quantity | INTEGER | NOT NULL |
| stock_before | INTEGER | NOT NULL |
| stock_after | INTEGER | NOT NULL |
| reference_type | TEXT |  |
| reference_id | INTEGER |  |
| note | TEXT |  |
| created_by | INTEGER | FK -> users.id |
| created_at | TEXT | NOT NULL |

Batasan (CHECK/UNIQUE):

- `movement_type TEXT NOT NULL CHECK (movement_type IN ('in','out'))`
- `quantity INTEGER NOT NULL CHECK (quantity > 0)`
- `stock_before INTEGER NOT NULL CHECK (stock_before >= 0)`
- `stock_after INTEGER NOT NULL CHECK (stock_after >= 0)`

Indeks: `idx_movements_ref`, `idx_movements_medicine`

## prescriptions

Resep dari pemeriksaan. Status: pending, partially_dispensed, dispensed.

| Kolom | Tipe | Keterangan |
|---|---|---|
| id | INTEGER | PK |
| visit_id | INTEGER | NOT NULL, FK -> visits.id |
| medical_record_id | INTEGER | NOT NULL, FK -> medical_records.id |
| doctor_id | INTEGER | NOT NULL, FK -> doctors.id |
| status | TEXT | NOT NULL, default 'pending' |
| notes | TEXT |  |
| created_at | TEXT | NOT NULL |
| updated_at | TEXT | NOT NULL |

Batasan (CHECK/UNIQUE):

- `status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','partially_dispensed','dispensed'))`

Indeks: `idx_prescriptions_status`, `idx_prescriptions_visit`

## prescription_details

Item resep: jumlah, dosis, aturan pakai, dan jumlah yang sudah diserahkan.

| Kolom | Tipe | Keterangan |
|---|---|---|
| id | INTEGER | PK |
| prescription_id | INTEGER | NOT NULL, FK -> prescriptions.id |
| medicine_id | INTEGER | NOT NULL, FK -> medicines.id |
| quantity | INTEGER | NOT NULL |
| dispensed_qty | INTEGER | NOT NULL, default 0 |
| dosage | TEXT | NOT NULL |
| instructions | TEXT | NOT NULL |

Batasan (CHECK/UNIQUE):

- `quantity INTEGER NOT NULL CHECK (quantity > 0)`
- `dispensed_qty INTEGER NOT NULL DEFAULT 0 CHECK (dispensed_qty >= 0)`
- `CHECK (dispensed_qty <= quantity)`

Indeks: `idx_rxdetails_rx`

## invoices

Tagihan per kunjungan (1 kunjungan = 1 tagihan). Status: unpaid, partial, paid. paid_amount <= total_amount.

| Kolom | Tipe | Keterangan |
|---|---|---|
| id | INTEGER | PK |
| invoice_no | TEXT | NOT NULL |
| visit_id | INTEGER | NOT NULL, FK -> visits.id |
| patient_id | INTEGER | NOT NULL, FK -> patients.id |
| total_amount | INTEGER | NOT NULL, default 0 |
| paid_amount | INTEGER | NOT NULL, default 0 |
| status | TEXT | NOT NULL, default 'unpaid' |
| created_at | TEXT | NOT NULL |
| updated_at | TEXT | NOT NULL |

Batasan (CHECK/UNIQUE):

- `invoice_no TEXT NOT NULL UNIQUE`
- `visit_id INTEGER NOT NULL UNIQUE REFERENCES visits(id)`
- `total_amount INTEGER NOT NULL DEFAULT 0 CHECK (total_amount >= 0)`
- `paid_amount INTEGER NOT NULL DEFAULT 0 CHECK (paid_amount >= 0)`
- `status TEXT NOT NULL DEFAULT 'unpaid' CHECK (status IN ('unpaid','partial','paid'))`
- `CHECK (paid_amount <= total_amount)`

Indeks: `idx_invoices_patient`, `idx_invoices_status`

## invoice_items

Rincian tagihan (konsultasi, tindakan, obat) dengan harga snapshot. subtotal = jumlah x harga.

| Kolom | Tipe | Keterangan |
|---|---|---|
| id | INTEGER | PK |
| invoice_id | INTEGER | NOT NULL, FK -> invoices.id |
| item_type | TEXT | NOT NULL |
| description | TEXT | NOT NULL |
| quantity | INTEGER | NOT NULL |
| unit_price | INTEGER | NOT NULL |
| subtotal | INTEGER | NOT NULL |
| reference_id | INTEGER |  |
| created_at | TEXT | NOT NULL |

Batasan (CHECK/UNIQUE):

- `item_type TEXT NOT NULL CHECK (item_type IN ('consultation','procedure','medicine'))`
- `quantity INTEGER NOT NULL CHECK (quantity > 0)`
- `unit_price INTEGER NOT NULL CHECK (unit_price >= 0)`
- `subtotal INTEGER NOT NULL CHECK (subtotal = quantity * unit_price)`

Indeks: `idx_invoice_items_invoice`

## payments

Transaksi pembayaran (cash, transfer, qris). Pembayaran sebagian diperbolehkan.

| Kolom | Tipe | Keterangan |
|---|---|---|
| id | INTEGER | PK |
| payment_no | TEXT | NOT NULL |
| invoice_id | INTEGER | NOT NULL, FK -> invoices.id |
| amount | INTEGER | NOT NULL |
| method | TEXT | NOT NULL |
| reference_no | TEXT |  |
| note | TEXT |  |
| paid_at | TEXT | NOT NULL |
| received_by | INTEGER | FK -> users.id |

Batasan (CHECK/UNIQUE):

- `payment_no TEXT NOT NULL UNIQUE`
- `amount INTEGER NOT NULL CHECK (amount > 0)`
- `method TEXT NOT NULL CHECK (method IN ('cash','transfer','qris'))`

Indeks: `idx_payments_paid_at`, `idx_payments_invoice`

## audit_logs

Catatan aktivitas penting (login, perubahan data, pembayaran, backup/restore).

| Kolom | Tipe | Keterangan |
|---|---|---|
| id | INTEGER | PK |
| user_id | INTEGER | FK -> users.id |
| username | TEXT |  |
| action | TEXT | NOT NULL |
| entity | TEXT | NOT NULL |
| entity_id | INTEGER |  |
| detail | TEXT |  |
| created_at | TEXT | NOT NULL |

Indeks: `idx_audit_entity`, `idx_audit_created`

## clinic_settings

Pengaturan klinik (key-value): identitas, tarif konsultasi, stok minimum default, hari peringatan kedaluwarsa.

| Kolom | Tipe | Keterangan |
|---|---|---|
| id | INTEGER | PK |
| key | TEXT | NOT NULL |
| value | TEXT | NOT NULL |
| updated_at | TEXT | NOT NULL |

Batasan (CHECK/UNIQUE):

- `key TEXT NOT NULL UNIQUE`
