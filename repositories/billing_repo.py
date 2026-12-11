"""Akses data invoices, invoice_items, dan payments."""
from utils.timeutil import now_iso


def next_number(conn, table, column, prefix, date_str):
    """Nomor unik berformat PREFIX-YYYYMMDD-NNNN (urut per hari)."""
    stem = f"{prefix}-{date_str.replace('-', '')}-"
    r = conn.execute(f"SELECT COALESCE(MAX(CAST(substr({column}, ?) AS INTEGER)),0)+1 FROM {table} "
                     f"WHERE {column} LIKE ?", (len(stem) + 1, stem + "%")).fetchone()
    return f"{stem}{r[0]:04d}"


def invoice_insert(conn, invoice_no, visit_id, patient_id, created_at=None) -> int:
    t = created_at or now_iso()
    cur = conn.execute("INSERT INTO invoices (invoice_no, visit_id, patient_id, total_amount, paid_amount, status, "
                       "created_at, updated_at) VALUES (?,?,?,0,0,'unpaid',?,?)",
                       (invoice_no, visit_id, patient_id, t, t))
    return cur.lastrowid


def item_insert(conn, invoice_id, item_type, description, qty, unit_price, reference_id=None, created_at=None):
    cur = conn.execute("INSERT INTO invoice_items (invoice_id, item_type, description, quantity, unit_price, subtotal, "
                       "reference_id, created_at) VALUES (?,?,?,?,?,?,?,?)",
                       (invoice_id, item_type, description, qty, unit_price, qty * unit_price, reference_id,
                        created_at or now_iso()))
    return cur.lastrowid


def item_update_price(conn, item_id, description, unit_price):
    conn.execute("UPDATE invoice_items SET description=?, unit_price=?, subtotal=quantity*? WHERE id=?",
                 (description, unit_price, unit_price, item_id))


def items(conn, invoice_id):
    return [dict(r) for r in conn.execute("SELECT * FROM invoice_items WHERE invoice_id=? ORDER BY id", (invoice_id,))]


def find_item(conn, invoice_id, item_type):
    r = conn.execute("SELECT * FROM invoice_items WHERE invoice_id=? AND item_type=? ORDER BY id LIMIT 1",
                     (invoice_id, item_type)).fetchone()
    return dict(r) if r else None


def recalc(conn, invoice_id):
    """Hitung ulang total dari rincian item dan dibayar dari tabel payments; tetapkan status."""
    total = conn.execute("SELECT COALESCE(SUM(subtotal),0) FROM invoice_items WHERE invoice_id=?",
                         (invoice_id,)).fetchone()[0]
    paid = conn.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE invoice_id=?", (invoice_id,)).fetchone()[0]
    status = "paid" if total > 0 and paid >= total else ("partial" if paid > 0 else "unpaid")
    if total == 0 and paid == 0:
        status = "unpaid"
    conn.execute("UPDATE invoices SET total_amount=?, paid_amount=?, status=?, updated_at=? WHERE id=?",
                 (total, paid, status, now_iso(), invoice_id))


def invoice_get(conn, invoice_id):
    r = conn.execute(INV_SELECT + " WHERE i.id=?", (invoice_id,)).fetchone()
    return dict(r) if r else None


def invoice_by_visit(conn, visit_id):
    r = conn.execute(INV_SELECT + " WHERE i.visit_id=?", (visit_id,)).fetchone()
    return dict(r) if r else None


INV_SELECT = ("SELECT i.*, p.full_name AS patient_name, p.medical_record_no, v.visit_date, v.doctor_id, "
              "d.full_name AS doctor_name, v.status AS visit_status FROM invoices i "
              "JOIN patients p ON p.id=i.patient_id JOIN visits v ON v.id=i.visit_id "
              "JOIN doctors d ON d.id=v.doctor_id")


def invoice_search(conn, status=None, q=None, date_from=None, date_to=None, limit=300):
    sql, args = INV_SELECT + " WHERE 1=1", []
    if status:
        sql += " AND i.status=?"; args.append(status)
    if q:
        sql += " AND (p.full_name LIKE ? OR p.medical_record_no LIKE ? OR i.invoice_no LIKE ?)"; args += [f"%{q}%"] * 3
    if date_from:
        sql += " AND v.visit_date>=?"; args.append(date_from)
    if date_to:
        sql += " AND v.visit_date<=?"; args.append(date_to)
    sql += " ORDER BY i.id DESC LIMIT ?"; args.append(limit)
    return [dict(r) for r in conn.execute(sql, args)]


def payment_insert(conn, payment_no, invoice_id, amount, method, reference_no, note, user_id, paid_at=None) -> int:
    cur = conn.execute("INSERT INTO payments (payment_no, invoice_id, amount, method, reference_no, note, paid_at, "
                       "received_by) VALUES (?,?,?,?,?,?,?,?)",
                       (payment_no, invoice_id, amount, method, reference_no, note, paid_at or now_iso(), user_id))
    return cur.lastrowid


def payments(conn, invoice_id):
    return [dict(r) for r in conn.execute(
        "SELECT pay.*, u.full_name AS received_by_name FROM payments pay LEFT JOIN users u ON u.id=pay.received_by "
        "WHERE pay.invoice_id=? ORDER BY pay.id", (invoice_id,))]


def payment_get(conn, payment_id):
    r = conn.execute("SELECT pay.*, u.full_name AS received_by_name FROM payments pay "
                     "LEFT JOIN users u ON u.id=pay.received_by WHERE pay.id=?", (payment_id,)).fetchone()
    return dict(r) if r else None


def payment_search(conn, date_from=None, date_to=None, method=None, doctor_id=None, limit=500):
    sql = ("SELECT pay.*, i.invoice_no, p.full_name AS patient_name, p.medical_record_no, d.full_name AS doctor_name, "
           "v.doctor_id, u.full_name AS received_by_name FROM payments pay JOIN invoices i ON i.id=pay.invoice_id "
           "JOIN visits v ON v.id=i.visit_id JOIN patients p ON p.id=i.patient_id JOIN doctors d ON d.id=v.doctor_id "
           "LEFT JOIN users u ON u.id=pay.received_by WHERE 1=1")
    args = []
    if date_from:
        sql += " AND substr(pay.paid_at,1,10)>=?"; args.append(date_from)
    if date_to:
        sql += " AND substr(pay.paid_at,1,10)<=?"; args.append(date_to)
    if method:
        sql += " AND pay.method=?"; args.append(method)
    if doctor_id:
        sql += " AND v.doctor_id=?"; args.append(doctor_id)
    sql += " ORDER BY pay.id DESC LIMIT ?"; args.append(limit)
    return [dict(r) for r in conn.execute(sql, args)]
