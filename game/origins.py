"""Nghề nghiệp và xuất thân của nhân vật (data/origins.json, data/backgrounds.json).

Bối cảnh Việt Nam từ năm 1858. Người chơi chọn tuổi (18–60, aging.py) rồi chọn:
- một xuất thân có sẵn (backgrounds.json: Lính thú, Thợ rèn, Thầy lang...), hoặc
- một nghề trong origins.json: chọn từ danh sách, hoặc ngẫu nhiên (phím r).

Nghề nào cũng phải có thật vào lúc đó, ở chỗ đó: chỉ lấy các nghề có `era` chứa năm
đang chơi, `parts` chứa miền của vùng bắt đầu (bac/trung/nam), `sex` hợp giới tính và
`age` chứa tuổi đã chọn. Ví dụ năm 1858 chưa có lính tập, thông ngôn (từ 1861), chưa có
phu kéo xe (từ 1884); người 20 tuổi không làm lý trưởng được.

Chỉ số và kỹ năng chia theo luật của bậc tuổi (aging.creation_rules) nghiêng về nghề.
Xuất thân có sẵn được thiết kế cho tuổi mặc định; chọn tuổi khác thì chia lại điểm giữ
đúng thứ tự ưu tiên của xuất thân đó (`adapt_background`). Kết quả là một dict cùng dạng
một mục backgrounds.json (thêm `age`, `sex`, `person`) để GameState.new_world dùng.
"""

from __future__ import annotations

import random

from game import aging
from game import sex as sex_mod
from game.data import GameData
from game.eras import FIRST_YEAR


def random_name(data: GameData, rng: random.Random, sex: str) -> str:
    """Tên Việt hợp với giới tính (sex.json)."""
    return sex_mod.random_name(data, rng, sex)


def fits(occ: dict, year: int = FIRST_YEAR, part: str = "", sex: str | None = None, age: int | None = None) -> bool:
    """Nghề `occ` có thật ở năm/miền này, hợp giới tính và tuổi không."""
    lo, hi = occ.get("era", (FIRST_YEAR, 9999))
    if not lo <= year <= hi:
        return False
    if part and "parts" in occ and part not in occ["parts"]:
        return False
    if sex and occ.get("sex") and occ["sex"] != sex:
        return False
    if age is not None and "age" in occ and not occ["age"][0] <= age <= occ["age"][1]:
        return False
    return True


def eligible(data: GameData, year: int = FIRST_YEAR, part: str = "", sex: str | None = None,
             age: int | None = None) -> list[dict]:
    """Các nghề chọn được (theo thứ tự trong file)."""
    return [o for o in data.origins["occupations"] if fits(o, year, part, sex, age)]


def _spread(rng: random.Random, keys: list[str], favored: list[str], start: int, total: int, caps: dict,
            weight: int) -> dict[str, int]:
    """Chia điểm tới đủ `total`, khoá k tối đa `caps[k]`; khoá ưa thích được chọn nhiều gấp `weight` lần."""
    out = {k: start for k in keys}
    pool = [k for k in keys for _ in range(weight if k in favored else 1)]
    total = min(total, sum(caps[k] for k in keys))
    while sum(out.values()) < total:
        k = rng.choice(pool)
        if out[k] < caps[k]:
            out[k] += 1
    return out


def _skills(data: GameData, rng: random.Random, favored: list[str], cc: dict) -> dict[str, int]:
    cap = cc["skill_max_at_creation"]
    skills = {k: 0 for k in data.skills}
    for k in favored:                           # nghề chính: mỗi kỹ năng có sẵn 2 điểm (nếu đủ điểm)
        skills[k] = min(cap, 2, max(0, cc["skill_points"] - sum(skills.values())))
    pool = [k for k in data.skills for _ in range(3 if k in favored else 1)]
    while sum(skills.values()) < cc["skill_points"]:
        k = rng.choice(pool)
        if skills[k] < cap:
            skills[k] += 1
    return {k: v for k, v in skills.items() if v}


def build(data: GameData, occ: dict, rng: random.Random, sex: str, age: int | None = None) -> dict:
    """Nhân vật theo nghề `occ` ở tuổi `age`: chỉ số, kỹ năng (luật tuổi), đồ, tên."""
    age = aging.clamp_age(data, age)
    cc = aging.creation_rules(data, age)
    presets = [(b["attributes"], {k: v for k, v in b["skills"].items() if v}) for b in data.backgrounds.values()]
    for _ in range(50):
        attrs = _spread(rng, list(data.rules["attributes"]), occ["attributes"], cc["attribute_min"],
                        cc["attribute_total"], cc["caps"], 4)
        skills = _skills(data, rng, occ["skills"], cc)
        if (attrs, skills) not in presets:
            break
    from game.eras import current_year, substitute
    year = current_year(data)                     # đồ khởi đầu đúng thời kỳ (súng Minié năm 1858, CKC năm 1965...)
    return {"id": occ.get("id", "random"), "name": occ["name"], "description": occ["description"],
            "attributes": attrs, "skills": skills, "weapon": substitute(data, "weapon", occ["weapon"], year),
            "armor": substitute(data, "armor", occ["armor"], year) if occ.get("armor") else occ.get("armor"),
            "items": dict(occ["items"]), "scrap": rng.randint(*occ["scrap"]),
            "reputation": cc["reputation"], "sex": sex, "age": age, "person": random_name(data, rng, sex)}


def generate_origin(data: GameData, rng: random.Random, sex: str | None = None, age: int | None = None,
                    year: int = FIRST_YEAR, part: str = "") -> dict:
    """Một nhân vật ngẫu nhiên: nghề ngẫu nhiên trong các nghề có thật ở năm/miền đó, hợp giới
    tính và tuổi. `sex` None = ngẫu nhiên; `age` None = tuổi mặc định."""
    age = aging.clamp_age(data, age)
    sex = sex or sex_mod.random_sex(rng)
    pool = eligible(data, year, part, sex, age) or eligible(data, year, part, sex) or data.origins["occupations"]
    return build(data, rng.choice(pool), rng, sex, age)


def adapt_background(data: GameData, background: dict, age: int | None, sex: str | None = None) -> dict:
    """Xuất thân có sẵn chỉnh theo tuổi. Tuổi thuộc bậc mặc định: giữ nguyên chỉ số, kỹ năng.
    Bậc khác: chia lại điểm theo luật bậc đó, ưu tiên đúng các chỉ số / kỹ năng cao nhất của
    xuất thân (cùng tuổi thì luôn ra cùng kết quả)."""
    age = aging.clamp_age(data, age)
    out = dict(background, age=age)
    if sex:
        out["sex"] = sex
    if aging.band(data, age) is aging.band(data, None):
        return out
    cc = aging.creation_rules(data, age)
    rng = random.Random(f"{background['id']}:{age}")
    attrs_rank = sorted(background["attributes"], key=lambda a: -background["attributes"][a])
    out["attributes"] = _spread(rng, list(data.rules["attributes"]), attrs_rank[:2], cc["attribute_min"],
                                cc["attribute_total"], cc["caps"], 4)
    top = [k for k, v in sorted(background["skills"].items(), key=lambda kv: -kv[1]) if v][:3]
    out["skills"] = _skills(data, rng, top, cc)
    out["reputation"] = background.get("reputation", 0) + cc["reputation"]
    return out
