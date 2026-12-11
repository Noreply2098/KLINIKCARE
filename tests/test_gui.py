"""Tes GUI (PySide6, mode offscreen): halaman terbuka, tombol/formulir benar-benar menyimpan ke SQLite."""
import pytest
from PySide6.QtWidgets import QDialog, QFileDialog

import app as app_module
from components import forms as forms_mod
from components import widgets as W
from core.permissions import menu_for
from modules.login import LoginWindow
from modules.main_window import MainWindow
from repositories import billing_repo, patients_repo, visits_repo
from services import auth_service, user_service
from tests.conftest import PATIENT
from utils.timeutil import today_iso


@pytest.fixture(scope="session")
def qapp():
    return app_module.create_app()


@pytest.fixture(autouse=True)
def dialogs(qapp, monkeypatch):
    """Dialog pesan tidak boleh memblokir tes: catat dan setujui otomatis."""
    log = {"errors": [], "infos": [], "confirms": []}
    monkeypatch.setattr(W, "show_error", lambda parent, msg: log["errors"].append(msg))
    monkeypatch.setattr(W, "show_info", lambda parent, msg, title="Informasi": log["infos"].append(msg))
    monkeypatch.setattr(W, "confirm", lambda parent, msg, ok_text="", danger=False: (log["confirms"].append(msg) or True))
    return log


def window(conn, user, pw):
    return MainWindow(conn, auth_service.login(conn, user, pw))


DEMO = {"admin": "Admin#2026", "resepsionis": "Resepsi#2026", "dr.andi": "Dokter#2026", "dr.sari": "Dokter#2026"}


@pytest.mark.parametrize("user", list(DEMO))
def test_every_page_opens_for_each_role(demo_conn, qapp, user, dialogs):
    w = window(demo_conn, user, DEMO[user])
    keys = [m[0] for m in menu_for(w.actor)]
    assert len(keys) >= 6
    for k in keys:
        w.navigate(k)
        qapp.processEvents()
        assert w.stack.currentWidget() is w.pages[k]
        assert w.menu_buttons[k].isChecked()
    assert dialogs["errors"] == []
    w.close()


def test_login_window(demo_conn, qapp):
    got = []
    lw = LoginWindow(demo_conn, got.append)
    lw.username.setText("admin")
    lw.password.setText("salah")
    lw.submit()
    assert not got and not lw.error.isHidden() and "salah" in lw.error.text().lower()
    lw.username.setText("admin")
    lw.password.setText("Admin#2026")
    lw.submit()
    assert got and got[0]["role"] == "admin"


def test_logout_invokes_callback(demo_conn, qapp):
    called = []
    w = MainWindow(demo_conn, auth_service.login(demo_conn, "admin", "Admin#2026"), on_logout=lambda: called.append(1))
    w.logout()
    assert called == [1]


def test_doctor_menu_has_no_forbidden_pages(demo_conn, qapp):
    w = window(demo_conn, "dr.andi", "Dokter#2026")
    for forbidden in ("billing", "settings", "users", "reports", "doctors", "dispense"):
        assert forbidden not in w.menu_buttons
        before = w.current_key
        w.navigate(forbidden)                                  # dicoba lewat kode: harus diabaikan
        assert w.current_key == before


def test_dashboards_differ_by_role(demo_conn, qapp):
    texts = {}
    for u in ("admin", "resepsionis", "dr.andi"):
        w = window(demo_conn, u, DEMO[u])
        texts[u] = " ".join(l.text() for l in w.pages["dashboard"].findChildren(__import__("PySide6.QtWidgets", fromlist=["QLabel"]).QLabel))
    assert "TOTAL PASIEN AKTIF" in texts["admin"] and "PENDAPATAN BULAN INI" in texts["admin"]
    assert "ANTREAN HARI INI" in texts["dr.andi"] and "PENDAPATAN" not in texts["dr.andi"]
    assert "TAGIHAN BELUM LUNAS" in texts["resepsionis"]


def test_deactivated_user_is_logged_out_on_navigation(conn, world, qapp, dialogs):
    called = []
    w = MainWindow(conn, world.rec, on_logout=lambda: called.append(1))
    user_service.set_active(conn, world.admin, world.rec["id"], False)
    w.navigate("billing")
    assert called == [1] and dialogs["infos"]


def test_billing_page_records_payment(demo_conn, qapp):
    w = window(demo_conn, "resepsionis", "Resepsi#2026")
    w.navigate("billing")
    page = w.pages["billing"]
    inv = demo_conn.execute("SELECT id FROM invoices WHERE status='unpaid' LIMIT 1").fetchone()["id"]
    page.table.select_payload(inv)
    assert page._inv["id"] == inv
    page.form.set_value("method", "qris")
    page.form.set_value("amount", 25000)
    page.form.set_value("reference_no", "QRIS-GUI-1")
    page.pay()
    row = billing_repo.invoice_get(demo_conn, inv)
    assert row["paid_amount"] == 25000 and row["status"] == "partial"
    p = billing_repo.payments(demo_conn, inv)[0]
    assert p["method"] == "qris" and p["reference_no"] == "QRIS-GUI-1"


def test_billing_overpayment_shows_error(demo_conn, qapp, dialogs):
    w = window(demo_conn, "resepsionis", "Resepsi#2026")
    w.navigate("billing")
    page = w.pages["billing"]
    inv = demo_conn.execute("SELECT id FROM invoices WHERE status='unpaid' LIMIT 1").fetchone()["id"]
    page.table.select_payload(inv)
    assert page.form.widgets["amount"].maximum() == page._inv["remaining"]      # UI membatasi nominal
    page.form.set_value("method", "transfer")                                   # tanpa referensi -> ditolak service
    page.pay()
    assert dialogs["errors"] and billing_repo.invoice_get(demo_conn, inv)["paid_amount"] == 0


def test_registration_page_registers_existing_patient(conn, world, patient_id, qapp):
    w = MainWindow(conn, world.rec)
    w.navigate("registration")
    page = w.pages["registration"]
    page._load_old()
    page.old_table.select_payload(patient_id)
    cb = page.old_picker.doctor
    assert cb.findData(world.doc1_id) >= 0 and cb.findData(world.doc2_id) >= 0      # kedua dokter berpraktik hari ini
    cb.setCurrentIndex(cb.findData(world.doc1_id))
    page.old_complaint.setPlainText("Demam tiga hari")
    page.register_old()
    v = visits_repo.search(conn, patient_id=patient_id)
    assert len(v) == 1 and v[0]["queue_no"] == 1 and v[0]["complaint"] == "Demam tiga hari"
    page.old_complaint.setPlainText("Duplikat")
    page.register_old()                                                          # duplikat hari yang sama ditolak


def test_registration_new_patient_page(conn, world, qapp):
    w = MainWindow(conn, world.rec)
    w.navigate("registration")
    page = w.pages["registration"]
    page.new_form.set_values({**PATIENT, "blood_type": "A"})
    page.new_complaint.setPlainText("Batuk berdahak")
    page.register_new()
    p = patients_repo.search(conn)[0]
    assert len(p) == 1 and p[0]["medical_record_no"] == "RM-000001" and p[0]["blood_type"] == "A"
    assert visits_repo.search(conn, patient_id=p[0]["id"])[0]["status"] == "waiting"


def test_patient_add_dialog_saves(conn, world, qapp, monkeypatch):
    w = MainWindow(conn, world.admin)
    w.navigate("patients")
    page = w.pages["patients"]

    def fake_exec(self):
        self.panel.set_values({**PATIENT, "full_name": "Pasien Dari Dialog"})
        self._submit()
        return QDialog.Accepted if self.result() == QDialog.Accepted else QDialog.Rejected
    monkeypatch.setattr(forms_mod.FormDialog, "exec", fake_exec)
    page.add_patient()
    assert patients_repo.search(conn, q="Dari Dialog")[1] == 1
    assert page.table.current_payload() is not None                              # pasien baru otomatis terpilih


def test_patient_dialog_shows_validation_error(conn, world, qapp):
    dlg = forms_mod.FormDialog(None, "x", [forms_mod.F("a", "A")], lambda v: (_ for _ in ()).throw(__import__("core.errors", fromlist=["ValidationError"]).ValidationError("Salah!")))
    dlg._submit()
    assert dlg.error.text() == "Salah!" and dlg.result() != QDialog.Accepted


def test_doctor_exam_flow_in_gui(conn, world, patient_id, qapp):
    from services import registration_service
    vid = registration_service.register_visit(conn, world.rec, patient_id, world.doc1_id, today_iso(), "Batuk")
    w = MainWindow(conn, world.doc1)
    w.navigate("queue_own")
    q = w.pages["queue_own"]
    q.table.select_payload(next(r for r in q.table._payloads if r["id"] == vid))
    q.open_exam()                                                                # mulai pemeriksaan + pindah halaman
    assert visits_repo.get(conn, vid)["status"] == "in_progress" and w.current_key == "exam"
    ex = w.pages["exam"]
    assert ex.combo.currentData() == vid
    ex.form.set_values({"systolic": 120, "diastolic": 80, "temperature": 37.2, "diagnosis": "Faringitis akut", "procedure_name": "Nebulisasi",
                        "procedure_fee": 60000})
    ex.save(False)
    ex.med.setCurrentIndex(ex.med.findData(world.med_pct))
    ex.qty.setValue(6)
    ex.dosage.setText("500 mg")
    ex.instr.setText("3x1 sesudah makan")
    ex.add_item()
    ex.save_prescription()
    ex.finish()
    assert visits_repo.get(conn, vid)["status"] == "examined"
    inv = billing_repo.invoice_by_visit(conn, vid)
    assert inv["total_amount"] == 75000 + 60000
    assert conn.execute("SELECT COUNT(*) FROM prescription_details").fetchone()[0] == 1
    assert visits_repo.record_get_by_visit(conn, vid)["diagnosis"] == "Faringitis akut"


def test_dispense_page(demo_conn, qapp):
    w = window(demo_conn, "resepsionis", "Resepsi#2026")
    w.navigate("dispense")
    page = w.pages["dispense"]
    row = demo_conn.execute("SELECT rx.id FROM prescriptions rx JOIN visits v ON v.id=rx.visit_id JOIN prescription_details d ON d.prescription_id=rx.id "
                            "JOIN medicines m ON m.id=d.medicine_id WHERE v.status='examined' AND rx.status='pending' AND m.stock>=d.quantity "
                            "AND m.is_active=1 AND (m.expiry_date IS NULL OR m.expiry_date>date('now')) LIMIT 1").fetchone()
    assert row, "data demo harus memiliki resep siap diserahkan"
    page.table.select_payload(row["id"])
    assert page.btn.isEnabled()
    first = next(iter(page.spins))
    page.spins[first].setValue(page.spins[first].maximum())
    before = demo_conn.execute("SELECT COUNT(*) FROM medicine_movements WHERE movement_type='out'").fetchone()[0]
    page.dispense()
    assert demo_conn.execute("SELECT COUNT(*) FROM medicine_movements WHERE movement_type='out'").fetchone()[0] == before + 1


def test_reports_export_files(demo_conn, qapp, tmp_path, monkeypatch):
    w = window(demo_conn, "admin", "Admin#2026")
    w.navigate("reports")
    page = w.pages["reports"]
    paths = iter([str(tmp_path / "laporan.csv"), str(tmp_path / "laporan.pdf")])
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (next(paths), ""))
    page.export("csv")
    page.export("pdf")
    assert (tmp_path / "laporan.csv").read_bytes().startswith(b"\xef\xbb\xbf")
    assert (tmp_path / "laporan.pdf").read_bytes().startswith(b"%PDF")
    for i in range(page.kind.count()):                                           # semua jenis laporan dapat ditampilkan
        page.kind.setCurrentIndex(i)
        assert page.table.table.columnCount() == len(page._df.columns)


def test_settings_backup_button(demo_conn, qapp, tmp_path):
    w = window(demo_conn, "admin", "Admin#2026")
    w.navigate("settings")
    page = w.pages["settings"]
    page.backup()
    assert page.b_table.total() == 1
    page.form.set_value("consultation_fee", 80000)
    page.save()
    assert demo_conn.execute("SELECT value FROM clinic_settings WHERE key='consultation_fee'").fetchone()[0] == "80000"
