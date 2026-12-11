"""Waktu berbasis zona Asia/Jakarta. Penyimpanan memakai ISO 8601."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

import config

TZ = ZoneInfo(config.TIMEZONE)


def now() -> datetime:
    return datetime.now(TZ).replace(microsecond=0)


def now_iso() -> str:
    return now().strftime("%Y-%m-%dT%H:%M:%S")


def today() -> date:
    return now().date()


def today_iso() -> str:
    return today().isoformat()


def parse_date(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()


def fmt_date(value) -> str:
    """ISO -> DD-MM-YYYY."""
    if not value:
        return "-"
    return parse_date(value).strftime("%d-%m-%Y")


def fmt_datetime(value) -> str:
    if not value:
        return "-"
    dt = datetime.strptime(str(value)[:19], "%Y-%m-%dT%H:%M:%S")
    return dt.strftime("%d-%m-%Y %H:%M")


def age_from(birth_date, ref=None) -> int:
    b = parse_date(birth_date)
    r = ref or today()
    return r.year - b.year - ((r.month, r.day) < (b.month, b.day))
