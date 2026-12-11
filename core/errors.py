"""Exception aplikasi. Pesan selalu dalam Bahasa Indonesia agar dapat ditampilkan ke pengguna."""


class AppError(Exception):
    """Basis semua kesalahan yang aman ditampilkan ke pengguna."""


class ValidationError(AppError):
    """Input tidak valid."""


class PermissionDenied(AppError):
    """Pengguna tidak berwenang melakukan operasi ini."""


class NotFound(AppError):
    """Data tidak ditemukan."""


class BusinessRuleError(AppError):
    """Pelanggaran aturan bisnis (stok, pembayaran, jadwal, dan sebagainya)."""


class AuthError(AppError):
    """Login gagal."""
