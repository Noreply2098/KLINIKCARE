"""Pendaftaran kunjungan dan antrean."""
from config import DAY_NAMES
from core.errors import BusinessRuleError, NotFound, PermissionDenied, ValidationError
from core.permissions import has_permission, require, require_any
from database.connection import transaction
from repositories import audit_repo, doctors_repo, patients_repo, visits_repo
from services import patient_service
from utils.timeutil import now, parse_date, today_iso


def _validate_complaint(complaint):
    c = (complaint or "").strip()
    if len(c) < 3:
        raise ValidationError("Keluhan awal wajib diisi (minimal 3 karakter).")
    if len(c) > 500:
        raise ValidationError("Keluhan maksimal 500 karakter.")
    return c


def _validate_date(visit_date, allow_past):
    try:
        d = parse_date(visit_date)
    except (ValueError, TypeError):
        raise ValidationError("Tanggal kunjungan tidak valid.")
    if not allow_past and d.isoformat() < today_iso():
        raise ValidationError("Tanggal kunjungan tidak boleh di masa lalu.")
    return d.isoformat()


def _schedule_error(conn, doctor_id, visit_date):
    """Kembalikan pesan kesalahan jika dokter tidak berpraktik pada tanggal tsb; None jika valid."""
    day = parse_date(visit_date).weekday()
    slots = [s for s in doctors_repo.schedule_list(conn, doctor_id, active_only=True) if s["day_of_week"] == day]
    if not slots:
        return f"Dokter tidak memiliki jadwal praktik pada hari {DAY_NAMES[day]}."
    if visit_date == today_iso():
        hhmm = now().strftime("%H:%M")
        if hhmm >= max(s["end_time"] for s in slots):
            return "Jam praktik dokter hari ini sudah berakhir."
    return None


def available_doctors(conn, actor, visit_date):
    """Dokter aktif yang berpraktik pada tanggal tertentu, lengkap dengan jam praktiknya."""
    require(actor, "registration.manage")
    visit_date = _validate_date(visit_date, allow_past=False)
    result = []
    for d in doctors_repo.list_all(conn, active_only=True):
        if _schedule_error(conn, d["id"], visit_date) is None:
            day = parse_date(visit_date).weekday()
            slots = [s for s in doctors_repo.schedule_list(conn, d["id"], True) if s["day_of_week"] == day]
            d["hours"] = ", ".join(f"{s['start_time']}-{s['end_time']}" for s in slots)
            result.append(d)
    return result


def register_visit(conn, actor, patient_id, doctor_id, visit_date, complaint, allow_past=False) -> int:
    require(actor, "registration.manage")
    complaint = _validate_complaint(complaint)
    visit_date = _validate_date(visit_date, allow_past)
    with transaction(conn):
        patient = patients_repo.get(conn, patient_id)
        if not patient:
            raise NotFound("Pasien tidak ditemukan.")
        if not patient["is_active"]:
            raise BusinessRuleError("Pasien nonaktif tidak dapat didaftarkan.")
        doctor = doctors_repo.get(conn, doctor_id)
        if not doctor:
            raise NotFound("Dokter tidak ditemukan.")
        if not doctor["is_active"]:
            raise BusinessRuleError("Dokter tidak aktif.")
        if not allow_past:
            err = _schedule_error(conn, doctor_id, visit_date)
            if err:
                raise BusinessRuleError(err)
        if visits_repo.find_active_duplicate(conn, patient_id, doctor_id, visit_date):
            raise BusinessRuleError("Pasien sudah terdaftar pada dokter dan tanggal yang sama.")
        qno = visits_repo.next_queue_no(conn, doctor_id, visit_date)
        vid = visits_repo.insert(conn, patient_id, doctor_id, visit_date, qno, complaint, actor["id"])
        audit_repo.log(conn, actor, "create", "visit", vid,
                       f"Pendaftaran {patient['medical_record_no']} ke dokter #{doctor_id} tgl {visit_date}, antrean {qno}")
    return vid


def register_new_patient_visit(conn, actor, patient_data: dict, doctor_id, visit_date, complaint):
    """Pasien baru + kunjungan dalam satu transaksi. Mengembalikan (patient_id, visit_id)."""
    require(actor, "registration.manage")
    require(actor, "patients.write")
    with transaction(conn):
        pid = patient_service.create_patient(conn, actor, **patient_data)
        vid = register_visit(conn, actor, pid, doctor_id, visit_date, complaint)
    return pid, vid


def cancel_visit(conn, actor, visit_id, reason):
    require(actor, "registration.manage")
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise ValidationError("Alasan pembatalan wajib diisi.")
    with transaction(conn):
        visit = visits_repo.get(conn, visit_id)
        if not visit:
            raise NotFound("Kunjungan tidak ditemukan.")
        if visit["status"] != "waiting":
            raise BusinessRuleError("Hanya kunjungan berstatus 'Menunggu' yang dapat dibatalkan.")
        visits_repo.set_status(conn, visit_id, "cancelled", reason)
        audit_repo.log(conn, actor, "cancel", "visit", visit_id, f"Kunjungan dibatalkan: {reason}")


def list_queue(conn, actor, visit_date=None, doctor_id=None, status=None):
    require_any(actor, "queue.view_all", "queue.view_own")
    if not has_permission(actor, "queue.view_all"):
        if not actor.get("doctor_id"):
            raise PermissionDenied("Akun dokter belum terhubung dengan data dokter.")
        doctor_id = actor["doctor_id"]
    d = parse_date(visit_date).isoformat() if visit_date else today_iso()
    rows = visits_repo.search(conn, date_from=d, date_to=d, doctor_id=doctor_id, status=status)
    return sorted(rows, key=lambda r: (r["doctor_id"], r["queue_no"]))


def list_visits(conn, actor, date_from=None, date_to=None, doctor_id=None, status=None, q=None):
    """Riwayat pendaftaran (admin/resepsionis)."""
    require(actor, "registration.manage")
    return visits_repo.search(conn, date_from, date_to, doctor_id, status, None, q)
