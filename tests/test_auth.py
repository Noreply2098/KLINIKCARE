import pytest

from core import security
from core.errors import AuthError, BusinessRuleError, ValidationError
from repositories import users_repo
from services import auth_service, user_service


def test_login_valid(conn, world):
    actor = auth_service.login(conn, "admin", "Admin#2026")
    assert actor["role"] == "admin" and actor["username"] == "admin"
    assert users_repo.get_by_username(conn, "admin")["last_login"]


def test_login_doctor_has_doctor_id(conn, world):
    assert auth_service.login(conn, "dr.satu", "Dokter#2026")["doctor_id"] == world.doc1_id


@pytest.mark.parametrize("user,pw", [("admin", "salah"), ("tidakada", "Admin#2026"), ("", ""), ("admin", "")])
def test_login_invalid(conn, world, user, pw):
    with pytest.raises(AuthError):
        auth_service.login(conn, user, pw)


def test_failed_login_is_audited_without_password(conn, world):
    with pytest.raises(AuthError):
        auth_service.login(conn, "admin", "RahasiaSalah123")
    rows = conn.execute("SELECT detail, username FROM audit_logs WHERE action='login_failed'").fetchall()
    assert rows and all("RahasiaSalah123" not in (r["detail"] or "") for r in rows)


def test_password_is_hashed_with_argon2(conn, world):
    h = users_repo.get_by_username(conn, "admin")["password_hash"]
    assert h.startswith("$argon2") and "Admin#2026" not in h
    assert security.verify_password(h, "Admin#2026") and not security.verify_password(h, "x")


def test_inactive_account_cannot_login(conn, world):
    uid = users_repo.get_by_username(conn, "resep")["id"]
    user_service.set_active(conn, world.admin, uid, False)
    with pytest.raises(AuthError):
        auth_service.login(conn, "resep", "Resep#2026")
    assert auth_service.refresh_actor(conn, uid) is None
    user_service.set_active(conn, world.admin, uid, True)
    assert auth_service.login(conn, "resep", "Resep#2026")


def test_change_password(conn, world):
    auth_service.change_password(conn, world.rec, "Resep#2026", "BaruAman99", "BaruAman99")
    with pytest.raises(AuthError):
        auth_service.login(conn, "resep", "Resep#2026")
    assert auth_service.login(conn, "resep", "BaruAman99")


@pytest.mark.parametrize("old,new,conf,exc", [("salah", "BaruAman99", "BaruAman99", AuthError),
                                              ("Resep#2026", "BaruAman99", "Beda12345", ValidationError),
                                              ("Resep#2026", "pendek1", "pendek1", ValidationError),
                                              ("Resep#2026", "hurufsajaaa", "hurufsajaaa", ValidationError)])
def test_change_password_rejected(conn, world, old, new, conf, exc):
    with pytest.raises(exc):
        auth_service.change_password(conn, world.rec, old, new, conf)


def test_cannot_deactivate_self_or_last_admin(conn, world):
    with pytest.raises(BusinessRuleError):
        user_service.set_active(conn, world.admin, world.admin["id"], False)


def test_duplicate_username_rejected(conn, world):
    with pytest.raises(BusinessRuleError):
        user_service.create_user(conn, world.admin, "ADMIN", "Lain", "admin", "Password123")
