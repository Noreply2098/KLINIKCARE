"""Akses data patients."""
from utils.timeutil import now_iso


def next_mrn(conn) -> str:
    row = conn.execute("SELECT COALESCE(MAX(CAST(substr(medical_record_no, 4) AS INTEGER)), 0) + 1 "
                       "FROM patients").fetchone()
    return f"RM-{row[0]:06d}"


def insert(conn, mrn, d: dict) -> int:
    t = now_iso()
    cur = conn.execute(
        "INSERT INTO patients (medical_record_no, full_name, gender, birth_date, phone, address, blood_type, "
        "allergies, emergency_contact, is_active, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,1,?,?)",
        (mrn, d["full_name"], d["gender"], d["birth_date"], d["phone"], d["address"], d.get("blood_type"),
         d.get("allergies"), d.get("emergency_contact"), t, t))
    return cur.lastrowid


def update(conn, patient_id, d: dict):
    conn.execute(
        "UPDATE patients SET full_name=?, gender=?, birth_date=?, phone=?, address=?, blood_type=?, allergies=?, "
        "emergency_contact=?, updated_at=? WHERE id=?",
        (d["full_name"], d["gender"], d["birth_date"], d["phone"], d["address"], d.get("blood_type"),
         d.get("allergies"), d.get("emergency_contact"), now_iso(), patient_id))


def set_active(conn, patient_id, active):
    conn.execute("UPDATE patients SET is_active=?, updated_at=? WHERE id=?",
                 (1 if active else 0, now_iso(), patient_id))


def get(conn, patient_id):
    r = conn.execute("SELECT * FROM patients WHERE id=?", (patient_id,)).fetchone()
    return dict(r) if r else None


def find_duplicate(conn, full_name, birth_date, exclude_id=None):
    r = conn.execute("SELECT id FROM patients WHERE full_name=? COLLATE NOCASE AND birth_date=? AND id<>?",
                     (full_name, birth_date, exclude_id or 0)).fetchone()
    return r["id"] if r else None


def search(conn, q=None, status=None, gender=None, doctor_id=None, limit=20, offset=0):
    """Cari pasien. Jika doctor_id diisi, hanya pasien yang pernah ditugaskan ke dokter tersebut."""
    where, args = ["1=1"], []
    if q:
        like = f"%{q.strip()}%"
        where.append("(p.full_name LIKE ? OR p.medical_record_no LIKE ? OR p.phone LIKE ?)")
        args += [like, like, like]
    if status in ("active", "inactive"):
        where.append("p.is_active=?"); args.append(1 if status == "active" else 0)
    if gender in ("L", "P"):
        where.append("p.gender=?"); args.append(gender)
    if doctor_id:
        where.append("EXISTS (SELECT 1 FROM visits v WHERE v.patient_id=p.id AND v.doctor_id=?)")
        args.append(doctor_id)
    w = " AND ".join(where)
    total = conn.execute(f"SELECT COUNT(*) FROM patients p WHERE {w}", args).fetchone()[0]
    rows = conn.execute(f"SELECT p.* FROM patients p WHERE {w} ORDER BY p.full_name COLLATE NOCASE LIMIT ? OFFSET ?",
                        args + [limit, offset]).fetchall()
    return [dict(r) for r in rows], total
