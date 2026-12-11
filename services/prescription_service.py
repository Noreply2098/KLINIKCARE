"""Resep obat dan penyerahan obat. Stok hanya berkurang saat obat diserahkan."""
from core.errors import BusinessRuleError, NotFound, PermissionDenied, ValidationError
from core.permissions import has_permission, require, require_any
from database.connection import transaction
from repositories import audit_repo, billing_repo, medicines_repo, prescriptions_repo, visits_repo
from services import billing_service
from utils.timeutil import today_iso


def create_prescription(conn, actor, visit_id, items, notes=None) -> int:
    """items: [{medicine_id, quantity, dosage, instructions}]. Hanya dokter pemilik kunjungan."""
    require(actor, "prescriptions.create")
    if not items:
        raise ValidationError("Resep harus berisi minimal satu obat.")
    seen = set()
    clean = []
    for it in items:
        try:
            mid, qty = int(it["medicine_id"]), int(it["quantity"])
        except (KeyError, TypeError, ValueError):
            raise ValidationError("Data obat pada resep tidak lengkap.")
        dosage = (it.get("dosage") or "").strip()
        instr = (it.get("instructions") or "").strip()
        if qty <= 0:
            raise ValidationError("Jumlah obat harus lebih dari 0.")
        if not dosage or not instr:
            raise ValidationError("Dosis dan aturan pakai wajib diisi untuk setiap obat.")
        if mid in seen:
            raise ValidationError("Obat yang sama tidak boleh muncul dua kali dalam satu resep.")
        seen.add(mid)
        clean.append((mid, qty, dosage, instr))
    with transaction(conn):
        visit = visits_repo.get(conn, visit_id)
        if not visit:
            raise NotFound("Kunjungan tidak ditemukan.")
        if not actor.get("doctor_id") or visit["doctor_id"] != actor["doctor_id"]:
            raise PermissionDenied("Kunjungan ini tidak ditugaskan kepada Anda.")
        if visit["status"] not in ("in_progress", "examined"):
            raise BusinessRuleError("Resep hanya dapat dibuat untuk kunjungan yang sedang/ telah diperiksa.")
        record = visits_repo.record_get_by_visit(conn, visit_id)
        if not record:
            raise BusinessRuleError("Resep harus berasal dari pemeriksaan: simpan data pemeriksaan terlebih dahulu.")
        for mid, *_ in clean:
            med = medicines_repo.get(conn, mid)
            if not med:
                raise NotFound("Obat tidak ditemukan.")
            if not med["is_active"]:
                raise BusinessRuleError(f"Obat {med['name']} tidak aktif.")
            if med["expiry_date"] and med["expiry_date"] < today_iso():
                raise BusinessRuleError(f"Obat {med['name']} sudah kedaluwarsa.")
        rx_id = prescriptions_repo.insert(conn, visit_id, record["id"], visit["doctor_id"], (notes or "").strip() or None)
        for mid, qty, dosage, instr in clean:
            prescriptions_repo.insert_detail(conn, rx_id, mid, qty, dosage, instr)
        audit_repo.log(conn, actor, "create", "prescription", rx_id, f"Resep untuk kunjungan #{visit_id}, {len(clean)} obat")
    return rx_id


def list_prescriptions(conn, actor, status=None, q=None, visit_id=None, date_from=None, date_to=None):
    require(actor, "prescriptions.view")
    doctor_id = None
    if not has_permission(actor, "dispense.manage") and actor["role"] == "doctor":
        doctor_id = actor.get("doctor_id") or 0
    return prescriptions_repo.search(conn, doctor_id, status, visit_id, q, date_from, date_to)


def get_prescription(conn, actor, rx_id) -> dict:
    require(actor, "prescriptions.view")
    rx = prescriptions_repo.get(conn, rx_id)
    if not rx:
        raise NotFound("Resep tidak ditemukan.")
    if actor["role"] == "doctor" and rx["doctor_id"] != actor.get("doctor_id"):
        raise PermissionDenied("Resep ini bukan milik Anda.")
    rx["details"] = prescriptions_repo.details(conn, rx_id)
    rx["history"] = prescriptions_repo.dispense_history(conn, rx_id)
    return rx


def dispense(conn, actor, rx_id, quantities: dict) -> dict:
    """Serahkan obat. quantities: {detail_id: jumlah}. Mendukung penyerahan sebagian.

    Atomik: stok, riwayat stok, item tagihan, status resep, dan status kunjungan berubah bersama atau tidak sama sekali.
    """
    require(actor, "dispense.manage")
    wanted = {}
    for k, v in (quantities or {}).items():
        try:
            k, v = int(k), int(v)
        except (TypeError, ValueError):
            raise ValidationError("Jumlah penyerahan harus berupa bilangan bulat.")
        if v < 0:
            raise ValidationError("Jumlah penyerahan tidak boleh negatif.")
        if v > 0:
            wanted[k] = v
    if not wanted:
        raise ValidationError("Isi jumlah obat yang akan diserahkan (minimal satu obat lebih dari 0).")
    with transaction(conn):
        rx = prescriptions_repo.get(conn, rx_id)
        if not rx:
            raise NotFound("Resep tidak ditemukan.")
        if rx["status"] == "dispensed":
            raise BusinessRuleError("Resep sudah diserahkan seluruhnya.")
        if rx["visit_status"] not in ("examined",):
            raise BusinessRuleError("Obat hanya dapat diserahkan setelah pemeriksaan selesai.")
        inv = billing_repo.invoice_by_visit(conn, rx["visit_id"])
        if not inv:
            raise BusinessRuleError("Tagihan untuk kunjungan ini belum tersedia.")
        details = {d["id"]: d for d in prescriptions_repo.details(conn, rx_id)}
        today = today_iso()
        for did, qty in wanted.items():
            det = details.get(did)
            if not det:
                raise ValidationError("Item resep tidak valid.")
            remaining = det["quantity"] - det["dispensed_qty"]
            if qty > remaining:
                raise BusinessRuleError(f"{det['medicine_name']}: jumlah melebihi sisa resep ({remaining}).")
            med = medicines_repo.get(conn, det["medicine_id"])
            if not med["is_active"]:
                raise BusinessRuleError(f"{med['name']}: obat tidak aktif.")
            if med["expiry_date"] and med["expiry_date"] < today:
                raise BusinessRuleError(f"{med['name']}: obat sudah kedaluwarsa.")
            if qty > med["stock"]:
                raise BusinessRuleError(f"{med['name']}: stok tidak mencukupi (tersedia {med['stock']}, diminta {qty}).")
            if not medicines_repo.decrease_stock(conn, med["id"], qty):
                raise BusinessRuleError(f"{med['name']}: stok tidak mencukupi.")
            mov = medicines_repo.add_movement(conn, med["id"], "out", qty, med["stock"], med["stock"] - qty,
                                              "prescription_detail", did, f"Resep #{rx_id}", actor["id"])
            prescriptions_repo.add_dispensed(conn, did, qty)
            # snapshot harga saat transaksi: perubahan harga berikutnya tidak memengaruhi tagihan ini
            billing_service.add_medicine_item(conn, inv["id"], f"{med['name']} ({med['unit']})", qty,
                                              med["price"], mov)
        fresh = prescriptions_repo.details(conn, rx_id)
        done = all(d["dispensed_qty"] >= d["quantity"] for d in fresh)
        any_done = any(d["dispensed_qty"] > 0 for d in fresh)
        status = "dispensed" if done else ("partially_dispensed" if any_done else "pending")
        prescriptions_repo.set_status(conn, rx_id, status)
        billing_service.complete_visit_if_ready(conn, rx["visit_id"])
        audit_repo.log(conn, actor, "dispense", "prescription", rx_id, f"Penyerahan obat, status resep: {status}")
    return {"status": status}
