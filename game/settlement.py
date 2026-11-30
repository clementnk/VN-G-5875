"""Định cư (Phần 10): khu định cư của người chơi và kinh tế hằng ngày.

Người chơi lập khu định cư ở một vùng (phím S, tốn `found_cost` quan tiền),
bắt đầu với `start_settlers` người. Mỗi người dân có kỹ năng và một việc:
- `farm` (Trồng trọt, kỹ năng Sinh tồn): ra lương thực.
- `scavenge` (Nhặt nhạnh, kỹ năng Kỹ thuật): ra vật liệu.
- `guard` (Canh gác, kỹ năng Cận chiến): góp phòng thủ.
- `idle` (Nghỉ).
Mỗi ngày (`settlement_day`), mỗi người làm việc tung pool kỹ năng của việc đó
(chỉ số + kỹ năng); ra `base` + số con 6. Lương thực bị ăn
`food_per_person` mỗi người. Thiếu ăn thì một người bỏ đi. Dư nhiều
(`growth_food_per_person` mỗi người) và còn chỗ ở thì có người mới tới.
Thỉnh thoảng có đột kích (tỉ lệ theo độ nguy hiểm của vùng): phòng thủ
(người canh gác + tường rào) đủ thì đẩy lui; không đủ thì mất của, có thể mất người.

Lương thực và vật liệu luôn trong [0, sức chứa]; dân số trong [0, số chỗ ở]
(xem test mô phỏng kinh tế). Nâng cấp (lán ngủ, kho chứa, tường rào) tốn vật liệu.
Người chơi gửi quan tiền vào kho (thành vật liệu) hoặc rút ra, gửi đồ ăn,
và chọn người dân đi theo làm đồng đội (Phần 10, xem world.py).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from game.character import Character
from game.data import GameData
from game.dice import DicePool, roll

ATTR_OF = {"survival": "wits", "tech": "wits", "fight": "strength"}


@dataclass
class Settler:
    name: str
    attributes: dict[str, int]
    skills: dict[str, int]
    job: str = "farm"
    sex: str = ""        # "male" / "female" (sex.py)

    def pool(self, skill: str) -> DicePool:
        return DicePool(base=self.attributes[ATTR_OF[skill]], skill=self.skills.get(skill, 0))


@dataclass
class Settlement:
    id: str
    name: str
    region: str
    pos: tuple[int, int]
    settlers: list[Settler] = field(default_factory=list)
    food: int = 5
    materials: int = 0
    levels: dict[str, int] = field(default_factory=lambda: {"beds": 0, "storage": 0, "walls": 0})
    defense: int = 0                 # phòng thủ hôm nay (người canh gác + tường rào)
    founded_day: int = 1
    history: list[str] = field(default_factory=list)

    @property
    def population(self) -> int:
        return len(self.settlers)


def beds(data: GameData, s: Settlement) -> int:
    r = data.settlements
    return r["base_beds"] + s.levels["beds"] * r["upgrades"]["beds"]["per_level"]


def storage(data: GameData, s: Settlement) -> int:
    r = data.settlements
    return r["base_storage"] + s.levels["storage"] * r["upgrades"]["storage"]["per_level"]


def walls(data: GameData, s: Settlement) -> int:
    return s.levels["walls"] * data.settlements["upgrades"]["walls"]["per_level"]


def make_settler(data: GameData, rng: random.Random) -> Settler:
    from game import sex as sex_mod
    sex = sex_mod.random_sex(rng)
    name = sex_mod.short_name(data, rng, sex)
    attrs = {a: rng.randint(1, 3) for a in data.rules["attributes"]}
    skills = {s: rng.randint(0, 2) for s in ("survival", "tech", "fight")}
    return Settler(name, attrs, skills, "farm", sex)  # người mới tới mặc định đi trồng trọt


def settler_character(data: GameData, settler: Settler) -> Character:
    """Người dân đi theo làm đồng đội: thành nhân vật có thể chiến đấu."""
    from game.gear import Weapon
    skills = {k: v for k, v in settler.skills.items() if v}
    skills.setdefault("shoot", 1)
    c = Character(data=data, name=settler.name, attributes=dict(settler.attributes), skills=skills,
                  sex=getattr(settler, "sex", ""))
    c.weapon = Weapon.from_data(data, "gay_tre" if settler.skills.get("fight", 0) >= 1 else "dao_gam")
    return c


def found_settlement(data: GameData, sid: str, region: str, pos: tuple[int, int], day: int,
                     rng: random.Random) -> Settlement:
    name = f"{rng.choice(data.settlements['names'])} {data.regions[region]['name']}"
    s = Settlement(sid, name, region, pos, founded_day=day)
    s.settlers = [make_settler(data, rng) for _ in range(data.settlements["start_settlers"])]
    s.history.append(f"Ngày {day}: lập {name} với {s.population} người.")
    return s


def _clamp(data: GameData, s: Settlement) -> None:
    cap = storage(data, s)
    s.food = max(0, min(cap, s.food))
    s.materials = max(0, min(cap, s.materials))


def settlement_day(data: GameData, s: Settlement, rng: random.Random, day: int, danger: int = 1) -> list[str]:
    """Một ngày ở khu định cư. Trả về các sự kiện (chữ)."""
    r = data.settlements
    events: list[str] = []
    made = {"food": 0, "materials": 0, "defense": 0}
    for p in s.settlers:
        job = r["jobs"][p.job]
        if not job["produces"]:
            continue
        made[job["produces"]] += job["base"] + roll(p.pool(job["skill"]), rng).successes
    s.food += made["food"]
    s.materials += made["materials"]
    s.defense = made["defense"] + walls(data, s)
    s.food -= r["food_per_person"] * s.population
    if s.food < 0 and s.settlers:
        gone = s.settlers.pop(rng.randrange(len(s.settlers)))
        events.append(f"Thiếu ăn, {gone.name} bỏ đi.")
    elif (s.food >= r["growth_food_per_person"] * max(1, s.population) and s.population < beds(data, s)):
        newcomer = make_settler(data, rng)
        s.settlers.append(newcomer)
        s.food -= r["growth_cost"]
        events.append(f"{newcomer.name} nghe tiếng tìm tới, xin ở lại.")
    if s.settlers and rng.random() < r["raid_chance_per_danger"] * max(1, danger):
        strength = rng.randint(1, 4 + danger)
        if s.defense >= strength:
            events.append(f"Đột kích bị đẩy lui (phòng thủ {s.defense} / sức tấn công {strength}).")
        else:
            lost_food, lost_mat = rng.randint(1, 4), rng.randint(1, 4)
            s.food -= lost_food
            s.materials -= lost_mat
            events.append(f"Bị đột kích! Mất {lost_food} thức ăn, {lost_mat} vật liệu.")
            if strength - s.defense >= 3 and s.settlers:
                dead = s.settlers.pop(rng.randrange(len(s.settlers)))
                events.append(f"{dead.name} chết trong trận đột kích.")
    _clamp(data, s)
    if not s.settlers and not any("bỏ hoang" in h for h in s.history[-1:]):
        events.append("Khu định cư bỏ hoang, không còn ai.")
    s.history += [f"Ngày {day}: {e}" for e in events]
    return events


def upgrade(data: GameData, s: Settlement, kind: str) -> str:
    u = data.settlements["upgrades"][kind]
    if s.levels[kind] >= u["max"]:
        raise ValueError(f"{u['name']} đã ở bậc cao nhất.")
    if s.materials < u["cost"]:
        raise ValueError(f"Cần {u['cost']} vật liệu (đang có {s.materials}).")
    s.materials -= u["cost"]
    s.levels[kind] += 1
    return f"Xây xong {u['name']} bậc {s.levels[kind]}: {u['text']}."


def cycle_job(data: GameData, settler: Settler) -> str:
    jobs = list(data.settlements["jobs"])
    settler.job = jobs[(jobs.index(settler.job) + 1) % len(jobs)]
    return settler.job
