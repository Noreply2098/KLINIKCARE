"""Akses data users."""
from utils.timeutil import now_iso


def get(conn, user_id):
    r = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    return dict(r) if r else None


def get_by_username(conn, username):
    r = conn.execute("SELECT * FROM users WHERE username=? COLLATE NOCASE", (username,)).fetchone()
    return dict(r) if r else None


def list_all(conn):
    return [dict(r) for r in conn.execute(
        "SELECT u.id, u.username, u.full_name, u.role, u.is_active, u.last_login, u.created_at, "
        "d.id AS doctor_id FROM users u LEFT JOIN doctors d ON d.user_id=u.id ORDER BY u.id")]


def insert(conn, username, password_hash, full_name, role):
    t = now_iso()
    cur = conn.execute(
        "INSERT INTO users (username, password_hash, full_name, role, is_active, created_at, updated_at) "
        "VALUES (?,?,?,?,1,?,?)", (username, password_hash, full_name, role, t, t))
    return cur.lastrowid


def update_profile(conn, user_id, full_name, role):
    conn.execute("UPDATE users SET full_name=?, role=?, updated_at=? WHERE id=?",
                 (full_name, role, now_iso(), user_id))


def set_password(conn, user_id, password_hash):
    conn.execute("UPDATE users SET password_hash=?, updated_at=? WHERE id=?",
                 (password_hash, now_iso(), user_id))


def set_active(conn, user_id, active):
    conn.execute("UPDATE users SET is_active=?, updated_at=? WHERE id=?",
                 (1 if active else 0, now_iso(), user_id))


def touch_login(conn, user_id):
    conn.execute("UPDATE users SET last_login=? WHERE id=?", (now_iso(), user_id))


def count_active_admins(conn):
    return conn.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND is_active=1").fetchone()[0]
