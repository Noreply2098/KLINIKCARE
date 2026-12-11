"""Akses data audit_logs."""
from utils.timeutil import now_iso


def log(conn, actor, action, entity, entity_id=None, detail=None, username=None):
    """Catat audit. Jangan pernah mengirim password pada argumen detail."""
    uid = actor.get("id") if actor else None
    uname = actor.get("username") if actor else username
    conn.execute(
        "INSERT INTO audit_logs (user_id, username, action, entity, entity_id, detail, created_at) "
        "VALUES (?,?,?,?,?,?,?)", (uid, uname, action, entity, entity_id, detail, now_iso()))


def recent(conn, limit=10):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,))]


def search(conn, date_from=None, date_to=None, entity=None, limit=500):
    sql, args = "SELECT * FROM audit_logs WHERE 1=1", []
    if date_from:
        sql += " AND substr(created_at,1,10) >= ?"; args.append(date_from)
    if date_to:
        sql += " AND substr(created_at,1,10) <= ?"; args.append(date_to)
    if entity:
        sql += " AND entity = ?"; args.append(entity)
    sql += " ORDER BY id DESC LIMIT ?"; args.append(limit)
    return [dict(r) for r in conn.execute(sql, args)]
