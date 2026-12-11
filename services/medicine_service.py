"""Manajemen obat dan stok."""
from core.errors import BusinessRuleError, NotFound, ValidationError
from core.permissions import require
from core.schemas import MedicineIn, parse
from database.connection import transaction
from repositories import audit_repo, medicines_repo, settings_repo
from utils.timeutil import parse_date, today, today_iso
from datetime import timedelta


def _check_unique_code(conn, code, exclude_id=None):
    r = conn.execute("SELECT id FROM medicines WHERE code=? COLLATE NOCASE AND id<>?", (code, exclude_id or 0)).fetchone()
    if r:
        raise BusinessRuleError("Kode obat sudah digunakan.")


def create_medicine(conn, actor, initial_stock=0, **data) -> int:
    require(actor, "medicines.manage")
    if data.get("min_stock") is None:
        data["min_stock"] = settings_repo.get_int(conn, "default_min_stock", 0)
    m = parse(MedicineIn, **data).model_dump()
    if initial_stock < 0:
        raise ValidationError("Stok awal tidak boleh negatif.")
    with transaction(conn):
        _check_unique_code(conn, m["code"])
        mid = medicines_repo.insert(conn, m)
        audit_repo.log(conn, actor, "create", "medicine", mid, f"Obat baru {m['code']}")
        if initial_stock > 0:
            _apply_in(conn, actor, mid, initial_stock, "Stok awal", "initial")
    return mid


def update_medicine(conn, actor, medicine_id, **data):
    require(actor, "medicines.manage")
    old = medicines_repo.get(conn, medicine_id)
    if not old:
        raise NotFound("Obat tidak ditemukan.")
    m = parse(MedicineIn, **data).model_dump()
    with transaction(conn):
        _check_unique_code(conn, m["code"], medicine_id)
        medicines_repo.update(conn, medicine_id, m)
        detail = f"Obat {m['code']} diubah"
        if old["price"] != m["price"]:
            detail += f"; harga {old['price']} -> {m['price']} (transaksi lama tidak berubah)"
        audit_repo.log(conn, actor, "update", "medicine", medicine_id, detail)


def set_active(conn, actor, medicine_id, active: bool):
    require(actor, "medicines.manage")
    if not medicines_repo.get(conn, medicine_id):
        raise NotFound("Obat tidak ditemukan.")
    with transaction(conn):
        medicines_repo.set_active(conn, medicine_id, active)
        audit_repo.log(conn, actor, "activate" if active else "deactivate", "medicine", medicine_id,
                       "Obat diaktifkan" if active else "Obat dinonaktifkan")


def _apply_in(conn, actor, medicine_id, qty, note, ref_type="restock"):
    med = medicines_repo.get(conn, medicine_id)
    medicines_repo.increase_stock(conn, medicine_id, qty)
    medicines_repo.add_movement(conn, medicine_id, "in", qty, med["stock"], med["stock"] + qty, ref_type, None,
                                note, actor["id"])


def add_stock(conn, actor, medicine_id, quantity, note=None, new_expiry=None):
    """Stok masuk (pembelian/penerimaan). Tanggal kedaluwarsa dapat diperbarui."""
    require(actor, "medicines.manage")
    if not isinstance(quantity, int) or quantity <= 0:
        raise ValidationError("Jumlah stok masuk harus bilangan bulat positif.")
    with transaction(conn):
        if not medicines_repo.get(conn, medicine_id):
            raise NotFound("Obat tidak ditemukan.")
        _apply_in(conn, actor, medicine_id, quantity, (note or "Stok masuk").strip())
        if new_expiry:
            medicines_repo.set_expiry(conn, medicine_id, parse_date(new_expiry).isoformat())
        audit_repo.log(conn, actor, "stock_in", "medicine", medicine_id, f"+{quantity}")


def remove_stock(conn, actor, medicine_id, quantity, reason):
    """Stok keluar manual (rusak/kedaluwarsa). Tidak boleh membuat stok negatif."""
    require(actor, "medicines.manage")
    if not isinstance(quantity, int) or quantity <= 0:
        raise ValidationError("Jumlah stok keluar harus bilangan bulat positif.")
    if len((reason or "").strip()) < 3:
        raise ValidationError("Alasan stok keluar wajib diisi.")
    with transaction(conn):
        med = medicines_repo.get(conn, medicine_id)
        if not med:
            raise NotFound("Obat tidak ditemukan.")
        if not medicines_repo.decrease_stock(conn, medicine_id, quantity):
            raise BusinessRuleError(f"Stok tidak mencukupi (tersedia {med['stock']}).")
        medicines_repo.add_movement(conn, medicine_id, "out", quantity, med["stock"], med["stock"] - quantity,
                                    "manual", None, reason.strip(), actor["id"])
        audit_repo.log(conn, actor, "stock_out", "medicine", medicine_id, f"-{quantity}: {reason.strip()}")


def list_medicines(conn, actor, q=None, category=None, active_only=False):
    require(actor, "medicines.view")
    rows = medicines_repo.list_all(conn, q, category, active_only)
    t = today_iso()
    warn_until = (today() + timedelta(days=settings_repo.get_int(conn, "expiry_warning_days", 60))).isoformat()
    for r in rows:
        r["is_low"] = r["stock"] <= r["min_stock"]
        r["is_expired"] = bool(r["expiry_date"]) and r["expiry_date"] < t
        r["is_near_expiry"] = bool(r["expiry_date"]) and t <= r["expiry_date"] <= warn_until
    return rows


def categories(conn, actor):
    require(actor, "medicines.view")
    return medicines_repo.categories(conn)


def alerts(conn, actor) -> dict:
    require(actor, "medicines.view")
    warn_until = (today() + timedelta(days=settings_repo.get_int(conn, "expiry_warning_days", 60))).isoformat()
    t = today_iso()
    exp = medicines_repo.expiring(conn, warn_until)
    return {"low_stock": medicines_repo.low_stock(conn),
            "expired": [m for m in exp if m["expiry_date"] < t],
            "near_expiry": [m for m in exp if m["expiry_date"] >= t]}


def movements(conn, actor, medicine_id=None, date_from=None, date_to=None, mtype=None):
    require(actor, "medicines.view")
    return medicines_repo.movements(conn, medicine_id, date_from, date_to, mtype)
