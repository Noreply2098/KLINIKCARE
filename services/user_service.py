"""Manajemen akun pengguna (khusus admin)."""
import sqlite3

from core import security
from core.errors import BusinessRuleError, NotFound, ValidationError
from core.permissions import require
from core.schemas import UserIn, parse
from database.connection import transaction
from repositories import audit_repo, doctors_repo, users_repo


def list_users(conn, actor):
    require(actor, "users.manage")
    return users_repo.list_all(conn)


def create_user(conn, actor, username, full_name, role, password) -> int:
    require(actor, "users.manage")
    data = parse(UserIn, username=username, full_name=full_name, role=role)
    security.validate_password_strength(password)
    if users_repo.get_by_username(conn, data.username):
        raise BusinessRuleError("Username sudah digunakan.")
    with transaction(conn):
        uid = users_repo.insert(conn, data.username, security.hash_password(password), data.full_name, data.role)
        audit_repo.log(conn, actor, "create", "user", uid, f"Akun dibuat: {data.username} ({data.role})")
    return uid


def update_user(conn, actor, user_id, full_name, role):
    require(actor, "users.manage")
    user = users_repo.get(conn, user_id)
    if not user:
        raise NotFound("Pengguna tidak ditemukan.")
    data = parse(UserIn, username=user["username"], full_name=full_name, role=role)
    if data.role != user["role"]:
        if doctors_repo.get_by_user(conn, user_id):
            raise BusinessRuleError("Role tidak dapat diubah karena akun terhubung dengan data dokter.")
        if user["role"] == "admin" and user["is_active"] and users_repo.count_active_admins(conn) <= 1:
            raise BusinessRuleError("Tidak dapat mengubah role admin aktif terakhir.")
    with transaction(conn):
        users_repo.update_profile(conn, user_id, data.full_name, data.role)
        audit_repo.log(conn, actor, "update", "user", user_id, f"Profil akun diubah (role={data.role})")


def set_active(conn, actor, user_id, active: bool):
    require(actor, "users.manage")
    user = users_repo.get(conn, user_id)
    if not user:
        raise NotFound("Pengguna tidak ditemukan.")
    if not active:
        if user_id == actor["id"]:
            raise BusinessRuleError("Anda tidak dapat menonaktifkan akun sendiri.")
        if user["role"] == "admin" and users_repo.count_active_admins(conn) <= 1:
            raise BusinessRuleError("Tidak dapat menonaktifkan admin aktif terakhir.")
    with transaction(conn):
        users_repo.set_active(conn, user_id, active)
        audit_repo.log(conn, actor, "activate" if active else "deactivate", "user", user_id,
                       f"Akun {user['username']} {'diaktifkan' if active else 'dinonaktifkan'}")


def reset_password(conn, actor, user_id, new_password):
    require(actor, "users.manage")
    if not users_repo.get(conn, user_id):
        raise NotFound("Pengguna tidak ditemukan.")
    security.validate_password_strength(new_password)
    with transaction(conn):
        users_repo.set_password(conn, user_id, security.hash_password(new_password))
        audit_repo.log(conn, actor, "reset_password", "user", user_id, "Password direset oleh admin")
