"""Fixture bersama. Semua tes memakai database SEMENTARA sehingga database demo tidak tersentuh."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from core.security import hash_password  # noqa: E402
from database.seed import init_database  # noqa: E402
from repositories import users_repo  # noqa: E402
from services import auth_service, doctor_service, medicine_service, user_service  # noqa: E402


@pytest.fixture(autouse=True)
def _fast_hasher(monkeypatch):
    """Argon2 dengan biaya rendah khusus tes (produksi memakai parameter default)."""
    from argon2 import PasswordHasher
    from core import security
    monkeypatch.setattr(security, "_hasher", PasswordHasher(time_cost=1, memory_cost=8, parallelism=1))


@pytest.fixture(autouse=True)
def _isolated_dirs(tmp_path, monkeypatch):
    """Arahkan DB dan folder backup ke direktori sementara untuk setiap tes."""
    monkeypatch.setenv("KLINIKCARE_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("KLINIKCARE_BACKUP_DIR", str(tmp_path / "backups"))


@pytest.fixture
def conn(tmp_path):
    c = init_database(tmp_path / "test.db", demo=False)
    yield c
    c.close()


@pytest.fixture
def demo_conn(tmp_path):
    c = init_database(tmp_path / "demo.db", demo=True)
    yield c
    c.close()


class World:
    pass


@pytest.fixture
def world(conn):
    """Admin, resepsionis, dua dokter (jadwal setiap hari), dan beberapa obat."""
    w = World()
    users_repo.insert(conn, "admin", hash_password("Admin#2026"), "Admin Uji", "admin")
    w.admin = auth_service.login(conn, "admin", "Admin#2026")
    user_service.create_user(conn, w.admin, "resep", "Resepsionis Uji", "receptionist", "Resep#2026")
    w.rec = auth_service.login(conn, "resep", "Resep#2026")
    w.doc1_id = doctor_service.create_doctor(conn, w.admin, create_account={"username": "dr.satu", "password": "Dokter#2026"},
                                             full_name="dr. Satu Uji", specialization="Umum", license_no="SIP-0001", phone="081200000001")
    w.doc2_id = doctor_service.create_doctor(conn, w.admin, create_account={"username": "dr.dua", "password": "Dokter#2026"},
                                             full_name="dr. Dua Uji", specialization="Anak", license_no="SIP-0002", phone="081200000002")
    for d in (w.doc1_id, w.doc2_id):
        for day in range(7):
            doctor_service.add_schedule(conn, w.admin, d, day, "00:00", "23:58")
    w.doc1 = auth_service.login(conn, "dr.satu", "Dokter#2026")
    w.doc2 = auth_service.login(conn, "dr.dua", "Dokter#2026")
    w.med_pct = medicine_service.create_medicine(conn, w.admin, initial_stock=100, code="PCT500", name="Paracetamol 500", category="Analgesik",
                                                 unit="tablet", price=700, min_stock=10, expiry_date="2099-01-01")
    w.med_amx = medicine_service.create_medicine(conn, w.admin, initial_stock=5, code="AMX500", name="Amoksisilin 500", category="Antibiotik",
                                                 unit="kapsul", price=1800, min_stock=10, expiry_date="2099-01-01")
    w.med_old = medicine_service.create_medicine(conn, w.admin, initial_stock=10, code="OLD001", name="Obat Kedaluwarsa", category="Lain",
                                                 unit="botol", price=5000, min_stock=1, expiry_date="2001-01-01")
    return w


PATIENT = dict(full_name="Budi Santoso", gender="L", birth_date="1990-05-10", phone="081234567890", address="Jl. Mawar No. 1, Jakarta")


@pytest.fixture
def patient_id(conn, world):
    from services import patient_service
    return patient_service.create_patient(conn, world.rec, **PATIENT)


def make_examined_visit(conn, w, patient_id, doctor_actor=None, doctor_id=None, with_rx=None, procedure=None, fee=0):
    """Helper: daftarkan -> mulai -> selesaikan pemeriksaan. Mengembalikan (visit_id, rx_id)."""
    from services import exam_service, prescription_service, registration_service
    from utils.timeutil import today_iso
    doctor_actor = doctor_actor or w.doc1
    doctor_id = doctor_id or w.doc1_id
    vid = registration_service.register_visit(conn, w.rec, patient_id, doctor_id, today_iso(), "Demam dan batuk")
    exam_service.start_exam(conn, doctor_actor, vid)
    exam_service.save_record(conn, doctor_actor, vid, finalize=False, complaint="Demam", diagnosis="")
    rx_id = None
    if with_rx:
        rx_id = prescription_service.create_prescription(conn, doctor_actor, vid, with_rx)
    exam_service.save_record(conn, doctor_actor, vid, finalize=True, complaint="Demam", systolic=120, diastolic=80, temperature=37.5,
                             diagnosis="ISPA", procedure_name=procedure, procedure_fee=fee)
    return vid, rx_id
