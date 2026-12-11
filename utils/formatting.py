"""Format tampilan: Rupiah dan label."""


def rupiah(value) -> str:
    try:
        n = int(value or 0)
    except (TypeError, ValueError):
        return "Rp 0"
    sign = "-" if n < 0 else ""
    return f"{sign}Rp {abs(n):,}".replace(",", ".")


def gender_label(code) -> str:
    return {"L": "Laki-laki", "P": "Perempuan"}.get(code, "-")
