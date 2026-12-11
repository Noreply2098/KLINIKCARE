"""Inisialisasi database dan data demo (SEMUA FIKTIF). Idempotent: tidak menimpa data yang sudah ada."""
import os
import random
from datetime import timedelta

from core.security import hash_password
from database.connection import connect, transaction
from database.schema import migrate
from repositories import billing_repo, medicines_repo, patients_repo, settings_repo

# Kredensial DEMO (bisa diganti lewat variabel lingkungan). Hanya untuk keperluan akademik.
DEMO_USERS = [
    ("admin", os.environ.get("KLINIKCARE_ADMIN_PASSWORD", "Admin#2026"), "Administrator Klinik", "admin"),
    ("resepsionis", os.environ.get("KLINIKCARE_RECEPTIONIST_PASSWORD", "Resepsi#2026"), "Rina Maharani", "receptionist"),
    ("dr.andi", os.environ.get("KLINIKCARE_DOCTOR_PASSWORD", "Dokter#2026"), "dr. Andi Prasetyo", "doctor"),
    ("dr.sari", os.environ.get("KLINIKCARE_DOCTOR_PASSWORD", "Dokter#2026"), "dr. Sari Wulandari, Sp.A", "doctor"),
]

PATIENTS = [
    ("Budi Santoso", "L", "1985-03-12", "A"), ("Siti Aminah", "P", "1990-07-21", "O"),
    ("Agus Wijaya", "L", "1978-11-02", "B"), ("Dewi Lestari", "P", "1995-01-15", "AB"),
    ("Rudi Hartono", "L", "1969-05-30", "O"), ("Putri Ayu Ningrum", "P", "2001-09-09", "A"),
    ("Eko Prabowo", "L", "1988-12-25", "B"), ("Lina Marlina", "P", "1982-04-18", "O"),
    ("Hendra Gunawan", "L", "1975-08-07", "A"), ("Maya Kusuma", "P", "1993-06-03", "B"),
    ("Dimas Anggara", "L", "2010-02-14", "O"), ("Nadia Safitri", "P", "2015-10-20", "A"),
    ("Rizki Ramadhan", "L", "1999-03-27", "AB"), ("Fitri Handayani", "P", "1987-09-16", "O"),
    ("Joko Susilo", "L", "1960-01-05", "B"), ("Ani Rahayu", "P", "1965-12-12", "A"),
    ("Bayu Setiawan", "L", "2005-07-30", "O"), ("Citra Dewanti", "P", "1998-05-22", "B"),
    ("Tono Wibowo", "L", "1972-10-10", "A"), ("Yuni Astuti", "P", "1980-02-28", "O"),
    ("Galih Pratama", "L", "2012-08-08", "B"), ("Wulan Sari", "P", "1991-11-11", "A"),
    ("Anton Kurniawan", "L", "1983-06-19", "AB"), ("Mega Puspita", "P", "2003-04-04", "O"),
]
STREETS = ["Jl. Kenanga", "Jl. Mawar", "Jl. Anggrek", "Jl. Cempaka", "Jl. Dahlia", "Jl. Flamboyan"]

# kode, nama, kategori, satuan, harga, stok awal pembelian, stok minimum, offset kedaluwarsa (hari)
MEDICINES = [
    ("PCT500", "Paracetamol 500 mg", "Analgesik", "tablet", 700, 600, 100, 420),
    ("AMX500", "Amoksisilin 500 mg", "Antibiotik", "kapsul", 1800, 400, 80, 380),
    ("CTZ10", "Cetirizine 10 mg", "Antihistamin", "tablet", 1200, 250, 50, 500),
    ("OMP20", "Omeprazole 20 mg", "Saluran Cerna", "kapsul", 2500, 200, 40, 300),
    ("IBU400", "Ibuprofen 400 mg", "Analgesik", "tablet", 1000, 260, 50, 450),
    ("ANT-SIR", "Antasida Sirup 60 ml", "Saluran Cerna", "botol", 12000, 50, 15, 25),
    ("VITC500", "Vitamin C 500 mg", "Vitamin", "tablet", 600, 500, 100, 600),
    ("SAL2", "Salbutamol 2 mg", "Pernapasan", "tablet", 900, 45, 40, 330),
    ("ORS", "Oralit Sachet", "Rehidrasi", "sachet", 2500, 60, 30, 700),
    ("AMB30", "Ambroxol 30 mg", "Pernapasan", "tablet", 1100, 220, 40, 360),
    ("HC25", "Salep Hidrokortison 2,5%", "Topikal", "tube", 15000, 40, 10, 280),
    ("BTK-SIR", "Sirup Batuk Anak 60 ml", "Pernapasan", "botol", 18000, 12, 5, -15),
]

CASES = [  # keluhan, diagnosis, resep [(kode, jumlah, dosis, aturan)], tindakan (nama, biaya)
    ("Demam dan batuk 3 hari", "Infeksi saluran pernapasan akut", [("PCT500", 10, "500 mg", "3x1 tablet sesudah makan bila demam"), ("AMB30", 10, "30 mg", "3x1 tablet sesudah makan")], None),
    ("Nyeri ulu hati dan mual", "Dispepsia", [("OMP20", 10, "20 mg", "1x1 kapsul sebelum makan pagi"), ("ANT-SIR", 1, "10 ml", "3x sehari sebelum makan")], None),
    ("Gatal dan kemerahan pada kulit", "Dermatitis alergi", [("CTZ10", 5, "10 mg", "1x1 tablet malam hari"), ("HC25", 1, "Oles tipis", "2x sehari pada area gatal")], None),
    ("Luka lecet di lutut", "Vulnus excoriatum", [("AMX500", 15, "500 mg", "3x1 kapsul sesudah makan")], ("Perawatan luka ringan", 35000)),
    ("Pusing dan pegal-pegal", "Myalgia", [("IBU400", 10, "400 mg", "3x1 tablet sesudah makan"), ("VITC500", 10, "500 mg", "1x1 tablet pagi hari")], None),
    ("Diare sejak kemarin", "Gastroenteritis akut", [("ORS", 6, "1 sachet", "Larutkan dalam 200 ml air setiap diare"), ("PCT500", 6, "500 mg", "3x1 tablet bila demam")], None),
    ("Sesak napas ringan", "Asma bronkial ringan", [("SAL2", 15, "2 mg", "3x1 tablet sesudah makan")], ("Nebulisasi", 60000)),
    ("Kontrol kesehatan rutin", "Observasi sehat", [], None),
    ("Sakit tenggorokan", "Faringitis akut", [("AMX500", 15, "500 mg", "3x1 kapsul sesudah makan"), ("PCT500", 10, "500 mg", "3x1 tablet bila demam")], None),
    ("Batuk berdahak 1 minggu", "Bronkitis akut", [("AMB30", 15, "30 mg", "3x1 tablet sesudah makan"), ("VITC500", 10, "500 mg", "1x1 tablet pagi hari")], None),
]
DOCTORS = [
    ("dr. Andi Prasetyo", "Dokter Umum", "SIP-503/2024/0011", "081200000011", "dr.andi",
     [(d, "08:00", "14:00") for d in range(5)] + [(5, "08:00", "12:00")]),
    ("dr. Sari Wulandari, Sp.A", "Dokter Anak", "SIP-503/2024/0022", "081200000022", "dr.sari",
     [(0, "14:00", "20:00"), (2, "14:00", "20:00"), (4, "14:00", "20:00"), (1, "08:00", "12:00"), (3, "08:00", "12:00")]),
]


def _audit(conn, user_id, username, action, entity, entity_id, detail, ts):
    conn.execute("INSERT INTO audit_logs (user_id, username, action, entity, entity_id, detail, created_at) "
                 "VALUES (?,?,?,?,?,?,?)", (user_id, username, action, entity, entity_id, detail, ts))


def init_database(path=None, demo=True):
    """Buat/ migrasi database. Data demo hanya diisi jika tabel users masih kosong."""
    from utils.timeutil import now_iso
    conn = connect(path)
    migrate(conn)
    with transaction(conn):
        settings_repo.ensure_defaults(conn)
    if demo and conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        with transaction(conn):
            _seed_demo(conn)
    return conn


def _seed_demo(conn):
    from utils.timeutil import now, today
    rnd = random.Random(2026)
    t0 = today()
    ts = lambda d, hh=9, mm=0: f"{d.isoformat()}T{hh:02d}:{mm:02d}:00"

    # --- pengguna & dokter & jadwal ---
    uid = {}
    for username, pw, full, role in DEMO_USERS:
        c = conn.execute("INSERT INTO users (username, password_hash, full_name, role, is_active, created_at, updated_at) "
                         "VALUES (?,?,?,?,1,?,?)", (username, hash_password(pw), full, role, ts(t0 - timedelta(days=40)),
                                                    ts(t0 - timedelta(days=40))))
        uid[username] = c.lastrowid
    doc_ids, doc_sched = {}, {}
    for name, spec, sip, phone, uname, slots in DOCTORS:
        c = conn.execute("INSERT INTO doctors (user_id, full_name, specialization, license_no, phone, is_active, created_at, "
                         "updated_at) VALUES (?,?,?,?,?,1,?,?)", (uid[uname], name, spec, sip, phone,
                                                                  ts(t0 - timedelta(days=40)), ts(t0 - timedelta(days=40))))
        doc_ids[uname] = c.lastrowid
        doc_sched[c.lastrowid] = {}
        for day, st, en in slots:
            conn.execute("INSERT INTO schedules (doctor_id, day_of_week, start_time, end_time, is_active, created_at, "
                         "updated_at) VALUES (?,?,?,?,1,?,?)", (c.lastrowid, day, st, en, ts(t0 - timedelta(days=40)),
                                                                ts(t0 - timedelta(days=40))))
            doc_sched[c.lastrowid][day] = (st, en)
    admin_id, rec_id = uid["admin"], uid["resepsionis"]

    # --- pasien ---
    pids = []
    for i, (name, g, bd, bt) in enumerate(PATIENTS):
        created = ts(t0 - timedelta(days=rnd.randint(15, 35)))
        mrn = patients_repo.next_mrn(conn)
        c = conn.execute(
            "INSERT INTO patients (medical_record_no, full_name, gender, birth_date, phone, address, blood_type, allergies, "
            "emergency_contact, is_active, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,1,?,?)",
            (mrn, name, g, bd, f"0812{rnd.randint(10000000, 99999999)}", f"{rnd.choice(STREETS)} No. {rnd.randint(1, 99)}, Jakarta",
             bt, "Alergi penisilin" if i == 3 else None, f"0813{rnd.randint(10000000, 99999999)}", created, created))
        pids.append(c.lastrowid)
        _audit(conn, rec_id, "resepsionis", "create", "patient", c.lastrowid, f"Pasien baru {mrn}", created)

    # --- obat & stok awal ---
    mid = {}
    for code, name, cat, unit, price, init, mn, exp in MEDICINES:
        created = ts(t0 - timedelta(days=36))
        c = conn.execute("INSERT INTO medicines (code, name, category, unit, price, stock, min_stock, expiry_date, is_active, "
                         "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,1,?,?)",
                         (code, name, cat, unit, price, init, mn, (t0 + timedelta(days=exp)).isoformat(), created, created))
        mid[code] = c.lastrowid
        medicines_repo.add_movement(conn, c.lastrowid, "in", init, 0, init, "initial", None, "Stok awal", admin_id, created)

    stock = {code: init for code, _, _, _, _, init, _, _ in MEDICINES}
    price = {code: p for code, _, _, _, p, *_ in MEDICINES}
    names = {code: (n, u) for code, n, _, u, *_ in MEDICINES}
    methods = ["cash", "transfer", "qris"]
    state = {"m": 0, "q": {}}
    fee = int(settings_repo.get_all(conn)["consultation_fee"])

    def pay(inv_id, amount, day, hh, mm):
        m = methods[state["m"] % 3]; state["m"] += 1
        ref = None if m == "cash" else (f"TRF{rnd.randint(100000, 999999)}" if m == "transfer" else f"QRIS{rnd.randint(100000, 999999)}")
        no = billing_repo.next_number(conn, "payments", "payment_no", "PAY", day.isoformat())
        billing_repo.payment_insert(conn, no, inv_id, amount, m, ref, None, rec_id, ts(day, hh, mm))
        billing_repo.recalc(conn, inv_id)
        _audit(conn, rec_id, "resepsionis", "payment", "invoice", inv_id, f"{no}: Rp{amount} via {m}", ts(day, hh, mm))

    def make_visit(day, doc, pid, scenario):
        qno = state["q"].get((doc, day), 0) + 1
        state["q"][(doc, day)] = qno
        case = rnd.choice(CASES)
        complaint, diagnosis, rx_items, proc = case
        hh = 8 + min(qno, 5)
        status = {"cancelled": "cancelled", "waiting": "waiting", "in_progress": "in_progress"}.get(scenario, "examined")
        vid = conn.execute("INSERT INTO visits (patient_id, doctor_id, visit_date, queue_no, complaint, status, cancel_reason, "
                           "created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                           (pid, doc, day.isoformat(), qno, complaint, status,
                            "Pasien berhalangan hadir" if scenario == "cancelled" else None, rec_id,
                            ts(day, hh - 1, 30), ts(day, hh, 0))).lastrowid
        _audit(conn, rec_id, "resepsionis", "create", "visit", vid, f"Pendaftaran antrean {qno}", ts(day, hh - 1, 30))
        if scenario in ("cancelled", "waiting"):
            return vid
        sys_ = rnd.randint(105, 145); dia = rnd.randint(65, 92)
        rec = conn.execute(
            "INSERT INTO medical_records (visit_id, complaint, systolic, diastolic, temperature, weight_kg, height_cm, diagnosis, "
            "procedure_name, procedure_fee, doctor_notes, is_final, created_at, updated_at, updated_by) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (vid, complaint, sys_, dia, round(rnd.uniform(36.2, 38.4), 1), round(rnd.uniform(45, 85), 1),
             round(rnd.uniform(150, 178), 1), "" if scenario == "in_progress" else diagnosis,
             proc[0] if proc else None, proc[1] if proc else 0, "Anjuran istirahat dan minum air putih cukup.",
             0 if scenario == "in_progress" else 1, ts(day, hh, 10), ts(day, hh, 20),
             uid["dr.andi"] if doc == doc_ids["dr.andi"] else uid["dr.sari"])).lastrowid
        if scenario == "in_progress":
            return vid
        dname = "dr.andi" if doc == doc_ids["dr.andi"] else "dr.sari"
        _audit(conn, uid[dname], dname, "finalize", "medical_record", rec, "Pemeriksaan diselesaikan, tagihan dibuat", ts(day, hh, 20))
        inv = billing_repo.invoice_insert(conn, billing_repo.next_number(conn, "invoices", "invoice_no", "INV", day.isoformat()),
                                          vid, pid, ts(day, hh, 20))
        billing_repo.item_insert(conn, inv, "consultation", "Biaya konsultasi", 1, fee, None, ts(day, hh, 20))
        if proc:
            billing_repo.item_insert(conn, inv, "procedure", f"Tindakan: {proc[0]}", 1, proc[1], None, ts(day, hh, 20))
        rx_status = None
        if rx_items:
            rx = conn.execute("INSERT INTO prescriptions (visit_id, medical_record_id, doctor_id, status, notes, created_at, updated_at) "
                              "VALUES (?,?,?,'pending',?,?,?)", (vid, rec, doc, "Obat diminum sesuai aturan.", ts(day, hh, 18), ts(day, hh, 18))).lastrowid
            _audit(conn, uid[dname], dname, "create", "prescription", rx, f"Resep untuk kunjungan #{vid}", ts(day, hh, 18))
            dispensed_all = True
            for code, qty, dosage, instr in rx_items:
                det = conn.execute("INSERT INTO prescription_details (prescription_id, medicine_id, quantity, dispensed_qty, dosage, "
                                   "instructions) VALUES (?,?,?,0,?,?)", (rx, mid[code], qty, dosage, instr)).lastrowid
                if scenario == "examined_rx_pending" or stock[code] < qty:
                    dispensed_all = False
                    continue
                before = stock[code]; stock[code] -= qty
                conn.execute("UPDATE medicines SET stock=? WHERE id=?", (stock[code], mid[code]))
                conn.execute("UPDATE prescription_details SET dispensed_qty=? WHERE id=?", (qty, det))
                mv = medicines_repo.add_movement(conn, mid[code], "out", qty, before, stock[code], "prescription_detail", det,
                                                 f"Resep #{rx}", rec_id, ts(day, hh, 40))
                billing_repo.item_insert(conn, inv, "medicine", f"{names[code][0]} ({names[code][1]})", qty, price[code], mv, ts(day, hh, 40))
            rx_status = "dispensed" if dispensed_all else "pending"
            conn.execute("UPDATE prescriptions SET status=? WHERE id=?", (rx_status, rx))
            if dispensed_all:
                _audit(conn, rec_id, "resepsionis", "dispense", "prescription", rx, "Penyerahan obat, status resep: dispensed", ts(day, hh, 40))
        billing_repo.recalc(conn, inv)
        total = conn.execute("SELECT total_amount FROM invoices WHERE id=?", (inv,)).fetchone()[0]
        if scenario in ("completed", "completed_split"):
            if scenario == "completed_split" and total > 20000:
                first = (total // 2 // 1000) * 1000
                pay(inv, first, day, hh + 1, 0); pay(inv, total - first, day, hh + 1, 30)
            else:
                pay(inv, total, day, hh + 1, 0)
            if rx_status in (None, "dispensed"):
                conn.execute("UPDATE visits SET status='completed' WHERE id=?", (vid,))
        elif scenario == "partial":
            pay(inv, (total // 2 // 1000) * 1000, day, hh + 1, 0)
        return vid

    # --- riwayat 14 hari terakhir ---
    for back in range(14, 0, -1):
        day = t0 - timedelta(days=back)
        for doc, sched in doc_sched.items():
            if day.weekday() not in sched:
                continue
            pool = rnd.sample(pids, 4)
            for k in range(rnd.randint(2, 4)):
                r = rnd.random()
                scen = ("cancelled" if r < 0.08 else "completed_split" if r < 0.30 else "completed")
                if back in (1, 3) and k == 0 and scen != "cancelled":
                    scen = "partial"  # contoh tagihan dibayar sebagian
                make_visit(day, doc, pool[k], scen)

    # --- hari ini ---
    pool = rnd.sample(pids, 8)
    i = 0
    for doc, sched in doc_sched.items():
        if t0.weekday() not in sched:
            continue
        for scen in ("completed", "examined_rx_pending", "in_progress", "waiting", "waiting"):
            make_visit(t0, doc, pool[i % 8], scen)
            i += 1
    # --- kunjungan mendatang ---
    for ahead in range(1, 8):
        day = t0 + timedelta(days=ahead)
        done = False
        for doc, sched in doc_sched.items():
            if day.weekday() in sched and not done:
                make_visit(day, doc, pool[(ahead + 3) % 8], "waiting")
                done = True
        if done:
            break

    # --- sinkronkan stok akhir ---
    for code, s in stock.items():
        conn.execute("UPDATE medicines SET stock=? WHERE id=?", (s, mid[code]))
    # restock contoh
    base = stock["PCT500"]
    medicines_repo.add_movement(conn, mid["PCT500"], "in", 100, base, base + 100, "restock", None, "Penerimaan dari supplier (demo)", admin_id, ts(t0 - timedelta(days=5)))
    conn.execute("UPDATE medicines SET stock=stock+100 WHERE id=?", (mid["PCT500"],))
    _audit(conn, admin_id, "admin", "stock_in", "medicine", mid["PCT500"], "+100", ts(t0 - timedelta(days=5)))
