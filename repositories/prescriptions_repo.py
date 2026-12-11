"""Akses data prescriptions dan prescription_details."""
from utils.timeutil import now_iso


def insert(conn, visit_id, record_id, doctor_id, notes) -> int:
    t = now_iso()
    cur = conn.execute("INSERT INTO prescriptions (visit_id, medical_record_id, doctor_id, status, notes, created_at, "
                       "updated_at) VALUES (?,?,?,'pending',?,?,?)", (visit_id, record_id, doctor_id, notes, t, t))
    return cur.lastrowid


def insert_detail(conn, rx_id, medicine_id, qty, dosage, instructions) -> int:
    cur = conn.execute("INSERT INTO prescription_details (prescription_id, medicine_id, quantity, dispensed_qty, "
                       "dosage, instructions) VALUES (?,?,?,0,?,?)", (rx_id, medicine_id, qty, dosage, instructions))
    return cur.lastrowid


def get(conn, rx_id):
    r = conn.execute(
        "SELECT rx.*, v.visit_date, v.status AS visit_status, p.full_name AS patient_name, p.medical_record_no, "
        "d.full_name AS doctor_name FROM prescriptions rx JOIN visits v ON v.id=rx.visit_id "
        "JOIN patients p ON p.id=v.patient_id JOIN doctors d ON d.id=rx.doctor_id WHERE rx.id=?", (rx_id,)).fetchone()
    return dict(r) if r else None


def details(conn, rx_id):
    return [dict(r) for r in conn.execute(
        "SELECT pd.*, m.code, m.name AS medicine_name, m.unit, m.price AS current_price, m.stock, m.expiry_date "
        "FROM prescription_details pd JOIN medicines m ON m.id=pd.medicine_id WHERE pd.prescription_id=? "
        "ORDER BY pd.id", (rx_id,))]


def detail_get(conn, detail_id):
    r = conn.execute("SELECT * FROM prescription_details WHERE id=?", (detail_id,)).fetchone()
    return dict(r) if r else None


def add_dispensed(conn, detail_id, qty):
    conn.execute("UPDATE prescription_details SET dispensed_qty=dispensed_qty+? WHERE id=?", (qty, detail_id))


def set_status(conn, rx_id, status):
    conn.execute("UPDATE prescriptions SET status=?, updated_at=? WHERE id=?", (status, now_iso(), rx_id))


def search(conn, doctor_id=None, status=None, visit_id=None, q=None, date_from=None, date_to=None, limit=300):
    sql = ("SELECT rx.*, v.visit_date, v.status AS visit_status, p.full_name AS patient_name, "
           "p.medical_record_no, d.full_name AS doctor_name, "
           "(SELECT COUNT(*) FROM prescription_details x WHERE x.prescription_id=rx.id) AS item_count "
           "FROM prescriptions rx JOIN visits v ON v.id=rx.visit_id JOIN patients p ON p.id=v.patient_id "
           "JOIN doctors d ON d.id=rx.doctor_id WHERE 1=1")
    args = []
    if doctor_id:
        sql += " AND rx.doctor_id=?"; args.append(doctor_id)
    if status:
        sql += " AND rx.status=?"; args.append(status)
    if visit_id:
        sql += " AND rx.visit_id=?"; args.append(visit_id)
    if q:
        sql += " AND (p.full_name LIKE ? OR p.medical_record_no LIKE ?)"; args += [f"%{q}%"] * 2
    if date_from:
        sql += " AND v.visit_date>=?"; args.append(date_from)
    if date_to:
        sql += " AND v.visit_date<=?"; args.append(date_to)
    sql += " ORDER BY rx.id DESC LIMIT ?"; args.append(limit)
    return [dict(r) for r in conn.execute(sql, args)]


def dispense_history(conn, rx_id):
    return [dict(r) for r in conn.execute(
        "SELECT mm.id, mm.created_at, mm.quantity, mm.note, md.code, md.name AS medicine_name, md.unit, "
        "u.full_name AS user_name FROM medicine_movements mm "
        "JOIN prescription_details pd ON pd.id=mm.reference_id AND mm.reference_type='prescription_detail' "
        "JOIN medicines md ON md.id=mm.medicine_id LEFT JOIN users u ON u.id=mm.created_by "
        "WHERE pd.prescription_id=? ORDER BY mm.id DESC", (rx_id,))]
