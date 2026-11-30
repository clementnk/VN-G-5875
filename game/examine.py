"""Xem kỹ đồ vật (nút Xem kỹ ở túi đồ): nhân vật tự nói món đồ là gì, theo trí thông minh.

Mức hiểu biết tính từ chỉ số `attribute` trong data/examine.json (mặc định WITS,
đã gồm cộng/trừ tạm thời):
- low  (dưới ngưỡng `mid`): không biết tên, chỉ đoán mò theo hình dạng.
- mid  (từ `mid` tới dưới `high`): nhận ra món đồ, biết đại khái công dụng.
- high (từ `high` trở lên): hiểu rõ: chỉ số, độ bền, nguy cơ nghiện, tính chất
  nguyên liệu; đồ thời trước chiến tranh thì kể được cả câu chuyện của nó.

Đồ thời trước chiến tranh (kind "prewar" trong items.json) có lời riêng cho từng
mức (`lore`). Các món khác dùng mẫu câu chung trong data/examine.json. Câu đoán
mò chọn theo id món, nên cùng một món thì lần nào xem cũng ra cùng một câu.
Hàm thuần, không đụng màn hình.
"""

from __future__ import annotations

from dataclasses import dataclass

from game.crafting import SCRAP, SCRAP_TRAITS, TRAIT_NAMES
from game.data import GameData
from game.gear import Armor, Weapon

LEVELS = ("low", "mid", "high")
BAND_NAMES = {"melee": "cận chiến", "near": "gần", "far": "xa"}


@dataclass
class Examination:
    title: str          # tên món, hoặc "Một thứ gì đó" nếu nhân vật không biết
    level: str          # "low" | "mid" | "high"
    lines: list[str]    # lời nhân vật, mỗi phần tử một đoạn


def examine_level(data: GameData, character) -> str:
    ex = data.examine
    value = character.effective_attribute(ex["attribute"])
    if value >= ex["thresholds"]["high"]:
        return "high"
    if value >= ex["thresholds"]["mid"]:
        return "mid"
    return "low"


def _pick(texts: list[str], key: str) -> str:
    return texts[sum(map(ord, key)) % len(texts)]


def _guess(data: GameData, kind: str, key: str) -> str:
    low = data.examine["low"]
    return _pick(low.get(kind) or low["material"], key)


def _gear_kind(g) -> str:
    if isinstance(g, Weapon):
        return g.category
    return "shield" if g.slot == "shield" else "body"


def _condition(data: GameData, g, level: str) -> str:
    cond = data.examine["condition"]
    state = "broken" if g.broken else "worn" if g.needs_repair else "good"
    text = cond[state][1 if level == "high" else 0]
    return text.format(rating=g.rating, max=g.max_rating)


def examine_gear(data: GameData, g: Weapon | Armor, level: str) -> Examination:
    ex = data.examine
    if level == "low":
        return Examination(ex["unknown_name"], level, [_guess(data, _gear_kind(g), g.id)])
    known = ex["high_known" if level == "high" else "mid_known"].format(name=g.name)
    lines = [known]
    if isinstance(g, Weapon):
        use = "đánh gần" if g.range == "melee" else f"bắn tầm {BAND_NAMES.get(g.range, g.range)}"
        if level == "mid":
            lines.append(f"Dùng để {use}.")
        else:
            skill = data.skills[g.skill]["name"]
            lines.append(f"Dùng để {use} (kỹ năng {skill}). Sát thương {g.damage}, "
                         f"xúc xắc trang bị {g.rating}/{g.max_rating}.")
            specials = [ex["special"][s] for s in g.special if s in ex["special"]]
            if specials:
                lines.append("Đặc biệt: " + ", ".join(specials) + ".")
        wdesc = data.weapons.get(g.id, {}).get("description", "")
        if wdesc:
            lines.append(wdesc)
    else:
        desc = data.armor.get(g.id, {}).get("description", "")
        what = "Khiên, cầm chặn đòn trước khi tới giáp." if g.slot == "shield" else "Đồ mặc chống đòn."
        if level == "mid":
            lines.append(desc or what)
        else:
            extra = f", trừ {g.agility_penalty} AGI khi mặc" if g.agility_penalty else ""
            lines.append(f"{what} {g.armor_value} xúc xắc giáp{extra}.")
            if desc:
                lines.append(desc)
    lines.append(_condition(data, g, level))
    return Examination(g.name, level, lines)


def _traits_text(traits: dict[str, int], numbers: bool) -> str:
    if numbers:
        return ", ".join(f"{TRAIT_NAMES[k]} {v}" for k, v in traits.items())
    return "có vẻ " + ", ".join(TRAIT_NAMES[k] for k in traits)


def examine_item(data: GameData, item: dict, level: str) -> Examination:
    """`item` là định nghĩa vật phẩm (items.json hoặc món tự chế)."""
    ex = data.examine
    kind = item["kind"]
    if kind == "prewar":
        title = item["name"] if level != "low" else ex["unknown_name"]
        return Examination(title, level, [item["lore"][level]])
    if level == "low":
        return Examination(ex["unknown_name"], level, [_guess(data, kind, item["id"])])
    lines = [ex["high_known" if level == "high" else "mid_known"].format(name=item["name"])]
    if item.get("description"):
        lines.append(item["description"])
    if kind == "material":
        lines.append(ex["material"][level].format(traits=_traits_text(item["traits"], level == "high")))
    addiction = item.get("addiction")
    if addiction:
        lines.append(ex["addiction"][level].format(chance=round(addiction["chance"] * 100)))
    return Examination(item["name"], level, lines)


def examine_scrap(data: GameData, amount: int, level: str) -> Examination:
    ex = data.examine
    if level == "low":
        return Examination(ex["unknown_name"], level, [_guess(data, "material", SCRAP)])
    lines = [ex["high_known" if level == "high" else "mid_known"].format(name=f"{amount} quan tiền"),
             ex["material"][level].format(traits=_traits_text(SCRAP_TRAITS, level == "high"))]
    return Examination("Tiền", level, lines)
