"""Pemeriksaan dan rekam medis. Dokter hanya dapat memproses kunjungan yang ditugaskan kepadanya."""
import json

from core.errors import BusinessRuleError, NotFound, PermissionDenied, ValidationError
from core.permissions import has_permission, require, require_any
from core.schemas import VitalsIn, parse
from database.connection import transaction
from repositories import audit_repo, billing_repo, prescriptions_repo, visits_repo
from services import billing_service
from utils.timeutil import today_iso

RECORD_FIELDS = ("complaint", "systolic", "diastolic", "temperature", "weight_kg", "height_cm", "diagnosis",
                 "procedure_name", "procedure_fee", "doctor_notes")


def _own_visit(conn, actor, visit_id) -> dict:
    require(actor, "exam.perform")
    visit = visits_repo.get(conn, visit_id)
    if not visit:
        raise NotFound("Kunjungan tidak ditemukan.")
    if not actor.get("doctor_id") or visit["doctor_id"] != actor["doctor_id"]:
        raise PermissionDenied("Kunjungan ini tidak ditugaskan kepada Anda.")
    return visit


def start_exam(conn, actor, visit_id):
    """Menunggu -> Diperiksa."""
    with transaction(conn):
        visit = _own_visit(conn, actor, visit_id)
        if visit["status"] != "waiting":
            raise BusinessRuleError("Hanya kunjungan berstatus 'Menunggu' yang dapat dimulai.")
        if visit["visit_date"] != today_iso():
            raise BusinessRuleError("Pemeriksaan hanya dapat dimulai pada tanggal kunjungan.")
        visits_repo.set_status(conn, visit_id, "in_progress")
        audit_repo.log(conn, actor, "start_exam", "visit", visit_id, "Pemeriksaan dimulai")


def get_record(conn, actor, visit_id):
    """Rekam medis satu kunjungan. Dokter: milik sendiri; admin: semua; resepsionis: ditolak."""
    require_any(actor, "exam.perform", "records.read_all", "records.read_own")
    visit = visits_repo.get(conn, visit_id)
    if not visit:
        raise NotFound("Kunjungan tidak ditemukan.")
    if not has_permission(actor, "records.read_all"):
        if not actor.get("doctor_id") or visit["doctor_id"] != actor["doctor_id"]:
            raise PermissionDenied("Anda tidak berwenang mengakses rekam medis kunjungan ini.")
    return visits_repo.record_get_by_visit(conn, visit_id)


def save_record(conn, actor, visit_id, finalize=False, **fields) -> int:
    """Simpan (draf/koreksi) atau selesaikan pemeriksaan. Diagnosis wajib saat diselesaikan."""
    data = parse(VitalsIn, **fields).model_dump()
    data["diagnosis"] = (data.get("diagnosis") or "").strip()
    if finalize and not data["diagnosis"]:
        raise ValidationError("Diagnosis wajib diisi sebelum pemeriksaan diselesaikan.")
    with transaction(conn):
        visit = _own_visit(conn, actor, visit_id)
        if visit["status"] not in ("in_progress", "examined"):
            raise BusinessRuleError("Rekam medis hanya dapat diisi untuk kunjungan yang sedang diperiksa.")
        record = visits_repo.record_get_by_visit(conn, visit_id)
        if record and record["is_final"] and visit["status"] != "examined":
            raise BusinessRuleError("Rekam medis sudah final dan tidak dapat diubah.")
        if record and record["is_final"] and not data["diagnosis"]:
            raise ValidationError("Diagnosis tidak boleh dikosongkan pada rekam medis final.")
        if record:
            before = {k: record[k] for k in RECORD_FIELDS}
            visits_repo.record_update(conn, record["id"], data, actor["id"])
            rid = record["id"]
            if record["is_final"]:
                billing_service.sync_procedure_item(conn, visit_id, data["procedure_name"], data["procedure_fee"])
                changed = {k: [before[k], data[k]] for k in RECORD_FIELDS if before[k] != data[k]}
                audit_repo.log(conn, actor, "correct", "medical_record", rid,
                               "Koreksi rekam medis: " + json.dumps(changed, ensure_ascii=False, default=str))
            else:
                audit_repo.log(conn, actor, "update", "medical_record", rid, "Draf pemeriksaan disimpan")
        else:
            rid = visits_repo.record_insert(conn, visit_id, data, actor["id"])
            visits_repo.record_update(conn, rid, data, actor["id"])
            audit_repo.log(conn, actor, "create", "medical_record", rid, "Pemeriksaan dibuat")
        if finalize and not (record and record["is_final"]):
            visits_repo.record_finalize(conn, rid)
            visits_repo.set_status(conn, visit_id, "examined")
            billing_service.create_invoice_for_visit(conn, visit_id, data["procedure_name"], data["procedure_fee"])
            audit_repo.log(conn, actor, "finalize", "medical_record", rid, "Pemeriksaan diselesaikan, tagihan dibuat")
    return rid


def doctor_patient_records(conn, actor, patient_id):
    """Riwayat pemeriksaan pasien yang relevan: hanya dari kunjungan milik dokter ini (admin: semua)."""
    require_any(actor, "records.read_own", "records.read_all")
    if has_permission(actor, "records.read_all"):
        return visits_repo.records_for_patient(conn, patient_id)
    return visits_repo.records_for_patient(conn, patient_id, actor.get("doctor_id") or 0)


def search_records(conn, actor, date_from=None, date_to=None, doctor_id=None, q=None):
    """Telusuri rekam medis (admin: semua; dokter: hanya miliknya)."""
    require_any(actor, "records.read_all", "records.read_own")
    if not has_permission(actor, "records.read_all"):
        doctor_id = actor.get("doctor_id") or 0
    return visits_repo.records_search(conn, date_from, date_to, doctor_id, q)
