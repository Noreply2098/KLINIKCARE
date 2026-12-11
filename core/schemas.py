"""Model validasi Pydantic. Kesalahan dikonversi menjadi ValidationError berbahasa Indonesia."""
import re
from datetime import date
from typing import Optional

from pydantic import BaseModel, ValidationError as PydanticValidationError, field_validator, model_validator

from core.errors import ValidationError
from utils.timeutil import parse_date, today

PHONE_RE = re.compile(r"^(\+62|62|0)8[0-9]{7,12}$|^0[2-9][0-9]{6,11}$")
TIME_RE = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.]{3,30}$")


def _clean(v):
    return v.strip() if isinstance(v, str) else v


class _Base(BaseModel):
    model_config = {"str_strip_whitespace": True}


class PatientIn(_Base):
    full_name: str
    gender: str
    birth_date: str
    phone: str
    address: str
    blood_type: Optional[str] = None
    allergies: Optional[str] = None
    emergency_contact: Optional[str] = None

    @field_validator("full_name")
    @classmethod
    def _name(cls, v):
        if len(v) < 3 or len(v) > 100:
            raise ValueError("Nama pasien harus 3-100 karakter.")
        return v

    @field_validator("gender")
    @classmethod
    def _gender(cls, v):
        if v not in ("L", "P"):
            raise ValueError("Jenis kelamin harus L atau P.")
        return v

    @field_validator("birth_date")
    @classmethod
    def _birth(cls, v):
        try:
            d = parse_date(v)
        except ValueError:
            raise ValueError("Tanggal lahir tidak valid.")
        if d > today() or d.year < 1900:
            raise ValueError("Tanggal lahir tidak valid.")
        return d.isoformat()

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        if not PHONE_RE.match(v.replace("-", "").replace(" ", "")):
            raise ValueError("Nomor telepon tidak valid.")
        return v.replace("-", "").replace(" ", "")

    @field_validator("address")
    @classmethod
    def _addr(cls, v):
        if len(v) < 5:
            raise ValueError("Alamat minimal 5 karakter.")
        return v

    @field_validator("blood_type")
    @classmethod
    def _blood(cls, v):
        if v in (None, "", "-"):
            return None
        if v not in ("A", "B", "AB", "O"):
            raise ValueError("Golongan darah harus A, B, AB, atau O.")
        return v


class DoctorIn(_Base):
    full_name: str
    specialization: str
    license_no: str
    phone: str

    @field_validator("full_name")
    @classmethod
    def _name(cls, v):
        if len(v) < 3:
            raise ValueError("Nama dokter minimal 3 karakter.")
        return v

    @field_validator("specialization")
    @classmethod
    def _spec(cls, v):
        if not v:
            raise ValueError("Spesialisasi wajib diisi.")
        return v

    @field_validator("license_no")
    @classmethod
    def _sip(cls, v):
        if len(v) < 5:
            raise ValueError("Nomor izin praktik minimal 5 karakter.")
        return v

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        if not PHONE_RE.match(v.replace("-", "").replace(" ", "")):
            raise ValueError("Nomor telepon tidak valid.")
        return v.replace("-", "").replace(" ", "")


class ScheduleIn(_Base):
    day_of_week: int
    start_time: str
    end_time: str

    @field_validator("day_of_week")
    @classmethod
    def _day(cls, v):
        if not 0 <= v <= 6:
            raise ValueError("Hari praktik tidak valid.")
        return v

    @field_validator("start_time", "end_time")
    @classmethod
    def _t(cls, v):
        if not TIME_RE.match(v):
            raise ValueError("Format jam harus HH:MM.")
        return v

    @model_validator(mode="after")
    def _order(self):
        if self.start_time >= self.end_time:
            raise ValueError("Jam mulai harus lebih awal dari jam selesai.")
        return self


class MedicineIn(_Base):
    code: str
    name: str
    category: str
    unit: str
    price: int
    min_stock: int = 0
    expiry_date: Optional[str] = None

    @field_validator("code")
    @classmethod
    def _code(cls, v):
        if not re.match(r"^[A-Za-z0-9\-]{3,20}$", v):
            raise ValueError("Kode obat 3-20 karakter (huruf, angka, strip).")
        return v.upper()

    @field_validator("name", "category", "unit")
    @classmethod
    def _req(cls, v):
        if not v:
            raise ValueError("Nama, kategori, dan satuan obat wajib diisi.")
        return v

    @field_validator("price", "min_stock")
    @classmethod
    def _nonneg(cls, v):
        if v < 0:
            raise ValueError("Harga dan stok minimum tidak boleh negatif.")
        return v

    @field_validator("expiry_date")
    @classmethod
    def _exp(cls, v):
        if not v:
            return None
        try:
            return parse_date(v).isoformat()
        except ValueError:
            raise ValueError("Tanggal kedaluwarsa tidak valid.")


class VitalsIn(_Base):
    complaint: Optional[str] = None
    systolic: Optional[int] = None
    diastolic: Optional[int] = None
    temperature: Optional[float] = None
    weight_kg: Optional[float] = None
    height_cm: Optional[float] = None
    diagnosis: str = ""
    procedure_name: Optional[str] = None
    procedure_fee: int = 0
    doctor_notes: Optional[str] = None

    @model_validator(mode="after")
    def _ranges(self):
        if (self.systolic is None) != (self.diastolic is None):
            raise ValueError("Tekanan darah sistolik dan diastolik harus diisi bersamaan.")
        if self.systolic is not None:
            if not 50 <= self.systolic <= 300 or not 30 <= self.diastolic <= 200:
                raise ValueError("Tekanan darah di luar rentang wajar.")
            if self.systolic <= self.diastolic:
                raise ValueError("Sistolik harus lebih besar dari diastolik.")
        if self.temperature is not None and not 30 <= self.temperature <= 45:
            raise ValueError("Suhu tubuh harus antara 30-45 °C.")
        if self.weight_kg is not None and not 1 <= self.weight_kg <= 400:
            raise ValueError("Berat badan harus antara 1-400 kg.")
        if self.height_cm is not None and not 30 <= self.height_cm <= 260:
            raise ValueError("Tinggi badan harus antara 30-260 cm.")
        if self.procedure_fee < 0:
            raise ValueError("Biaya tindakan tidak boleh negatif.")
        if self.procedure_fee > 0 and not (self.procedure_name or "").strip():
            raise ValueError("Nama tindakan wajib diisi jika ada biaya tindakan.")
        return self


class UserIn(_Base):
    username: str
    full_name: str
    role: str

    @field_validator("username")
    @classmethod
    def _u(cls, v):
        if not USERNAME_RE.match(v):
            raise ValueError("Username 3-30 karakter: huruf, angka, titik, garis bawah.")
        return v.lower()

    @field_validator("full_name")
    @classmethod
    def _n(cls, v):
        if len(v) < 3:
            raise ValueError("Nama lengkap minimal 3 karakter.")
        return v

    @field_validator("role")
    @classmethod
    def _r(cls, v):
        if v not in ("admin", "receptionist", "doctor"):
            raise ValueError("Role tidak valid.")
        return v


def parse(model, **data):
    """Validasi data dan kembalikan model; ubah error Pydantic menjadi ValidationError."""
    try:
        return model(**data)
    except PydanticValidationError as exc:
        msgs = []
        for err in exc.errors():
            msg = err.get("msg", "")
            msg = msg.replace("Value error, ", "")
            if err.get("type") in ("missing", "string_type", "int_parsing", "float_parsing", "int_type", "float_type"):
                loc = ".".join(str(x) for x in err.get("loc", ()))
                msg = f"Isian '{loc}' wajib diisi dengan format yang benar."
            msgs.append(msg)
        raise ValidationError(" ".join(dict.fromkeys(msgs)))
