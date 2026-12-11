"""Konfigurasi global KlinikCare. Tidak ada secret yang disimpan di sini."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
ASSETS_DIR = BASE_DIR / "assets"

APP_NAME = "KlinikCare"
APP_TAGLINE = "Sistem Informasi Manajemen Klinik Umum"
TIMEZONE = "Asia/Jakarta"
CURRENCY = "IDR"

ROLE_ADMIN = "admin"
ROLE_RECEPTIONIST = "receptionist"
ROLE_DOCTOR = "doctor"
ROLES = (ROLE_ADMIN, ROLE_RECEPTIONIST, ROLE_DOCTOR)
ROLE_LABELS = {ROLE_ADMIN: "Admin", ROLE_RECEPTIONIST: "Resepsionis", ROLE_DOCTOR: "Dokter"}

PAYMENT_METHODS = ("cash", "transfer", "qris")
PAYMENT_LABELS = {"cash": "Tunai", "transfer": "Transfer", "qris": "QRIS"}

VISIT_STATUSES = ("waiting", "in_progress", "examined", "completed", "cancelled")
VISIT_LABELS = {"waiting": "Menunggu", "in_progress": "Diperiksa", "examined": "Selesai Diperiksa",
                "completed": "Selesai", "cancelled": "Dibatalkan"}
INVOICE_LABELS = {"unpaid": "Belum Dibayar", "partial": "Sebagian", "paid": "Lunas"}
RX_LABELS = {"pending": "Menunggu", "partially_dispensed": "Sebagian Diserahkan", "dispensed": "Diserahkan"}
DAY_NAMES = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]

COLORS = {"primary": "#2563EB", "navy": "#0F172A", "background": "#F1F5F9", "surface": "#FFFFFF",
          "success": "#16A34A", "warning": "#D97706", "danger": "#DC2626"}


def get_db_path() -> Path:
    """Lokasi database. Dapat diubah lewat variabel lingkungan KLINIKCARE_DB."""
    return Path(os.environ.get("KLINIKCARE_DB", DATA_DIR / "klinikcare.db"))


def get_backup_dir() -> Path:
    return Path(os.environ.get("KLINIKCARE_BACKUP_DIR", DATA_DIR / "backups"))
