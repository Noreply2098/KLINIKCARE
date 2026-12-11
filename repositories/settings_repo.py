"""Akses data clinic_settings."""
from utils.timeutil import now_iso

DEFAULTS = {
    "clinic_name": "Klinik Sehat Sentosa (Demo)",
    "clinic_address": "Jl. Melati No. 10, Jakarta Selatan",
    "clinic_phone": "021-5551234",
    "operating_hours": "Senin-Jumat 08.00-20.00, Sabtu 08.00-12.00",
    "consultation_fee": "75000",
    "default_min_stock": "20",
    "expiry_warning_days": "60",
}


def ensure_defaults(conn):
    for k, v in DEFAULTS.items():
        conn.execute("INSERT OR IGNORE INTO clinic_settings (key, value, updated_at) VALUES (?,?,?)",
                     (k, v, now_iso()))


def get_all(conn) -> dict:
    data = dict(DEFAULTS)
    data.update({r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM clinic_settings")})
    return data


def get_int(conn, key, default=0) -> int:
    try:
        return int(get_all(conn).get(key, default))
    except (TypeError, ValueError):
        return default


def set_value(conn, key, value):
    conn.execute(
        "INSERT INTO clinic_settings (key, value, updated_at) VALUES (?,?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
        (key, str(value), now_iso()))
