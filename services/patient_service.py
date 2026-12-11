"""Layanan data pasien."""
from core.errors import BusinessRuleError, NotFound, PermissionDenied
from core.permissions import has_permission, require, require_any
from core.schemas import PatientIn, parse
from database.connection import transaction
from repositories import audit_repo, patients_repo, visits_repo

ACTIVE_VISIT_STATUSES = ("waiting", "in_progress", "examined")


def create_patient(conn, actor, **data) -> int:
    require(actor, "patients.write")
    p = parse(PatientIn, **data).model_dump()
    with transaction(conn):
        if patients_repo.find_duplicate(conn, p["full_name"], p["birth_date"]):
            raise BusinessRuleError("Pasien dengan nama dan tanggal lahir yang sama sudah terdaftar.")
        mrn = patients_repo.next_mrn(conn)
        pid = patients_repo.insert(conn, mrn, p)
        audit_repo.log(conn, actor, "create", "patient", pid, f"Pasien baru {mrn}")
    return pid


def update_patient(conn, actor, patient_id, **data):
    require(actor, "patients.write")
    if not patients_repo.get(conn, patient_id):
        raise NotFound("Pasien tidak ditemukan.")
    p = parse(PatientIn, **data).model_dump()
    with transaction(conn):
        if patients_repo.find_duplicate(conn, p["full_name"], p["birth_date"], exclude_id=patient_id):
            raise BusinessRuleError("Pasien lain dengan nama dan tanggal lahir yang sama sudah ada.")
        patients_repo.update(conn, patient_id, p)
        audit_repo.log(conn, actor, "update", "patient", patient_id, "Data pasien diubah")


def set_active(conn, actor, patient_id, active: bool):
    require(actor, "patients.write")
    if not patients_repo.get(conn, patient_id):
        raise NotFound("Pasien tidak ditemukan.")
    if not active:
        n = conn.execute("SELECT COUNT(*) FROM visits WHERE patient_id=? AND status IN ('waiting','in_progress','examined')",
                         (patient_id,)).fetchone()[0]
        if n:
            raise BusinessRuleError("Pasien masih memiliki kunjungan aktif dan tidak dapat dinonaktifkan.")
    with transaction(conn):
        patients_repo.set_active(conn, patient_id, active)
        audit_repo.log(conn, actor, "activate" if active else "deactivate", "patient", patient_id,
                       "Pasien diaktifkan" if active else "Pasien dinonaktifkan")


def search_patients(conn, actor, q=None, status=None, gender=None, page=1, page_size=15):
    """Admin/resepsionis: semua pasien. Dokter: hanya pasien yang pernah ditugaskan kepadanya."""
    require_any(actor, "patients.view", "patients.view_assigned")
    doctor_id = None
    if not has_permission(actor, "patients.view"):
        doctor_id = actor.get("doctor_id")
        if not doctor_id:
            raise PermissionDenied("Akun dokter belum terhubung dengan data dokter.")
    return patients_repo.search(conn, q, status, gender, doctor_id, page_size, (max(page, 1) - 1) * page_size)


def get_patient(conn, actor, patient_id) -> dict:
    require_any(actor, "patients.view", "patients.view_assigned")
    patient = patients_repo.get(conn, patient_id)
    if not patient:
        raise NotFound("Pasien tidak ditemukan.")
    if not has_permission(actor, "patients.view"):
        n = conn.execute("SELECT COUNT(*) FROM visits WHERE patient_id=? AND doctor_id=?",
                         (patient_id, actor.get("doctor_id") or 0)).fetchone()[0]
        if not n:
            raise PermissionDenied("Pasien ini tidak ditugaskan kepada Anda.")
    return patient


def get_profile(conn, actor, patient_id) -> dict:
    """Profil pasien lengkap: data, riwayat kunjungan, dan rekam medis sesuai kewenangan."""
    patient = get_patient(conn, actor, patient_id)
    doctor_scope = actor.get("doctor_id") if actor["role"] == "doctor" else None
    visits = visits_repo.search(conn, patient_id=patient_id, doctor_id=doctor_scope)
    records = []
    if has_permission(actor, "records.read_all"):
        records = visits_repo.records_for_patient(conn, patient_id)
    elif has_permission(actor, "records.read_own"):
        records = visits_repo.records_for_patient(conn, patient_id, doctor_scope)
    return {"patient": patient, "visits": visits, "records": records,
            "can_view_records": has_permission(actor, "records.read_all") or has_permission(actor, "records.read_own")}
