"""Skema, migrasi, integritas, dan persistensi data setelah aplikasi dimulai ulang."""
import sqlite3

import pytest

from database import schema
from database.connection import connect, transaction
from database.seed import init_database
from services import auth_service, patient_service
from tests.conftest import PATIENT

EXPECTED = {"users", "patients", "doctors", "schedules", "visits", "medical_records", "medicines", "medicine_movements", "prescriptions",
            "prescription_details", "invoices", "invoice_items", "payments", "audit_logs", "clinic_settings"}


def test_schema_has_15_tables_and_fk_enabled(conn):
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    assert tables == EXPECTED and len(tables) == 15
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert schema.get_version(conn) == schema.LATEST_VERSION


def test_foreign_keys_enforced(conn, world):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO visits (patient_id,doctor_id,visit_date,queue_no,complaint,created_at,updated_at) "
                     "VALUES (999,999,'2026-01-01',1,'x','2026-01-01T00:00:00','2026-01-01T00:00:00')")


def test_primary_keys_are_integer(conn):
    for t in EXPECTED:
        pk = [r for r in conn.execute(f"PRAGMA table_info({t})") if r["pk"]]
        assert len(pk) == 1 and pk[0]["type"] == "INTEGER", t


def test_migration_is_idempotent_and_keeps_data(tmp_path):
    c = init_database(tmp_path / "m.db", demo=False)
    with transaction(c):
        c.execute("INSERT INTO clinic_settings (key,value,updated_at) VALUES ('catatan','tetap ada','2026-01-01T00:00:00')")
    assert schema.migrate(c) == schema.LATEST_VERSION                          # dijalankan ulang: tidak ada perubahan
    c.close()
    c2 = init_database(tmp_path / "m.db", demo=False)
    assert c2.execute("SELECT value FROM clinic_settings WHERE key='catatan'").fetchone()[0] == "tetap ada"


def test_future_migration_applies_without_losing_data(tmp_path, monkeypatch):
    c = init_database(tmp_path / "m2.db", demo=False)
    with transaction(c):
        c.execute("INSERT INTO clinic_settings (key,value,updated_at) VALUES ('a','1','2026-01-01T00:00:00')")
    monkeypatch.setitem(schema.MIGRATIONS, 2, "ALTER TABLE patients ADD COLUMN occupation TEXT;")
    assert schema.migrate(c) == 2
    assert c.execute("SELECT value FROM clinic_settings WHERE key='a'").fetchone()[0] == "1"
    assert "occupation" in [r["name"] for r in c.execute("PRAGMA table_info(patients)")]


def test_failed_migration_rolls_back(tmp_path, monkeypatch):
    c = init_database(tmp_path / "m3.db", demo=False)
    monkeypatch.setitem(schema.MIGRATIONS, 2, "ALTER TABLE patients ADD COLUMN x TEXT; THIS IS NOT SQL;")
    with pytest.raises(Exception):
        schema.migrate(c)
    assert schema.get_version(c) == 1
    assert "x" not in [r["name"] for r in c.execute("PRAGMA table_info(patients)")]


def test_transaction_rollback(conn, world):
    with pytest.raises(RuntimeError):
        with transaction(conn):
            conn.execute("INSERT INTO clinic_settings (key,value,updated_at) VALUES ('tmp','1','2026-01-01T00:00:00')")
            raise RuntimeError("gagal")
    assert conn.execute("SELECT COUNT(*) FROM clinic_settings WHERE key='tmp'").fetchone()[0] == 0


def test_data_persists_after_restart(tmp_path):
    path = tmp_path / "persist.db"
    c = init_database(path, demo=True)
    patients = c.execute("SELECT COUNT(*) FROM patients").fetchone()[0]
    visits = c.execute("SELECT COUNT(*) FROM visits").fetchone()[0]
    admin = auth_service.login(c, "admin", "Admin#2026")
    pid = patient_service.create_patient(c, admin, **PATIENT)
    c.close()
    # "restart": proses/koneksi baru, init_database dipanggil lagi
    c2 = init_database(path, demo=True)
    assert c2.execute("SELECT COUNT(*) FROM patients").fetchone()[0] == patients + 1
    assert c2.execute("SELECT COUNT(*) FROM visits").fetchone()[0] == visits
    assert c2.execute("SELECT full_name FROM patients WHERE id=?", (pid,)).fetchone()[0] == PATIENT["full_name"]
    assert c2.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 4          # seed tidak dijalankan ulang
    c2.close()
    c3 = connect(path)
    assert c3.execute("SELECT COUNT(*) FROM patients").fetchone()[0] == patients + 1


def test_demo_seed_consistency(demo_conn):
    c = demo_conn
    assert c.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 4
    assert c.execute("SELECT COUNT(*) FROM doctors").fetchone()[0] == 2
    assert c.execute("SELECT COUNT(*) FROM patients").fetchone()[0] >= 20
    assert c.execute("SELECT COUNT(*) FROM medicines").fetchone()[0] >= 10
    assert {r[0] for r in c.execute("SELECT DISTINCT method FROM payments")} == {"cash", "transfer", "qris"}
    assert c.execute("SELECT COUNT(*) FROM medicines WHERE stock<0").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM prescription_details WHERE dispensed_qty>quantity").fetchone()[0] == 0
    assert c.execute("PRAGMA foreign_key_check").fetchall() == [] and c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    # total tagihan = jumlah item; dibayar = jumlah pembayaran; stok = jumlah mutasi
    assert c.execute("SELECT COUNT(*) FROM invoices i WHERE total_amount != (SELECT COALESCE(SUM(subtotal),0) FROM invoice_items WHERE invoice_id=i.id) "
                     "OR paid_amount != (SELECT COALESCE(SUM(amount),0) FROM payments WHERE invoice_id=i.id)").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM medicines m WHERE stock != (SELECT COALESCE(SUM(CASE movement_type WHEN 'in' THEN quantity ELSE -quantity END),0) "
                     "FROM medicine_movements WHERE medicine_id=m.id)").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM invoices WHERE status<>'paid'").fetchone()[0] >= 1
    assert c.execute("SELECT COUNT(DISTINCT status) FROM invoices").fetchone()[0] == 3
