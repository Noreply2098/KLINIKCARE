"""Tagihan dan pembayaran."""
from config import PAYMENT_METHODS
from core.errors import BusinessRuleError, NotFound, ValidationError
from core.permissions import require
from database.connection import transaction
from repositories import audit_repo, billing_repo, settings_repo, visits_repo
from utils.timeutil import today_iso


def create_invoice_for_visit(conn, visit_id, procedure_name=None, procedure_fee=0):
    """Dipanggil saat pemeriksaan diselesaikan (dalam transaksi pemeriksaan)."""
    visit = visits_repo.get(conn, visit_id)
    existing = billing_repo.invoice_by_visit(conn, visit_id)
    if existing:
        return existing["id"]
    no = billing_repo.next_number(conn, "invoices", "invoice_no", "INV", today_iso())
    inv_id = billing_repo.invoice_insert(conn, no, visit_id, visit["patient_id"])
    fee = settings_repo.get_int(conn, "consultation_fee", 0)
    billing_repo.item_insert(conn, inv_id, "consultation", "Biaya konsultasi", 1, fee)
    if procedure_fee and procedure_fee > 0:
        billing_repo.item_insert(conn, inv_id, "procedure", f"Tindakan: {procedure_name}", 1, procedure_fee)
    billing_repo.recalc(conn, inv_id)
    return inv_id


def sync_procedure_item(conn, visit_id, procedure_name, procedure_fee):
    """Sinkronkan item tindakan setelah koreksi rekam medis (hanya jika belum ada pembayaran)."""
    inv = billing_repo.invoice_by_visit(conn, visit_id)
    if not inv:
        return
    item = billing_repo.find_item(conn, inv["id"], "procedure")
    current_fee = item["unit_price"] if item else 0
    if (procedure_fee or 0) == current_fee and (not item or item["description"] == f"Tindakan: {procedure_name}"):
        return
    if inv["paid_amount"] > 0:
        raise BusinessRuleError("Biaya tindakan tidak dapat diubah karena tagihan sudah memiliki pembayaran.")
    if item and procedure_fee > 0:
        billing_repo.item_update_price(conn, item["id"], f"Tindakan: {procedure_name}", procedure_fee)
    elif item and procedure_fee <= 0:
        # data historis tidak dihapus: item dinolkan dan ditandai sebagai koreksi
        billing_repo.item_update_price(conn, item["id"], "Tindakan dikoreksi (dibatalkan)", 0)
    elif procedure_fee > 0:
        billing_repo.item_insert(conn, inv["id"], "procedure", f"Tindakan: {procedure_name}", 1, procedure_fee)
    billing_repo.recalc(conn, inv["id"])


def add_medicine_item(conn, invoice_id, description, qty, unit_price, movement_id):
    billing_repo.item_insert(conn, invoice_id, "medicine", description, qty, unit_price, movement_id)
    billing_repo.recalc(conn, invoice_id)


def complete_visit_if_ready(conn, visit_id):
    """Kunjungan 'completed' bila tagihan lunas dan semua resep sudah diserahkan."""
    visit = visits_repo.get(conn, visit_id)
    if not visit or visit["status"] != "examined":
        return False
    inv = billing_repo.invoice_by_visit(conn, visit_id)
    if not inv or inv["status"] != "paid":
        return False
    open_rx = conn.execute("SELECT COUNT(*) FROM prescriptions WHERE visit_id=? AND status<>'dispensed'",
                           (visit_id,)).fetchone()[0]
    if open_rx:
        return False
    visits_repo.set_status(conn, visit_id, "completed")
    return True


def list_invoices(conn, actor, status=None, q=None, date_from=None, date_to=None):
    require(actor, "billing.view")
    return billing_repo.invoice_search(conn, status, q, date_from, date_to)


def get_invoice(conn, actor, invoice_id) -> dict:
    require(actor, "billing.view")
    inv = billing_repo.invoice_get(conn, invoice_id)
    if not inv:
        raise NotFound("Tagihan tidak ditemukan.")
    inv["items"] = billing_repo.items(conn, invoice_id)
    inv["payments"] = billing_repo.payments(conn, invoice_id)
    inv["remaining"] = inv["total_amount"] - inv["paid_amount"]
    return inv


def pay(conn, actor, invoice_id, amount, method, reference_no=None, note=None) -> int:
    """Catat pembayaran (tunai/transfer/QRIS). Atomik: pembayaran + status tagihan + status kunjungan."""
    require(actor, "billing.pay")
    if method not in PAYMENT_METHODS:
        raise ValidationError("Metode pembayaran tidak valid. Pilih tunai, transfer, atau QRIS.")
    try:
        amount = int(amount)
    except (TypeError, ValueError):
        raise ValidationError("Nominal pembayaran harus berupa angka bulat.")
    if amount <= 0:
        raise ValidationError("Nominal pembayaran harus lebih dari 0.")
    reference_no = (reference_no or "").strip() or None
    if method in ("transfer", "qris") and not reference_no:
        raise ValidationError("Nomor referensi wajib diisi untuk pembayaran transfer/QRIS.")
    if reference_no and len(reference_no) > 60:
        raise ValidationError("Nomor referensi maksimal 60 karakter.")
    with transaction(conn):
        inv = billing_repo.invoice_get(conn, invoice_id)
        if not inv:
            raise NotFound("Tagihan tidak ditemukan.")
        if inv["status"] == "paid":
            raise BusinessRuleError("Tagihan sudah lunas dan tidak dapat menerima pembayaran baru.")
        remaining = inv["total_amount"] - inv["paid_amount"]
        if amount > remaining:
            raise BusinessRuleError(f"Pembayaran melebihi sisa tagihan (sisa: {remaining}).")
        no = billing_repo.next_number(conn, "payments", "payment_no", "PAY", today_iso())
        pid = billing_repo.payment_insert(conn, no, invoice_id, amount, method, reference_no,
                                          (note or "").strip() or None, actor["id"])
        billing_repo.recalc(conn, invoice_id)
        complete_visit_if_ready(conn, inv["visit_id"])
        audit_repo.log(conn, actor, "payment", "invoice", invoice_id, f"{no}: Rp{amount} via {method}")
    return pid


def get_payment(conn, actor, payment_id):
    require(actor, "billing.view")
    pay_row = billing_repo.payment_get(conn, payment_id)
    if not pay_row:
        raise NotFound("Pembayaran tidak ditemukan.")
    return pay_row


def receipt_pdf(conn, actor, payment_id) -> bytes:
    """Bukti pembayaran PDF untuk satu transaksi pembayaran."""
    from utils import pdf
    pay_row = get_payment(conn, actor, payment_id)
    inv = get_invoice(conn, actor, pay_row["invoice_id"])
    # sisa tagihan saat pembayaran ini dilakukan
    paid_until = sum(p["amount"] for p in inv["payments"] if p["id"] <= payment_id)
    return pdf.receipt(settings_repo.get_all(conn), inv, pay_row, inv["total_amount"] - paid_until)
