"""Akses data medicines dan medicine_movements."""
from utils.timeutil import now_iso


def insert(conn, d: dict) -> int:
    t = now_iso()
    cur = conn.execute(
        "INSERT INTO medicines (code, name, category, unit, price, stock, min_stock, expiry_date, is_active, "
        "created_at, updated_at) VALUES (?,?,?,?,?,0,?,?,1,?,?)",
        (d["code"], d["name"], d["category"], d["unit"], d["price"], d["min_stock"], d.get("expiry_date"), t, t))
    return cur.lastrowid


def update(conn, medicine_id, d: dict):
    conn.execute("UPDATE medicines SET code=?, name=?, category=?, unit=?, price=?, min_stock=?, expiry_date=?, "
                 "updated_at=? WHERE id=?",
                 (d["code"], d["name"], d["category"], d["unit"], d["price"], d["min_stock"], d.get("expiry_date"),
                  now_iso(), medicine_id))


def set_active(conn, medicine_id, active):
    conn.execute("UPDATE medicines SET is_active=?, updated_at=? WHERE id=?",
                 (1 if active else 0, now_iso(), medicine_id))


def set_expiry(conn, medicine_id, expiry_date):
    conn.execute("UPDATE medicines SET expiry_date=?, updated_at=? WHERE id=?", (expiry_date, now_iso(), medicine_id))


def get(conn, medicine_id):
    r = conn.execute("SELECT * FROM medicines WHERE id=?", (medicine_id,)).fetchone()
    return dict(r) if r else None


def list_all(conn, q=None, category=None, active_only=False):
    sql, args = "SELECT * FROM medicines WHERE 1=1", []
    if q:
        sql += " AND (name LIKE ? OR code LIKE ?)"; args += [f"%{q}%", f"%{q}%"]
    if category:
        sql += " AND category=?"; args.append(category)
    if active_only:
        sql += " AND is_active=1"
    sql += " ORDER BY name COLLATE NOCASE"
    return [dict(r) for r in conn.execute(sql, args)]


def categories(conn):
    return [r[0] for r in conn.execute("SELECT DISTINCT category FROM medicines ORDER BY category")]


def increase_stock(conn, medicine_id, qty) -> bool:
    cur = conn.execute("UPDATE medicines SET stock=stock+?, updated_at=? WHERE id=?", (qty, now_iso(), medicine_id))
    return cur.rowcount == 1


def decrease_stock(conn, medicine_id, qty) -> bool:
    """Kurangi stok hanya jika mencukupi (atomik). Mengembalikan False jika stok kurang."""
    cur = conn.execute("UPDATE medicines SET stock=stock-?, updated_at=? WHERE id=? AND stock>=?",
                       (qty, now_iso(), medicine_id, qty))
    return cur.rowcount == 1


def add_movement(conn, medicine_id, mtype, qty, before, after, ref_type, ref_id, note, user_id, created_at=None):
    cur = conn.execute(
        "INSERT INTO medicine_movements (medicine_id, movement_type, quantity, stock_before, stock_after, "
        "reference_type, reference_id, note, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (medicine_id, mtype, qty, before, after, ref_type, ref_id, note, user_id, created_at or now_iso()))
    return cur.lastrowid


def movements(conn, medicine_id=None, date_from=None, date_to=None, mtype=None, limit=500):
    sql = ("SELECT m.*, md.code, md.name AS medicine_name, md.unit, u.full_name AS user_name "
           "FROM medicine_movements m JOIN medicines md ON md.id=m.medicine_id "
           "LEFT JOIN users u ON u.id=m.created_by WHERE 1=1")
    args = []
    if medicine_id:
        sql += " AND m.medicine_id=?"; args.append(medicine_id)
    if date_from:
        sql += " AND substr(m.created_at,1,10)>=?"; args.append(date_from)
    if date_to:
        sql += " AND substr(m.created_at,1,10)<=?"; args.append(date_to)
    if mtype:
        sql += " AND m.movement_type=?"; args.append(mtype)
    sql += " ORDER BY m.id DESC LIMIT ?"; args.append(limit)
    return [dict(r) for r in conn.execute(sql, args)]


def low_stock(conn):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM medicines WHERE is_active=1 AND stock <= min_stock ORDER BY stock - min_stock, name")]


def expiring(conn, until_date):
    """Obat aktif dengan stok > 0 yang kedaluwarsa pada/ sebelum until_date."""
    return [dict(r) for r in conn.execute(
        "SELECT * FROM medicines WHERE is_active=1 AND expiry_date IS NOT NULL AND expiry_date<=? "
        "ORDER BY expiry_date", (until_date,))]
