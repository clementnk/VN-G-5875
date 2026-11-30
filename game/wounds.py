"""Vết thương theo bộ phận cơ thể (data/wounds.json).

Mỗi đòn gây sát thương lên người (cả người chơi lẫn đối phương) có thể để lại một vết
thương ở đúng bộ phận bị trúng: đầu, thân, tay trái/phải, chân trái/phải. Có 80 loại
vết thương (20 cho mỗi nhóm đầu, thân, tay, chân), 5 mức nặng:

- Loại vết thương tùy loại đòn: chém, đập, đâm, đạn, bỏng, nổ, cắn (`wound_type` của vũ
  khí, không có thì theo nhóm vũ khí).
- Mức nặng tùy sát thương thực nhận, loại đòn, và việc bộ phận đó có được giáp bao bọc
  không (`covers` của giáp; giáp tự nhiên từ thiên bẩm bọc mọi chỗ). Bộ phận có giáp
  thì nhẹ đi một mức và KHÔNG BAO GIỜ bị đứt lìa.
- Vết thương trừ vào kỹ năng/chỉ số liên quan (tay: bắn, đánh, kỹ thuật; chân: di
  chuyển, lén lút, tốc độ; đầu: quan sát, trí tuệ...). Hai chân đứt thì không đi được.
- Vết thương chưa sơ cứu thì chảy máu: mỗi lượt có thể mất máu. Đứt động mạch, đứt lìa
  tay chân chảy máu rất nhanh.
- Một số vết thương ở đầu và thân (vỡ sọ, đứt đầu, xuyên tim, chém đứt ngang thân)
  giết chết ngay lập tức: không hấp hối, không gượng dậy được.
- Chữa: chọn vết thương (phím W), cần vật phẩm theo mức nặng, tốn nhiều lượt, tung
  Chữa trị cộng độ khó của vết thương. Thành công thì cầm máu và bắt đầu lành (theo
  ngày). Vết nhẹ nhất tự lành không cần chữa.
- Lành rồi vẫn có thể để lại hậu quả vĩnh viễn (`perm`): sẹo, chột mắt, đi khập khiễng,
  cụt tay chân (đứt lìa thì chắc chắn).

Hàm thuần nhận Character, không biết gì về bản đồ; world.py lo phần lượt và nhật ký.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field


@dataclass
class Wound:
    id: str                 # id trong wounds.json
    location: str           # head, torso, arm_l, arm_r, leg_l, leg_r
    stage: str = "fresh"    # "fresh": chưa chữa; "treated": đã chữa, đang lành
    days_left: int = 0      # số ngày còn lại trước khi lành (khi đã chữa)
    clotted: bool = False   # máu đã tự đông (sau khi gượng dậy): không chảy nữa nhưng vẫn cần chữa


@dataclass
class Scar:
    """Hậu quả vĩnh viễn của một vết thương đã lành."""
    name: str
    location: str
    fx: dict[str, int] = field(default_factory=dict)


def rules(data) -> dict:
    return data.wounds["rules"]


def wound_def(data, wound_or_id) -> dict:
    wid = wound_or_id if isinstance(wound_or_id, str) else wound_or_id.id
    return data.wounds["by_id"][wid]


def location_name(data, loc: str) -> str:
    return rules(data)["location_names"].get(loc, loc)


def fx_text(data, fx: dict[str, int]) -> str:
    """'fight -2, speed -20' -> 'Cận chiến -2, tốc độ -20%' (tên kỹ năng/chỉ số tiếng Việt)."""
    from game.progression import ATTR_SHORT
    parts = []
    for k, v in fx.items():
        if k == "speed":
            parts.append(f"tốc độ {v:+d}%")
        elif k in data.skills:
            parts.append(f"{data.skills[k]['name']} {v:+d}")
        else:
            parts.append(f"{ATTR_SHORT.get(k, k)} {v:+d}")
    return ", ".join(parts)


def describe(data, w: Wound) -> str:
    d = wound_def(data, w)
    return f"{d['name']} ({location_name(data, w.location)})"


# --- trạng thái trên người --------------------------------------------------------------

def wounds_of(c) -> list[Wound]:
    return getattr(c, "wounds", None) or []


def scars_of(c) -> list[Scar]:
    return getattr(c, "scars", None) or []


def severed(data, c, loc: str) -> bool:
    """Bộ phận này đã bị đứt lìa chưa (kể cả đã lành thành tật)."""
    return any(w.location == loc and wound_def(data, w).get("sever") for w in wounds_of(c)) or \
        any(s.location == loc and s.name.startswith("Cụt") for s in scars_of(c))


def penalty(data, c, key: str) -> int:
    """Tổng cộng/trừ vào `key` (id kỹ năng, chỉ số, hoặc 'speed') từ vết thương chưa lành và sẹo."""
    total = sum(wound_def(data, w)["fx"].get(key, 0) for w in wounds_of(c))
    total += sum(s.fx.get(key, 0) for s in scars_of(c))
    return total


def speed_percent(data, c) -> int:
    """% tốc độ di chuyển bị mất (âm). -100 trở xuống: không đi được."""
    return penalty(data, c, "speed")


def bleeding(data, c) -> int:
    return sum(wound_def(data, w)["bleed"] for w in wounds_of(c) if w.stage == "fresh" and not w.clotted)


def bleed_tick(data, c, rng: random.Random) -> int:
    """Một lượt mất máu: trả về số máu mất (0 hoặc 1)."""
    b = bleeding(data, c)
    return 1 if b and rng.random() < b * rules(data)["bleed_chance"] else 0


# --- bị trúng đòn ---------------------------------------------------------------------------

def weapon_type(data, weapon) -> str:
    wt = getattr(weapon, "wound_type", "") or ""
    return wt or rules(data)["default_types"].get(weapon.category, "blunt")


def hit_location(data, aim: str, c, rng) -> str:
    """Chỗ trúng thật sự khi nhắm vào `aim` (torso/head/arms/legs); tránh chi đã đứt.
    Nhắm thân (mặc định) thì đòn có thể trượt sang chỗ khác (`stray_hits`)."""
    stray = rules(data).get("stray_hits", {})
    if aim == "torso" and stray:
        roll, acc = rng.random(), 0.0
        for loc, p in stray.items():
            acc += p
            if roll < acc and not severed(data, c, loc):
                return loc
        return "torso"
    options = [loc for loc in rules(data)["aim_locations"].get(aim, ["torso"]) if not severed(data, c, loc)]
    if not options:
        return "torso"
    return options[0] if len(options) == 1 else options[rng.randint(0, len(options) - 1)]


def covered(data, c, loc: str) -> bool:
    """Bộ phận có giáp bao bọc: giáp đang mặc (còn dùng được) có `covers` chứa nhóm bộ phận,
    hoặc có giáp tự nhiên từ thiên bẩm."""
    if c.natural_armor_dice > 0:
        return True
    a = c.armor
    if a is None or not a.usable:
        return False
    part = rules(data)["locations"][loc]
    return part in (getattr(a, "covers", ()) or ())


def roll_wound(data, c, loc: str, wtype: str, damage: int, zero: bool, rng) -> Wound | None:
    """Có để lại vết thương không, nặng tới đâu, loại nào. None nếu không."""
    r = rules(data)
    chance = r["chance_base"] + r["chance_per_damage"] * damage + (1 if zero else 0)
    if rng.random() >= chance:
        return None
    cover = covered(data, c, loc)
    sev = 1 + int(damage * r["severity_per_damage"]) + r["type_severity"].get(wtype, 0)
    sev += rng.randint(-1, 1) + (r["zero_health_bonus"] if zero else 0)
    if cover:
        sev = min(sev - r["covered_reduction"], r["covered_max"])
    if damage < r["sever_min_damage"]:
        sev = min(sev, 4)
    sev = max(1, min(5, sev))
    part = r["locations"][loc]
    pool = [d for d in data.wounds["wounds"] if d["part"] == part and wtype in d["types"]
            and not (cover and d.get("sever"))]
    for s in range(sev, 0, -1):
        choices = [d for d in pool if d["sev"] == s]
        if choices:
            d = choices[rng.randint(0, len(choices) - 1)]
            return Wound(d["id"], loc)
    return None


def apply(data, c, w: Wound) -> bool:
    """Gắn vết thương vào người. Trả về True nếu vết thương này giết chết ngay."""
    if not hasattr(c, "wounds") or c.wounds is None:
        c.wounds = []
    c.wounds.append(w)
    d = wound_def(data, w)
    if d["sev"] <= rules(data)["self_heal_max_sev"]:
        w.days_left = d["days"]            # vết nhẹ tự lành, không cần chữa
    if d.get("lethal") and not c.immortal:
        c.health = 0
        c.dead = True
        c.killed_outright = True
        return True
    return False


# --- chữa trị và lành ------------------------------------------------------------------------

def needs_treatment(data, w: Wound) -> bool:
    return w.stage == "fresh" and wound_def(data, w)["sev"] > rules(data)["self_heal_max_sev"]


def missing_items(data, w: Wound, supplies) -> dict[str, int]:
    need = wound_def(data, w)["treat"]["items"]
    return {iid: n - supplies.get(iid, 0) for iid, n in need.items() if supplies.get(iid, 0) < n}


def mark_treated(data, w: Wound) -> None:
    w.stage = "treated"
    w.clotted = False
    w.days_left = wound_def(data, w)["days"]


def tick_day(data, c, rng: random.Random | None = None) -> tuple[list[Wound], list[Scar]]:
    """Qua một ngày: vết đã chữa (và vết nhẹ) bớt một ngày; lành thì gỡ, có khi để lại sẹo.
    Trả về (vết vừa lành, hậu quả vĩnh viễn mới)."""
    healed, scars = [], []
    keep = []
    for w in wounds_of(c):
        d = wound_def(data, w)
        if w.stage == "treated" or d["sev"] <= rules(data)["self_heal_max_sev"]:
            w.days_left -= 1
            if w.days_left <= 0:
                healed.append(w)
                perm = d.get("perm")
                r = rng or random.Random(f"{c.name}:{w.id}:{w.location}:{len(scars_of(c))}")
                if perm and r.random() < perm["chance"]:
                    scars.append(Scar(perm["name"], w.location, dict(perm["fx"])))
                continue
        keep.append(w)
    c.wounds = keep
    if scars:
        c.scars = scars_of(c) + scars
    return healed, scars


def stabilize_all(data, c) -> None:
    """Máu tự đông (sau khi gượng dậy): ngừng chảy máu nhưng vết thương vẫn phải chữa."""
    for w in wounds_of(c):
        if w.stage == "fresh":
            w.clotted = True


def auto_treat(data, c) -> int:
    """NPC (đồng đội...) tự băng bó qua ngày: vết chưa chữa thành đã chữa. Trả về số vết."""
    n = 0
    for w in wounds_of(c):
        if needs_treatment(data, w):
            mark_treated(data, w)
            n += 1
    return n
