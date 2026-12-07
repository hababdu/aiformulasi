"""Muddatni matndan o'qish va vaqt hisoblari. O'zbekiston vaqti (UTC+5, yozgi vaqt yo'q)."""
from datetime import datetime, timedelta, timezone

UZ = timezone(timedelta(hours=5))
FORMATS = (
    "%d.%m.%Y %H:%M", "%d.%m.%Y %H.%M", "%d.%m.%y %H:%M", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M",
    "%d.%m.%Y", "%d.%m.%y", "%d/%m/%Y", "%Y-%m-%d",
)
DB_FMT = "%Y-%m-%d %H:%M:%S"


def week_start_utc(now: datetime | None = None) -> str:
    """Joriy haftaning boshi (dushanba 00:00, O'zbekiston vaqti) – UTC «YYYY-MM-DD HH:MM:SS»."""
    n = (now or now_utc()).astimezone(UZ)
    start = (n - timedelta(days=n.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return start.astimezone(timezone.utc).strftime(DB_FMT)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def parse(text: str | None) -> tuple[str | None, str | None]:
    """Matndan muddatni o'qiydi. Qaytaradi: (ko'rsatiladigan matn, UTC vaqt 'YYYY-MM-DD HH:MM:SS').
    Faqat sana berilsa, kun oxiri (23:59) olinadi. O'qib bo'lmasa: (asl matn, None)."""
    raw = (text or "").strip()
    if not raw:
        return None, None
    for fmt in FORMATS:
        try:
            d = datetime.strptime(raw, fmt)
        except ValueError:
            continue
        if "%H" not in fmt:
            d = d.replace(hour=23, minute=59)
        return d.strftime("%d.%m.%Y %H:%M"), d.replace(tzinfo=UZ).astimezone(timezone.utc).strftime(DB_FMT)
    return raw, None


def to_dt(db_value: str | None) -> datetime | None:
    if not db_value:
        return None
    return datetime.strptime(db_value, DB_FMT).replace(tzinfo=timezone.utc)


def is_overdue(deadline_at: str | None) -> bool:
    d = to_dt(deadline_at)
    return bool(d and now_utc() > d)


def left_text(deadline_at: str | None) -> str:
    """«1 kun», «2 soat», «35 daqiqa» ko'rinishida qolgan vaqt."""
    d = to_dt(deadline_at)
    if not d:
        return ""
    mins = max(int((d - now_utc()).total_seconds() // 60), 0)
    if mins >= 24 * 60:
        return f"{mins // (24 * 60)} kun"
    if mins >= 60:
        return f"{mins // 60} soat"
    return f"{max(mins, 1)} daqiqa"


def to_input(db_value: str | None) -> str:
    """datetime-local maydoni uchun «YYYY-MM-DDTHH:MM» (O'zbekiston vaqti)."""
    d = to_dt(db_value)
    return d.astimezone(UZ).strftime("%Y-%m-%dT%H:%M") if d else ""
