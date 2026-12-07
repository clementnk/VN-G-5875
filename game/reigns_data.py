"""Nạp bộ thẻ bài Reigns Việt Nam 1858–1975, kết hợp sáng tạo dữ liệu danh nhân (`famous.json`) & lịch sử (`history.json`)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from game.paths import data_dir


@dataclass(frozen=True)
class Choice:
    label: str
    effects: dict[str, int]
    set_flags: tuple[str, ...] = ()
    next_card: str = ""


@dataclass(frozen=True)
class Card:
    id: str
    eras: tuple[str, ...]
    speaker: str
    role: str
    portrait: str
    text: str
    left: Choice
    right: Choice
    require_flags: tuple[str, ...] = ()
    forbid_flags: tuple[str, ...] = ()
    weight: int = 10
    unique: bool = False
    year_hint: int | None = None


@dataclass(frozen=True)
class Era:
    id: str
    name: str
    start_year: int
    end_year: int
    backdrop: str
    accent: tuple[int, int, int]
    ruler_titles: tuple[str, ...]


@dataclass(frozen=True)
class PillarDef:
    id: str
    name: str
    short: str
    color: tuple[int, int, int]


@dataclass(frozen=True)
class EndingDef:
    id: str
    title: str
    portrait: str
    text: str


@dataclass
class ReignsData:
    eras: list[Era] = field(default_factory=list)
    pillars: list[PillarDef] = field(default_factory=list)
    endings: dict[str, EndingDef] = field(default_factory=dict)
    cards: list[Card] = field(default_factory=list)
    cards_by_id: dict[str, Card] = field(default_factory=dict)

    def era_for_year(self, year: int) -> Era:
        for era in self.eras:
            if era.start_year <= year <= era.end_year:
                return era
        return self.eras[-1]


def _era_ids_for_span(eras: list[Era], born: int, died: int) -> tuple[str, ...]:
    active_start = max(1858, born + 18)
    active_end = min(1975, died)
    matched = [e.id for e in eras if not (active_end < e.start_year or active_start > e.end_year)]
    return tuple(matched) if matched else (eras[0].id,)


def _portrait_for_famous(person: dict) -> str:
    pid = person.get("id", "")
    title = person.get("title", "").lower()
    if pid in ("tu_duc", "ham_nghi"):
        return "king"
    if pid in ("nguyen_thi_minh_khai", "vo_thi_sau", "nguyen_thi_dinh"):
        return "woman"
    if pid in ("ho_chi_minh",):
        return "hero"
    if "tướng" in title or "quân" in title:
        return "general"
    if "đốc" in title or "đại thần" in title or "kinh lược" in title or "tổng thống" in title:
        return "mandarin"
    if "giáo chủ" in title or "hộ pháp" in title:
        return "healer"
    if "bình xuyên" in title or "cờ đen" in title:
        return "warlord"
    if "nghĩa" in title or "thủ lĩnh" in title or "quản" in title:
        return "rebel"
    return "scholar"


def _synthesize_famous_cards(famous_raw: dict, eras: list[Era], existing_speakers: set[str]) -> list[Card]:
    """Chuyển hóa các nhân vật lịch sử có thật từ `famous.json` thành thẻ gặp gỡ Reigns sinh động."""
    cards: list[Card] = []
    for p in famous_raw.get("people", []):
        name = p.get("name", "")
        if not name or name in existing_speakers:
            continue
        title = p.get("title", "Danh Nhân")
        about = p.get("about", "").strip()
        lines = p.get("lines", [])
        quote = (lines[0] if lines else p.get("legacy", "")).replace("{toi}", "ta").replace("{Toi}", "Ta")
        quote = quote.replace("{cau}", "ngài").replace("{Cau}", "Ngài")
        era_ids = _era_ids_for_span(eras, int(p.get("born", 1850)), int(p.get("died", 1920)))
        portrait = _portrait_for_famous(p)
        desc = f"\"{quote}\"" if quote else about.capitalize()
        if about and len(desc) < 110:
            desc = f"{title} {name} ({about}): {desc}"

        gift = p.get("gift", {})
        if "scrap" in gift:
            left_eff = {"treasury": 15, "legitimacy": -10, "military": 5}
            right_eff = {"legitimacy": 10, "people": 5, "treasury": -5}
            l_lbl, r_lbl = "Hợp tác nhận ngân lượng", "Cảm ơn, giữ khoảng cách"
        elif portrait in ("general", "rebel", "warlord"):
            left_eff = {"military": 15, "legitimacy": 10, "treasury": -10}
            right_eff = {"people": 10, "treasury": 10, "military": -5}
            l_lbl, r_lbl = "Mời vào bàn kế binh pháp", "Tặng lộ phí, hẹn ngày tái ngộ"
        elif portrait in ("healer", "woman", "scholar", "hero"):
            left_eff = {"people": 15, "legitimacy": 10, "treasury": -10}
            right_eff = {"treasury": 10, "military": 5, "people": -5}
            l_lbl, r_lbl = "Nghe lời hiến kế, giúp dân", "Ghi nhận, ưu tiên quân vụ"
        else:
            left_eff = {"legitimacy": 15, "people": 5, "treasury": -10}
            right_eff = {"treasury": 10, "military": 5, "legitimacy": -10}
            l_lbl, r_lbl = "Trọng dụng lời khuyên", "Giữ chủ kiến của mình"

        cards.append(Card(
            id=f"famous_{p['id']}",
            eras=era_ids,
            speaker=name,
            role=title,
            portrait=portrait,
            text=desc,
            left=Choice(l_lbl, left_eff),
            right=Choice(r_lbl, right_eff),
            weight=7,
            unique=True,
        ))
    return cards


def _synthesize_history_cards(history_raw: dict, eras: list[Era]) -> list[Card]:
    """Chuyển hóa một số mốc sử kiện nổi bật từ `history.json` thành thẻ biến cố thời đại."""
    selected = {
        "phap_gia_dinh": ("Báo Tin Gia Định", "Quân Báo", "general", "Chi viện giữ Chí Hòa", "Rút về cố thủ miền Tây"),
        "ba_tinh_mien_tay": ("Phan Thanh Giản", "Kinh Lược Sứ", "mandarin", "Kiên quyết giữ thành", "Cứu lấy sinh mạng dân"),
        "ba_dinh": ("Đinh Công Tráng", "Thủ Lĩnh Ba Đình", "rebel", "Tiếp tế lũy tre Ba Đình", "Rút quân lên rừng bảo toàn"),
        "duy_tan": ("Vua Duy Tân", "Hoàng Đế Trẻ", "king", "Hưởng ứng mưu khởi nghĩa", "Khuyên vua chờ thời cơ"),
        "yen_bai": ("Nguyễn Thái Học", "Việt Nam Quốc Dân Đảng", "rebel", "Hưởng ứng khởi nghĩa Yên Bái", "Giữ lực lượng hoạt động bí mật"),
        "nhat_dao_chinh": ("Tin Khẩn Đông Dương", "Quân Báo", "spy", "Chớp thời cơ tổng khởi nghĩa", "Chờ thời cơ chín muồi thêm"),
        "cach_mang_thang_tam": ("Mặt Trận Việt Minh", "Quảng Trường Ba Đình", "hero", "Tuyên bố Độc lập ngay!", "Thận trọng đàm phán trước"),
        "nam_bo_khang_chien": ("Nghĩa Quân Nam Bộ", "Sài Gòn – Chợ Lớn", "rebel", "Cầm tầm vông đứng lên!", "Tạm rút về chiến khu"),
    }
    cards: list[Card] = []
    for ev in history_raw.get("timeline", []):
        eid = ev.get("id", "")
        if eid not in selected:
            continue
        speaker, role, portrait, l_lbl, r_lbl = selected[eid]
        year = int(str(ev.get("date", "1858"))[:4])
        era = next((e for e in eras if e.start_year <= year <= e.end_year), eras[0])
        cards.append(Card(
            id=f"hist_{eid}",
            eras=(era.id,),
            speaker=speaker,
            role=f"{role} · {year}",
            portrait=portrait,
            text=ev.get("text", ""),
            left=Choice(l_lbl, {"military": 15, "legitimacy": 15, "treasury": -10, "people": -5}),
            right=Choice(r_lbl, {"people": 10, "treasury": 10, "military": -10, "legitimacy": -5}),
            weight=9,
            unique=True,
            year_hint=year,
        ))
    return cards


def load_reigns_data(base_dir: Path | None = None) -> ReignsData:
    root = Path(base_dir) if base_dir is not None else data_dir()
    raw = json.loads((root / "reigns_cards.json").read_text(encoding="utf-8"))

    eras = [
        Era(
            id=e["id"],
            name=e["name"],
            start_year=int(e["start_year"]),
            end_year=int(e["end_year"]),
            backdrop=e["backdrop"],
            accent=tuple(e["accent"]),
            ruler_titles=tuple(e["ruler_titles"]),
        )
        for e in raw["eras"]
    ]
    pillars = [
        PillarDef(id=p["id"], name=p["name"], short=p["short"], color=tuple(p["color"]))
        for p in raw["pillars"]
    ]
    endings = {
        eid: EndingDef(id=eid, title=ed["title"], portrait=ed["portrait"], text=ed["text"])
        for eid, ed in raw["endings"].items()
    }

    cards: list[Card] = []
    for c in raw["cards"]:
        cards.append(Card(
            id=c["id"],
            eras=tuple(c["eras"]),
            speaker=c["speaker"],
            role=c["role"],
            portrait=c["portrait"],
            text=c["text"],
            left=Choice(
                label=c["left"]["label"],
                effects=dict(c["left"].get("effects", {})),
                set_flags=tuple(c["left"].get("set_flags", ())),
                next_card=c["left"].get("next_card", ""),
            ),
            right=Choice(
                label=c["right"]["label"],
                effects=dict(c["right"].get("effects", {})),
                set_flags=tuple(c["right"].get("set_flags", ())),
                next_card=c["right"].get("next_card", ""),
            ),
            require_flags=tuple(c.get("require_flags", ())),
            forbid_flags=tuple(c.get("forbid_flags", ())),
            weight=int(c.get("weight", 10)),
            unique=bool(c.get("unique", False)),
            year_hint=c.get("year_hint"),
        ))

    existing_speakers = {c.speaker for c in cards}
    famous_path = root / "famous.json"
    if famous_path.exists():
        famous_raw = json.loads(famous_path.read_text(encoding="utf-8"))
        cards.extend(_synthesize_famous_cards(famous_raw, eras, existing_speakers))

    history_path = root / "history.json"
    if history_path.exists():
        history_raw = json.loads(history_path.read_text(encoding="utf-8"))
        cards.extend(_synthesize_history_cards(history_raw, eras))

    return ReignsData(
        eras=eras,
        pillars=pillars,
        endings=endings,
        cards=cards,
        cards_by_id={c.id: c for c in cards},
    )
