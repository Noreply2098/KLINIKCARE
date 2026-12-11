"""Hak akses diperiksa di lapisan service (bukan hanya menu)."""
import pytest

from core.errors import PermissionDenied
from core.permissions import has_permission, menu_for
from services import (billing_service, dashboard_service, doctor_service, exam_service, medicine_service, patient_service,
                      prescription_service, registration_service, report_service, settings_service, user_service)
from tests.conftest import PATIENT, make_examined_visit
from utils.timeutil import today_iso


def test_admin_permissions(conn, world, patient_id):
    a = world.admin
    assert user_service.list_users(conn, a)
    assert patient_service.search_patients(conn, a)[1] >= 1
    assert doctor_service.list_doctors(conn, a)
    assert medicine_service.list_medicines(conn, a)
    assert dashboard_service.get_dashboard(conn, a)["role"] == "admin"
    assert settings_service.get_settings(conn, a)
    assert report_service.generate(conn, a, "visits")
    # admin tidak berwenang pada pembayaran dan penyerahan obat
    with pytest.raises(PermissionDenied):
        billing_service.list_invoices(conn, a)
    with pytest.raises(PermissionDenied):
        prescription_service.dispense(conn, a, 1, {1: 1})
    with pytest.raises(PermissionDenied):
        exam_service.start_exam(conn, a, 1)


def test_receptionist_permissions(conn, world, patient_id):
    r = world.rec
    assert registration_service.list_queue(conn, r) == []
    assert billing_service.list_invoices(conn, r) == []
    assert patient_service.search_patients(conn, r)[1] == 1
    assert dashboard_service.get_dashboard(conn, r)["role"] == "receptionist"
    for fn, args in [(user_service.list_users, ()), (doctor_service.create_doctor, ()), (settings_service.get_settings, ()),
                     (settings_service.backup_database, ()), (report_service.generate, ("visits",)),
                     (exam_service.search_records, ()), (settings_service.audit_logs, ())]:
        if fn is settings_service.get_settings:
            continue  # pembacaan pengaturan dipakai bersama (nama klinik untuk dokumen)
        with pytest.raises(PermissionDenied):
            fn(conn, r, *args)
    with pytest.raises(PermissionDenied):
        settings_service.update_settings(conn, r, clinic_name="X" * 5)
    with pytest.raises(PermissionDenied):
        medicine_service.create_medicine(conn, r, code="ZZZ", name="Z", category="c", unit="u", price=1)
    with pytest.raises(PermissionDenied):
        doctor_service.add_schedule(conn, r, world.doc1_id, 0, "08:00", "09:00")


def test_receptionist_cannot_change_medical_record(conn, world, patient_id):
    vid, _ = make_examined_visit(conn, world, patient_id)
    with pytest.raises(PermissionDenied):
        exam_service.save_record(conn, world.rec, vid, finalize=False, diagnosis="Diubah resepsionis")
    with pytest.raises(PermissionDenied):
        exam_service.get_record(conn, world.rec, vid)
    # resepsionis tidak melihat rekam medis pada profil pasien
    prof = patient_service.get_profile(conn, world.rec, patient_id)
    assert prof["records"] == [] and prof["can_view_records"] is False


def test_doctor_cannot_access_admin_features(conn, world, patient_id):
    d = world.doc1
    for call in (lambda: user_service.list_users(conn, d), lambda: settings_service.update_settings(conn, d, clinic_name="Hack"),
                 lambda: settings_service.backup_database(conn, d), lambda: billing_service.list_invoices(conn, d),
                 lambda: billing_service.pay(conn, d, 1, 1000, "cash"), lambda: report_service.generate(conn, d, "visits"),
                 lambda: doctor_service.create_doctor(conn, d, full_name="x", specialization="y", license_no="zzzzz", phone="081200000009"),
                 lambda: medicine_service.add_stock(conn, d, world.med_pct, 5),
                 lambda: registration_service.register_visit(conn, d, patient_id, world.doc1_id, today_iso(), "x"),
                 lambda: prescription_service.dispense(conn, d, 1, {1: 1}),
                 lambda: settings_service.restore_database(conn, d, "x.db")):
        with pytest.raises(PermissionDenied):
            call()


def test_doctor_only_sees_assigned_visits_and_patients(conn, world, patient_id):
    vid, _ = make_examined_visit(conn, world, patient_id)          # dokter 1
    # dokter 2 tidak boleh mengakses kunjungan dokter 1
    with pytest.raises(PermissionDenied):
        exam_service.start_exam(conn, world.doc2, vid)
    with pytest.raises(PermissionDenied):
        exam_service.get_record(conn, world.doc2, vid)
    with pytest.raises(PermissionDenied):
        exam_service.save_record(conn, world.doc2, vid, finalize=False, diagnosis="x")
    with pytest.raises(PermissionDenied):
        prescription_service.create_prescription(conn, world.doc2, vid, [{"medicine_id": world.med_pct, "quantity": 1, "dosage": "a", "instructions": "b"}])
    with pytest.raises(PermissionDenied):
        patient_service.get_patient(conn, world.doc2, patient_id)
    assert patient_service.search_patients(conn, world.doc2)[1] == 0
    assert patient_service.search_patients(conn, world.doc1)[1] == 1
    assert registration_service.list_queue(conn, world.doc2) == []
    assert len(registration_service.list_queue(conn, world.doc1)) == 1
    assert exam_service.search_records(conn, world.doc2) == []


def test_unauthenticated_denied(conn, world):
    with pytest.raises(PermissionDenied):
        patient_service.search_patients(conn, None)


def test_menus_per_role(world):
    adm = {m[0] for m in menu_for(world.admin)}
    rec = {m[0] for m in menu_for(world.rec)}
    doc = {m[0] for m in menu_for(world.doc1)}
    assert {"users", "settings", "reports", "doctors", "records"} <= adm and "billing" not in adm
    assert {"billing", "dispense", "registration"} <= rec and not ({"users", "settings", "reports", "exam"} & rec)
    assert {"exam", "queue_own", "schedules_own"} <= doc and not ({"billing", "settings", "users", "reports"} & doc)
    assert not has_permission(world.doc1, "billing.pay")
