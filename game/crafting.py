"""Chế tạo, chạy offline.

Màn chế tạo liệt kê mọi món chế được từ nguyên liệu trong túi (`craftable`):
bộ máy thử nhiều cách gọi tên món (tên gốc trong `recipes` của từng dạng món,
thêm nguyên tố, thêm tên nguyên liệu, "loại tốt"), bỏ các kết quả trùng hoặc bị
món khác lấn át, rồi người chơi chỉ việc chọn.

Bên dưới là bộ máy hiểu tên món (vd. "giáo tre tẩm độc"). `plan_craft` đọc câu
đó cùng nguyên liệu trong túi và trả về một `Plan`: món đồ làm được gì (chỉ
số, công dụng), tốn nguyên liệu gì, thiếu gì. Người chơi đồng ý thì
`build_item` tạo ra món đồ thật.

Cách hiểu câu chữ (data/crafting.json):
1. Bỏ dấu tiếng Việt, tìm từ khoá. Từ khoá DẠNG MÓN ("giáo", "áo giáp", "bom",
   "thuốc"...) quyết định loại đồ. Nhiều từ khoá cùng khớp thì từ khoá dài hơn
   thắng, rồi tới từ đứng trước (tiếng Việt đặt danh từ chính lên đầu).
   Không có từ khoá dạng món thì đoán theo tính chất nguyên liệu được nhắc tới.
2. Từ khoá NGUYÊN TỐ ("độc", "lửa", "điện", "nặng") kéo thêm một nguyên liệu
   có tính chất đó và thêm hiệu ứng tương ứng.
3. Tên NGUYÊN LIỆU nhắc trong câu ("tre", "xương", "nanh"...) được ưu tiên
   dùng nếu có trong túi.
4. Mỗi dạng món cần một ngưỡng tính chất tối thiểu (vd. vũ khí cận chiến cần
   tổng "sắc" + "nặng" >= 2). Thiếu thì bộ máy tự chọn thêm nguyên liệu trong
   túi (quan tiền cũng là nguyên liệu: chắc 1, nặng 1 mỗi đơn vị), tối đa
   `max_parts` phần.
5. Nguyên liệu được nhắc tên (hoặc mọi nguyên liệu, nếu câu có từ chỉ chất
   lượng như "tốt", "chắc", "xịn") được thêm từng phần chừng nào món còn tốt
   lên. Nên tả càng kỹ, món càng mạnh (và càng tốn).
6. Chỉ số tính từ tổng tính chất của các phần, có trần để không vượt đồ tốt
   nhất trong game.

Khi chế, tung Kỹ thuật: ra ít nhất một con 6 thì món tốt hơn một bậc.
Hàm thuần, không đụng màn hình; RNG truyền từ ngoài vào.
"""

from __future__ import annotations

import json
import random
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

from game.data import GameData
from game.dice import roll
from game.gear import Armor, Weapon

SCRAP = "phe_lieu"
SCRAP_TRAITS = {"sturdy": 1, "heavy": 1}
CRAFT_SKILL = "tech"
NAME_MAX = 32

TRAIT_NAMES = {
    "sharp": "sắc", "heavy": "nặng", "sturdy": "chắc", "flexible": "dẻo", "binding": "kết dính",
    "fuel": "dễ cháy", "toxic": "độc", "medicinal": "chữa thương", "electric": "điện", "explosive": "nổ",
    "radioactive": "lam chướng", "organic": "ăn được", "barrel": "làm nòng", "mechanism": "cơ khí",
    "stimulant": "kích thích",
}

# Mỗi dạng món: các ngưỡng (nhóm tính chất, tổng tối thiểu) và tính chất có ích.
REQUIREMENTS: dict[str, list[tuple[tuple[str, ...], int]]] = {
    "melee": [(("sharp", "heavy"), 2)],
    "bow": [(("flexible",), 2), (("sharp",), 1)],
    "gun": [(("barrel",), 2), (("mechanism",), 1), (("explosive",), 1)],
    "explosive": [(("explosive", "fuel"), 2)],
    "armor": [(("sturdy", "flexible"), 3)],
    "shield": [(("sturdy",), 2)],
    "medicine": [(("medicinal",), 1)],
    "food": [(("organic",), 2)],
    "chem": [(("stimulant",), 1)],
    "radmed": [(("medicinal",), 2)],
}
GUESS_ORDER = [  # đoán dạng món khi câu không có từ khoá dạng món
    (("explosive", "fuel"), "explosive"), (("stimulant",), "chem"), (("sharp",), "melee"),
    (("medicinal",), "medicine"), (("organic",), "food"), (("sturdy", "flexible"), "armor"),
    (("heavy",), "melee"),
]
FAR_WORDS = ("truong", "ban tia", "tam xa")
QUALITY_WORDS = ["tot", "chac", "chac chan", "xin", "ben", "manh", "loai mot", "cao cap", "tinh xao"]
ELEMENT_NEED = {"electric": 2, "heavy": 2}   # nguyên tố cần tổng tính chất này mới có hiệu ứng
SHIELD_WORDS = ("chan", "chong", "ngua", "phong")


def normalize(text: str) -> str:
    """Chữ thường, bỏ dấu, chỉ giữ chữ cái và khoảng trắng: "Giáo tre!" -> "giao tre"."""
    text = text.lower().replace("đ", "d")
    text = "".join(ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn")
    return " ".join(re.sub(r"[^a-z]+", " ", text).split())


def find(norm: str, keyword: str) -> int:
    """Vị trí (theo ký tự) của từ khoá nguyên từ trong câu đã chuẩn hoá, -1 nếu không có."""
    m = re.search(rf"(?<![a-z]){re.escape(keyword)}(?![a-z])", norm)
    return m.start() if m else -1


def mentions(norm: str, keywords: list[str]) -> bool:
    return any(find(norm, k) >= 0 for k in keywords)


def clamp(v: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, v))


@dataclass
class Plan:
    text: str
    name: str
    form: str | None
    form_name: str = ""
    ok: bool = False
    lines: list[str] = field(default_factory=list)     # công dụng, hiển thị cho người chơi
    parts: Counter = field(default_factory=Counter)    # id nguyên liệu (hoặc SCRAP) -> số lượng
    missing: str = ""
    result: dict = field(default_factory=dict)         # cách dựng món đồ, xem build_item
    turns: int = 0

    def cost_text(self, data: GameData) -> str:
        parts = [f"{data.items[i]['name']} x{n}" for i, n in sorted(self.parts.items()) if i != SCRAP]
        if self.parts.get(SCRAP):
            parts.append(f"{self.parts[SCRAP]} quan tiền")
        return ", ".join(parts) or "không tốn gì"


# --- chọn dạng món và nguyên liệu ------------------------------------------------

def detect_form(data: GameData, norm: str) -> str | None:
    best = None
    for form in data.crafting["forms"]:
        for kw in form["keywords"]:
            pos = find(norm, kw)
            if pos >= 0:
                score = (len(kw.split()), -pos)
                if best is None or score > best[0]:
                    best = (score, form["id"])
    return best[1] if best else None


def traits_of(data: GameData, mid: str) -> dict[str, int]:
    return SCRAP_TRAITS if mid == SCRAP else data.items[mid]["traits"]


def total_traits(data: GameData, parts: Counter) -> Counter:
    t = Counter()
    for mid, n in parts.items():
        for k, v in traits_of(data, mid).items():
            t[k] += v * n
    return t


def mentioned_materials(data: GameData, norm: str) -> list[str]:
    found = []
    for mid, it in sorted(data.items.items()):
        if it["kind"] == "material" and mentions(norm, it.get("keywords", []) + [normalize(it["name"])]):
            found.append(mid)
    if mentions(norm, ["phe lieu", "sat vun", "sat", "kim loai", "ton"]):
        found.append(SCRAP)
    return found


def wishes(form: str, norm: str) -> list[tuple[tuple[str, ...], int]]:
    """Ngưỡng nên đạt nếu túi có đủ, nhưng thiếu vẫn chế được (món yếu hơn)."""
    if form == "gun" and mentions(norm, list(FAR_WORDS)):
        return [(("barrel",), 3)]              # súng bắn xa cần nòng dài
    return []


def _unmet(data: GameData, reqs, parts: Counter) -> list[tuple[tuple[str, ...], int]]:
    t = total_traits(data, parts)
    return [(group, need) for group, need in reqs if sum(t[k] for k in group) < need]


def _pick(data: GameData, avail: Counter, parts: Counter, wanted: tuple[str, ...]) -> str | None:
    """Nguyên liệu còn trong túi góp nhiều nhất cho các tính chất `wanted`
    (hoà thì ưu tiên món ít tính chất thừa, rồi quan tiền, rồi theo id)."""
    best = None
    for mid in sorted(avail):
        if avail[mid] - parts[mid] <= 0:
            continue
        tr = traits_of(data, mid)
        gain = sum(tr.get(k, 0) for k in wanted)
        if gain <= 0:
            continue
        waste = sum(v for k, v in tr.items() if k not in wanted)
        key = (gain, -waste, mid == SCRAP)
        if best is None or key > best[0]:
            best = (key, mid)
    return best[1] if best else None


def choose_parts(data: GameData, form: str, norm: str, avail: Counter) -> tuple[Counter, list[str], str, list[str]]:
    """Chọn nguyên liệu. Trả về (các phần, các nguyên tố dùng được, lời báo thiếu,
    ghi chú về những gì câu chữ đòi mà túi không có)."""
    notes: list[str] = []
    max_parts = data.crafting["max_parts"]
    reqs = REQUIREMENTS[form]
    parts: Counter = Counter()
    for mid in mentioned_materials(data, norm):
        if avail[mid] > 0 and sum(parts.values()) < max_parts:
            parts[mid] += 1
        elif avail[mid] <= 0:
            name = "quan tiền" if mid == SCRAP else data.items[mid]["name"]
            notes.append(f"Trong túi không có {name}, phải dùng thứ khác.")
    elements = []
    for el in data.crafting["elements"]:
        if not mentions(norm, el["keywords"]):
            continue
        need = ELEMENT_NEED.get(el["trait"], 1)
        while total_traits(data, parts)[el["trait"]] < need and sum(parts.values()) < max_parts:
            mid = _pick(data, avail, parts, (el["trait"],))
            if mid is None:
                break
            parts[mid] += 1
        if total_traits(data, parts)[el["trait"]] > 0:
            elements.append(el["id"])
        else:
            notes.append(f"Không có nguyên liệu {TRAIT_NAMES[el['trait']]} nên không {el['name']} được.")
    while (unmet := _unmet(data, reqs, parts)) and sum(parts.values()) < max_parts:
        mid = _pick(data, avail, parts, unmet[0][0])
        if mid is None:
            break
        parts[mid] += 1
    for group, need in wishes(form, norm):
        while sum(total_traits(data, parts)[k] for k in group) < need and sum(parts.values()) < max_parts:
            mid = _pick(data, avail, parts, group)
            if mid is None:
                break
            parts[mid] += 1
    unmet = _unmet(data, reqs, parts)
    missing = ""
    if unmet:
        group, need = unmet[0]
        names = " hoặc ".join(TRAIT_NAMES[k] for k in group)
        sources = [it["name"] for it in data.items.values()
                   if it["kind"] == "material" and any(k in it["traits"] for k in group)]
        if any(k in SCRAP_TRAITS for k in group):
            sources.append("quan tiền")
        missing = f"Thiếu thứ gì đó {names} (cần tổng {need}). Có thể dùng: {', '.join(sources[:5])}."
    return parts, elements, missing, notes


# --- chỉ số theo dạng món ------------------------------------------------------------

def _weapon(name, category, skill, dmg, gear, rng_band, special=()):
    return {"type": "weapon", "fields": {"name": name, "category": category, "skill": skill, "damage": dmg,
                                         "max_rating": gear, "range": rng_band, "special": tuple(special)}}


def _stats(data: GameData, form: str, name: str, norm: str, t: Counter, elements: list[str]) -> tuple[dict, list[str]]:
    toxic, fire, electric, heavy = (e in elements for e in ("toxic", "fire", "electric", "heavy"))
    lines: list[str] = []
    if form == "melee":
        dmg = clamp(1 + (t["sharp"] + t["heavy"]) // 2, 1, 3)
        if toxic and dmg < 3:
            dmg += 1
            lines.append("Tẩm độc: +1 sát thương.")
        gear = clamp((t["sturdy"] + t["binding"] + 1) // 2, 1, 3)
        special = []
        if electric and t["electric"] >= 2:
            special.append("armor_piercing")
            lines.append("Điện giật: xuyên giáp (giáp chỉ chặn một nửa).")
        if heavy and t["heavy"] >= 2:
            special.append("stun")
            lines.append("Nặng tay: có thể làm choáng.")
        lines.insert(0, f"Vũ khí cận chiến (kỹ năng Cận chiến). Sát thương {dmg}, xúc xắc trang bị {gear}.")
        return _weapon(name, "melee", "fight", dmg, gear, "melee", special), lines
    if form == "bow":
        dmg = clamp(1 + t["sharp"] // 2, 1, 2)
        if toxic:
            dmg += 1
            lines.append("Tên tẩm độc: +1 sát thương.")
        gear = clamp(t["flexible"] // 2, 1, 2)
        lines.insert(0, f"Vũ khí tầm gần (kỹ năng Bắn), bắn không cần đạn. Sát thương {dmg}, xúc xắc trang bị {gear}.")
        return _weapon(name, "ballistic", "shoot", dmg, gear, "near"), lines
    if form == "gun":
        dmg = clamp(1 + t["explosive"] // 2 + t["barrel"] // 2, 2, 3)
        gear = clamp(t["mechanism"], 1, 2)
        far = mentions(norm, list(FAR_WORDS)) and t["barrel"] >= 3
        band = "far" if far else "near"
        category, special = "ballistic", []
        lines.insert(0, f"Súng tự chế, tầm {'xa' if far else 'gần'} (kỹ năng Bắn). "
                        f"Sát thương {dmg}, xúc xắc trang bị {gear}.")
        if mentions(norm, list(FAR_WORDS)) and not far:
            lines.append("Nòng chưa đủ dài để bắn xa (cần thêm ống thép).")
        return _weapon(name, category, "shoot", dmg, gear, band, special), lines
    if form == "explosive":
        dmg = clamp(1 + (t["explosive"] + t["fuel"]) // 2, 2, 3)
        gear = clamp(t["binding"], 0, 1)
        special = ["blast"] + (["burn"] if fire or t["fuel"] >= 2 else [])
        lines.append(f"Vật ném nổ, tầm gần (kỹ năng Bắn). Sát thương {dmg}"
                     + (", cháy lan." if "burn" in special else "."))
        return _weapon(name, "explosive", "shoot", dmg, gear, "near", special), lines
    if form in ("armor", "shield"):
        if form == "armor":
            value = clamp((2 * t["sturdy"] + t["flexible"]) // 5, 1, 4)
            penalty = 1 if t["heavy"] >= 3 else 0
            what = "Áo giáp"
        else:
            value = clamp(t["sturdy"] // 2, 1, 2)
            penalty = 1 if t["heavy"] >= 2 else 0
            what = "Khiên (chặn đòn trước giáp)"
        lines.append(f"{what}: {value} xúc xắc giáp." + (f" Nặng: trừ {penalty} AGI khi mặc." if penalty else ""))
        return {"type": "armor", "fields": {"name": name, "max_rating": value, "agility_penalty": penalty,
                                            "slot": "body" if form == "armor" else "shield"}}, lines
    effects: list[dict] = []
    item: dict = {"name": name, "description": ""}
    if form == "medicine":
        heal = clamp(t["medicinal"] + t["organic"] // 2, 1, 4)
        effects.append({"type": "heal_health", "amount": heal})
        lines.append(f"Thuốc: hồi {heal} máu.")
        if t["flexible"]:
            item["skill"] = "heal"
            lines.append("Có băng bó: tung Chữa trị, mỗi con 6 hồi thêm máu.")
        if t["medicinal"] >= 3:
            effects.append({"type": "heal_trauma", "amount": 1})
            lines.append("Đủ mạnh để hồi 1 trauma.")
        kind = "medicine"
    elif form == "food":
        heal = clamp(t["organic"] // 2 + (1 if t["medicinal"] else 0), 1, 3)
        effects += [{"type": "heal_health", "amount": heal}, {"type": "heal_resolve", "amount": 1}]
        lines.append(f"Đồ ăn: hồi {heal} máu và 1 Resolve.")
        kind = "medicine"
    elif form == "chem":
        keys = [f["key"] for f in data.crafting["focus"] if mentions(norm, f["keywords"])][:2] or ["skill:fight"]
        bonus = clamp(t["stimulant"], 1, 2)
        turns = 20 + 10 * min(t["medicinal"], 2)
        mods = {k: bonus for k in keys}
        effects.append({"type": "status", "name": name[:16], "turns": turns, "modifiers": mods})
        chance = round(clamp(15 + 10 * t["toxic"] + 5 * t["stimulant"], 10, 60) / 100, 2)
        attr = next((k for k in keys if k.startswith("attribute:")), None)
        if attr is None:
            skill = next((k.split(":")[1] for k in keys if k.startswith("skill:")), "fight")
            attr = "attribute:" + data.skills[skill]["attribute"]
        item["addiction"] = {"chance": chance, "withdrawal_after": 200, "name": f"Thèm {name[:20]}",
                             "modifiers": {attr: -1}}
        lines.append(f"Chất kích thích: {_mods_text(data, mods)} trong {turns} lượt.")
        lines.append(f"Nguy cơ nghiện {round(chance * 100)}% mỗi lần dùng.")
        kind = "chem"
    else:  # radmed
        if mentions(norm, list(SHIELD_WORDS)):
            resist = clamp(25 * t["medicinal"], 25, 75)
            effects.append({"type": "status", "name": "Chặn chướng", "turns": 100, "modifiers": {"rad_resist": resist}})
            lines.append(f"Thuốc phòng chướng: giảm {resist}% lam chướng ngấm vào trong 100 lượt.")
        else:
            amount = clamp(5 * t["medicinal"], 5, 15)
            effects.append({"type": "reduce_rads", "amount": amount})
            lines.append(f"Thuốc giải chướng: giảm {amount} điểm lam chướng.")
        kind = "radmed"
    if t["toxic"] and form in ("medicine", "food"):
        effects.append({"type": "lose_resolve", "amount": 1})
        lines.append("Lẫn chất độc: mất 1 Resolve khi dùng.")
    if t["radioactive"] and form in ("medicine", "food", "chem"):
        amount = 2 * t["radioactive"]
        effects.append({"type": "gain_rads", "amount": amount})
        lines.append(f"Nhiễm lam chướng: +{amount} điểm lam chướng khi dùng.")
    item.update(kind=kind, effects=effects, description=" ".join(lines))
    return {"type": "item", "def": item}, lines


def _mods_text(data: GameData, mods: dict[str, int]) -> str:
    out = []
    for k, v in mods.items():
        if k == "armor":
            out.append(f"+{v} xúc xắc giáp")
        else:
            kind, key = k.split(":")
            label = data.skills[key]["name"] if kind == "skill" else key.upper()[:3]
            out.append(f"+{v} {label}")
    return ", ".join(out)


def score(result: dict) -> int:
    """Món tốt cỡ nào (để quyết định có nên thêm nguyên liệu)."""
    if result["type"] == "weapon":
        f = result["fields"]
        return 2 * f["damage"] + f["max_rating"] + 2 * len(f["special"])
    if result["type"] == "armor":
        f = result["fields"]
        return 2 * f["max_rating"] - 2 * f["agility_penalty"]
    total = 0
    for e in result["def"].get("effects", []):
        if e["type"] == "status":
            total += sum(v for v in e["modifiers"].values()) + e["turns"] // 10
        elif e["type"] in ("lose_resolve", "gain_rads"):
            total -= e["amount"]
        elif "amount" in e:
            total += e["amount"]
    return total + (1 if "skill" in result["def"] else 0)


def upgrade(data: GameData, form: str, name: str, norm: str, parts: Counter, elements: list[str],
            avail: Counter) -> Counter:
    """Thêm từng phần nguyên liệu (được nhắc tên, hoặc bất kỳ nếu câu đòi đồ tốt)
    chừng nào món còn tốt lên và chưa quá `max_parts`."""
    pool = mentioned_materials(data, norm)
    if mentions(norm, QUALITY_WORDS):
        pool = sorted(set(pool) | {m for m in avail if avail[m] > 0})
    best = score(_stats(data, form, name, norm, total_traits(data, parts), elements)[0])
    max_parts = data.crafting["max_parts"]
    while sum(parts.values()) < max_parts:
        choice = None   # (điểm tăng trên mỗi phần, điểm, các phần thêm)
        for mid in pool:
            for k in (1, 2):   # nhìn trước 2 phần: có món phải thêm 2 phần mới lên bậc
                if avail[mid] - parts[mid] < k or sum(parts.values()) + k > max_parts:
                    break
                trial = parts + Counter({mid: k})
                s = score(_stats(data, form, name, norm, total_traits(data, trial), elements)[0])
                if s > best and (choice is None or (s - best) / k > choice[0]):
                    choice = ((s - best) / k, s, Counter({mid: k}))
        if choice is None:
            return parts
        best, parts = choice[1], parts + choice[2]
    return parts


def guess_form(data: GameData, norm: str) -> str | None:
    named = mentioned_materials(data, norm)
    if not named:
        return None
    t = total_traits(data, Counter(named))
    for group, form in GUESS_ORDER:
        if any(t[k] for k in group):
            return form
    return None


def item_name(text: str) -> str:
    name = " ".join(text.split())[:NAME_MAX]
    return name[:1].upper() + name[1:]


def plan_craft(data: GameData, text: str, avail: Counter) -> Plan:
    """Kế hoạch chế món `text` từ nguyên liệu `avail` (id -> số lượng, gồm SCRAP)."""
    norm = normalize(text)
    name = item_name(text)
    if not norm:
        return Plan(text, name, None, missing="Hãy gõ tên món bạn muốn chế.")
    form = detect_form(data, norm) or guess_form(data, norm)
    if form is None:
        examples = "dao xương, giáo tre tẩm độc, áo giáp da, khiên tôn, bom xăng, súng ống thép, " \
                   "thuốc thảo mộc, súp thịt, thuốc kích thích bắn, thuốc giải chướng"
        return Plan(text, name, None, missing=f"Bạn chưa hình dung ra món này dùng để làm gì. Thử: {examples}.")
    form_name = next(f["name"] for f in data.crafting["forms"] if f["id"] == form)
    parts, elements, missing, notes = choose_parts(data, form, norm, avail)
    if not missing:
        parts = upgrade(data, form, name, norm, parts, elements, avail)
    t = total_traits(data, parts)
    result, lines = _stats(data, form, name, norm, t, elements)
    ammo = {"gun": "dan_ghem", "bow": "mui_ten", "explosive": "self"}.get(form, "")
    if result.get("type") == "weapon" and ammo:            # súng, cung tự chế cũng cần đạn; vật ném dùng một lần
        result["fields"]["ammo"] = ammo
        lines.append("Ném xong là mất." if ammo == "self" else f"Dùng {data.items[ammo]['name']}.")
    lines += notes
    lines.append("Khi chế tung Kỹ thuật: ra 6 thì món tốt hơn một bậc.")
    return Plan(text, name, form, form_name, ok=not missing, lines=lines, parts=parts, missing=missing,
                result=result, turns=data.crafting["turns"])


# --- dựng món đồ ---------------------------------------------------------------------

def build_item(data: GameData, plan: Plan, item_id: str, rng: random.Random, skill_pool) -> tuple[object, bool]:
    """Dựng món đồ từ kế hoạch. `skill_pool` là pool Kỹ thuật của người chế.
    Trả về (Weapon | Armor | định nghĩa vật phẩm, tay nghề tốt?)."""
    good = roll(skill_pool, rng).successes > 0
    r = plan.result
    if r["type"] in ("weapon", "armor"):
        f = dict(r["fields"])
        if good:
            f["max_rating"] = min(f["max_rating"] + 1, 4)
        cls = Weapon if r["type"] == "weapon" else Armor
        return cls(id=item_id, **f), good
    d = json.loads(json.dumps(r["def"]))      # bản sao sâu
    d["id"] = item_id
    if good:
        for e in d.get("effects", []):
            if e["type"] in ("heal_health", "reduce_rads"):
                e["amount"] += 1
                break
            if e["type"] == "status":
                e["turns"] += 10
                break
    return d, good


# --- danh sách món chế được -------------------------------------------------------------

WEAPON_FORMS = ("melee", "bow", "gun", "explosive")
QUALITY_SUFFIX = "loại tốt"
NO_MATERIAL_NAMES = ("chem",)   # tên nguyên liệu chen vào tên chem dễ trùng từ khoá tiêu điểm
HARMFUL_EFFECTS = ("lose_resolve", "gain_rads")   # tác dụng phụ: không làm món thành kiểu khác


def _signature(plan: Plan) -> str:
    """Chỉ số của món, bỏ tên và mô tả: hai cách gọi ra cùng một món thì trùng chữ ký."""
    def strip(v):
        if isinstance(v, dict):
            return {k: strip(x) for k, x in v.items() if k not in ("name", "description")}
        if isinstance(v, list):
            return [strip(x) for x in v]
        return v
    return f"{plan.form}:{json.dumps(strip(plan.result), sort_keys=True)}"


def recipe_texts(data: GameData, form: dict, avail: Counter) -> list[str]:
    """Các cách gọi tên để thử cho một dạng món: tên gốc, thêm nguyên tố (với vũ
    khí), thêm tên từng nguyên liệu đang có, và bản "loại tốt" (dồn thêm nguyên liệu)."""
    texts = []
    for base in form["recipes"]:
        texts.append(base)
        if form["id"] in WEAPON_FORMS:
            texts += [f"{base} {el['name']}" for el in data.crafting["elements"]]
        if form["id"] not in NO_MATERIAL_NAMES:
            texts += [f"{base} {data.items[m]['name'].lower()}" for m in sorted(avail) if m != SCRAP]
        texts.append(f"{base} {QUALITY_SUFFIX}")
    return texts


def _kind(plan: Plan) -> tuple:
    """Kiểu công dụng: chỉ so hơn kém giữa các món cùng kiểu (cùng tầm, cùng hiệu ứng)."""
    r = plan.result
    if r["type"] == "weapon":
        f = r["fields"]
        return plan.form, f["category"], f["range"], tuple(sorted(f["special"]))
    if r["type"] == "armor":
        return plan.form, r["fields"]["slot"]
    effects = [e for e in r["def"].get("effects", []) if e["type"] not in HARMFUL_EFFECTS]
    keys = sorted(e["type"] + ":" + ",".join(sorted(e.get("modifiers", {}))) for e in effects)
    return plan.form, r["def"]["kind"], tuple(keys), "skill" in r["def"]


def _dominates(a: Plan, b: Plan) -> bool:
    """`a` cùng kiểu công dụng, tốt ít nhất bằng `b` mà chỉ tốn một phần nguyên liệu của `b`."""
    if _kind(a) != _kind(b) or score(a.result) < score(b.result):
        return False
    if any(n > b.parts[m] for m, n in a.parts.items()):
        return False
    return score(a.result) > score(b.result) or a.parts != b.parts


def craftable(data: GameData, avail: Counter) -> list[Plan]:
    """Mọi món chế được từ nguyên liệu `avail`, mỗi kết quả khác nhau một dòng.

    Thử các cách gọi tên ở `recipe_texts` qua bộ máy `plan_craft`; nhiều cách ra
    cùng một món (cùng chỉ số) thì giữ cách tốn ít nguyên liệu nhất. Bỏ món bị
    món khác lấn át (tốt bằng hoặc hơn mà chỉ tốn một phần nguyên liệu của nó). Xếp theo
    thứ tự dạng món trong crafting.json, trong mỗi dạng món tốt nhất lên đầu.
    """
    best: dict[str, Plan] = {}
    order = {f["id"]: i for i, f in enumerate(data.crafting["forms"])}
    for form in data.crafting["forms"]:
        for text in recipe_texts(data, form, avail):
            plan = plan_craft(data, text, avail)
            if not plan.ok or plan.form != form["id"]:
                continue
            key = _signature(plan)
            old = best.get(key)
            if old is None or (sum(plan.parts.values()), len(plan.name)) < (sum(old.parts.values()), len(old.name)):
                best[key] = plan
    plans = list(best.values())
    kept = [p for p in plans if not any(_dominates(q, p) for q in plans if q is not p)]
    return sorted(kept, key=lambda p: (order[p.form], -score(p.result), sum(p.parts.values()), p.name))
