"""Autentikasi: login, refresh sesi, ubah password."""
from core import security
from core.errors import AuthError, ValidationError
from database.connection import transaction
from repositories import audit_repo, doctors_repo, users_repo


def build_actor(conn, user: dict) -> dict:
    doctor = doctors_repo.get_by_user(conn, user["id"]) if user["role"] == "doctor" else None
    return {"id": user["id"], "username": user["username"], "full_name": user["full_name"],
            "role": user["role"], "doctor_id": doctor["id"] if doctor else None}


def login(conn, username: str, password: str) -> dict:
    username = (username or "").strip()
    if not username or not password:
        raise AuthError("Username dan password wajib diisi.")
    user = users_repo.get_by_username(conn, username)
    ok = bool(user) and security.verify_password(user["password_hash"], password)
    if not ok:
        with transaction(conn):
            audit_repo.log(conn, None, "login_failed", "user", user["id"] if user else None,
                           "Percobaan login gagal", username=username[:50])
        raise AuthError("Username atau password salah.")
    if not user["is_active"]:
        raise AuthError("Akun Anda dinonaktifkan. Hubungi admin.")
    with transaction(conn):
        users_repo.touch_login(conn, user["id"])
        actor = build_actor(conn, user)
        audit_repo.log(conn, actor, "login", "user", user["id"], "Login berhasil")
    return actor


def refresh_actor(conn, user_id: int):
    """Muat ulang pengguna dari database; None jika tidak ada atau nonaktif."""
    user = users_repo.get(conn, user_id)
    if not user or not user["is_active"]:
        return None
    return build_actor(conn, user)


def logout(conn, actor):
    if actor:
        with transaction(conn):
            audit_repo.log(conn, actor, "logout", "user", actor["id"], "Logout")


def change_password(conn, actor, old_password: str, new_password: str, confirm: str):
    if not actor:
        raise AuthError("Anda harus login.")
    user = users_repo.get(conn, actor["id"])
    if not user or not security.verify_password(user["password_hash"], old_password or ""):
        raise AuthError("Password lama salah.")
    if new_password != confirm:
        raise ValidationError("Konfirmasi password baru tidak sama.")
    if new_password == old_password:
        raise ValidationError("Password baru harus berbeda dari password lama.")
    security.validate_password_strength(new_password)
    with transaction(conn):
        users_repo.set_password(conn, actor["id"], security.hash_password(new_password))
        audit_repo.log(conn, actor, "change_password", "user", actor["id"], "Password diubah")
