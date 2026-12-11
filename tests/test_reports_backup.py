"""Laporan, ekspor CSV/PDF, backup dan pemulihan database."""
import csv
import io
import sqlite3
from datetime import timedelta

import pytest

from core.errors import PermissionDenied, ValidationError
from database.connection import connect
from services import auth_service, billing_service, patient_service, report_service, settings_service
from tests.conftest import PATIENT, make_examined_visit
from utils.timeutil import today, today_iso

KEYS = ["patients", "visits", "doctors", "exams", "income", "payments", "stock", "usage"]


@pytest.fixture
def busy(conn, world, patient_id):
    """Beberapa transaksi lengkap (tunai/transfer/QRIS) untuk laporan."""
    from tests.test_pharmacy_billing import rx
    from repositories import billing_repo, prescriptions_repo
    from services import prescription_service
    vid, rid = make_examined_visit(conn, world, patient_id, with_rx=[rx(world.med_pct, 10)])
    det = prescriptions_repo.details(conn, rid)[0]["id"]
    prescription_service.dispense(conn, world.rec, rid, {det: 10})
    inv = billing_repo.invoice_by_visit(conn, vid)
    billing_service.pay(conn, world.rec, inv["id"], 40000, "cash")
    billing_service.pay(conn, world.rec, inv["id"], 30000, "transfer", "TRF1")
    billing_service.pay(conn, world.rec, inv["id"], 12000, "qris", "QR1")
    return inv


@pytest.mark.parametrize("key", KEYS)
def test_every_report_generates(conn, world, busy, key):
    df, summary = report_service.generate(conn, world.admin, key, today_iso(), today_iso())
    assert len(df.columns) >= 3 and summary
    csv_bytes = report_service.export_csv(conn, world.admin, key, today_iso(), today_iso())
    assert csv_bytes.startswith(b"\xef\xbb\xbf")                              # BOM UTF-8 agar terbaca di Excel
    pdf = report_service.export_pdf(conn, world.admin, key, today_iso(), today_iso())
    assert pdf.startswith(b"%PDF") and len(pdf) > 1500


def test_income_report_matches_database(conn, world, busy):
    df, summary = report_service.generate(conn, world.admin, "income", today_iso(), today_iso())
    total_db = conn.execute("SELECT SUM(amount) FROM payments").fetchone()[0]
    assert int(df["Total (Rp)"].sum()) == total_db == 82000
    assert int(df["Tunai (Rp)"].sum()) == 40000 and int(df["Transfer (Rp)"].sum()) == 30000 and int(df["QRIS (Rp)"].sum()) == 12000
    pay_df, _ = report_service.generate(conn, world.admin, "payments", today_iso(), today_iso())
    assert len(pay_df) == 3 and int(pay_df["Jumlah (Rp)"].sum()) == total_db


def test_csv_content_is_valid(conn, world, busy):
    data = report_service.export_csv(conn, world.admin, "payments", today_iso(), today_iso()).decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(data)))
    assert len(rows) == 3 and {r["Metode"] for r in rows} == {"Tunai", "Transfer", "QRIS"}
    assert sum(int(r["Jumlah (Rp)"]) for r in rows) == 82000


def test_date_and_doctor_filters(conn, world, busy):
    future = (today() + timedelta(days=5)).isoformat()
    assert report_service.generate(conn, world.admin, "visits", future, future)[0].empty
    assert len(report_service.generate(conn, world.admin, "visits", today_iso(), today_iso(), world.doc1_id)[0]) == 1
    assert report_service.generate(conn, world.admin, "visits", today_iso(), today_iso(), world.doc2_id)[0].empty
    assert report_service.generate(conn, world.admin, "income", today_iso(), today_iso(), world.doc2_id)[0].empty
    with pytest.raises(ValidationError):
        report_service.generate(conn, world.admin, "visits", today_iso(), (today() - timedelta(days=3)).isoformat())
    # laporan dokter: pendapatan dokter 1 = total pembayaran
    docs, _ = report_service.generate(conn, world.admin, "doctors", today_iso(), today_iso())
    assert int(docs[docs["Dokter"] == "dr. Satu Uji"]["Pendapatan (Rp)"].iloc[0]) == 82000


def test_stock_and_usage_reports(conn, world, busy):
    stock, _ = report_service.generate(conn, world.admin, "stock")
    row = stock[stock["Kode"] == "PCT500"].iloc[0]
    assert row["Stok"] == 90 and row["Status"] == "Normal"
    assert stock[stock["Kode"] == "AMX500"].iloc[0]["Status"] == "Stok Menipis"
    assert stock[stock["Kode"] == "OLD001"].iloc[0]["Status"] == "Kedaluwarsa"
    usage, _ = report_service.generate(conn, world.admin, "usage", today_iso(), today_iso())
    assert usage.iloc[0]["Kode"] == "PCT500" and usage.iloc[0]["Jumlah Keluar"] == 10 and int(usage.iloc[0]["Nilai (Rp)"]) == 7000


def test_reports_admin_only(conn, world):
    for actor in (world.rec, world.doc1):
        with pytest.raises(PermissionDenied):
            report_service.generate(conn, actor, "visits")
        with pytest.raises(PermissionDenied):
            report_service.export_csv(conn, actor, "visits")
        with pytest.raises(PermissionDenied):
            report_service.export_pdf(conn, actor, "visits")


# ---------------- backup & restore ----------------
def test_backup_creates_valid_database(conn, world, patient_id):
    path = settings_service.backup_database(conn, world.admin)
    assert path.exists() and path.parent.name == "backups"
    b = sqlite3.connect(path)
    assert b.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert b.execute("SELECT COUNT(*) FROM patients").fetchone()[0] == 1
    b.close()
    assert [x["name"] for x in settings_service.list_backups(conn, world.admin)] == [path.name]
    assert conn.execute("SELECT COUNT(*) FROM audit_logs WHERE action='backup'").fetchone()[0] == 1


def test_restore_reverts_changes(conn, world, patient_id):
    backup = settings_service.backup_database(conn, world.admin)
    patient_service.create_patient(conn, world.rec, **{**PATIENT, "full_name": "Pasien Setelah Backup"})
    assert conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0] == 2
    res = settings_service.restore_database(conn, world.admin, backup)
    assert conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM patients WHERE full_name='Pasien Setelah Backup'").fetchone()[0] == 0
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    from pathlib import Path
    assert Path(res["safety_backup"]).exists()                               # backup pengaman otomatis
    assert conn.execute("SELECT COUNT(*) FROM audit_logs WHERE action='restore'").fetchone()[0] == 1
    assert auth_service.login(conn, "admin", "Admin#2026")                   # akun tetap bisa login


def test_restore_from_uploaded_bytes(conn, world, patient_id):
    backup = settings_service.backup_database(conn, world.admin)
    data = backup.read_bytes()
    patient_service.create_patient(conn, world.rec, **{**PATIENT, "full_name": "Tambahan"})
    settings_service.restore_from_bytes(conn, world.admin, data)
    assert conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0] == 1


def test_restore_rejects_invalid_files(conn, world, tmp_path):
    junk = tmp_path / "junk.db"
    junk.write_bytes(b"ini bukan database sqlite" * 100)
    with pytest.raises(ValidationError):
        settings_service.restore_database(conn, world.admin, junk)
    other = tmp_path / "other.db"
    o = sqlite3.connect(other)
    o.execute("CREATE TABLE foo (id INTEGER)")
    o.commit()
    o.close()
    with pytest.raises(ValidationError):
        settings_service.restore_database(conn, world.admin, other)
    with pytest.raises(ValidationError):
        settings_service.restore_database(conn, world.admin, tmp_path / "tidak_ada.db")
    with pytest.raises(ValidationError):
        settings_service.restore_from_bytes(conn, world.admin, b"kecil")
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] >= 1      # database tetap utuh


def test_backup_restore_admin_only(conn, world):
    for actor in (world.rec, world.doc1):
        with pytest.raises(PermissionDenied):
            settings_service.backup_database(conn, actor)
        with pytest.raises(PermissionDenied):
            settings_service.restore_database(conn, actor, "x.db")
        with pytest.raises(PermissionDenied):
            settings_service.list_backups(conn, actor)


def test_integrity_check(conn, world):
    r = settings_service.check_integrity(conn, world.admin)
    assert r == {"integrity": "ok", "foreign_key_violations": 0, "schema_version": 1}


def test_update_settings_validation(conn, world):
    settings_service.update_settings(conn, world.admin, clinic_name="Klinik Baru", consultation_fee=90000, expiry_warning_days=45)
    s = settings_service.get_settings(conn, world.admin)
    assert s["clinic_name"] == "Klinik Baru" and s["consultation_fee"] == "90000"
    for bad in (dict(clinic_name="ab"), dict(consultation_fee=-1), dict(consultation_fee="abc"), dict(clinic_phone="!!"), dict(expiry_warning_days=0)):
        with pytest.raises(ValidationError):
            settings_service.update_settings(conn, world.admin, **bad)
