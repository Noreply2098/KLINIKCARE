"""Laporan operasional + ekspor CSV/PDF. Semua angka berasal dari database."""
import pandas as pd

import config
from core.errors import NotFound, ValidationError
from core.permissions import require
from repositories import audit_repo, doctors_repo, settings_repo
from utils import pdf
from utils.formatting import rupiah
from utils.timeutil import fmt_date, parse_date, today_iso


def _range(date_from, date_to):
    f = parse_date(date_from).isoformat() if date_from else None
    t = parse_date(date_to).isoformat() if date_to else None
    if f and t and f > t:
        raise ValidationError("Tanggal awal tidak boleh melebihi tanggal akhir.")
    return f, t


def _q(conn, sql, args):
    return pd.read_sql_query(sql, conn, params=args)


def _where(col_date, f, t, doc_col=None, doctor_id=None, date_is_ts=False):
    parts, args = [], []
    expr = f"substr({col_date},1,10)" if date_is_ts else col_date
    if f:
        parts.append(f"{expr} >= ?"); args.append(f)
    if t:
        parts.append(f"{expr} <= ?"); args.append(t)
    if doctor_id and doc_col:
        parts.append(f"{doc_col} = ?"); args.append(doctor_id)
    return (" AND " + " AND ".join(parts)) if parts else "", args


def _patients(conn, f, t, doctor_id):
    w, a = _where("p.created_at", f, t, date_is_ts=True)
    if doctor_id:
        w += (" AND EXISTS (SELECT 1 FROM visits v WHERE v.patient_id=p.id AND v.doctor_id=?"
              + (" AND v.visit_date>=?" if f else "") + (" AND v.visit_date<=?" if t else "") + ")")
        a += [doctor_id] + ([f] if f else []) + ([t] if t else [])
    df = _q(conn, "SELECT p.medical_record_no AS 'No. RM', p.full_name AS 'Nama', p.gender AS 'JK', "
                  "p.birth_date AS 'Tgl Lahir', p.phone AS 'Telepon', p.address AS 'Alamat', "
                  "CASE p.is_active WHEN 1 THEN 'Aktif' ELSE 'Nonaktif' END AS 'Status', "
                  "substr(p.created_at,1,10) AS 'Terdaftar' FROM patients p WHERE 1=1" + w + " ORDER BY p.id", a)
    for c in ("Tgl Lahir", "Terdaftar"):
        df[c] = df[c].map(fmt_date)
    return df, [("Jumlah pasien", len(df))]


def _visits(conn, f, t, doctor_id):
    w, a = _where("v.visit_date", f, t, "v.doctor_id", doctor_id)
    df = _q(conn, "SELECT v.visit_date AS 'Tanggal', v.queue_no AS 'Antrean', p.medical_record_no AS 'No. RM', "
                  "p.full_name AS 'Pasien', d.full_name AS 'Dokter', v.status AS 'Status', v.complaint AS 'Keluhan' "
                  "FROM visits v JOIN patients p ON p.id=v.patient_id JOIN doctors d ON d.id=v.doctor_id WHERE 1=1"
            + w + " ORDER BY v.visit_date, d.full_name, v.queue_no", a)
    df["Tanggal"] = df["Tanggal"].map(fmt_date)
    df["Status"] = df["Status"].map(config.VISIT_LABELS)
    return df, [("Jumlah kunjungan", len(df)), ("Dibatalkan", int((df["Status"] == "Dibatalkan").sum()))]


def _doctors(conn, f, t, doctor_id):
    vw, va = _where("v.visit_date", f, t)
    pw, pa = _where("pay.paid_at", f, t, date_is_ts=True)
    sql = ("SELECT d.full_name AS 'Dokter', d.specialization AS 'Spesialisasi', d.license_no AS 'No. SIP', "
           "(SELECT COUNT(*) FROM visits v WHERE v.doctor_id=d.id AND v.status<>'cancelled'" + vw + ") AS 'Kunjungan', "
           "(SELECT COUNT(*) FROM visits v WHERE v.doctor_id=d.id AND v.status IN ('examined','completed')" + vw + ") AS 'Diperiksa', "
           "(SELECT COUNT(*) FROM visits v WHERE v.doctor_id=d.id AND v.status='cancelled'" + vw + ") AS 'Dibatalkan', "
           "(SELECT COALESCE(SUM(pay.amount),0) FROM payments pay JOIN invoices i ON i.id=pay.invoice_id "
           "JOIN visits v ON v.id=i.visit_id WHERE v.doctor_id=d.id" + pw + ") AS 'Pendapatan (Rp)' "
           "FROM doctors d WHERE 1=1")
    args = va + va + va + pa
    if doctor_id:
        sql += " AND d.id=?"; args.append(doctor_id)
    df = _q(conn, sql + " ORDER BY d.full_name", args)
    return df, [("Jumlah dokter", len(df)), ("Total pendapatan", rupiah(df["Pendapatan (Rp)"].sum()))]


def _exams(conn, f, t, doctor_id):
    w, a = _where("v.visit_date", f, t, "v.doctor_id", doctor_id)
    df = _q(conn, "SELECT v.visit_date AS 'Tanggal', p.medical_record_no AS 'No. RM', p.full_name AS 'Pasien', "
                  "d.full_name AS 'Dokter', r.complaint AS 'Keluhan', "
                  "CASE WHEN r.systolic IS NULL THEN '-' ELSE r.systolic||'/'||r.diastolic END AS 'TD', "
                  "r.temperature AS 'Suhu', r.weight_kg AS 'BB', r.height_cm AS 'TB', r.diagnosis AS 'Diagnosis', "
                  "r.procedure_name AS 'Tindakan', CASE r.is_final WHEN 1 THEN 'Final' ELSE 'Draf' END AS 'Status' "
                  "FROM medical_records r JOIN visits v ON v.id=r.visit_id JOIN patients p ON p.id=v.patient_id "
                  "JOIN doctors d ON d.id=v.doctor_id WHERE 1=1" + w + " ORDER BY v.visit_date, r.id", a)
    df["Tanggal"] = df["Tanggal"].map(fmt_date)
    return df, [("Jumlah pemeriksaan", len(df))]


def _income(conn, f, t, doctor_id):
    w, a = _where("pay.paid_at", f, t, "v.doctor_id", doctor_id, date_is_ts=True)
    df = _q(conn, "SELECT substr(pay.paid_at,1,10) AS 'Tanggal', COUNT(*) AS 'Transaksi', "
                  "SUM(CASE WHEN pay.method='cash' THEN pay.amount ELSE 0 END) AS 'Tunai (Rp)', "
                  "SUM(CASE WHEN pay.method='transfer' THEN pay.amount ELSE 0 END) AS 'Transfer (Rp)', "
                  "SUM(CASE WHEN pay.method='qris' THEN pay.amount ELSE 0 END) AS 'QRIS (Rp)', "
                  "SUM(pay.amount) AS 'Total (Rp)' FROM payments pay JOIN invoices i ON i.id=pay.invoice_id "
                  "JOIN visits v ON v.id=i.visit_id WHERE 1=1" + w + " GROUP BY substr(pay.paid_at,1,10) "
                  "ORDER BY 1", a)
    total = int(df["Total (Rp)"].sum()) if not df.empty else 0
    df["Tanggal"] = df["Tanggal"].map(fmt_date)
    return df, [("Total pendapatan", rupiah(total)), ("Jumlah transaksi", int(df["Transaksi"].sum()) if not df.empty else 0)]


def _payments(conn, f, t, doctor_id):
    w, a = _where("pay.paid_at", f, t, "v.doctor_id", doctor_id, date_is_ts=True)
    df = _q(conn, "SELECT pay.payment_no AS 'No. Transaksi', pay.paid_at AS 'Waktu', i.invoice_no AS 'No. Tagihan', "
                  "p.full_name AS 'Pasien', d.full_name AS 'Dokter', pay.method AS 'Metode', "
                  "pay.reference_no AS 'Referensi', pay.amount AS 'Jumlah (Rp)', i.status AS 'Status Tagihan' "
                  "FROM payments pay JOIN invoices i ON i.id=pay.invoice_id JOIN visits v ON v.id=i.visit_id "
                  "JOIN patients p ON p.id=i.patient_id JOIN doctors d ON d.id=v.doctor_id WHERE 1=1" + w +
                  " ORDER BY pay.id", a)
    df["Waktu"] = df["Waktu"].map(lambda x: f"{fmt_date(x)} {x[11:16]}")
    df["Metode"] = df["Metode"].map(config.PAYMENT_LABELS)
    df["Status Tagihan"] = df["Status Tagihan"].map(config.INVOICE_LABELS)
    return df, [("Jumlah pembayaran", len(df)), ("Total diterima", rupiah(df["Jumlah (Rp)"].sum()))]


def _stock(conn, f, t, doctor_id):
    today = today_iso()
    df = _q(conn, "SELECT code AS 'Kode', name AS 'Nama Obat', category AS 'Kategori', unit AS 'Satuan', "
                  "price AS 'Harga (Rp)', stock AS 'Stok', min_stock AS 'Stok Min', expiry_date AS 'Kedaluwarsa', "
                  "stock*price AS 'Nilai Stok (Rp)', "
                  "CASE WHEN is_active=0 THEN 'Nonaktif' WHEN expiry_date IS NOT NULL AND expiry_date < ? THEN 'Kedaluwarsa' "
                  "WHEN stock <= min_stock THEN 'Stok Menipis' ELSE 'Normal' END AS 'Status' "
                  "FROM medicines ORDER BY name", [today])
    df["Kedaluwarsa"] = df["Kedaluwarsa"].map(fmt_date)
    return df, [("Jumlah jenis obat", len(df)), ("Stok menipis", int((df["Status"] == "Stok Menipis").sum())),
                ("Total nilai stok", rupiah(df["Nilai Stok (Rp)"].sum()))]


def _usage(conn, f, t, doctor_id):
    w, a = _where("mm.created_at", f, t, "rx.doctor_id", doctor_id, date_is_ts=True)
    df = _q(conn, "SELECT md.code AS 'Kode', md.name AS 'Nama Obat', md.unit AS 'Satuan', SUM(mm.quantity) AS 'Jumlah Keluar', "
                  "COALESCE(SUM(ii.subtotal),0) AS 'Nilai (Rp)' FROM medicine_movements mm "
                  "JOIN medicines md ON md.id=mm.medicine_id "
                  "JOIN prescription_details pd ON pd.id=mm.reference_id "
                  "JOIN prescriptions rx ON rx.id=pd.prescription_id "
                  "LEFT JOIN invoice_items ii ON ii.reference_id=mm.id AND ii.item_type='medicine' "
                  "WHERE mm.movement_type='out' AND mm.reference_type='prescription_detail'" + w +
                  " GROUP BY md.id ORDER BY SUM(mm.quantity) DESC", a)
    return df, [("Jenis obat digunakan", len(df)), ("Total nilai penyerahan", rupiah(df["Nilai (Rp)"].sum()))]


REPORTS = {
    "patients": ("Laporan Pasien", _patients),
    "visits": ("Laporan Kunjungan", _visits),
    "doctors": ("Laporan Dokter", _doctors),
    "exams": ("Laporan Pemeriksaan", _exams),
    "income": ("Laporan Pendapatan", _income),
    "payments": ("Laporan Pembayaran", _payments),
    "stock": ("Laporan Stok Obat", _stock),
    "usage": ("Laporan Penggunaan Obat", _usage),
}


def report_title(key):
    return REPORTS[key][0]


def generate(conn, actor, key, date_from=None, date_to=None, doctor_id=None):
    """Kembalikan (DataFrame, ringkasan[list of (label, nilai)])."""
    require(actor, "reports.view")
    if key not in REPORTS:
        raise NotFound("Jenis laporan tidak dikenal.")
    f, t = _range(date_from, date_to)
    df, summary = REPORTS[key][1](conn, f, t, doctor_id)
    return df, summary


def filters_text(conn, date_from, date_to, doctor_id):
    parts = [f"Periode {fmt_date(date_from) if date_from else 'awal'} s.d. {fmt_date(date_to) if date_to else 'sekarang'}"]
    if doctor_id:
        d = doctors_repo.get(conn, doctor_id)
        parts.append(f"Dokter: {d['full_name'] if d else doctor_id}")
    return "; ".join(parts)


def export_csv(conn, actor, key, date_from=None, date_to=None, doctor_id=None) -> bytes:
    df, _ = generate(conn, actor, key, date_from, date_to, doctor_id)
    return df.to_csv(index=False).encode("utf-8-sig")


def export_pdf(conn, actor, key, date_from=None, date_to=None, doctor_id=None) -> bytes:
    df, summary = generate(conn, actor, key, date_from, date_to, doctor_id)
    return pdf.report(settings_repo.get_all(conn), report_title(key), filters_text(conn, date_from, date_to, doctor_id),
                      df, summary)
