"""Skema database dan mekanisme migrasi berbasis PRAGMA user_version.

Menambah perubahan struktur: tambahkan entri baru pada MIGRATIONS (versi berikutnya).
Migrasi hanya dijalankan sekali dan tidak pernah menghapus data lama.
"""
import sqlite3

SCHEMA_V1 = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (length(trim(username)) >= 3),
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL CHECK (length(trim(full_name)) > 0),
    role TEXT NOT NULL CHECK (role IN ('admin','receptionist','doctor')),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    last_login TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE patients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    medical_record_no TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL CHECK (length(trim(full_name)) > 0),
    gender TEXT NOT NULL CHECK (gender IN ('L','P')),
    birth_date TEXT NOT NULL,
    phone TEXT NOT NULL,
    address TEXT NOT NULL,
    blood_type TEXT CHECK (blood_type IS NULL OR blood_type IN ('A','B','AB','O')),
    allergies TEXT,
    emergency_contact TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX idx_patients_name ON patients(full_name COLLATE NOCASE);
CREATE INDEX idx_patients_phone ON patients(phone);

CREATE TABLE doctors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER UNIQUE REFERENCES users(id),
    full_name TEXT NOT NULL CHECK (length(trim(full_name)) > 0),
    specialization TEXT NOT NULL,
    license_no TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX idx_doctors_name ON doctors(full_name COLLATE NOCASE);

CREATE TABLE schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id INTEGER NOT NULL REFERENCES doctors(id),
    day_of_week INTEGER NOT NULL CHECK (day_of_week BETWEEN 0 AND 6),
    start_time TEXT NOT NULL CHECK (start_time GLOB '[0-2][0-9]:[0-5][0-9]'),
    end_time TEXT NOT NULL CHECK (end_time GLOB '[0-2][0-9]:[0-5][0-9]'),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (start_time < end_time)
);
CREATE INDEX idx_schedules_doctor_day ON schedules(doctor_id, day_of_week);

CREATE TABLE visits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    doctor_id INTEGER NOT NULL REFERENCES doctors(id),
    visit_date TEXT NOT NULL,
    queue_no INTEGER NOT NULL CHECK (queue_no > 0),
    complaint TEXT NOT NULL CHECK (length(trim(complaint)) > 0),
    status TEXT NOT NULL DEFAULT 'waiting'
        CHECK (status IN ('waiting','in_progress','examined','completed','cancelled')),
    cancel_reason TEXT,
    created_by INTEGER REFERENCES users(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (doctor_id, visit_date, queue_no)
);
CREATE INDEX idx_visits_date ON visits(visit_date);
CREATE INDEX idx_visits_patient ON visits(patient_id);
CREATE INDEX idx_visits_doctor_date ON visits(doctor_id, visit_date);

CREATE TABLE medical_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    visit_id INTEGER NOT NULL UNIQUE REFERENCES visits(id),
    complaint TEXT,
    systolic INTEGER CHECK (systolic IS NULL OR systolic BETWEEN 50 AND 300),
    diastolic INTEGER CHECK (diastolic IS NULL OR diastolic BETWEEN 30 AND 200),
    temperature REAL CHECK (temperature IS NULL OR temperature BETWEEN 30 AND 45),
    weight_kg REAL CHECK (weight_kg IS NULL OR weight_kg BETWEEN 1 AND 400),
    height_cm REAL CHECK (height_cm IS NULL OR height_cm BETWEEN 30 AND 260),
    diagnosis TEXT NOT NULL DEFAULT '',
    procedure_name TEXT,
    procedure_fee INTEGER NOT NULL DEFAULT 0 CHECK (procedure_fee >= 0),
    doctor_notes TEXT,
    is_final INTEGER NOT NULL DEFAULT 0 CHECK (is_final IN (0,1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    updated_by INTEGER REFERENCES users(id),
    CHECK (is_final = 0 OR length(trim(diagnosis)) > 0)
);

CREATE TABLE medicines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    category TEXT NOT NULL,
    unit TEXT NOT NULL,
    price INTEGER NOT NULL CHECK (price >= 0),
    stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0),
    min_stock INTEGER NOT NULL DEFAULT 0 CHECK (min_stock >= 0),
    expiry_date TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX idx_medicines_name ON medicines(name COLLATE NOCASE);
CREATE INDEX idx_medicines_expiry ON medicines(expiry_date);

CREATE TABLE medicine_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    medicine_id INTEGER NOT NULL REFERENCES medicines(id),
    movement_type TEXT NOT NULL CHECK (movement_type IN ('in','out')),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    stock_before INTEGER NOT NULL CHECK (stock_before >= 0),
    stock_after INTEGER NOT NULL CHECK (stock_after >= 0),
    reference_type TEXT,
    reference_id INTEGER,
    note TEXT,
    created_by INTEGER REFERENCES users(id),
    created_at TEXT NOT NULL
);
CREATE INDEX idx_movements_medicine ON medicine_movements(medicine_id, created_at);
CREATE INDEX idx_movements_ref ON medicine_movements(reference_type, reference_id);

CREATE TABLE prescriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    visit_id INTEGER NOT NULL REFERENCES visits(id),
    medical_record_id INTEGER NOT NULL REFERENCES medical_records(id),
    doctor_id INTEGER NOT NULL REFERENCES doctors(id),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','partially_dispensed','dispensed')),
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX idx_prescriptions_visit ON prescriptions(visit_id);
CREATE INDEX idx_prescriptions_status ON prescriptions(status);

CREATE TABLE prescription_details (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prescription_id INTEGER NOT NULL REFERENCES prescriptions(id),
    medicine_id INTEGER NOT NULL REFERENCES medicines(id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    dispensed_qty INTEGER NOT NULL DEFAULT 0 CHECK (dispensed_qty >= 0),
    dosage TEXT NOT NULL,
    instructions TEXT NOT NULL,
    CHECK (dispensed_qty <= quantity)
);
CREATE INDEX idx_rxdetails_rx ON prescription_details(prescription_id);

CREATE TABLE invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_no TEXT NOT NULL UNIQUE,
    visit_id INTEGER NOT NULL UNIQUE REFERENCES visits(id),
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    total_amount INTEGER NOT NULL DEFAULT 0 CHECK (total_amount >= 0),
    paid_amount INTEGER NOT NULL DEFAULT 0 CHECK (paid_amount >= 0),
    status TEXT NOT NULL DEFAULT 'unpaid' CHECK (status IN ('unpaid','partial','paid')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (paid_amount <= total_amount)
);
CREATE INDEX idx_invoices_status ON invoices(status);
CREATE INDEX idx_invoices_patient ON invoices(patient_id);

CREATE TABLE invoice_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL REFERENCES invoices(id),
    item_type TEXT NOT NULL CHECK (item_type IN ('consultation','procedure','medicine')),
    description TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price INTEGER NOT NULL CHECK (unit_price >= 0),
    subtotal INTEGER NOT NULL CHECK (subtotal = quantity * unit_price),
    reference_id INTEGER,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_invoice_items_invoice ON invoice_items(invoice_id);

CREATE TABLE payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payment_no TEXT NOT NULL UNIQUE,
    invoice_id INTEGER NOT NULL REFERENCES invoices(id),
    amount INTEGER NOT NULL CHECK (amount > 0),
    method TEXT NOT NULL CHECK (method IN ('cash','transfer','qris')),
    reference_no TEXT,
    note TEXT,
    paid_at TEXT NOT NULL,
    received_by INTEGER REFERENCES users(id)
);
CREATE INDEX idx_payments_invoice ON payments(invoice_id);
CREATE INDEX idx_payments_paid_at ON payments(paid_at);

CREATE TABLE audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id),
    username TEXT,
    action TEXT NOT NULL,
    entity TEXT NOT NULL,
    entity_id INTEGER,
    detail TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_audit_created ON audit_logs(created_at);
CREATE INDEX idx_audit_entity ON audit_logs(entity, entity_id);

CREATE TABLE clinic_settings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL UNIQUE,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

# Versi -> skrip SQL. Tambahkan versi baru di sini untuk perubahan struktur berikutnya.
MIGRATIONS = {1: SCHEMA_V1}

LATEST_VERSION = max(MIGRATIONS)


def get_version(conn: sqlite3.Connection) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


def migrate(conn: sqlite3.Connection) -> int:
    """Jalankan migrasi yang belum diterapkan. Aman dipanggil berulang kali."""
    current = get_version(conn)
    for version in sorted(MIGRATIONS):
        if version <= current:
            continue
        script = f"BEGIN;\n{MIGRATIONS[version]}\nPRAGMA user_version = {version};\nCOMMIT;"
        try:
            conn.executescript(script)
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        conn.execute("PRAGMA foreign_keys = ON")
    return get_version(conn)
