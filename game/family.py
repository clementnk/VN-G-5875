"""Dòng tộc: hôn nhân, con cái, học hành, người nối dõi, tổng kết năm 1975 (rules.json `family`).

Bối cảnh bắt đầu năm 1858 và kéo dài tới 1975, dài hơn một đời người. Người chơi lập gia
đình, sinh con, dạy con, và khi qua đời (vì tuổi già, bệnh, giặc giã) thì một người con
đủ tuổi nối nghiệp: hưởng tiền bạc, đồ đạc, cơ nghiệp (cửa hiệu, xưởng, khu định cư) và một
phần uy tín của dòng họ. Không còn ai nối dõi thì dòng tộc tuyệt tự: game kết thúc.

- Hôn nhân theo thời đại: phải nhờ bà mối ở một làng (camps.py), nộp sính lễ (người chơi
  là nữ thì nhà trai dẫn lễ tới). Người được giới thiệu có thể là con nhà nghèo, nhà khá giả,
  con nhà gia giáo, hoặc con một gia tộc trong vùng (thành thông gia: uy tín với họ tăng).
  Trước năm `polygamy_until` (luật hôn nhân 1959 ở miền Bắc, 1958 ở miền Nam) đàn ông có
  thể lấy thêm vợ lẽ.
- Con cái: người mẹ trong tuổi sinh nở thì mỗi ngày có cơ hội có mang, `pregnancy_days`
  ngày sau sinh. Trẻ dưới `infant_age` tuổi có thể chết yểu (thời đó rất thường).
- Học hành: con từ 6 tới 15 tuổi đi học chữ, học võ hoặc học nghề (tốn tiền), mỗi khóa thêm
  điểm kỹ năng khi lớn lên. Tố chất (chỉ số trội) thừa hưởng từ cha mẹ.
- Người nối dõi: con còn sống từ `heir_min_age` tuổi. Có thể chọn trước; không chọn thì
  lúc qua đời được hỏi.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from game import aging, dates

ATTRS = ("strength", "agility", "wits", "empathy")


@dataclass
class Kin:
    id: str
    name: str
    sex: str
    birth: str
    role: str                      # "spouse" (vợ/chồng), "concubine" (vợ lẽ), "child"
    alive: bool = True
    clan: str = ""                 # id phe gia tộc bên ngoại (thông gia), nếu có
    traits: list = field(default_factory=list)       # chỉ số trội (thừa hưởng)
    schooling: dict = field(default_factory=dict)    # khóa học -> số khóa đã học
    note: str = ""                 # xuất thân / ghi chú
    died: str = ""


@dataclass
class Family:
    surname: str
    home: str = ""
    members: list = field(default_factory=list)
    heads: list = field(default_factory=list)        # các đời gia trưởng đã qua: dict(name, born, died, cause)
    generation: int = 1
    due_day: int = 0                                  # ngày sinh nở dự kiến (0 = không có mang)
    heir: str = ""
    next_id: int = 1
    ended: bool = False                               # đã hiện bảng tổng kết 1975


def cfg(state) -> dict:
    return state.data.rules["family"]


def get(state) -> Family:
    fam = state.__dict__.get("family")
    if fam is None:
        name = state.player.character.name.split()
        fam = Family(name[0] if len(name) > 1 else "Nguyễn", home=getattr(state, "region_id", "") or "")
        state.family = fam
    return fam


def age(state, k: Kin) -> int:
    return dates.age_on(k.birth, dates.today(state))


def living(state, role: str | None = None) -> list[Kin]:
    return [k for k in get(state).members if k.alive and (role is None or k.role == role)]


def spouses(state) -> list[Kin]:
    return [k for k in living(state) if k.role in ("spouse", "concubine")]


def children(state) -> list[Kin]:
    return living(state, "child")


def heirs(state) -> list[Kin]:
    return [k for k in children(state) if age(state, k) >= cfg(state)["heir_min_age"]]


# --- hôn nhân ------------------------------------------------------------------------------------

def can_marry(state) -> str:
    """Lý do chưa cưới được ("" = được)."""
    c, me = cfg(state), state.player.character
    if aging.age_of(state) < c["marry_min_age"]:
        return f"Phải từ {c['marry_min_age']} tuổi mới lập gia đình được."
    have = spouses(state)
    if have:
        if me.sex != "male" or dates.year(state) > c["polygamy_until"]:
            return "Bạn đã có gia đình." + (" Luật hôn nhân mới cấm lấy vợ lẽ." if me.sex == "male" else "")
        if len(have) >= c["max_spouses"]:
            return "Nhà bạn đã đủ thê thiếp."
    from game import camps
    camp = camps.here(state)
    if camp is None or not camp.contains(state.player.pos):
        return "Phải tới một làng, nhờ bà mối giới thiệu."
    return ""


def dowry(state, cand: dict) -> int:
    lo, hi = cfg(state)["dowry"]
    mult = {"poor": 0.5, "decent": 1.0, "rich": 1.6, "clan": 1.4}[cand["background"]]
    second = 0.6 if spouses(state) else 1.0                 # lễ cưới vợ lẽ nhỏ hơn
    return max(1, round((lo + (hi - lo) * cand["price"]) * mult * second))


def candidates(state, rng: random.Random | None = None) -> list[dict]:
    """Ba người bà mối giới thiệu hôm nay (cố định theo ngày, vùng)."""
    from game import sex as sex_mod
    from game.climate import today
    rng = rng or random.Random(f"{state.world.seed if state.world else 0}:{state.region_id}:{today(state)}:mai_moi")
    me = state.player.character
    other = sex_mod.FEMALE if me.sex == sex_mod.MALE else sex_mod.MALE
    my_age = aging.age_of(state)
    lo, hi = (18, max(18, min(my_age, 40))) if other == sex_mod.FEMALE else (max(18, my_age - 5), max(20, my_age + 12))
    clans = [f for f in state.world.history.alive() if f.kind == "clan"] if state.world else []
    out = []
    for i in range(3):
        bg = rng.choice(["poor", "decent", "rich"] + (["clan"] if clans else []))
        clan = rng.choice(clans) if bg == "clan" else None
        surname = clan.name.split()[-1] if clan else rng.choice(state.data.history["surnames"])
        given = sex_mod.random_name(state.data, rng, other).split()[-1]
        mid = "Thị" if other == sex_mod.FEMALE else rng.choice(["Văn", "Hữu", "Đình", "Công"])
        note = {"poor": "con nhà nghèo, chịu thương chịu khó", "decent": "con nhà gia giáo, biết chữ nghĩa",
                "rich": "con nhà khá giả, ruộng sâu trâu nái", "clan": f"con gái {clan.name}" if clan and other == sex_mod.FEMALE
                else f"con trai {clan.name}" if clan else ""}[bg]
        out.append({"name": f"{surname} {mid} {given}", "sex": other, "age": rng.randint(lo, hi), "background": bg,
                    "clan": clan.id if clan else "", "note": note, "price": rng.random(),
                    "traits": rng.sample(list(ATTRS), 2)})
    return out


def marry(state, cand: dict) -> str:
    """Cưới người được giới thiệu. Trả về dòng nhật ký (hoặc lý do không cưới được)."""
    why = can_marry(state)
    if why:
        return why
    c, me, fam = cfg(state), state.player.character, get(state)
    price = dowry(state, cand)
    if me.sex == "male":
        if state.scrap < price:
            return f"Không đủ {price} quan tiền làm sính lễ."
        state.scrap -= price
    else:
        state.scrap += price                                  # nhà trai dẫn lễ
    role = "concubine" if spouses(state) else "spouse"
    birth = dates.birth_for_age(cand["age"], dates.today(state), random.Random(cand["name"]).randint(1, 365)).isoformat()
    fam.members.append(Kin(f"k{fam.next_id}", cand["name"], cand["sex"], birth, role, clan=cand["clan"],
                           traits=list(cand["traits"]), note=cand["note"]))
    fam.next_id += 1
    fam.home = state.region_id
    if cand["clan"]:
        state.change_reputation(cand["clan"], c["inlaw_reputation"], "kết thông gia")
    what = "cưới vợ lẽ" if role == "concubine" else ("cưới vợ" if me.sex == "male" else "lấy chồng")
    money = f"nộp {price} quan tiền sính lễ" if me.sex == "male" else f"nhà trai dẫn lễ {price} quan tiền"
    line = f"Bạn {what}: {cand['name']}, {cand['note']} ({money})."
    state.log(line)
    return line


# --- con cái, học hành ---------------------------------------------------------------------------

def _mother_age(state) -> int | None:
    me = state.player.character
    if me.sex == "female":
        return aging.age_of(state) if spouses(state) else None
    wives = [age(state, k) for k in spouses(state) if k.sex == "female"]
    return min(wives) if wives else None


def day(state, rng: random.Random | None = None) -> list[str]:
    """Một ngày của gia đình (GameState.day_hooks): có mang, sinh nở, trẻ chết yểu, người thân già đi."""
    if not state.world or "family" not in state.__dict__:
        return []
    from game.climate import today
    c, fam = cfg(state), get(state)
    d = today(state)
    rng = rng or random.Random(f"{state.world.seed}:family:{d}")
    out = []
    if fam.due_day and d >= fam.due_day:
        fam.due_day = 0
        out.append(_birth(state, rng))
    elif not fam.due_day:
        m = _mother_age(state)
        lo, hi = c["fertile"]
        if m is not None and lo <= m <= hi and rng.random() < c["birth_per_year"] / 365:
            fam.due_day = d + c["pregnancy_days"]
            out.append("Nhà bạn có tin vui: " + ("bạn đã có mang." if state.player.character.sex == "female"
                                                  else "vợ bạn đã có mang."))
    today_ = dates.today(state)
    for k in living(state):
        a = age(state, k)
        if k.role == "child" and a < c["infant_age"] and rng.random() < c["infant_death_per_year"] / 365:
            k.alive, k.died = False, today_.isoformat()
            out.append(f"Đau xót: bé {k.name} mất vì bạo bệnh khi mới {a} tuổi.")
        elif a >= aging.cfg(state.data)["death_from"] and dates.is_birthday(k.birth, today_):
            chance = aging.cfg(state.data)["death_chance"] + aging.cfg(state.data)["death_step"] * (a - aging.cfg(state.data)["death_from"])
            if rng.random() < chance:
                k.alive, k.died = False, today_.isoformat()
                out.append(f"{k.name} qua đời, thọ {a} tuổi.")
    for line in out:
        state.log(line)
    return out


def _birth(state, rng: random.Random) -> str:
    from game import sex as sex_mod
    fam, me = get(state), state.player.character
    sx = rng.choice([sex_mod.MALE, sex_mod.FEMALE])
    father = me if me.sex == "male" else None
    surname = fam.surname if father else (spouses(state)[0].name.split()[0] if spouses(state) else fam.surname)
    given = sex_mod.random_name(state.data, rng, sx).split()
    mid = "Thị" if sx == sex_mod.FEMALE else given[1] if len(given) > 2 else "Văn"
    name = f"{surname} {mid} {given[-1]}"
    mother = next((k for k in spouses(state) if k.sex == "female"), None)
    mine = sorted(ATTRS, key=lambda a: -me.attributes.get(a, 0))[:1]
    other = (mother.traits[:1] if mother and mother.traits else [rng.choice(ATTRS)])
    kid = Kin(f"k{fam.next_id}", name, sx, dates.today(state).isoformat(), "child",
              traits=list(dict.fromkeys(mine + other)), note="con " + ("trai" if sx == "male" else "gái"))
    fam.next_id += 1
    fam.members.append(kid)
    return f"Nhà bạn thêm một {kid.note}: {name}."


def schools(state) -> dict:
    return cfg(state)["school"]


def educate(state, kid_id: str, school: str) -> str:
    """Cho con đi học một khóa (chữ, võ, nghề). Trả về dòng nhật ký."""
    c, k = cfg(state), next((x for x in children(state) if x.id == kid_id), None)
    if k is None:
        return "Không có đứa con này."
    s = schools(state).get(school)
    lo, hi = c["school_age"]
    if s is None:
        return "Không có lớp này."
    if not lo <= age(state, k) <= hi:
        return f"Chỉ cho con từ {lo} tới {hi} tuổi đi học được."
    if k.schooling.get(school, 0) >= s["max"]:
        return f"{k.name} đã học hết lớp {s['name']}."
    if state.scrap < s["cost"]:
        return f"Không đủ {s['cost']} quan tiền học phí."
    state.scrap -= s["cost"]
    k.schooling[school] = k.schooling.get(school, 0) + 1
    line = f"{k.name} đi học {s['name']} (khóa {k.schooling[school]}/{s['max']}, {s['cost']} quan tiền)."
    state.log(line)
    return line


def choose_heir(state, kid_id: str) -> str:
    k = next((x for x in children(state) if x.id == kid_id), None)
    if k is None:
        return "Không có người này."
    get(state).heir = k.id
    return f"Bạn chọn {k.name} làm người nối dõi."


# --- nối dõi -------------------------------------------------------------------------------------

def heir_character(state, k: Kin):
    """Nhân vật người chơi mới từ người con `k`: chỉ số theo tuổi và tố chất, kỹ năng theo việc học."""
    from game.character import create_character
    from game.origins import _skills, _spread
    a = aging.clamp_age(state.data, age(state, k))
    cc = aging.creation_rules(state.data, a)
    rng = random.Random(f"{k.id}:{k.birth}:heir")
    attrs = _spread(rng, list(ATTRS), k.traits or [rng.choice(ATTRS)], cc["attribute_min"], cc["attribute_total"],
                    cc["caps"], 4)
    favored = [sk for school, n in k.schooling.items() for sk in schools(state)[school]["skills"] for _ in range(n)]
    favored = list(dict.fromkeys(favored))[:3] or ["survival"]
    skills = _skills(state.data, rng, favored, cc)
    c = create_character(state.data, k.name, attrs, skills, age=a)
    c.sex, c.birth = k.sex, k.birth
    c.talent_points += cc["talents"]
    return c


def succeed(state, kid_id: str = "") -> str:
    """Người chơi qua đời: người con `kid_id` (hoặc người đã chọn, hoặc con lớn nhất) nối dõi."""
    fam = get(state)
    pool = heirs(state)
    if not pool:
        return ""
    k = next((x for x in pool if x.id == (kid_id or fam.heir)), None) or max(pool, key=lambda x: age(state, x))
    old = state.player.character
    fam.heads.append({"name": old.name, "born": old.birth, "died": dates.today(state).isoformat(),
                      "cause": state.death_cause or "qua đời"})
    new = heir_character(state, k)
    new.weapon, new.armor, new.shield = old.weapon, old.armor, old.shield
    if new.weapon is not None and new.weapon.broken:
        new.weapon = None
    state.player.character = new
    k.alive, k.role = False, "heir"
    fam.members.remove(k)
    for sp in spouses(state):                  # vợ/chồng của người đã mất ở lại làm mẹ/cha góa trong nhà
        sp.role = "widow"
    fam.generation += 1
    fam.heir = ""
    keep = cfg(state)["inherit_reputation"]
    for fid in list(state.reputation):
        state.reputation[fid] = round(state.reputation[fid] * keep)
    cause = state.death_cause or "qua đời"
    state.death_cause = ""
    if state.world and fam.home and fam.home in state.data.regions and fam.home != state.region_id:
        from game.fast_travel import _arrive
        _arrive(state, fam.home, None)
    state.update_fov()
    line = (f"{old.name} {cause}. Tang lễ xong, {k.name} ({age(state, k) if k.birth else '?'} tuổi) "
            f"đứng ra gánh vác cơ nghiệp họ {fam.surname}, đời thứ {fam.generation}.")
    state.log(line)
    return line


# --- tổng kết ------------------------------------------------------------------------------------

def summary_lines(state) -> list[str]:
    fam = get(state)
    lines = [f"Dòng họ {fam.surname}, {fam.generation} đời gia trưởng."]
    for h in fam.heads:
        lines.append(f"  • {h['name']} ({h['born'][:4]}–{h['died'][:4]}): {h['cause']}.")
    me = state.player.character
    lines.append(f"  • {me.name}, đang gánh vác dòng họ ({aging.age_of(state)} tuổi).")
    lines.append(f"Con cháu còn sống: {len(children(state))}. Vợ chồng: {len(spouses(state))}.")
    lines.append(f"Của cải: {state.scrap} quan tiền.")
    h = state.world.history if state.world else None
    if h is not None:
        averted = getattr(h, "averted", [])
        lines.append(f"Biến cố lịch sử bạn đã làm rẽ hướng: {len(averted)}." if averted
                     else "Lịch sử đã diễn ra như sử sách chép.")
        best = sorted(((state.reputation.get(f.id, 0), f.name) for f in h.factions.values()), reverse=True)[:2]
        if best:
            lines.append("Được nể trọng nhất ở: " + ", ".join(f"{n} ({r:+d})" for r, n in best) + ".")
    return lines
