"""CRUD pasien, dokter, jadwal dokter."""
import pytest

from core.errors import BusinessRuleError, NotFound, ValidationError
from repositories import patients_repo
from services import doctor_service, patient_service, registration_service
from tests.conftest import PATIENT, make_examined_visit
from utils.timeutil import today_iso


# ---------------- pasien ----------------
def test_create_patient_generates_unique_mrn(conn, world):
    a = patient_service.create_patient(conn, world.rec, **PATIENT)
    b = patient_service.create_patient(conn, world.rec, **{**PATIENT, "full_name": "Siti Aminah"})
    ma, mb = patients_repo.get(conn, a)["medical_record_no"], patients_repo.get(conn, b)["medical_record_no"]
    assert ma == "RM-000001" and mb == "RM-000002" and ma != mb


def test_duplicate_patient_rejected(conn, world, patient_id):
    with pytest.raises(BusinessRuleError):
        patient_service.create_patient(conn, world.admin, **PATIENT)


@pytest.mark.parametrize("field,value", [("full_name", "A"), ("gender", "X"), ("birth_date", "2999-01-01"), ("birth_date", "bukan-tanggal"),
                                         ("phone", "123"), ("address", "abc"), ("blood_type", "Z")])
def test_patient_validation(conn, world, field, value):
    with pytest.raises(ValidationError):
        patient_service.create_patient(conn, world.rec, **{**PATIENT, field: value})


def test_update_patient_and_audit(conn, world, patient_id):
    patient_service.update_patient(conn, world.rec, patient_id, **{**PATIENT, "phone": "081299998888", "allergies": "Penisilin"})
    p = patients_repo.get(conn, patient_id)
    assert p["phone"] == "081299998888" and p["allergies"] == "Penisilin"
    assert conn.execute("SELECT COUNT(*) FROM audit_logs WHERE entity='patient' AND action='update'").fetchone()[0] == 1
    with pytest.raises(NotFound):
        patient_service.update_patient(conn, world.rec, 9999, **PATIENT)


def test_search_and_filter_patients(conn, world, patient_id):
    patient_service.create_patient(conn, world.rec, **{**PATIENT, "full_name": "Siti Aminah", "gender": "P"})
    assert patient_service.search_patients(conn, world.rec, q="siti")[1] == 1
    assert patient_service.search_patients(conn, world.rec, q="RM-000001")[1] == 1
    assert patient_service.search_patients(conn, world.rec, gender="P")[1] == 1
    assert patient_service.search_patients(conn, world.rec, status="inactive")[1] == 0


def test_deactivate_patient_rules_and_history_kept(conn, world, patient_id):
    registration_service.register_visit(conn, world.rec, patient_id, world.doc1_id, today_iso(), "Batuk")
    with pytest.raises(BusinessRuleError):
        patient_service.set_active(conn, world.rec, patient_id, False)
    other = patient_service.create_patient(conn, world.rec, **{**PATIENT, "full_name": "Rina Ayu"})
    patient_service.set_active(conn, world.rec, other, False)
    assert patients_repo.get(conn, other)["is_active"] == 0           # data tidak dihapus
    with pytest.raises(BusinessRuleError):
        registration_service.register_visit(conn, world.rec, other, world.doc1_id, today_iso(), "x kel")
    patient_service.set_active(conn, world.rec, other, True)


def test_patient_profile_history(conn, world, patient_id):
    make_examined_visit(conn, world, patient_id)
    prof = patient_service.get_profile(conn, world.admin, patient_id)
    assert len(prof["visits"]) == 1 and prof["records"][0]["diagnosis"] == "ISPA"


# ---------------- dokter ----------------
def test_doctor_crud(conn, world):
    did = doctor_service.create_doctor(conn, world.admin, full_name="dr. Baru", specialization="Gigi", license_no="SIP-9999", phone="081211112222")
    doctor_service.update_doctor(conn, world.admin, did, full_name="dr. Baru S", specialization="Gigi", license_no="SIP-9999", phone="081211113333")
    assert doctor_service.get_doctor(conn, world.admin, did)["full_name"] == "dr. Baru S"
    doctor_service.set_active(conn, world.admin, did, False)
    assert doctor_service.get_doctor(conn, world.admin, did)["is_active"] == 0
    assert did not in [d["id"] for d in doctor_service.list_doctors(conn, world.admin, active_only=True)]
    assert did in [d["id"] for d in doctor_service.list_doctors(conn, world.admin)]


def test_doctor_unique_license_and_validation(conn, world):
    with pytest.raises(BusinessRuleError):
        doctor_service.create_doctor(conn, world.admin, full_name="dr. X Y", specialization="Umum", license_no="SIP-0001", phone="081211112222")
    with pytest.raises(ValidationError):
        doctor_service.create_doctor(conn, world.admin, full_name="dr. X Y", specialization="", license_no="SIP-7777", phone="081211112222")


def test_doctor_create_account_is_atomic(conn, world):
    with pytest.raises(BusinessRuleError):                       # username sudah dipakai -> dokter tidak ikut tersimpan
        doctor_service.create_doctor(conn, world.admin, create_account={"username": "admin", "password": "Dokter#2026"},
                                     full_name="dr. Gagal", specialization="Umum", license_no="SIP-5555", phone="081211112222")
    assert conn.execute("SELECT COUNT(*) FROM doctors WHERE license_no='SIP-5555'").fetchone()[0] == 0


# ---------------- jadwal ----------------
def test_schedule_overlap_rejected_adjacent_allowed(conn, world):
    did = doctor_service.create_doctor(conn, world.admin, full_name="dr. Jadwal", specialization="Umum", license_no="SIP-3333", phone="081211112222")
    s1 = doctor_service.add_schedule(conn, world.admin, did, 0, "08:00", "12:00")
    with pytest.raises(BusinessRuleError):
        doctor_service.add_schedule(conn, world.admin, did, 0, "11:00", "13:00")
    with pytest.raises(BusinessRuleError):
        doctor_service.add_schedule(conn, world.admin, did, 0, "09:00", "10:00")
    s2 = doctor_service.add_schedule(conn, world.admin, did, 0, "12:00", "15:00")       # menempel = boleh
    doctor_service.add_schedule(conn, world.admin, did, 1, "08:00", "12:00")            # hari lain = boleh
    with pytest.raises(BusinessRuleError):
        doctor_service.update_schedule(conn, world.admin, s2, 0, "11:00", "15:00")
    doctor_service.update_schedule(conn, world.admin, s1, 0, "07:00", "11:00")          # tidak bentrok dengan dirinya sendiri
    doctor_service.set_schedule_active(conn, world.admin, s2, False)
    doctor_service.add_schedule(conn, world.admin, did, 0, "12:00", "14:00")            # jadwal nonaktif tidak membuat bentrok
    with pytest.raises(BusinessRuleError):
        doctor_service.set_schedule_active(conn, world.admin, s2, True)


@pytest.mark.parametrize("day,start,end", [(7, "08:00", "09:00"), (0, "10:00", "09:00"), (0, "10:00", "10:00"), (0, "8:00", "9:00"), (0, "25:00", "26:00")])
def test_schedule_validation(conn, world, day, start, end):
    with pytest.raises(ValidationError):
        doctor_service.add_schedule(conn, world.admin, world.doc1_id, day, start, end)


def test_weekly_grid_and_own_schedule(conn, world):
    own = doctor_service.list_schedules(conn, world.doc1)
    assert {s["doctor_id"] for s in own} == {world.doc1_id} and len(own) == 7
    grid = doctor_service.weekly_grid(doctor_service.list_schedules(conn, world.admin))
    assert sorted(grid) == list(range(7)) and len(grid[0]) == 2
