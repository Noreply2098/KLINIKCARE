"""Akses data visits dan medical_records."""
from utils.timeutil import now_iso

VISIT_SELECT = ("SELECT v.*, p.full_name AS patient_name, p.medical_record_no, p.birth_date, p.gender, "
                "d.full_name AS doctor_name, d.specialization FROM visits v "
                "JOIN patients p ON p.id=v.patient_id JOIN doctors d ON d.id=v.doctor_id")


def next_queue_no(conn, doctor_id, visit_date) -> int:
    r = conn.execute("SELECT COALESCE(MAX(queue_no),0)+1 FROM visits WHERE doctor_id=? AND visit_date=?",
                     (doctor_id, visit_date)).fetchone()
    return r[0]


def insert(conn, patient_id, doctor_id, visit_date, queue_no, complaint, created_by) -> int:
    t = now_iso()
    cur = conn.execute(
        "INSERT INTO visits (patient_id, doctor_id, visit_date, queue_no, complaint, status, created_by, created_at, "
        "updated_at) VALUES (?,?,?,?,?,'waiting',?,?,?)",
        (patient_id, doctor_id, visit_date, queue_no, complaint, created_by, t, t))
    return cur.lastrowid


def get(conn, visit_id):
    r = conn.execute(VISIT_SELECT + " WHERE v.id=?", (visit_id,)).fetchone()
    return dict(r) if r else None


def set_status(conn, visit_id, status, cancel_reason=None):
    conn.execute("UPDATE visits SET status=?, cancel_reason=COALESCE(?, cancel_reason), updated_at=? WHERE id=?",
                 (status, cancel_reason, now_iso(), visit_id))


def find_active_duplicate(conn, patient_id, doctor_id, visit_date):
    r = conn.execute("SELECT id FROM visits WHERE patient_id=? AND doctor_id=? AND visit_date=? "
                     "AND status<>'cancelled'", (patient_id, doctor_id, visit_date)).fetchone()
    return r["id"] if r else None


def search(conn, date_from=None, date_to=None, doctor_id=None, status=None, patient_id=None, q=None,
           limit=500, offset=0):
    where, args = ["1=1"], []
    if date_from:
        where.append("v.visit_date >= ?"); args.append(date_from)
    if date_to:
        where.append("v.visit_date <= ?"); args.append(date_to)
    if doctor_id:
        where.append("v.doctor_id = ?"); args.append(doctor_id)
    if status:
        where.append("v.status = ?"); args.append(status)
    if patient_id:
        where.append("v.patient_id = ?"); args.append(patient_id)
    if q:
        where.append("(p.full_name LIKE ? OR p.medical_record_no LIKE ?)"); args += [f"%{q}%", f"%{q}%"]
    w = " AND ".join(where)
    sql = (VISIT_SELECT + f" WHERE {w} ORDER BY v.visit_date DESC, v.doctor_id, v.queue_no LIMIT ? OFFSET ?")
    return [dict(r) for r in conn.execute(sql, args + [limit, offset])]


# --- rekam medis ---
def record_get_by_visit(conn, visit_id):
    r = conn.execute("SELECT * FROM medical_records WHERE visit_id=?", (visit_id,)).fetchone()
    return dict(r) if r else None


def record_insert(conn, visit_id, d: dict, user_id) -> int:
    t = now_iso()
    cur = conn.execute(
        "INSERT INTO medical_records (visit_id, complaint, systolic, diastolic, temperature, weight_kg, height_cm, "
        "diagnosis, procedure_name, procedure_fee, doctor_notes, is_final, created_at, updated_at, updated_by) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,0,?,?,?)",
        (visit_id, d.get("complaint"), d.get("systolic"), d.get("diastolic"), d.get("temperature"),
         d.get("weight_kg"), d.get("height_cm"), d.get("diagnosis") or "", d.get("procedure_name"),
         d.get("procedure_fee", 0), d.get("doctor_notes"), t, t, user_id))
    return cur.lastrowid


def record_update(conn, record_id, d: dict, user_id):
    conn.execute(
        "UPDATE medical_records SET complaint=?, systolic=?, diastolic=?, temperature=?, weight_kg=?, height_cm=?, "
        "diagnosis=?, procedure_name=?, procedure_fee=?, doctor_notes=?, updated_at=?, updated_by=? WHERE id=?",
        (d.get("complaint"), d.get("systolic"), d.get("diastolic"), d.get("temperature"), d.get("weight_kg"),
         d.get("height_cm"), d.get("diagnosis") or "", d.get("procedure_name"), d.get("procedure_fee", 0),
         d.get("doctor_notes"), now_iso(), user_id, record_id))


def record_finalize(conn, record_id):
    conn.execute("UPDATE medical_records SET is_final=1, updated_at=? WHERE id=?", (now_iso(), record_id))


def records_for_patient(conn, patient_id, doctor_id=None):
    sql = ("SELECT r.*, v.visit_date, v.queue_no, v.status AS visit_status, v.doctor_id, d.full_name AS doctor_name "
           "FROM medical_records r JOIN visits v ON v.id=r.visit_id JOIN doctors d ON d.id=v.doctor_id "
           "WHERE v.patient_id=?")
    args = [patient_id]
    if doctor_id:
        sql += " AND v.doctor_id=?"; args.append(doctor_id)
    sql += " ORDER BY v.visit_date DESC, r.id DESC"
    return [dict(r) for r in conn.execute(sql, args)]


def records_search(conn, date_from=None, date_to=None, doctor_id=None, q=None, limit=300):
    sql = ("SELECT r.*, v.visit_date, v.queue_no, v.doctor_id, d.full_name AS doctor_name, p.full_name AS patient_name, "
           "p.medical_record_no FROM medical_records r JOIN visits v ON v.id=r.visit_id "
           "JOIN doctors d ON d.id=v.doctor_id JOIN patients p ON p.id=v.patient_id WHERE 1=1")
    args = []
    if date_from:
        sql += " AND v.visit_date>=?"; args.append(date_from)
    if date_to:
        sql += " AND v.visit_date<=?"; args.append(date_to)
    if doctor_id:
        sql += " AND v.doctor_id=?"; args.append(doctor_id)
    if q:
        sql += " AND (p.full_name LIKE ? OR p.medical_record_no LIKE ? OR r.diagnosis LIKE ?)"; args += [f"%{q}%"] * 3
    sql += " ORDER BY v.visit_date DESC, r.id DESC LIMIT ?"; args.append(limit)
    return [dict(r) for r in conn.execute(sql, args)]
