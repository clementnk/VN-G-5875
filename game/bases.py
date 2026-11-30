"""Trụ sở và chốt của các phe, phòng thủ tự rút kinh nghiệm (kiểu Metal Gear Solid V).

Mỗi vùng có chủ có một nơi đóng quân (`Base`): vùng gốc là trụ sở (có thủ lĩnh phe
đóng ở đó), vùng khác là chốt (có chỉ huy). Lính canh lấy theo kiểu phe, số lính theo
sức mạnh của phe. Bạn tới vùng thì lính hiện ra quanh chốt (`sync`).

Mỗi lần bạn (hoặc đồng đội) đánh lính chốt, chốt ghi lại cách bị đánh (`record`):
ban đêm, bắn vào đầu, bắn tỉa từ xa, đấu súng, cận chiến, đánh lén, chất nổ, lao xe vào.
Toán đột kích A-life đánh vào cũng được ghi (`record_raid`). Vụ việc khép lại khi bạn rời
vùng hoặc qua ngày (`close_incident`): một hai cách bị đánh nhiều nhất thành biện pháp
phòng thủ (`measures`, tối đa `max_level` bậc), áp dụng từ lần lính được bổ sung kế tiếp:

- đánh đêm → đuốc (ban đêm nhìn xa như ban ngày);
- bắn vào đầu → mũ sắt (có khi đỡ được phát vào đầu);
- bắn tỉa → lính bắn tỉa (súng trường tầm xa, nhìn xa hơn);
- đấu súng → giáp dày hơn;
- cận chiến → đi tuần thành cặp (thêm lính);
- đánh lén → chó nghiệp vụ, lính cảnh giác (Lén lút hết tác dụng);
- chất nổ → đứng giãn ra;
- lao xe → ụ chắn quanh chốt;
- bị hạ gần hết / bị đột kích → tăng quân.
Lâu không bị đánh (`decay_days`) thì lơ là dần, bỏ bớt một biện pháp.

Lưu trong `GameState.bases` (tạo khi cần), theo id vùng.
"""

from __future__ import annotations

from game.climate import today

import random
from collections import Counter
from dataclasses import dataclass, field

from game.world_map import distance


@dataclass
class Base:
    region: str
    faction: str
    kind: str                   # "hq" (trụ sở, vùng gốc) / "outpost" (chốt)
    name: str
    center: tuple | None = None
    radius: int = 5
    commander: str = ""         # tên chỉ huy chốt (trụ sở: thủ lĩnh phe)
    version: int = 0            # tăng khi cần dựng lại lính (đổi biện pháp, đổi chủ)
    spawned: int = -1           # version của lứa lính đang đứng
    refill_day: int = 0         # từ ngày này mới bổ sung lính
    garrison: int = 0
    measures: dict = field(default_factory=dict)       # biện pháp -> bậc
    incident: Counter = field(default_factory=Counter)  # cách bị đánh trong vụ hiện tại
    losses: int = 0
    last_attack_day: int = 0
    announce: str = ""          # lời báo lần tới bạn vào vùng (đã đổi cách phòng thủ)
    covered: int = 0            # bậc ụ chắn đã đắp trên bản đồ


def cfg(state) -> dict:
    return state.data.living["bases"]


def get_map(state) -> dict:
    if "bases" not in state.__dict__:
        state.bases = {}
    return state.bases


def of(state, e) -> Base | None:
    return get_map(state).get(e.base) if getattr(e, "base", "") else None


def level(state, e, measure: str) -> int:
    b = of(state, e)
    return b.measures.get(measure, 0) if b else 0


# --- dựng chốt ----------------------------------------------------------------------------------

def _new_base(state, region: str, fid: str) -> Base:
    from game.history import person_name
    h = state.world.history
    f = h.factions[fid]
    hq = region == f.home
    c = cfg(state)
    name = (c["hq_name"] if hq else c["outpost_name"]).format(faction=f.name)
    rng = random.Random(f"{state.world.seed}:{region}:{fid}:base")
    b = Base(region, fid, "hq" if hq else "outpost", name, radius=rng.randint(*c["radius"]))
    b.commander = f.leader if hq else f"Chỉ huy {person_name(state.data.history, rng)}"
    return b


def _choose_center(state, b: Base) -> tuple | None:
    from game import camps as camps_mod
    rng = random.Random(f"{state.world.seed}:{b.region}:base:center")
    camp = camps_mod.here(state)
    cells = sorted(state.zone_cells)
    if not cells:
        return None
    have = state.zone_cells
    room = [p for p in cells if sum((p[0] + dx, p[1] + dy) in have
                                    for dx in range(-2, 3) for dy in range(-2, 3)) >= 18]   # chỗ đủ rộng
    ok = [p for p in room if (camp is None or distance(p, camp.center) > camp.radius + b.radius + 4)
          and distance(p, state.player.pos) >= cfg(state)["start_gap"]]
    return rng.choice(ok or room or cells)


def sync(state, entering: bool = True) -> None:
    """Vùng đang đứng: chốt theo đúng chủ vùng; lúc mới vào vùng thì bổ sung lính nếu cần."""
    if not state.world or not state.region_id or not state.zone_cells:
        return
    h = state.world.history
    owner = h.owner(state.region_id)
    bases = get_map(state)
    b = bases.get(state.region_id)
    if not owner:
        if b is not None:
            del bases[state.region_id]
        return
    f = h.factions[owner]
    want = "hq" if state.region_id == f.home else "outpost"
    if b is None or b.faction != owner or b.kind != want:
        center = b.center if b is not None else None
        b = _new_base(state, state.region_id, owner)
        b.center = center
        bases[state.region_id] = b
    if b.kind == "hq":
        b.commander = f.leader
    if not entering:
        return
    if b.center is None:
        b.center = _choose_center(state, b)
        if b.center is None:
            return
    standing = [e for e in state.enemies if e.base == b.region and e.active]
    if b.spawned == b.version and standing:
        return
    if b.spawned == b.version and today(state) < b.refill_day:
        return
    for e in standing:
        state.enemies.remove(e)
    spawn(state, b)
    if b.announce:
        state.log("Tin tình báo: " + b.announce)
        b.announce = ""


def spawn(state, b: Base) -> list:
    from game import politics
    from game.eras import substitute
    from game.gear import Armor, Weapon
    c = cfg(state)
    h = state.world.history
    f = h.factions[b.faction]
    m = b.measures
    rng = random.Random(f"{state.world.seed}:{b.region}:base:{b.version}:{today(state)}")
    n = (c["hq_guards"] if b.kind == "hq" else c["outpost_guards"]) + f.strength // c["guards_per_strength"]
    n += 2 * m.get("more_guards", 0) + m.get("patrols", 0) * 2
    radius = b.radius + 3 * m.get("spread", 0)
    occupied = {a.pos for a in state.actors if a.active}
    ring = sorted(p for p in state.zone_cells if distance(p, b.center) <= radius and p not in occupied)
    rng.shuffle(ring)
    made = []
    group = state.new_group()

    def put(kind: str, pos, role: str, name: str = ""):
        e = state._make_enemy(kind, *pos)
        e.faction, e.base, e.base_role, e.group = b.faction, b.region, role, group
        e.home = b.center if role in ("guard", "dog") else pos
        if name:
            e.character.name = name
            e.named = True
        state.enemies.append(e)
        made.append(e)
        return e

    if ring:
        spot = min(ring, key=lambda p: (distance(p, b.center), p))
        ring.remove(spot)
        boss = put("bandit_chief", spot, "leader" if b.kind == "hq" else "commander", b.commander)
        if b.kind == "hq":
            state.make_important(boss)               # thủ lĩnh phe: mạnh hơn chỉ huy chốt
    members = politics.members(state, b.faction)
    snipers = m.get("snipers", 0)
    for i in range(min(n, len(ring))):
        e = put(rng.choice(members), ring.pop(), "guard")
        armor = {1: "giap_tran", 2: "mu_sat_giap"}.get(m.get("armor", 0))
        armor = substitute(state.data, "armor", armor) if armor else None
        if armor:
            e.character.armor = Armor.from_data(state.data, armor)
        if i < snipers:                              # xạ thủ: súng trường bắn xa đúng thời kỳ
            gun = substitute(state.data, "weapon", "sung_minie" if snipers == 1 else "sung_chassepot")
            e.character.weapon = Weapon.from_data(state.data, gun)
            e.base_role = "sniper"
            e.ammo = max(e.ammo, 8)
    for _ in range(2 * m.get("dogs", 0)):
        if ring:
            put("feral_hound", ring.pop(), "dog", "Chó nghiệp vụ")
    _place_cover(state, b, rng)
    b.spawned = b.version
    b.garrison = len(made)
    return made


def _place_cover(state, b: Base, rng: random.Random) -> None:
    """Ụ chắn (đống đổ nát làm cover) quanh chốt, đắp một lần cho mỗi bậc."""
    from game.world_map import Tile
    want = b.measures.get("cover", 0)
    if want <= b.covered or "rubble" not in state.data.tiles:
        return
    occupied = {a.pos for a in state.actors if a.active}
    edge = sorted(p for p in state.zone_cells if b.radius <= distance(p, b.center) <= b.radius + 1
                  and p not in occupied and state.map.tile(*p).id in ("floor", "road", "weeds", "paddy", "dike", "mud"))
    rng.shuffle(edge)
    for p in edge[:6 * (want - b.covered)]:
        state.map.set_tile(*p, Tile.from_data(state.data.tiles["rubble"]))
    b.covered = want


# --- ghi lại cách bị đánh ---------------------------------------------------------------------

def styles_of(state, attacker, defender, weapon, part: str, sneak: bool) -> list[str]:
    from game.combat import is_ranged
    out = []
    if state.climate and state.climate.phase == "night":
        out.append("night")
    if part == "head":
        out.append("headshot")
    if weapon.category == "explosive":
        out.append("explosive")
    elif is_ranged(weapon):
        out.append("sniper" if distance(attacker.pos, defender.pos) >= 7 else "gunfight")
    else:
        out.append("melee")
    if sneak:
        out.append("stealth")
    if attacker.is_player and state.vehicle is not None:
        out.append("vehicle")
    return out


def record(state, attacker, defender, weapon, part: str, sneak: bool) -> None:
    b = of(state, defender)
    if b is None or not (attacker.is_player or attacker in state.allies):
        return
    b.incident.update(styles_of(state, attacker, defender, weapon, part, sneak))
    b.last_attack_day = today(state)


def record_raid(state, b: Base) -> None:
    b.incident["raid"] += cfg(state)["incident_min"]
    b.last_attack_day = today(state)
    close_incident(state, b)


def actor_died(state, e) -> None:
    b = of(state, e)
    if b is not None and e.base_role != "dog":
        b.losses += 1


def close_incident(state, b: Base) -> list[str]:
    """Khép vụ việc: rút kinh nghiệm thành biện pháp phòng thủ. Trả về các biện pháp vừa thêm."""
    c = cfg(state)
    if not b.incident and not b.losses:
        return []
    ranked = sorted(b.incident.items(), key=lambda kv: (-kv[1], kv[0]))
    chosen = [s for s, n in ranked[:2] if n >= c["incident_min"]] or [s for s, _ in ranked[:1]]
    measures = [c["styles"][s]["measure"] for s in chosen]
    if b.garrison and b.losses >= c["wipe_frac"] * b.garrison:
        measures.append("more_guards")
    added = []
    for m in dict.fromkeys(measures):
        if b.measures.get(m, 0) < c["max_level"]:
            b.measures[m] = b.measures.get(m, 0) + 1
            added.append(m)
    if added:
        style = ", ".join(c["styles"][s]["name"] for s in chosen) or "thiệt quân"
        b.announce = c["adapted"].format(base=b.name, style=style,
                                         measures="; ".join(c["measures"][m] for m in added))
        b.version += 1
        b.refill_day = today(state) + c["refill_days"]
    elif b.losses:
        b.version += 1                                   # bổ sung lính bị hạ
        b.refill_day = today(state) + c["refill_days"]
    b.incident.clear()
    b.losses = 0
    return added


def leave_zone(state) -> None:
    b = get_map(state).get(state.region_id) if state.region_id else None
    if b is not None:
        close_incident(state, b)


def new_day(state) -> None:
    """Qua ngày: vụ việc của hôm trước khép lại (dù bạn còn ở đó)."""
    for b in get_map(state).values():
        if b.incident and b.last_attack_day < today(state):
            close_incident(state, b)


def decay(state) -> None:
    """Lâu không bị đánh: lơ là dần, bỏ bớt một biện pháp (bậc cao nhất trước)."""
    c = cfg(state)
    for b in get_map(state).values():
        if b.measures and today(state) - b.last_attack_day >= c["decay_days"]:
            m = max(sorted(b.measures), key=lambda k: b.measures[k])
            b.measures[m] -= 1
            if not b.measures[m]:
                del b.measures[m]
            b.version += 1
            b.last_attack_day = today(state)


# --- biện pháp có tác dụng lúc đánh nhau ---------------------------------------------------------

def sight(state, e, radius: int) -> int:
    """Tầm nhìn của lính chốt: đuốc ban đêm, lính bắn tỉa nhìn xa hơn."""
    b = of(state, e)
    if b is None:
        return radius
    if b.measures.get("lights") and state.climate and state.climate.phase == "night":
        radius = max(radius, state.data.rules["world"]["enemy_sight_radius"])
    if e.base_role == "sniper":
        radius += 2 * b.measures.get("snipers", 1)
    return radius


def vigilant(state, e) -> bool:
    """Lính cảnh giác (có chó nghiệp vụ / đi tuần cặp): Lén lút không làm họ nhìn kém đi."""
    b = of(state, e)
    return bool(b and (b.measures.get("dogs") or b.measures.get("patrols")))


def helmet_saves(state, defender, part: str, rng: random.Random) -> bool:
    lv = level(state, defender, "helmets")
    return part == "head" and lv > 0 and defender.base_role != "dog" and rng.random() < 0.35 * lv


def commander_killed(state, e, by_player: bool) -> None:
    """Chỉ huy chốt bị hạ: lính mất tinh thần, phe thiệt hại; chốt sẽ có chỉ huy mới."""
    from game import politics, ranking
    from game.history import person_name
    b = of(state, e)
    if b is None:
        return
    h = state.world.history
    f = h.factions.get(b.faction)
    rng = random.Random(f"{state.world.seed}:{b.region}:new_commander:{today(state)}")
    b.commander = f"Chỉ huy {person_name(state.data.history, rng)}"
    b.losses += 2
    for x in state.enemies:
        if x.base == b.region and x.active and x.base_role == "guard" and rng.random() < 0.5:
            x.attitude, x.last_seen_player = "neutral", None      # mất chỉ huy: bỏ súng, không muốn đánh tiếp
    state.log(f"{e.name} gục ngã. Lính ở {b.name} hoang mang, nhiều người buông súng.")
    if f is not None and f.alive:
        politics.weaken(state, f, ranking.cfg(state)["commander_hit"])
