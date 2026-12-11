"""Pengaturan klinik, backup, dan pemulihan database."""
import re
import sqlite3
import tempfile
from pathlib import Path

import config
from core.errors import BusinessRuleError, ValidationError
from core.permissions import require
from database import schema
from database.connection import transaction
from repositories import audit_repo, settings_repo
from utils.timeutil import now

REQUIRED_TABLES = {"users", "patients", "doctors", "schedules", "visits", "medical_records", "medicines",
                   "medicine_movements", "prescriptions", "prescription_details", "invoices", "invoice_items",
                   "payments", "audit_logs", "clinic_settings"}


def get_settings(conn, actor=None) -> dict:
    return settings_repo.get_all(conn)


def update_settings(conn, actor, **values):
    require(actor, "settings.manage")
    cur = settings_repo.get_all(conn)
    new = {**cur, **{k: str(v).strip() for k, v in values.items() if k in settings_repo.DEFAULTS}}
    if len(new["clinic_name"]) < 3:
        raise ValidationError("Nama klinik minimal 3 karakter.")
    if len(new["clinic_address"]) < 5:
        raise ValidationError("Alamat klinik minimal 5 karakter.")
    if not re.match(r"^[0-9+\-\s()]{6,20}$", new["clinic_phone"]):
        raise ValidationError("Nomor telepon klinik tidak valid.")
    if not new["operating_hours"]:
        raise ValidationError("Jam operasional wajib diisi.")
    for key, label, lo, hi in (("consultation_fee", "Tarif konsultasi", 0, 100_000_000),
                               ("default_min_stock", "Batas stok minimum", 0, 100_000),
                               ("expiry_warning_days", "Peringatan kedaluwarsa (hari)", 1, 730)):
        try:
            n = int(new[key])
        except ValueError:
            raise ValidationError(f"{label} harus berupa bilangan bulat.")
        if not lo <= n <= hi:
            raise ValidationError(f"{label} harus antara {lo} dan {hi}.")
        new[key] = str(n)
    with transaction(conn):
        changed = [k for k in settings_repo.DEFAULTS if cur.get(k) != new[k]]
        for k in settings_repo.DEFAULTS:
            settings_repo.set_value(conn, k, new[k])
        audit_repo.log(conn, actor, "update", "settings", None, "Pengaturan diubah: " + (", ".join(changed) or "-"))


# ---------------- backup & restore ----------------
def backup_database(conn, actor=None, label="backup") -> Path:
    """Backup konsisten memakai SQLite backup API."""
    if actor is not None:
        require(actor, "backup.manage")
    out_dir = config.get_backup_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"klinikcare_{label}_{now().strftime('%Y%m%d_%H%M%S_%f')}.db"
    dest = sqlite3.connect(str(path))
    try:
        conn.backup(dest)
    finally:
        dest.close()
    if actor is not None:
        with transaction(conn):
            audit_repo.log(conn, actor, "backup", "database", None, f"Backup dibuat: {path.name}")
    return path


def list_backups(conn, actor):
    require(actor, "backup.manage")
    d = config.get_backup_dir()
    if not d.exists():
        return []
    files = sorted(d.glob("klinikcare_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [{"name": f.name, "path": str(f), "size_kb": round(f.stat().st_size / 1024, 1),
             "modified": f.stat().st_mtime} for f in files]


def _validate_backup_file(path: Path):
    try:
        src = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error:
        raise ValidationError("File bukan database SQLite yang valid.")
    try:
        try:
            if src.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValidationError("Integritas file backup gagal diverifikasi.")
            tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        except sqlite3.DatabaseError:
            raise ValidationError("File bukan database SQLite yang valid.")
        if not REQUIRED_TABLES <= tables:
            raise ValidationError("File backup bukan database KlinikCare (tabel tidak lengkap).")
        if src.execute("PRAGMA user_version").fetchone()[0] > schema.LATEST_VERSION:
            raise ValidationError("Versi database backup lebih baru dari aplikasi ini.")
        if not src.execute("SELECT 1 FROM users WHERE role='admin' AND is_active=1 LIMIT 1").fetchone():
            raise ValidationError("Backup tidak memiliki akun admin aktif; pemulihan dibatalkan.")
    finally:
        src.close()


def restore_database(conn, actor, source_path) -> dict:
    """Pulihkan database dari file backup. Backup pengaman dibuat otomatis sebelum pemulihan."""
    require(actor, "backup.manage")
    path = Path(source_path)
    if not path.exists():
        raise ValidationError("File backup tidak ditemukan.")
    _validate_backup_file(path)
    if conn.in_transaction:
        raise BusinessRuleError("Tidak dapat memulihkan saat transaksi berjalan.")
    safety = backup_database(conn, None, label="pre_restore")
    src = sqlite3.connect(str(path))
    try:
        src.backup(conn)
    finally:
        src.close()
    conn.execute("PRAGMA foreign_keys = ON")
    schema.migrate(conn)
    bad = conn.execute("PRAGMA foreign_key_check").fetchall()
    if bad:
        raise BusinessRuleError("Pemulihan menghasilkan data tidak konsisten; pulihkan dari backup pengaman.")
    settings_repo.ensure_defaults(conn)
    with transaction(conn):
        audit_repo.log(conn, None, "restore", "database", None,
                       f"Database dipulihkan dari {path.name} (backup pengaman: {safety.name})", username=actor["username"])
    return {"safety_backup": str(safety)}


def restore_from_bytes(conn, actor, data: bytes) -> dict:
    require(actor, "backup.manage")
    if not data or len(data) < 1024:
        raise ValidationError("File backup kosong atau terlalu kecil.")
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "upload.db"
        p.write_bytes(data)
        return restore_database(conn, actor, p)


def check_integrity(conn, actor) -> dict:
    require(actor, "backup.manage")
    return {"integrity": conn.execute("PRAGMA integrity_check").fetchone()[0],
            "foreign_key_violations": len(conn.execute("PRAGMA foreign_key_check").fetchall()),
            "schema_version": schema.get_version(conn)}


def audit_logs(conn, actor, date_from=None, date_to=None, entity=None):
    require(actor, "audit.view")
    return audit_repo.search(conn, date_from, date_to, entity)
