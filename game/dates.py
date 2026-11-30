"""Lịch dương thật của ván chơi (bối cảnh Việt Nam 1858–1975).

Đồng hồ trong `climate.Climate` đếm phút từ 00:00 của "ngày 1". Ngày 1 là
`rules.world.start_date` (mặc định 1858-09-01, ngày liên quân Pháp – Tây Ban Nha
nổ súng ở Đà Nẵng). Module này đổi số ngày đó ra ngày/tháng/năm, mùa, và tính
tuổi theo ngày sinh. Không có trạng thái riêng: mọi thứ suy ra từ `climate.day`,
nên ván lưu chỉ cần lưu đồng hồ như trước.
"""

from __future__ import annotations

from datetime import date, timedelta

DEFAULT_START = "1858-09-01"
END_DATE = date(1975, 4, 30)

# Mùa ở Việt Nam: miền Bắc 4 mùa; miền Trung và miền Nam chủ yếu mùa mưa / mùa khô.
NORTH_SEASONS = {12: "Đông", 1: "Đông", 2: "Xuân", 3: "Xuân", 4: "Xuân", 5: "Hạ", 6: "Hạ", 7: "Hạ",
                 8: "Thu", 9: "Thu", 10: "Thu", 11: "Đông"}


def start_date(data) -> date:
    return date.fromisoformat(data.rules["world"].get("start_date", DEFAULT_START))


def date_of_day(data, day: int) -> date:
    """Ngày dương lịch của "ngày thứ `day`" (ngày 1 = ngày bắt đầu ván)."""
    return start_date(data) + timedelta(days=max(0, day - 1))


def day_of_date(data, d: date) -> int:
    """Ngược lại: số ngày trong game của ngày dương lịch `d` (có thể <= 0 nếu trước khi bắt đầu)."""
    return (d - start_date(data)).days + 1


def today(state) -> date:
    """Ngày dương lịch hiện tại của ván."""
    c = getattr(state, "climate", None)
    return date_of_day(state.data, c.day if c else 1)


def year(state) -> int:
    return today(state).year


def text(d: date, weekday: bool = False) -> str:
    """'ngày 1 tháng 9 năm 1858' (kèm thứ nếu muốn)."""
    s = f"ngày {d.day} tháng {d.month} năm {d.year}"
    if weekday:
        s = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật")[d.weekday()] + ", " + s
    return s


def short(d: date) -> str:
    """'1/9/1858'."""
    return f"{d.day}/{d.month}/{d.year}"


def season(d: date, north: bool = False) -> str:
    """Tên mùa: miền Bắc theo bốn mùa; miền Trung, Nam theo mùa mưa (tháng 5–11) và mùa khô."""
    if north:
        return NORTH_SEASONS[d.month]
    return "mùa mưa" if 5 <= d.month <= 11 else "mùa khô"


def parse(value) -> date | None:
    """Ngày từ chuỗi ISO ('1830-05-17') hoặc None nếu rỗng / sai."""
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        return None


def age_on(birth, on: date) -> int:
    """Tuổi tròn (tuổi tây) vào ngày `on`. Không có ngày sinh thì 0."""
    b = parse(birth)
    if b is None:
        return 0
    return on.year - b.year - ((on.month, on.day) < (b.month, b.day))


def birth_for_age(age: int, on: date, day_of_year: int) -> date:
    """Ngày sinh để vào ngày `on` người đó vừa tròn `age` tuổi, sinh vào ngày thứ `day_of_year`
    (1–365) của năm sinh. Dùng khi tạo nhân vật / NPC: tuổi chọn trước, ngày sinh suy ra."""
    y = on.year - age
    b = date(y, 1, 1) + timedelta(days=max(0, min(364, day_of_year - 1)))
    if (b.month, b.day) > (on.month, on.day):      # sinh nhật năm nay chưa tới: lùi một năm
        b = date(y - 1, 1, 1) + timedelta(days=max(0, min(364, day_of_year - 1)))
    return b


def is_birthday(birth, on: date) -> bool:
    b = parse(birth)
    if b is None:
        return False
    if b.month == 2 and b.day == 29:            # sinh ngày 29/2: năm thường tính ngày 28/2
        return (on.month, on.day) == (2, 29) or ((on.month, on.day) == (2, 28) and not _leap(on.year))
    return (on.month, on.day) == (b.month, b.day)


def _leap(y: int) -> bool:
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
