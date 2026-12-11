"""Pembuatan PDF (ReportLab): bukti pembayaran dan laporan."""
import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

import config
from utils.formatting import rupiah
from utils.timeutil import fmt_date, fmt_datetime, now

PRIMARY = colors.HexColor(config.COLORS["primary"])
NAVY = colors.HexColor(config.COLORS["navy"])
GRID = colors.HexColor("#CBD5E1")
ZEBRA = colors.HexColor("#F1F5F9")

_ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=_ss["Heading1"], fontSize=15, textColor=NAVY, spaceAfter=2)
H2 = ParagraphStyle("H2", parent=_ss["Heading2"], fontSize=11, textColor=NAVY, spaceAfter=4)
BODY = ParagraphStyle("B", parent=_ss["BodyText"], fontSize=9, leading=12)
SMALL = ParagraphStyle("S", parent=_ss["BodyText"], fontSize=7.5, leading=9.5)
SMALLB = ParagraphStyle("SB", parent=SMALL, textColor=colors.white, fontName="Helvetica-Bold")
MUTED = ParagraphStyle("M", parent=BODY, textColor=colors.HexColor("#64748B"), fontSize=8)


def _p(text, style=BODY):
    return Paragraph(escape(str(text if text is not None else "-")), style)


def _header(settings):
    return [Paragraph(escape(settings.get("clinic_name", config.APP_NAME)), H1),
            Paragraph(escape(f"{settings.get('clinic_address', '')} | Telp. {settings.get('clinic_phone', '')}"), MUTED),
            Spacer(1, 4 * mm)]


def receipt(settings, invoice, payment, remaining_after) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=15 * mm,
                            bottomMargin=15 * mm, title=f"Bukti Pembayaran {payment['payment_no']}")
    story = _header(settings)
    story.append(Paragraph("BUKTI PEMBAYARAN", H2))
    method = config.PAYMENT_LABELS.get(payment["method"], payment["method"])
    info = [["No. Transaksi", payment["payment_no"], "Tanggal", fmt_datetime(payment["paid_at"])],
            ["No. Tagihan", invoice["invoice_no"], "Metode", method],
            ["Pasien", f"{invoice['patient_name']} ({invoice['medical_record_no']})", "Referensi", payment.get("reference_no") or "-"],
            ["Dokter", invoice["doctor_name"], "Kasir", payment.get("received_by_name") or "-"],
            ["Tgl. Kunjungan", fmt_date(invoice["visit_date"]), "Status Tagihan", config.INVOICE_LABELS[invoice["status"]]]]
    t = Table([[_p(c) for c in r] for r in info], colWidths=[30 * mm, 58 * mm, 28 * mm, 58 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    story += [t, Spacer(1, 5 * mm), Paragraph("Rincian Tagihan", H2)]
    rows = [[_p(h, SMALLB) for h in ("Uraian", "Jml", "Harga Satuan", "Subtotal")]]
    for it in invoice["items"]:
        rows.append([_p(it["description"]), _p(it["quantity"]), _p(rupiah(it["unit_price"])), _p(rupiah(it["subtotal"]))])
    rows.append([_p("Total Tagihan"), "", "", _p(rupiah(invoice["total_amount"]))])
    tb = Table(rows, colWidths=[85 * mm, 15 * mm, 37 * mm, 37 * mm], repeatRows=1)
    tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), PRIMARY), ("GRID", (0, 0), (-1, -1), 0.4, GRID),
                            ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")]))
    story += [tb, Spacer(1, 5 * mm)]
    sm = [["Jumlah dibayar (transaksi ini)", rupiah(payment["amount"])],
          ["Sisa tagihan setelah pembayaran", rupiah(remaining_after)]]
    ts = Table([[_p(a), _p(b)] for a, b in sm], colWidths=[100 * mm, 74 * mm])
    ts.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, PRIMARY), ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                            ("BACKGROUND", (0, 0), (-1, 0), ZEBRA), ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold")]))
    story += [ts, Spacer(1, 8 * mm),
              Paragraph("Terima kasih. Dokumen ini dibuat otomatis oleh KlinikCare dan sah tanpa tanda tangan.", MUTED)]
    doc.build(story)
    return buf.getvalue()


def _fmt_cell(col, val):
    if val is None or (isinstance(val, float) and val != val):
        return "-"
    if "(Rp)" in col:
        try:
            return f"{int(val):,}".replace(",", ".")
        except (TypeError, ValueError):
            return str(val)
    return str(val)


def report(settings, title, filters_text, df, summary=None) -> bytes:
    buf = io.BytesIO()
    wide = len(df.columns) > 6
    page = landscape(A4) if wide else A4
    doc = SimpleDocTemplate(buf, pagesize=page, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm,
                            bottomMargin=14 * mm, title=title)
    story = _header(settings)
    story += [Paragraph(escape(title), H2), Paragraph(escape(f"Filter: {filters_text}"), MUTED),
              Paragraph(escape(f"Dicetak: {now().strftime('%d-%m-%Y %H:%M')} WIB"), MUTED), Spacer(1, 3 * mm)]
    if summary:
        srows = [[_p(k), _p(v)] for k, v in summary]
        st = Table(srows, colWidths=[60 * mm, 50 * mm])
        st.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, GRID), ("BACKGROUND", (0, 0), (0, -1), ZEBRA)]))
        story += [st, Spacer(1, 4 * mm)]
    cols = list(df.columns)
    if df.empty:
        story.append(Paragraph("Tidak ada data pada filter yang dipilih.", BODY))
    else:
        data = [[_p(c, SMALLB) for c in cols]]
        for _, row in df.iterrows():
            data.append([_p(_fmt_cell(c, row[c]), SMALL) for c in cols])
        avail = page[0] - 24 * mm
        lens = [max(len(str(c)), min(28, max(len(str(v)) for v in df[c].astype(str)))) for c in cols]
        widths = [avail * l / sum(lens) for l in lens]
        tb = Table(data, colWidths=widths, repeatRows=1)
        style = [("BACKGROUND", (0, 0), (-1, 0), PRIMARY), ("GRID", (0, 0), (-1, -1), 0.3, GRID),
                 ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 3),
                 ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
        for i in range(2, len(data), 2):
            style.append(("BACKGROUND", (0, i), (-1, i), ZEBRA))
        tb.setStyle(TableStyle(style))
        story.append(tb)

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(12 * mm, 8 * mm, f"{config.APP_NAME} - {title}")
        canvas.drawRightString(page[0] - 12 * mm, 8 * mm, f"Halaman {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
