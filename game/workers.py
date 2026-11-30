"""Người làm thuê của người chơi (economy.json `business.workers`).

Mỗi người làm thuê là một NPC thật: tên, giới tính, tuổi, tay nghề (`skill` 1–5), lòng trung
thành (`loyalty` 0–100), lương ngày (`wage`), chỗ ở (`home`). Thuê bao nhiêu cũng được, miễn có
tiền trả lương và có chỗ cho họ ngủ.

- Thuê: mỗi vùng mỗi ngày có vài người tìm việc (`candidates`, tay nghề và lòng trung thành ngẫu
  nhiên, đòi lương theo tay nghề), hoặc mời thẳng một người trung lập đang đứng trên bản đồ
  (`hire_actor`, họ có chịu không tùy thiện cảm và Thuyết phục).
- Việc (`role`): trông hàng / tiếp khách ở cửa hiệu, nhà thuốc, tiệm rèn (`staff`); thợ ở xưởng
  (`craft`); áp tải, khuân vác cho tuyến hàng (`crew`). Cơ sở không có người trông thì đóng cửa
  khi bạn đi vắng; xưởng không có thợ thì không làm ra hàng; tuyến hàng không có người áp tải thì
  không xuất được chuyến nào, mỗi người áp tải chở được `crew_capacity` món.
- Sức làm của một người (`power`) = tay nghề × (0,5 + trung thành / 200): cửa hiệu đông khách
  hơn, nhà thuốc tiếp nhiều khách hơn, xưởng chạy đủ ca hơn.
- Chỗ ở: giường ở nhà tập thể (cơ sở loại `dorm`, `beds` giường) hoặc ở khu định cư của bạn, cùng
  vùng với chỗ làm. Không có giường thì trung thành giảm mỗi ngày, ngủ đường `homeless_quit` ngày
  thì bỏ việc.
- Mỗi ngày (`day`): trả lương từ két của chỗ làm. Thiếu tiền thì nợ lương (trung thành giảm mạnh),
  nợ `unpaid_quit` ngày thì bỏ việc. Lương cao hơn mức xứng đáng (`fair_wage`) thì trung thành
  tăng dần, thấp hơn thì giảm. Làm lâu thì lên tay nghề (nhanh hơn khi trung thành cao). Trung
  thành thấp thì có khi ăn cắp tiền trong két hay hàng trong kho; quá thấp thì bỏ việc.
- Đối xử: thưởng (tiền túi của bạn, phải có mặt), tăng / giảm lương, hỏi han khi nói chuyện
  (mỗi ngày một lần), sa thải (người ở lại hơi chột dạ). Người áp tải chết dọc đường, hay bạn đánh
  người làm của mình, thì ai cũng sợ.
- Trong vùng: người làm thuê đứng quanh xóm / khu định cư ở vùng có cơ sở (`sync_zone`); ở màn
  Khu vực thấy họ đang làm gì, nói chuyện để hỏi han.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from game.climate import today
from game.world_map import Point, distance

ROLE_NAMES = {"staff": "trông hàng", "craft": "thợ", "crew": "áp tải"}


@dataclass
class Worker:
    id: str
    name: str
    sex: str
    age: int
    skill: int
    loyalty: float
    wage: int
    business: str = ""         # id cơ sở đang làm
    role: str = "staff"
    home: str = ""             # id nhà tập thể, "settlement" hoặc "" (không có chỗ ở)
    region: str = ""
    days: int = 0
    unpaid: int = 0
    homeless: int = 0
    xp: float = 0.0
    trip: str = ""             # id đoàn xe đang áp tải
    talked: int = -1           # ngày được hỏi han gần nhất
    kind: str = "dan_cu"       # loại người (hình vẽ)

    @property
    def power(self) -> float:
        return self.skill * (0.5 + self.loyalty / 200)


def cfg(state) -> dict:
    return state.data.economy["business"]["workers"]


def all_workers(state) -> list[Worker]:
    from game import business
    co = business.get(state)
    if "workers" not in co.__dict__:
        co.workers = []
        co.__dict__.setdefault("worker_counter", 0)
        co.__dict__.setdefault("hired_today", [])
        for b in co.businesses:                       # ván cũ: "số người trông" thành người thật
            for _ in range(getattr(b, "staff", 0)):
                w = _new(state, random.Random(f"{b.id}:{len(co.workers)}:migrate"), b.region)
                w.business, w.role = b.id, default_role(b)
                co.workers.append(w)
    return co.workers


def at(state, b) -> list[Worker]:
    return [w for w in all_workers(state) if w.business == b.id]


def by_id(state, wid: str) -> Worker | None:
    return next((w for w in all_workers(state) if w.id == wid), None)


def default_role(b) -> str:
    return "craft" if b.kind == "factory" else "staff"


def fair_wage(state, skill: int) -> int:
    c = cfg(state)
    return c["base_wage"] + c["wage_per_skill"] * skill


def _new(state, rng: random.Random, region: str, name: str = "", sex: str = "") -> Worker:
    from game import business, sex as sex_mod
    c = cfg(state)
    co = business.get(state)
    co.__dict__.setdefault("worker_counter", 0)
    co.worker_counter += 1
    sex = sex or sex_mod.random_sex(rng)
    if not name:
        given = rng.choice(state.data.sex["sexes"][sex]["given"])
        name = f"{rng.choice(c['family_names'])} {given}"
    skill = rng.choices([1, 2, 3, 4, 5], c["skill_weights"])[0]
    loyalty = float(rng.randint(*c["loyalty_start"]))
    wage = max(1, fair_wage(state, skill) + rng.randint(-1, 1))
    kind = "dan_cu" if rng.random() < 0.7 else rng.choice(["lu_khach", "tho_san", "thuong_lai"])
    return Worker(f"w{co.worker_counter}", name, sex, rng.randint(16, 50), skill, loyalty, wage, region=region,
                  kind=kind)


# --- thuê ----------------------------------------------------------------------------------------------

def candidates(state, region: str | None = None) -> list[Worker]:
    """Người tìm việc ở vùng này hôm nay (cố định trong ngày; ai đã thuê thì không còn trong danh sách)."""
    from game import business, economy
    region = region or state.region_id
    m = economy.market(state, region)
    if m is None:
        return []
    c = cfg(state)
    day = today(state)
    co = business.get(state)
    hired = set(co.__dict__.get("hired_today", []))
    n = min(c["candidates_max"], c["candidates_min"] + int(m.population // c["candidates_per_people"]))
    rng = random.Random(f"{state.world.seed if state.world else 0}:{region}:{day}:jobseekers")
    counter = co.__dict__.get("worker_counter", 0)
    out = []
    for i in range(n):
        w = _new(state, rng, region)
        w.id = f"c{day}:{region}:{i}"
        if w.id not in hired:
            out.append(w)
    co.worker_counter = counter                        # chỉ là người tìm việc, chưa phát mã
    return out


def _place(state, b) -> bool:
    if b.region != state.region_id:
        state.log(f"Phải tới {state.data.regions[b.region]['name']} mới thuê người cho {b.name} được.")
        return False
    if b.kind == "dorm":
        state.log("Nhà tập thể là chỗ ở, không cần người làm.")
        return False
    return True


def hire(state, b, index: int) -> Worker | None:
    """Thuê người tìm việc thứ `index` cho cơ sở `b` (phải đứng ở vùng đó)."""
    from game import business
    if not _place(state, b):
        return None
    pool = candidates(state, b.region)
    if not 0 <= index < len(pool):
        return None
    w = pool[index]
    co = business.get(state)
    co.__dict__.setdefault("hired_today", []).append(w.id)
    co.worker_counter = co.__dict__.get("worker_counter", 0) + 1
    w.id = f"w{co.worker_counter}"
    w.business, w.role = b.id, default_role(b)
    all_workers(state).append(w)
    house(state)
    state.log(f"Bạn thuê {w.name} ({_skill_word(w.skill)}, lương {w.wage} quan/ngày) {ROLE_NAMES[w.role]} cho {b.name}."
              + ("" if w.home else " Chưa có chỗ ở cho người này!"))
    sync_zone(state)
    return w


def hire_actor(state, b, pos: Point) -> Worker | None:
    """Mời người trung lập đứng sát bên về làm cho cơ sở `b`. Tốn 1 lượt."""
    from game import speech
    from game.rumors import is_person
    a = state.active_actor_at(*pos)
    ok = (a is not None and a.active and not a.is_player and a not in state.allies and is_person(a)
          and not state.hostile(a) and distance(a.pos, state.player.pos) <= 1)
    if not _place(state, b) or not ok or getattr(a, "worker", ""):
        state.log("Không mời được người đó.")
        return None
    if getattr(a, "role", "") in ("merchant", "guard", "tavern") or a.famous or a.squad or a.quest:
        speech.say(state, a, "{Toi} có việc của {toi} rồi.")
        return None
    rng = random.Random(f"{state.world.seed}:{state.turn}:{a.name}:hire")
    c = cfg(state)
    p = c["invite_base"] + speech.goodwill(state, a) * c["invite_goodwill"] + state.skill("persuade") * c["invite_persuade"]
    if rng.random() >= p:
        speech.say(state, a, rng.choice(c["invite_no"]))
        return None
    speech.say(state, a, rng.choice(c["invite_yes"]))
    w = _new(state, rng, b.region, a.character.name, getattr(a.character, "sex", "") or "male")
    w.kind = a.kind if a.kind in ("dan_cu", "lu_khach", "tho_san", "thuong_lai", "nguoi_buon") else "dan_cu"
    w.business, w.role = b.id, default_role(b)
    w.loyalty = min(100.0, w.loyalty + c["invite_loyalty"])
    all_workers(state).append(w)
    if a in state.enemies:
        state.enemies.remove(a)
    house(state)
    state.log(f"{w.name} về làm {ROLE_NAMES[w.role]} cho {b.name} ({_skill_word(w.skill)}, lương {w.wage} quan/ngày).")
    sync_zone(state)
    return w


def _skill_word(skill: int) -> str:
    return ["", "vụng về", "tạm được", "khá", "giỏi", "lành nghề"][max(1, min(5, skill))]


def loyalty_word(v: float) -> str:
    return "bất mãn" if v < 25 else "lơ là" if v < 45 else "tạm ổn" if v < 65 else "tận tụy" if v < 85 else "trung thành"


# --- chỗ ở ---------------------------------------------------------------------------------------------

def beds(state, region: str) -> int:
    """Số giường cho người làm thuê ở vùng này: nhà tập thể + chỗ trống ở khu định cư của bạn."""
    from game import business, settlement as st
    c = state.data.economy["business"]["kinds"]["dorm"]
    n = sum(c["beds"] for b in business.get(state).businesses if b.kind == "dorm" and b.region == region)
    s = state.settlement_here_at(region) if hasattr(state, "settlement_here_at") else None
    if s is not None:
        n += max(0, st.beds(state.data, s) - s.population)
    return n


def house(state) -> None:
    """Xếp chỗ ở: người chưa có giường được xếp vào chỗ trống cùng vùng với chỗ làm."""
    from game import business
    for region in sorted({w.region for w in all_workers(state)}):
        people = [w for w in all_workers(state) if w.region == region]
        free = beds(state, region)
        dorms = [b.id for b in business.get(state).businesses if b.kind == "dorm" and b.region == region]
        for i, w in enumerate(sorted(people, key=lambda w: (not w.home, w.id))):
            w.home = (dorms[0] if dorms else "settlement") if i < free else ""


# --- đối xử ---------------------------------------------------------------------------------------------

def bonus(state, w: Worker) -> bool:
    """Thưởng bằng tiền túi của bạn (phải có mặt ở vùng đó)."""
    c = cfg(state)
    amount = w.wage * c["bonus_days"]
    if w.region != state.region_id:
        state.log("Phải tới tận nơi mới thưởng được.")
        return False
    if state.scrap < amount:
        state.log(f"Không đủ quan tiền để thưởng (cần {amount}).")
        return False
    state.scrap -= amount
    _change(w, c["bonus_loyalty"])
    state.log(f"Bạn thưởng {w.name} {amount} quan tiền. {w.name} mừng ra mặt.")
    return True


def set_wage(state, w: Worker, delta: int) -> bool:
    c = cfg(state)
    new = max(1, w.wage + delta)
    if new == w.wage:
        return False
    _change(w, c["raise_loyalty"] if delta > 0 else -c["cut_loyalty"])
    w.wage = new
    state.log(f"Lương của {w.name} giờ là {w.wage} quan/ngày.")
    return True


def set_role(state, w: Worker, role: str) -> bool:
    if role not in ROLE_NAMES or w.trip:
        return False
    w.role = role
    return True


def move(state, w: Worker, b) -> bool:
    """Chuyển sang cơ sở khác cùng vùng."""
    if b.region != w.region or b.kind == "dorm" or w.trip:
        state.log("Chỉ chuyển được sang cơ sở cùng vùng.")
        return False
    w.business, w.role = b.id, default_role(b)
    return True


def fire(state, w: Worker, why: str = "") -> None:
    """Cho nghỉ việc (hoặc tự bỏ việc nếu có `why`)."""
    if w in all_workers(state):
        all_workers(state).remove(w)
    for e in list(state.enemies):
        if getattr(e, "worker", "") == w.id:
            state.enemies.remove(e)
    if why:
        state.log(f"{w.name} bỏ việc: {why}.")
    else:
        state.log(f"Bạn cho {w.name} nghỉ việc.")
        for o in all_workers(state):
            if o.region == w.region:
                _change(o, -cfg(state)["fire_scare"])


def _change(w: Worker, amount: float) -> None:
    w.loyalty = max(0.0, min(100.0, w.loyalty + amount))


def scare_all(state, amount: float, region: str = "") -> None:
    for w in all_workers(state):
        if not region or w.region == region:
            _change(w, -amount)


# --- một ngày -------------------------------------------------------------------------------------------

def day(state, rng: random.Random) -> None:
    """Trả lương, chỗ ở, trung thành, tay nghề, ăn cắp, bỏ việc (gọi đầu business.day)."""
    from game import business, economy
    c = cfg(state)
    co = business.get(state)
    prefix = f"c{today(state)}:"
    co.hired_today = [h for h in co.__dict__.get("hired_today", []) if h.startswith(prefix)]
    house(state)
    for w in list(all_workers(state)):
        b = business.by_id(state, w.business)
        if b is None:                                    # cơ sở đóng cửa: mất việc
            fire(state, w, "chỗ làm đã đóng cửa")
            continue
        _trip_check(state, w)
        if w not in all_workers(state):
            continue
        w.days += 1
        if b.till >= w.wage:
            b.till -= w.wage
            m = economy.market(state, w.region)
            if m is not None:
                m.cash += w.wage                         # lương về tay người làm, họ tiêu ở chợ trong vùng
            w.unpaid = 0
            fair = fair_wage(state, w.skill)
            _change(w, c["paid_loyalty"] + c["wage_loyalty"] * (w.wage - fair))
        else:
            w.unpaid += 1
            _change(w, -c["unpaid_loyalty"])
        if w.home:
            w.homeless = 0
        else:
            w.homeless += 1
            _change(w, -c["homeless_loyalty"])
        w.xp += 0.5 + w.loyalty / 100
        if w.skill < 5 and w.xp >= c["xp_per_skill"] * w.skill:
            w.xp = 0
            w.skill += 1
            if w.region == state.region_id:
                state.log(f"{w.name} lên tay nghề: giờ đã {_skill_word(w.skill)}.")
        if w.unpaid >= c["unpaid_quit"]:
            fire(state, w, f"bị nợ lương {w.unpaid} ngày")
            continue
        if w.homeless >= c["homeless_quit"]:
            fire(state, w, "không có chỗ ở")
            continue
        if w.loyalty < c["quit_below"] and rng.random() < c["quit_chance"]:
            fire(state, w, "chán làm cho bạn")
            continue
        if w.loyalty < c["steal_below"] and rng.random() < c["steal_chance"]:
            _steal(state, w, b, rng)


def _steal(state, w: Worker, b, rng: random.Random) -> None:
    from game.items import take
    if b.stock and rng.random() < 0.5:
        iid = rng.choice(sorted(b.stock))
        n = max(1, b.stock[iid] // 4)
        take(b.stock, iid, n)
        what = f"{n} {state.data.items[iid]['name']}"
    else:
        n = int(min(max(0.0, b.till), w.wage * cfg(state)["steal_days"]))
        if n <= 0:
            return
        b.till -= n
        what = f"{n} quan tiền trong két"
    b.note = (b.note + " · " if b.note else "") + f"hụt mất {what}, nghi có người làm ăn cắp"


# --- sức làm cho từng loại cơ sở ------------------------------------------------------------------------

def working(state, b, role: str | None = None) -> list[Worker]:
    role = role or default_role(b)
    return [w for w in at(state, b) if w.role == role and not w.trip]


def power(state, b, role: str | None = None) -> float:
    return sum(w.power for w in working(state, b, role))


def has_staff(state, b) -> bool:
    return bool(working(state, b, "staff"))


def shop_boost(state, b) -> float:
    """Cửa hiệu: người trông giỏi, tận tụy thì đông khách hơn (nhân vào phần khách)."""
    c = cfg(state)
    return min(c["shop_boost_max"], c["shop_boost_base"] + c["shop_boost_per"] * power(state, b, "staff"))


def service_capacity(state, b) -> int:
    return int(cfg(state)["service_per_power"] * power(state, b, "staff") + 0.5)


def factory_share(state, b) -> float:
    """Xưởng: phần ca làm chạy được theo sức thợ so với số thợ cần."""
    need = state.data.economy["facilities"][b.facility]["workers"] * cfg(state)["craft_power_per_worker"]
    return min(1.0, power(state, b, "craft") / max(1.0, need))


def crew_capacity(state, b) -> int:
    return len(working(state, b, "crew")) * cfg(state)["crew_capacity"]


# --- tuyến hàng: người áp tải là người làm thuê thật --------------------------------------------------------

def send_crew(state, b) -> list[Worker]:
    crew = working(state, b, "crew")
    return crew


def start_trip(state, crew: list[Worker], squad_id: str) -> None:
    for w in crew:
        w.trip = squad_id
    sync_zone(state)


def trip_done(state, sq) -> None:
    """Đoàn xe tới nơi: người còn sống về lại chỗ làm, người đã chết thì mất."""
    for w in [w for w in all_workers(state) if w.trip == sq.id]:
        m = next((m for m in sq.members if m.name == w.name), None)
        w.trip = ""
        if m is None or not m.alive:
            _lost(state, w)
        else:
            w.xp += 2
            _change(w, cfg(state)["trip_loyalty"])


def _trip_check(state, w: Worker) -> None:
    """Đoàn xe bị xóa sổ dọc đường: người áp tải trên đoàn coi như đã chết."""
    if not w.trip:
        return
    from game import alife
    sq = alife.squad_by_id(state, w.trip)
    m = next((m for m in sq.members if m.name == w.name), None) if sq is not None else None
    if sq is None or m is None or not m.alive:
        w.trip = ""
        _lost(state, w)


def _lost(state, w: Worker) -> None:
    if w in all_workers(state):
        all_workers(state).remove(w)
    state.log(f"{w.name}, người áp tải hàng của bạn, đã bỏ mạng dọc đường.")
    scare_all(state, cfg(state)["death_scare"])


# --- trên bản đồ ----------------------------------------------------------------------------------------

def _spot(state) -> Point:
    from game import camps
    camp = camps.here(state)
    if camp is not None:
        return camp.center
    s = state.settlement_here() if hasattr(state, "settlement_here") else None
    if s is not None and getattr(s, "pos", None):
        return tuple(s.pos)
    return (state.map.width // 2, state.map.height // 2)


def sync_zone(state) -> None:
    """Người làm thuê đang ở vùng này (không đi áp tải) có mặt trên bản đồ; người không còn thì bỏ đi."""
    if not getattr(state, "world", None) or not state.zone_cells:
        return
    here = {w.id: w for w in all_workers(state) if w.region == state.region_id and not w.trip}
    shown = {getattr(e, "worker", ""): e for e in state.enemies if getattr(e, "worker", "")}
    for wid, e in shown.items():
        if wid not in here:
            state.enemies.remove(e)
    need = [w for wid, w in sorted(here.items()) if wid not in shown]
    if not need:
        return
    center = _spot(state)
    free = sorted((p for p in state.zone_cells if state.active_actor_at(*p) is None and p != state.player.pos),
                  key=lambda p: (distance(p, center), p[1], p[0]))
    for w, p in zip(need, free):
        e = state._make_enemy(w.kind, *p)
        e.character.name = w.name
        e.character.sex = w.sex
        e.named, e.worker, e.attitude, e.faction, e.home = True, w.id, "neutral", "", p
        state.enemies.append(e)


def strip_zone(state) -> None:
    """Trước khi rời vùng: bỏ người làm thuê khỏi bản đồ (vào lại thì dựng lại)."""
    state.enemies = [e for e in state.enemies if not getattr(e, "worker", "")]


def activity(state, actor) -> str:
    """Việc người làm thuê đang làm (hiện trên dòng của họ ở màn Khu vực)."""
    from game import business
    w = by_id(state, getattr(actor, "worker", ""))
    if w is None:
        return ""
    b = business.by_id(state, w.business)
    return f"đang {ROLE_NAMES[w.role]} cho {b.name if b else 'bạn'} ({loyalty_word(w.loyalty)})"


def talk(state, actor) -> bool:
    """Hỏi han người làm của mình: mỗi ngày một lần thì họ vui hơn."""
    from game import speech
    w = by_id(state, getattr(actor, "worker", ""))
    if w is None:
        return False
    c = cfg(state)
    d = today(state)
    first = w.talked != d
    if first:
        w.talked = d
        _change(w, c["talk_loyalty"])
    mood = c["talk_lines"][loyalty_word(w.loyalty)]
    speech.say(state, actor, random.Random(f"{w.id}:{d}").choice(mood))
    state.log(f"{w.name}: {_skill_word(w.skill)}, {loyalty_word(w.loyalty)} ({w.loyalty:.0f}), lương {w.wage} quan/ngày, "
              + ("có chỗ ở." if w.home else "chưa có chỗ ở!"))
    return True


def actor_died(state, e) -> None:
    w = by_id(state, getattr(e, "worker", ""))
    if w is not None:
        all_workers(state).remove(w)
        state.log(f"Người làm của bạn, {w.name}, đã chết.")
        scare_all(state, cfg(state)["death_scare"], w.region)


def attacked_by_player(state, e) -> None:
    w = by_id(state, getattr(e, "worker", ""))
    if w is not None:
        scare_all(state, cfg(state)["beaten_scare"], w.region)
        _change(w, -100)
        e.worker = ""
        fire(state, w, "bị chính chủ đánh")
