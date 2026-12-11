"""Role-based access control. Dipakai oleh service pada SETIAP operasi data."""
from config import ROLE_ADMIN, ROLE_DOCTOR, ROLE_RECEPTIONIST
from core.errors import PermissionDenied

PERMISSIONS = {
    ROLE_ADMIN: {
        "dashboard.view", "users.manage", "patients.view", "patients.write", "doctors.manage",
        "schedules.manage", "registration.manage", "queue.view_all",
        "records.read_all", "medicines.view", "medicines.manage", "prescriptions.view",
        "reports.view", "settings.manage", "backup.manage", "audit.view",
    },
    ROLE_RECEPTIONIST: {
        "dashboard.view", "patients.view", "patients.write", "schedules.view_all",
        "registration.manage", "queue.view_all", "medicines.view", "prescriptions.view",
        "dispense.manage", "billing.view", "billing.pay",
    },
    ROLE_DOCTOR: {
        "dashboard.view", "schedules.view_own", "queue.view_own", "patients.view_assigned",
        "exam.perform", "records.read_own", "prescriptions.create", "prescriptions.view",
        "medicines.view",
    },
}

# (kunci halaman, label, nama ikon Lucide, izin yang dibutuhkan)
MENU = [
    ("dashboard", "Dashboard", "layout-dashboard", "dashboard.view"),
    ("registration", "Pendaftaran & Antrean", "clipboard-plus", "registration.manage"),
    ("queue_own", "Antrean Saya", "clipboard-list", "queue.view_own"),
    ("exam", "Pemeriksaan", "stethoscope", "exam.perform"),
    ("patients", "Data Pasien", "users", "patients.view"),
    ("patients_doctor", "Pasien Saya", "users", "patients.view_assigned"),
    ("doctors", "Data Dokter", "user-round", "doctors.manage"),
    ("schedules", "Jadwal Dokter", "calendar-days", "schedules.manage"),
    ("schedules_view", "Jadwal Dokter", "calendar-days", "schedules.view_all"),
    ("schedules_own", "Jadwal Saya", "calendar-days", "schedules.view_own"),
    ("records", "Rekam Medis", "activity", "records.read_all"),
    ("medicines", "Manajemen Obat", "pill", "medicines.view"),
    ("dispense", "Penyerahan Obat", "package", "dispense.manage"),
    ("billing", "Pembayaran", "wallet", "billing.view"),
    ("reports", "Laporan", "chart-column", "reports.view"),
    ("users", "Manajemen Pengguna", "user-cog", "users.manage"),
    ("settings", "Pengaturan", "settings", "settings.manage"),
    ("account", "Akun Saya", "user-round", "dashboard.view"),
]


def has_permission(actor, permission: str) -> bool:
    return bool(actor) and permission in PERMISSIONS.get(actor.get("role"), set())


def require(actor, permission: str) -> None:
    if not actor:
        raise PermissionDenied("Anda harus login terlebih dahulu.")
    if not has_permission(actor, permission):
        raise PermissionDenied("Anda tidak memiliki hak akses untuk operasi ini.")


def require_any(actor, *permissions: str) -> None:
    if not actor:
        raise PermissionDenied("Anda harus login terlebih dahulu.")
    if not any(has_permission(actor, p) for p in permissions):
        raise PermissionDenied("Anda tidak memiliki hak akses untuk operasi ini.")


def menu_for(actor):
    return [m for m in MENU if has_permission(actor, m[3])]
