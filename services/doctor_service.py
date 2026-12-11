"""Layanan dokter dan jadwal praktik."""
import sqlite3

from config import DAY_NAMES
from core import security
from core.errors import BusinessRuleError, NotFound, PermissionDenied, ValidationError
from core.permissions import has_permission, require, require_any
from core.schemas import DoctorIn, ScheduleIn, UserIn, parse
from database.connection import transaction
from repositories import audit_repo, doctors_repo, users_repo
from utils.timeutil import today_iso


def _unique_license(conn, license_no, exclude_id=None):
    r = conn.execute("SELECT id FROM doctors WHERE license_no=? AND id<>?", (license_no, exclude_id or 0)).fetchone()
    if r:
        raise BusinessRuleError("Nomor izin praktik sudah terdaftar.")


def create_doctor(conn, actor, create_account=None, link_user_id=None, **data) -> int:
    """create_account: dict(username, password) untuk membuat akun dokter sekaligus (atomik)."""
    require(actor, "doctors.manage")
    d = parse(DoctorIn, **data).model_dump()
    with transaction(conn):
        _unique_license(conn, d["license_no"])
        user_id = link_user_id
        if create_account:
            u = parse(UserIn, username=create_account["username"], full_name=d["full_name"], role="doctor")
            security.validate_password_strength(create_account["password"])
            if users_repo.get_by_username(conn, u.username):
                raise BusinessRuleError("Username sudah digunakan.")
            user_id = users_repo.insert(conn, u.username, security.hash_password(create_account["password"]),
                                        u.full_name, "doctor")
            audit_repo.log(conn, actor, "create", "user", user_id, f"Akun dokter dibuat: {u.username}")
        elif user_id:
            user = users_repo.get(conn, user_id)
            if not user or user["role"] != "doctor":
                raise ValidationError("Akun yang dipilih bukan akun dokter.")
            if doctors_repo.get_by_user(conn, user_id):
                raise BusinessRuleError("Akun tersebut sudah terhubung ke dokter lain.")
        did = doctors_repo.insert(conn, d, user_id)
        audit_repo.log(conn, actor, "create", "doctor", did, f"Dokter ditambahkan: {d['full_name']}")
    return did


def update_doctor(conn, actor, doctor_id, **data):
    require(actor, "doctors.manage")
    if not doctors_repo.get(conn, doctor_id):
        raise NotFound("Dokter tidak ditemukan.")
    d = parse(DoctorIn, **data).model_dump()
    with transaction(conn):
        _unique_license(conn, d["license_no"], doctor_id)
        doctors_repo.update(conn, doctor_id, d)
        audit_repo.log(conn, actor, "update", "doctor", doctor_id, "Data dokter diubah")


def set_active(conn, actor, doctor_id, active: bool):
    require(actor, "doctors.manage")
    if not doctors_repo.get(conn, doctor_id):
        raise NotFound("Dokter tidak ditemukan.")
    if not active:
        n = conn.execute("SELECT COUNT(*) FROM visits WHERE doctor_id=? AND visit_date>=? "
                         "AND status IN ('waiting','in_progress')", (doctor_id, today_iso())).fetchone()[0]
        if n:
            raise BusinessRuleError("Dokter masih memiliki kunjungan yang belum selesai/ dibatalkan.")
    with transaction(conn):
        doctors_repo.set_active(conn, doctor_id, active)
        audit_repo.log(conn, actor, "activate" if active else "deactivate", "doctor", doctor_id,
                       "Dokter diaktifkan" if active else "Dokter dinonaktifkan")


def list_doctors(conn, actor, active_only=False, q=None):
    require_any(actor, "doctors.manage", "registration.manage", "schedules.view_all", "queue.view_all")
    return doctors_repo.list_all(conn, active_only, q)


def get_doctor(conn, actor, doctor_id):
    require_any(actor, "doctors.manage", "registration.manage", "schedules.view_all")
    d = doctors_repo.get(conn, doctor_id)
    if not d:
        raise NotFound("Dokter tidak ditemukan.")
    return d


# ---------------- jadwal ----------------
def _check_overlap(conn, doctor_id, day, start, end, exclude_id=None):
    clash = doctors_repo.schedule_find_overlap(conn, doctor_id, day, start, end, exclude_id)
    if clash:
        raise BusinessRuleError(
            f"Jadwal bertabrakan dengan jadwal {DAY_NAMES[clash['day_of_week']]} "
            f"{clash['start_time']}-{clash['end_time']}.")


def add_schedule(conn, actor, doctor_id, day_of_week, start_time, end_time) -> int:
    require(actor, "schedules.manage")
    if not doctors_repo.get(conn, doctor_id):
        raise NotFound("Dokter tidak ditemukan.")
    s = parse(ScheduleIn, day_of_week=day_of_week, start_time=start_time, end_time=end_time)
    with transaction(conn):
        _check_overlap(conn, doctor_id, s.day_of_week, s.start_time, s.end_time)
        sid = doctors_repo.schedule_insert(conn, doctor_id, s.day_of_week, s.start_time, s.end_time)
        audit_repo.log(conn, actor, "create", "schedule", sid,
                       f"Jadwal {DAY_NAMES[s.day_of_week]} {s.start_time}-{s.end_time} dokter #{doctor_id}")
    return sid


def update_schedule(conn, actor, schedule_id, day_of_week, start_time, end_time):
    require(actor, "schedules.manage")
    sch = doctors_repo.schedule_get(conn, schedule_id)
    if not sch:
        raise NotFound("Jadwal tidak ditemukan.")
    s = parse(ScheduleIn, day_of_week=day_of_week, start_time=start_time, end_time=end_time)
    with transaction(conn):
        if sch["is_active"]:
            _check_overlap(conn, sch["doctor_id"], s.day_of_week, s.start_time, s.end_time, schedule_id)
        doctors_repo.schedule_update(conn, schedule_id, s.day_of_week, s.start_time, s.end_time)
        audit_repo.log(conn, actor, "update", "schedule", schedule_id, "Jadwal diubah")


def set_schedule_active(conn, actor, schedule_id, active: bool):
    require(actor, "schedules.manage")
    sch = doctors_repo.schedule_get(conn, schedule_id)
    if not sch:
        raise NotFound("Jadwal tidak ditemukan.")
    with transaction(conn):
        if active:
            _check_overlap(conn, sch["doctor_id"], sch["day_of_week"], sch["start_time"], sch["end_time"], schedule_id)
        doctors_repo.schedule_set_active(conn, schedule_id, active)
        audit_repo.log(conn, actor, "activate" if active else "deactivate", "schedule", schedule_id,
                       "Jadwal diaktifkan" if active else "Jadwal dinonaktifkan")


def list_schedules(conn, actor, doctor_id=None, active_only=False):
    """Admin/resepsionis melihat semua; dokter hanya jadwal sendiri."""
    require_any(actor, "schedules.manage", "schedules.view_all", "schedules.view_own")
    if not has_permission(actor, "schedules.view_all") and not has_permission(actor, "schedules.manage"):
        if not actor.get("doctor_id"):
            raise PermissionDenied("Akun dokter belum terhubung dengan data dokter.")
        doctor_id = actor["doctor_id"]
    return doctors_repo.schedule_list(conn, doctor_id, active_only)


def weekly_grid(schedules):
    """Kelompokkan jadwal per hari: {0: [..], ..., 6: [..]}."""
    grid = {i: [] for i in range(7)}
    for s in schedules:
        grid[s["day_of_week"]].append(s)
    return grid
