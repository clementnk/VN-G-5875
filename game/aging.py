"""Tuổi tác: luật tạo nhân vật theo tuổi, sinh nhật, già đi, chết già (rules.json `age`).

Người chơi chọn tuổi từ `age.min` tới `age.max` (18–60). Mỗi bậc tuổi (`bands`, áp
tới hết tuổi `to`) đổi luật tạo nhân vật kiểu Forbidden Lands (cũng là luật YZE):

- trẻ: nhiều điểm chỉ số hơn, trần Sức/Nhanh nhẹn cao hơn, nhưng ít điểm kỹ năng,
  ít người biết tới (uy tín ban đầu thấp hơn), hồi sức nhanh;
- có tuổi: ít điểm chỉ số, trần Sức/Nhanh nhẹn thấp, nhưng nhiều điểm kỹ năng, trần
  Đầu óc/Đồng cảm cao hơn, có thêm talent, được nể hơn, hồi sức chậm.

Trong lúc chơi thời gian trôi thật (dates.py). Mỗi sinh nhật:
- từ `decline_from` tuổi: có `decline_chance` mất 1 điểm của một chỉ số thể chất
  (không xuống dưới 1);
- từ `death_from` tuổi: có thể qua đời vì tuổi già (`death_chance` + `death_step` mỗi
  năm vượt). Khi đó dòng tộc chọn người kế tục (làm ở bước dòng tộc).
"""

from __future__ import annotations

import random
from datetime import date

from game import dates


def cfg(data) -> dict:
    return data.rules["age"]


def clamp_age(data, age: int | None) -> int:
    a = cfg(data)
    if age is None:
        return a["default"]
    return max(a["min"], min(a["max"], int(age)))


def band(data, age: int | None) -> dict:
    """Bậc tuổi áp cho `age` (None = tuổi mặc định)."""
    age = clamp_age(data, age)
    for b in cfg(data)["bands"]:
        if age <= b["to"]:
            return b
    return cfg(data)["bands"][-1]


def creation_rules(data, age: int | None) -> dict:
    """Luật tạo nhân vật cho tuổi này: giống `rules.character_creation` nhưng tổng điểm chỉ số,
    điểm kỹ năng và trần từng chỉ số lấy theo bậc tuổi."""
    cc = dict(data.rules["character_creation"])
    b = band(data, age)
    cc["attribute_total"] = b["attribute_total"]
    cc["skill_points"] = b["skill_points"]
    cc["caps"] = {a: b["caps"].get(a, cc["attribute_max"]) for a in data.rules["attributes"]}
    cc["talents"] = b["talents"]
    cc["reputation"] = b["reputation"]
    return cc


def age_of(state, character=None) -> int:
    c = character or state.player.character
    return dates.age_on(getattr(c, "birth", ""), dates.today(state))


def heal_mult(state, character=None) -> float:
    """Hệ số hồi sức theo tuổi hiện tại (trẻ hồi nhanh, già hồi chậm)."""
    c = character or state.player.character
    if not getattr(c, "birth", ""):
        return 1.0
    return band(state.data, age_of(state, c))["heal_mult"]


def set_birth(data, character, age: int, on: date, rng: random.Random) -> None:
    """Gán ngày sinh để vào ngày `on` nhân vật tròn `age` tuổi."""
    character.birth = dates.birth_for_age(clamp_age(data, age), on, rng.randint(1, 365)).isoformat()


def birthday(state, rng: random.Random | None = None) -> list[str]:
    """Gọi mỗi ngày mới. Hôm nay là sinh nhật người chơi thì có thể yếu đi hoặc qua đời.
    Trả về các dòng nhật ký."""
    c = state.player.character
    today = dates.today(state)
    if not getattr(c, "birth", "") or not dates.is_birthday(c.birth, today):
        return []
    a = cfg(state.data)
    age = dates.age_on(c.birth, today)
    rng = rng or random.Random(f"{getattr(state.world, 'seed', 0)}:{c.birth}:{age}:age")
    out = [f"Hôm nay bạn tròn {age} tuổi."]
    if age >= a["decline_from"] and rng.random() < a["decline_chance"]:
        options = [x for x in a["decline_attributes"] if c.attributes.get(x, 0) > 1]
        if options:
            attr = rng.choice(options)
            c.attributes[attr] -= 1
            c.health = min(c.health, c.health_max)
            c.resolve = min(c.resolve, c.resolve_max)
            name = ATTR_NAMES.get(attr, attr)
            out.append(f"Tuổi tác bắt đầu thấm: {name} giảm 1 (còn {c.attributes[attr]}).")
    if age >= a["death_from"]:
        chance = a["death_chance"] + a["death_step"] * (age - a["death_from"])
        if rng.random() < chance and not c.immortal:
            out.append(f"Bạn trút hơi thở cuối cùng ở tuổi {age}, thọ như ý trời.")
            c.dead = True
            state.death_cause = f"qua đời vì tuổi già ({age} tuổi)"
    return out


ATTR_NAMES = {"strength": "Sức mạnh", "agility": "Nhanh nhẹn", "wits": "Đầu óc", "empathy": "Đồng cảm"}
