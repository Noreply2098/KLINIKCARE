"""Akses data doctors dan schedules."""
from utils.timeutil import now_iso


def insert(conn, d: dict, user_id=None) -> int:
    t = now_iso()
    cur = conn.execute(
        "INSERT INTO doctors (user_id, full_name, specialization, license_no, phone, is_active, created_at, updated_at) "
        "VALUES (?,?,?,?,?,1,?,?)", (user_id, d["full_name"], d["specialization"], d["license_no"], d["phone"], t, t))
    return cur.lastrowid


def update(conn, doctor_id, d: dict):
    conn.execute("UPDATE doctors SET full_name=?, specialization=?, license_no=?, phone=?, updated_at=? WHERE id=?",
                 (d["full_name"], d["specialization"], d["license_no"], d["phone"], now_iso(), doctor_id))


def set_active(conn, doctor_id, active):
    conn.execute("UPDATE doctors SET is_active=?, updated_at=? WHERE id=?",
                 (1 if active else 0, now_iso(), doctor_id))


def get(conn, doctor_id):
    r = conn.execute("SELECT d.*, u.username FROM doctors d LEFT JOIN users u ON u.id=d.user_id WHERE d.id=?",
                     (doctor_id,)).fetchone()
    return dict(r) if r else None


def get_by_user(conn, user_id):
    r = conn.execute("SELECT * FROM doctors WHERE user_id=?", (user_id,)).fetchone()
    return dict(r) if r else None


def list_all(conn, active_only=False, q=None):
    sql = "SELECT d.*, u.username FROM doctors d LEFT JOIN users u ON u.id=d.user_id WHERE 1=1"
    args = []
    if active_only:
        sql += " AND d.is_active=1"
    if q:
        sql += " AND (d.full_name LIKE ? OR d.specialization LIKE ? OR d.license_no LIKE ?)"
        args += [f"%{q}%"] * 3
    sql += " ORDER BY d.full_name COLLATE NOCASE"
    return [dict(r) for r in conn.execute(sql, args)]


# --- jadwal ---
def schedule_insert(conn, doctor_id, day, start, end) -> int:
    t = now_iso()
    cur = conn.execute("INSERT INTO schedules (doctor_id, day_of_week, start_time, end_time, is_active, created_at, "
                       "updated_at) VALUES (?,?,?,?,1,?,?)", (doctor_id, day, start, end, t, t))
    return cur.lastrowid


def schedule_update(conn, schedule_id, day, start, end):
    conn.execute("UPDATE schedules SET day_of_week=?, start_time=?, end_time=?, updated_at=? WHERE id=?",
                 (day, start, end, now_iso(), schedule_id))


def schedule_set_active(conn, schedule_id, active):
    conn.execute("UPDATE schedules SET is_active=?, updated_at=? WHERE id=?",
                 (1 if active else 0, now_iso(), schedule_id))


def schedule_get(conn, schedule_id):
    r = conn.execute("SELECT * FROM schedules WHERE id=?", (schedule_id,)).fetchone()
    return dict(r) if r else None


def schedule_list(conn, doctor_id=None, active_only=False):
    sql = ("SELECT s.*, d.full_name AS doctor_name, d.specialization FROM schedules s "
           "JOIN doctors d ON d.id=s.doctor_id WHERE 1=1")
    args = []
    if doctor_id:
        sql += " AND s.doctor_id=?"; args.append(doctor_id)
    if active_only:
        sql += " AND s.is_active=1"
    sql += " ORDER BY s.day_of_week, s.start_time, d.full_name"
    return [dict(r) for r in conn.execute(sql, args)]


def schedule_find_overlap(conn, doctor_id, day, start, end, exclude_id=None):
    r = conn.execute(
        "SELECT * FROM schedules WHERE doctor_id=? AND day_of_week=? AND is_active=1 AND id<>? "
        "AND start_time < ? AND end_time > ?", (doctor_id, day, exclude_id or 0, end, start)).fetchone()
    return dict(r) if r else None
