"""Obat, resep, penyerahan, tagihan, dan pembayaran."""
import sqlite3

import pytest

from core.errors import BusinessRuleError, NotFound, PermissionDenied, ValidationError
from repositories import billing_repo, medicines_repo, prescriptions_repo, visits_repo
from services import billing_service, medicine_service, prescription_service
from tests.conftest import make_examined_visit


def rx(med, qty, dosage="500 mg", instr="3x1 sesudah makan"):
    return {"medicine_id": med, "quantity": qty, "dosage": dosage, "instructions": instr}


def stock(conn, med):
    return medicines_repo.get(conn, med)["stock"]


# ---------------- obat ----------------
def test_medicine_crud_and_movements(conn, world):
    mid = medicine_service.create_medicine(conn, world.admin, initial_stock=20, code="ibu400", name="Ibuprofen", category="Analgesik",
                                           unit="tablet", price=1000, min_stock=5, expiry_date="2099-01-01")
    m = medicines_repo.get(conn, mid)
    assert m["code"] == "IBU400" and m["stock"] == 20
    medicine_service.add_stock(conn, world.admin, mid, 10, "Pembelian")
    medicine_service.remove_stock(conn, world.admin, mid, 5, "Rusak")
    assert stock(conn, mid) == 25
    mv = medicine_service.movements(conn, world.admin, mid)
    assert [(x["movement_type"], x["quantity"]) for x in reversed(mv)] == [("in", 20), ("in", 10), ("out", 5)]
    medicine_service.update_medicine(conn, world.admin, mid, code="IBU400", name="Ibuprofen 400", category="Analgesik", unit="tablet",
                                     price=1200, min_stock=5, expiry_date="2099-01-01")
    assert medicines_repo.get(conn, mid)["price"] == 1200
    with pytest.raises(BusinessRuleError):
        medicine_service.create_medicine(conn, world.admin, code="IBU400", name="Dup", category="x", unit="u", price=1)
    with pytest.raises(BusinessRuleError):                                   # stok tidak boleh negatif
        medicine_service.remove_stock(conn, world.admin, mid, 999, "Salah")
    with pytest.raises(ValidationError):
        medicine_service.add_stock(conn, world.admin, mid, 0)
    with pytest.raises(ValidationError):
        medicine_service.create_medicine(conn, world.admin, code="NEG1", name="Neg", category="x", unit="u", price=-1)


def test_stock_alerts(conn, world):
    a = medicine_service.alerts(conn, world.admin)
    assert [m["code"] for m in a["low_stock"]] == ["AMX500"]                  # stok 5 <= min 10
    assert [m["code"] for m in a["expired"]] == ["OLD001"]
    medicine_service.create_medicine(conn, world.admin, initial_stock=50, code="SOON1", name="Segera", category="x", unit="u", price=1,
                                     min_stock=1, expiry_date=(__import__("utils.timeutil", fromlist=["today"]).today().isoformat()))
    assert "SOON1" in [m["code"] for m in medicine_service.alerts(conn, world.admin)["near_expiry"]]
    rows = {m["code"]: m for m in medicine_service.list_medicines(conn, world.admin)}
    assert rows["AMX500"]["is_low"] and rows["OLD001"]["is_expired"] and not rows["PCT500"]["is_low"]


def test_stock_cannot_go_negative_at_db_level(conn, world):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE medicines SET stock=-1 WHERE id=?", (world.med_pct,))


# ---------------- resep ----------------
def test_create_prescription_rules(conn, world, patient_id):
    from services import registration_service
    from utils.timeutil import today_iso
    vid = registration_service.register_visit(conn, world.rec, patient_id, world.doc1_id, today_iso(), "Batuk")
    with pytest.raises(BusinessRuleError):                                    # belum diperiksa
        prescription_service.create_prescription(conn, world.doc1, vid, [rx(world.med_pct, 5)])
    vid2, _ = make_examined_visit(conn, world, patient_id, doctor_actor=world.doc2, doctor_id=world.doc2_id)
    with pytest.raises(ValidationError):
        prescription_service.create_prescription(conn, world.doc2, vid2, [])
    with pytest.raises(ValidationError):
        prescription_service.create_prescription(conn, world.doc2, vid2, [rx(world.med_pct, 0)])
    with pytest.raises(ValidationError):
        prescription_service.create_prescription(conn, world.doc2, vid2, [rx(world.med_pct, 5, dosage="")])
    with pytest.raises(ValidationError):
        prescription_service.create_prescription(conn, world.doc2, vid2, [rx(world.med_pct, 5), rx(world.med_pct, 3)])
    with pytest.raises(BusinessRuleError):                                    # obat kedaluwarsa
        prescription_service.create_prescription(conn, world.doc2, vid2, [rx(world.med_old, 1)])
    with pytest.raises(NotFound):
        prescription_service.create_prescription(conn, world.doc2, vid2, [rx(9999, 1)])


def test_prescription_requires_medical_record(conn, world, patient_id):
    from services import exam_service, registration_service
    from utils.timeutil import today_iso
    vid = registration_service.register_visit(conn, world.rec, patient_id, world.doc1_id, today_iso(), "Batuk")
    exam_service.start_exam(conn, world.doc1, vid)
    with pytest.raises(BusinessRuleError):                                    # resep harus berasal dari pemeriksaan
        prescription_service.create_prescription(conn, world.doc1, vid, [rx(world.med_pct, 5)])
    exam_service.save_record(conn, world.doc1, vid, finalize=False, diagnosis="")
    assert prescription_service.create_prescription(conn, world.doc1, vid, [rx(world.med_pct, 5)])


def test_stock_unchanged_until_dispensed(conn, world, patient_id):
    vid, rid = make_examined_visit(conn, world, patient_id, with_rx=[rx(world.med_pct, 10)])
    assert stock(conn, world.med_pct) == 100 and prescriptions_repo.get(conn, rid)["status"] == "pending"
    prescription_service.dispense(conn, world.rec, rid, {prescriptions_repo.details(conn, rid)[0]["id"]: 10})
    assert stock(conn, world.med_pct) == 90


def test_full_dispense_updates_stock_invoice_and_status(conn, world, patient_id):
    vid, rid = make_examined_visit(conn, world, patient_id, with_rx=[rx(world.med_pct, 10), rx(world.med_amx, 3)])
    d = {x["medicine_code"] if False else x["code"]: x["id"] for x in prescriptions_repo.details(conn, rid)}
    res = prescription_service.dispense(conn, world.rec, rid, {d["PCT500"]: 10, d["AMX500"]: 3})
    assert res["status"] == "dispensed"
    assert stock(conn, world.med_pct) == 90 and stock(conn, world.med_amx) == 2
    inv = billing_repo.invoice_by_visit(conn, vid)
    assert inv["total_amount"] == 75000 + 10 * 700 + 3 * 1800
    assert prescription_service.get_prescription(conn, world.rec, rid)["history"]
    with pytest.raises(BusinessRuleError):
        prescription_service.dispense(conn, world.rec, rid, {d["PCT500"]: 1})


def test_partial_dispense_history_and_status(conn, world, patient_id):
    vid, rid = make_examined_visit(conn, world, patient_id, with_rx=[rx(world.med_pct, 10)])
    det = prescriptions_repo.details(conn, rid)[0]["id"]
    assert prescription_service.dispense(conn, world.rec, rid, {det: 4})["status"] == "partially_dispensed"
    assert prescriptions_repo.detail_get(conn, det)["dispensed_qty"] == 4 and stock(conn, world.med_pct) == 96
    with pytest.raises(BusinessRuleError):                                    # melebihi sisa resep
        prescription_service.dispense(conn, world.rec, rid, {det: 7})
    assert prescription_service.dispense(conn, world.rec, rid, {det: 6})["status"] == "dispensed"
    hist = prescription_service.get_prescription(conn, world.rec, rid)["history"]
    assert sorted(h["quantity"] for h in hist) == [4, 6]
    assert billing_repo.invoice_by_visit(conn, vid)["total_amount"] == 75000 + 10 * 700


def test_insufficient_stock_blocks_dispense_and_rolls_back(conn, world, patient_id):
    vid, rid = make_examined_visit(conn, world, patient_id, with_rx=[rx(world.med_pct, 10), rx(world.med_amx, 8)])   # amx stok hanya 5
    d = {x["code"]: x["id"] for x in prescriptions_repo.details(conn, rid)}
    with pytest.raises(BusinessRuleError, match="stok"):
        prescription_service.dispense(conn, world.rec, rid, {d["PCT500"]: 10, d["AMX500"]: 8})
    assert stock(conn, world.med_pct) == 100 and stock(conn, world.med_amx) == 5           # transaksi dibatalkan seluruhnya
    assert billing_repo.invoice_by_visit(conn, vid)["total_amount"] == 75000
    assert prescription_service.dispense(conn, world.rec, rid, {d["AMX500"]: 5})["status"] == "partially_dispensed"
    assert stock(conn, world.med_amx) == 0
    with pytest.raises(BusinessRuleError):
        prescription_service.dispense(conn, world.rec, rid, {d["AMX500"]: 1})              # stok habis


def test_dispense_validation_and_state(conn, world, patient_id):
    vid, rid = make_examined_visit(conn, world, patient_id, with_rx=[rx(world.med_pct, 10)])
    det = prescriptions_repo.details(conn, rid)[0]["id"]
    for bad in ({}, {det: 0}, {det: -1}):
        with pytest.raises(ValidationError):
            prescription_service.dispense(conn, world.rec, rid, bad)
    with pytest.raises(ValidationError):
        prescription_service.dispense(conn, world.rec, rid, {9999: 1})
    with pytest.raises(NotFound):
        prescription_service.dispense(conn, world.rec, 9999, {det: 1})


def test_price_snapshot_unaffected_by_later_price_change(conn, world, patient_id):
    vid, rid = make_examined_visit(conn, world, patient_id, with_rx=[rx(world.med_pct, 10)])
    det = prescriptions_repo.details(conn, rid)[0]["id"]
    prescription_service.dispense(conn, world.rec, rid, {det: 10})
    m = medicines_repo.get(conn, world.med_pct)
    medicine_service.update_medicine(conn, world.admin, world.med_pct, code=m["code"], name=m["name"], category=m["category"], unit=m["unit"],
                                     price=9999, min_stock=m["min_stock"], expiry_date=m["expiry_date"])
    inv = billing_repo.invoice_by_visit(conn, vid)
    med_item = [i for i in billing_repo.items(conn, inv["id"]) if i["item_type"] == "medicine"][0]
    assert med_item["unit_price"] == 700 and inv["total_amount"] == 75000 + 7000


# ---------------- pembayaran ----------------
def invoice_for(conn, world, patient_id, **kw):
    vid, rid = make_examined_visit(conn, world, patient_id, **kw)
    return vid, rid, billing_repo.invoice_by_visit(conn, vid)


def test_invoice_total_computed_from_items(conn, world, patient_id):
    vid, rid, inv = invoice_for(conn, world, patient_id, procedure="Nebulisasi", fee=60000)
    items = billing_repo.items(conn, inv["id"])
    assert inv["total_amount"] == sum(i["subtotal"] for i in items) == 135000
    with pytest.raises(sqlite3.IntegrityError):                              # subtotal harus = jumlah x harga
        conn.execute("INSERT INTO invoice_items (invoice_id,item_type,description,quantity,unit_price,subtotal,created_at) "
                     "VALUES (?,?,?,?,?,?,?)", (inv["id"], "medicine", "x", 2, 100, 999, "2026-01-01T00:00:00"))


@pytest.mark.parametrize("method,ref", [("cash", None), ("transfer", "TRF123456"), ("qris", "QRIS987654")])
def test_payment_methods_full(conn, world, patient_id, method, ref):
    vid, rid, inv = invoice_for(conn, world, patient_id)
    pid = billing_service.pay(conn, world.rec, inv["id"], 75000, method, ref)
    fresh = billing_service.get_invoice(conn, world.rec, inv["id"])
    assert fresh["status"] == "paid" and fresh["paid_amount"] == 75000 and fresh["remaining"] == 0
    assert fresh["payments"][0]["method"] == method and fresh["payments"][0]["payment_no"].startswith("PAY-")
    assert visits_repo.get(conn, vid)["status"] == "completed"             # lunas + tanpa resep -> selesai


def test_transfer_and_qris_require_reference(conn, world, patient_id):
    vid, rid, inv = invoice_for(conn, world, patient_id)
    for m in ("transfer", "qris"):
        with pytest.raises(ValidationError):
            billing_service.pay(conn, world.rec, inv["id"], 1000, m, "")


def test_partial_then_full_payment(conn, world, patient_id):
    vid, rid, inv = invoice_for(conn, world, patient_id)
    billing_service.pay(conn, world.rec, inv["id"], 30000, "cash")
    f = billing_service.get_invoice(conn, world.rec, inv["id"])
    assert f["status"] == "partial" and f["remaining"] == 45000
    assert visits_repo.get(conn, vid)["status"] == "examined"                # belum lunas
    billing_service.pay(conn, world.rec, inv["id"], 45000, "qris", "QRIS1")
    f = billing_service.get_invoice(conn, world.rec, inv["id"])
    assert f["status"] == "paid" and len(f["payments"]) == 2
    assert f["paid_amount"] == sum(p["amount"] for p in f["payments"])


def test_overpayment_prevented(conn, world, patient_id):
    vid, rid, inv = invoice_for(conn, world, patient_id)
    with pytest.raises(BusinessRuleError):
        billing_service.pay(conn, world.rec, inv["id"], 75001, "cash")
    billing_service.pay(conn, world.rec, inv["id"], 70000, "cash")
    with pytest.raises(BusinessRuleError):
        billing_service.pay(conn, world.rec, inv["id"], 5001, "cash")
    assert billing_service.get_invoice(conn, world.rec, inv["id"])["paid_amount"] == 70000
    with pytest.raises(sqlite3.IntegrityError):                              # sabuk pengaman di level database
        conn.execute("UPDATE invoices SET paid_amount=total_amount+1 WHERE id=?", (inv["id"],))


def test_paid_invoice_rejects_new_payment(conn, world, patient_id):
    vid, rid, inv = invoice_for(conn, world, patient_id)
    billing_service.pay(conn, world.rec, inv["id"], 75000, "cash")
    with pytest.raises(BusinessRuleError, match="lunas"):
        billing_service.pay(conn, world.rec, inv["id"], 1, "cash")


@pytest.mark.parametrize("amount,method", [(0, "cash"), (-5, "cash"), ("abc", "cash"), (1000, "kartu"), (1000, "")])
def test_payment_validation(conn, world, patient_id, amount, method):
    vid, rid, inv = invoice_for(conn, world, patient_id)
    with pytest.raises(ValidationError):
        billing_service.pay(conn, world.rec, inv["id"], amount, method)


def test_visit_completes_only_after_paid_and_dispensed(conn, world, patient_id):
    vid, rid, inv = invoice_for(conn, world, patient_id, with_rx=[rx(world.med_pct, 10)])
    det = prescriptions_repo.details(conn, rid)[0]["id"]
    billing_service.pay(conn, world.rec, inv["id"], 75000, "cash")            # lunas, obat belum diserahkan
    assert visits_repo.get(conn, vid)["status"] == "examined"
    prescription_service.dispense(conn, world.rec, rid, {det: 10})            # tagihan bertambah -> belum lunas lagi
    assert billing_service.get_invoice(conn, world.rec, inv["id"])["status"] == "partial"
    assert visits_repo.get(conn, vid)["status"] == "examined"
    billing_service.pay(conn, world.rec, inv["id"], 7000, "transfer", "TRF1")
    assert visits_repo.get(conn, vid)["status"] == "completed"


def test_receipt_pdf(conn, world, patient_id):
    vid, rid, inv = invoice_for(conn, world, patient_id, with_rx=[rx(world.med_pct, 2)])
    pid = billing_service.pay(conn, world.rec, inv["id"], 20000, "cash")
    pdf = billing_service.receipt_pdf(conn, world.rec, pid)
    assert pdf.startswith(b"%PDF") and len(pdf) > 1500
    with pytest.raises(PermissionDenied):
        billing_service.receipt_pdf(conn, world.doc1, pid)
