"""Pendaftaran, antrean, pemeriksaan, dan rekam medis."""
from datetime import timedelta

import pytest

from core.errors import BusinessRuleError, NotFound, PermissionDenied, ValidationError
from repositories import billing_repo, visits_repo
from services import doctor_service, exam_service, patient_service, registration_service
from tests.conftest import PATIENT, make_examined_visit
from utils.timeutil import today, today_iso


def test_register_existing_patient_and_queue_numbers(conn, world, patient_id):
    p2 = patient_service.create_patient(conn, world.rec, **{**PATIENT, "full_name": "Siti Aminah"})
    p3 = patient_service.create_patient(conn, world.rec, **{**PATIENT, "full_name": "Agus Wijaya"})
    d = today_iso()
    v1 = registration_service.register_visit(conn, world.rec, patient_id, world.doc1_id, d, "Batuk")
    v2 = registration_service.register_visit(conn, world.rec, p2, world.doc1_id, d, "Pilek")
    v3 = registration_service.register_visit(conn, world.rec, p3, world.doc2_id, d, "Demam")   # dokter lain: mulai dari 1 lagi
    assert [visits_repo.get(conn, v)["queue_no"] for v in (v1, v2, v3)] == [1, 2, 1]
    assert visits_repo.get(conn, v1)["status"] == "waiting"


def test_queue_number_per_date_and_not_reused_after_cancel(conn, world, patient_id):
    tomorrow = (today() + timedelta(days=1)).isoformat()
    p2 = patient_service.create_patient(conn, world.rec, **{**PATIENT, "full_name": "Siti Aminah"})
    v1 = registration_service.register_visit(conn, world.rec, patient_id, world.doc1_id, today_iso(), "Batuk")
    v2 = registration_service.register_visit(conn, world.rec, patient_id, world.doc1_id, tomorrow, "Kontrol")
    assert visits_repo.get(conn, v2)["queue_no"] == 1                       # antrean per tanggal
    registration_service.cancel_visit(conn, world.rec, v1, "Pasien berhalangan")
    v3 = registration_service.register_visit(conn, world.rec, p2, world.doc1_id, today_iso(), "Pilek")
    assert visits_repo.get(conn, v3)["queue_no"] == 2                       # nomor dibatalkan tidak dipakai ulang


def test_register_validations(conn, world, patient_id):
    with pytest.raises(ValidationError):
        registration_service.register_visit(conn, world.rec, patient_id, world.doc1_id, (today() - timedelta(days=1)).isoformat(), "Batuk")
    with pytest.raises(ValidationError):
        registration_service.register_visit(conn, world.rec, patient_id, world.doc1_id, today_iso(), "  ")
    registration_service.register_visit(conn, world.rec, patient_id, world.doc1_id, today_iso(), "Batuk")
    with pytest.raises(BusinessRuleError):                                   # duplikat hari yang sama
        registration_service.register_visit(conn, world.rec, patient_id, world.doc1_id, today_iso(), "Batuk lagi")
    with pytest.raises(NotFound):
        registration_service.register_visit(conn, world.rec, 9999, world.doc1_id, today_iso(), "Batuk")


def test_schedule_validation_on_registration(conn, world, patient_id):
    did = doctor_service.create_doctor(conn, world.admin, full_name="dr. Senin", specialization="Umum", license_no="SIP-4444", phone="081211112222")
    doctor_service.add_schedule(conn, world.admin, did, 0, "08:00", "12:00")          # hanya Senin
    d = today()
    non_monday = d + timedelta(days=(1 - d.weekday()) % 7 or 7)                       # hari Selasa terdekat
    with pytest.raises(BusinessRuleError):
        registration_service.register_visit(conn, world.rec, patient_id, did, non_monday.isoformat(), "Batuk")
    monday = d + timedelta(days=(7 - d.weekday()) % 7 or 7)
    assert registration_service.register_visit(conn, world.rec, patient_id, did, monday.isoformat(), "Batuk")
    assert did in [x["id"] for x in registration_service.available_doctors(conn, world.rec, monday.isoformat())]
    assert did not in [x["id"] for x in registration_service.available_doctors(conn, world.rec, non_monday.isoformat())]
    doctor_service.set_active(conn, world.admin, world.doc2_id, False)
    with pytest.raises(BusinessRuleError):
        registration_service.register_visit(conn, world.rec, patient_id, world.doc2_id, today_iso(), "Batuk")


def test_register_new_patient_with_visit_is_atomic(conn, world):
    pid, vid = registration_service.register_new_patient_visit(conn, world.rec, PATIENT, world.doc1_id, today_iso(), "Batuk")
    assert visits_repo.get(conn, vid)["patient_id"] == pid
    with pytest.raises(NotFound):                                             # dokter tidak ada -> pasien baru juga dibatalkan
        registration_service.register_new_patient_visit(conn, world.rec, {**PATIENT, "full_name": "Pasien Batal"}, 9999, today_iso(), "x kel")
    assert conn.execute("SELECT COUNT(*) FROM patients WHERE full_name='Pasien Batal'").fetchone()[0] == 0


def test_cancel_visit_rules(conn, world, patient_id):
    v = registration_service.register_visit(conn, world.rec, patient_id, world.doc1_id, today_iso(), "Batuk")
    with pytest.raises(ValidationError):
        registration_service.cancel_visit(conn, world.rec, v, "")
    registration_service.cancel_visit(conn, world.rec, v, "Pasien berhalangan")
    assert visits_repo.get(conn, v)["status"] == "cancelled"
    with pytest.raises(BusinessRuleError):
        registration_service.cancel_visit(conn, world.rec, v, "Lagi")
    v2, _ = make_examined_visit(conn, world, patient_id)
    with pytest.raises(BusinessRuleError):                                    # sudah diperiksa tidak bisa dibatalkan
        registration_service.cancel_visit(conn, world.rec, v2, "Terlambat")


def test_list_queue_filters(conn, world, patient_id):
    registration_service.register_visit(conn, world.rec, patient_id, world.doc1_id, today_iso(), "Batuk")
    assert len(registration_service.list_queue(conn, world.rec)) == 1
    assert registration_service.list_queue(conn, world.rec, doctor_id=world.doc2_id) == []
    assert registration_service.list_queue(conn, world.rec, status="completed") == []
    assert len(registration_service.list_visits(conn, world.admin, today_iso(), today_iso())) == 1


# ---------------- pemeriksaan ----------------
def test_full_exam_flow_creates_invoice(conn, world, patient_id):
    vid, _ = make_examined_visit(conn, world, patient_id, procedure="Perawatan luka", fee=35000)
    assert visits_repo.get(conn, vid)["status"] == "examined"
    inv = billing_repo.invoice_by_visit(conn, vid)
    items = billing_repo.items(conn, inv["id"])
    assert {i["item_type"] for i in items} == {"consultation", "procedure"}
    assert inv["total_amount"] == 75000 + 35000 and inv["status"] == "unpaid"


def test_diagnosis_required_to_finalize(conn, world, patient_id):
    vid = registration_service.register_visit(conn, world.rec, patient_id, world.doc1_id, today_iso(), "Batuk")
    exam_service.start_exam(conn, world.doc1, vid)
    with pytest.raises(ValidationError):
        exam_service.save_record(conn, world.doc1, vid, finalize=True, diagnosis="   ")
    exam_service.save_record(conn, world.doc1, vid, finalize=False, diagnosis="")       # draf boleh
    assert billing_repo.invoice_by_visit(conn, vid) is None
    assert visits_repo.get(conn, vid)["status"] == "in_progress"
    with pytest.raises(sqlite_integrity()):                                              # CHECK database: final tanpa diagnosis
        conn.execute("UPDATE medical_records SET is_final=1 WHERE visit_id=?", (vid,))


def sqlite_integrity():
    import sqlite3
    return sqlite3.IntegrityError


def test_exam_state_rules(conn, world, patient_id):
    vid = registration_service.register_visit(conn, world.rec, patient_id, world.doc1_id, today_iso(), "Batuk")
    with pytest.raises(BusinessRuleError):                                    # belum dimulai
        exam_service.save_record(conn, world.doc1, vid, finalize=False, diagnosis="x")
    exam_service.start_exam(conn, world.doc1, vid)
    with pytest.raises(BusinessRuleError):                                    # tidak bisa mulai dua kali
        exam_service.start_exam(conn, world.doc1, vid)


@pytest.mark.parametrize("fields", [dict(systolic=80, diastolic=120), dict(systolic=120), dict(temperature=50.0), dict(weight_kg=0.1),
                                    dict(height_cm=500), dict(procedure_fee=1000), dict(procedure_fee=-5, procedure_name="x")])
def test_vitals_validation(conn, world, patient_id, fields):
    vid = registration_service.register_visit(conn, world.rec, patient_id, world.doc1_id, today_iso(), "Batuk")
    exam_service.start_exam(conn, world.doc1, vid)
    with pytest.raises(ValidationError):
        exam_service.save_record(conn, world.doc1, vid, finalize=False, diagnosis="x", **fields)


def test_correction_after_final_is_audited(conn, world, patient_id):
    vid, _ = make_examined_visit(conn, world, patient_id)
    exam_service.save_record(conn, world.doc1, vid, finalize=False, diagnosis="ISPA berat", complaint="Demam")
    rec = exam_service.get_record(conn, world.doc1, vid)
    assert rec["diagnosis"] == "ISPA berat" and rec["is_final"] == 1
    row = conn.execute("SELECT detail FROM audit_logs WHERE action='correct'").fetchone()
    assert row and "ISPA berat" in row["detail"]
    assert conn.execute("SELECT COUNT(*) FROM invoices WHERE visit_id=?", (vid,)).fetchone()[0] == 1    # tidak membuat tagihan ganda


def test_admin_can_read_records_receptionist_cannot(conn, world, patient_id):
    vid, _ = make_examined_visit(conn, world, patient_id)
    assert exam_service.get_record(conn, world.admin, vid)["diagnosis"] == "ISPA"
    assert len(exam_service.search_records(conn, world.admin)) == 1
    with pytest.raises(PermissionDenied):
        exam_service.get_record(conn, world.rec, vid)
