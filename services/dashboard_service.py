"""Data dashboard per role. Semua angka dihitung dari database."""
from datetime import timedelta

from core.permissions import require
from repositories import audit_repo, medicines_repo, settings_repo
from services import medicine_service
from utils.timeutil import today, today_iso


def _days(n=14):
    t = today()
    return [(t - timedelta(days=i)).isoformat() for i in range(n - 1, -1, -1)]


def _series(conn, sql, args, days):
    got = {r[0]: r[1] for r in conn.execute(sql, args)}
    return [{"tanggal": d, "nilai": int(got.get(d, 0))} for d in days]


def _visit_chart(conn, days, doctor_id=None):
    sql = ("SELECT visit_date, COUNT(*) FROM visits WHERE status<>'cancelled' AND visit_date>=? AND visit_date<=?"
           + (" AND doctor_id=?" if doctor_id else "") + " GROUP BY visit_date")
    args = [days[0], days[-1]] + ([doctor_id] if doctor_id else [])
    return _series(conn, sql, args, days)


def _revenue_chart(conn, days):
    return _series(conn, "SELECT substr(paid_at,1,10), SUM(amount) FROM payments WHERE substr(paid_at,1,10)>=? "
                         "AND substr(paid_at,1,10)<=? GROUP BY 1", [days[0], days[-1]], days)


def _queue(conn, doctor_id=None):
    sql = ("SELECT v.id, v.queue_no, v.status, p.full_name AS patient_name, p.medical_record_no, d.full_name AS doctor_name, "
           "v.complaint FROM visits v JOIN patients p ON p.id=v.patient_id JOIN doctors d ON d.id=v.doctor_id "
           "WHERE v.visit_date=? AND v.status<>'cancelled'" + (" AND v.doctor_id=?" if doctor_id else "")
           + " ORDER BY v.doctor_id, v.queue_no")
    return [dict(r) for r in conn.execute(sql, [today_iso()] + ([doctor_id] if doctor_id else []))]


def _one(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()[0] or 0


def get_dashboard(conn, actor) -> dict:
    require(actor, "dashboard.view")
    t = today_iso()
    month = t[:7]
    role = actor["role"]
    days = _days(14)
    data = {"role": role, "today": t}
    if role == "doctor":
        did = actor.get("doctor_id") or 0
        data.update({
            "queue": _queue(conn, did),
            "waiting": _one(conn, "SELECT COUNT(*) FROM visits WHERE doctor_id=? AND visit_date=? AND status='waiting'", (did, t)),
            "in_progress": _one(conn, "SELECT COUNT(*) FROM visits WHERE doctor_id=? AND visit_date=? AND status='in_progress'", (did, t)),
            "examined_today": _one(conn, "SELECT COUNT(*) FROM visits WHERE doctor_id=? AND visit_date=? AND status IN ('examined','completed')", (did, t)),
            "visits_today": _one(conn, "SELECT COUNT(*) FROM visits WHERE doctor_id=? AND visit_date=? AND status<>'cancelled'", (did, t)),
            "my_patients": _one(conn, "SELECT COUNT(DISTINCT patient_id) FROM visits WHERE doctor_id=?", (did,)),
            "upcoming": _one(conn, "SELECT COUNT(*) FROM visits WHERE doctor_id=? AND visit_date>? AND status='waiting'", (did, t)),
            "rx_count": _one(conn, "SELECT COUNT(*) FROM prescriptions WHERE doctor_id=?", (did,)),
            "chart_visits": _visit_chart(conn, days, did),
            "schedule_today": [dict(r) for r in conn.execute(
                "SELECT start_time, end_time FROM schedules WHERE doctor_id=? AND day_of_week=? AND is_active=1 ORDER BY start_time",
                (did, today().weekday()))],
            "activity": [dict(r) for r in conn.execute("SELECT * FROM audit_logs WHERE user_id=? ORDER BY id DESC LIMIT 8", (actor["id"],))],
        })
        return data
    data.update({
        "visits_today": _one(conn, "SELECT COUNT(*) FROM visits WHERE visit_date=? AND status<>'cancelled'", (t,)),
        "waiting": _one(conn, "SELECT COUNT(*) FROM visits WHERE visit_date=? AND status='waiting'", (t,)),
        "revenue_today": _one(conn, "SELECT COALESCE(SUM(amount),0) FROM payments WHERE substr(paid_at,1,10)=?", (t,)),
        "revenue_month": _one(conn, "SELECT COALESCE(SUM(amount),0) FROM payments WHERE substr(paid_at,1,7)=?", (month,)),
        "outstanding": _one(conn, "SELECT COALESCE(SUM(total_amount-paid_amount),0) FROM invoices WHERE status<>'paid'"),
        "unpaid_count": _one(conn, "SELECT COUNT(*) FROM invoices WHERE status<>'paid'"),
        "pending_rx": _one(conn, "SELECT COUNT(*) FROM prescriptions WHERE status<>'dispensed'"),
        "queue": _queue(conn),
        "chart_visits": _visit_chart(conn, days),
        "alerts": medicine_service.alerts(conn, actor),
    })
    if role == "admin":
        data.update({
            "total_patients": _one(conn, "SELECT COUNT(*) FROM patients WHERE is_active=1"),
            "total_doctors": _one(conn, "SELECT COUNT(*) FROM doctors WHERE is_active=1"),
            "chart_revenue": _revenue_chart(conn, days),
            "activity": audit_repo.recent(conn, 10),
        })
    else:
        data.update({
            "total_patients": _one(conn, "SELECT COUNT(*) FROM patients WHERE is_active=1"),
            "total_doctors": _one(conn, "SELECT COUNT(*) FROM doctors WHERE is_active=1"),
            "chart_revenue": _revenue_chart(conn, days),
            "activity": [dict(r) for r in conn.execute("SELECT * FROM audit_logs WHERE user_id=? ORDER BY id DESC LIMIT 10", (actor["id"],))],
        })
    return data
