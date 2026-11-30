"""Đi nhanh từ màn Bản đồ cả nước (data/travel.json).

Chọn một vùng trên bản đồ, game tìm đường qua các vùng kề nhau (lưới vùng của
overworld), ước thời gian theo địa hình mỗi vùng phải băng qua (đi xe thì
nhanh gấp `tiles` lần và tốn nhiên liệu). Rồi thời gian trôi từng chặng:
đồng hồ, thời tiết, hiệu ứng thuốc, hồi máu, lam chướng của vùng đang băng qua.
Mỗi chặng có thể:

- tình cờ nhặt được gì đó bên đường (bảng loot của vùng);
- gặp sự kiện (`events`): người, thú, xe bò bỏ lại, trại bỏ hoang. Khi đó chuyến đi
  dừng lại, người chơi được đưa vào bản đồ của vùng đó ngay chỗ xảy ra chuyện,
  kèm một câu báo mập mờ (không nói trước là bạn hay thù).

Không gặp gì thì tới nơi, kèm bản báo cáo: mất bao lâu so với dự kiến (và vì
sao nhanh/chậm), được gì, mất gì. Xác suất gặp sự kiện tăng theo mức nguy hiểm
của vùng và vào ban đêm. Mọi số ngẫu nhiên lấy từ `world_rng` nên lưu/tải và
chạy lại vẫn ra như nhau.
"""

from __future__ import annotations

import random
from collections import Counter, deque
from dataclasses import dataclass, field

from game.loot import roll_loot, weighted_choice
from game.mapgen import nearest
from game.world_map import Point, distance

DIRS = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]


@dataclass
class TravelPlan:
    ok: bool
    path: list[str] = field(default_factory=list)   # các vùng, kể cả vùng đi và vùng đến
    hours: float = 0.0                              # dự kiến
    mode: str = "đi bộ"
    fuel: int = 0
    reason: str = ""                                # vì sao không đi được


@dataclass
class TravelReport:
    origin: str
    dest: str
    path: list[str]
    planned_hours: float
    minutes: int = 0
    arrived: bool = False
    stop_region: str = ""
    event: str = ""              # id sự kiện
    event_text: str = ""
    pace: str = ""               # "đúng dự kiến" / "chậm hơn..." / "nhanh hơn..."
    gained: list[str] = field(default_factory=list)
    lost: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def route(state, dest: str) -> list[str]:
    """Đường ngắn nhất qua các vùng kề nhau (8 hướng) từ vùng đang đứng tới `dest`."""
    world = state.world
    start = state.region_id
    prev = {start: None}
    q = deque([start])
    while q:
        cur = q.popleft()
        if cur == dest:
            break
        for dx, dy in DIRS:
            nb = world.neighbor(cur, dx, dy)
            if nb and nb["id"] not in prev:
                prev[nb["id"]] = cur
                q.append(nb["id"])
    if dest not in prev:
        return []
    path = [dest]
    while prev[path[-1]] is not None:
        path.append(prev[path[-1]])
    return path[::-1]


def move_factor(state) -> float:
    """Di chuyển: đi bộ nhanh hơn mỗi bậc (không áp dụng khi đi xe)."""
    if state.vehicle:
        return 1.0
    return max(0.6, 1 - state.fx("move_travel_per_level") * state.skill("move"))


def survival_factor(state) -> float:
    """Sinh tồn: biết chọn đường an toàn, ít gặp chuyện hơn."""
    return max(state.fx("survival_min_factor"), 1 - state.fx("survival_event_per_level") * state.skill("survival"))


def hop_hours(state, region_id: str) -> float:
    return state.data.travel["hours_per_hop"][state.data.regions[region_id]["biome"]]


def plan(state, dest: str) -> TravelPlan:
    """Ước tính chuyến đi; `ok` False kèm lý do nếu không đi được lúc này."""
    if not state.world:
        return TravelPlan(False, reason="Bản đồ này không thuộc thế giới mở.")
    if dest == state.region_id:
        return TravelPlan(False, reason="Bạn đang ở đây rồi.")
    if dest not in state.data.regions:
        return TravelPlan(False, reason="Không có vùng này.")
    path = route(state, dest)
    if not path:
        return TravelPlan(False, reason="Không có đường tới đó.")
    hours = sum(hop_hours(state, r) for r in path[1:]) * move_factor(state)
    p = TravelPlan(True, path, hours)
    v = state.vehicle
    if v is not None:
        per_hop = -(-state.data.travel["fuel_tiles_per_hop"] * v.cost // v.tiles)
        p.fuel = per_hop * (len(path) - 1)
        p.mode = f"lái {v.name}"
        p.hours = hours / v.tiles
        if v.fuel < p.fuel:
            p.ok = False
            p.reason = f"{v.name} không đủ nhiên liệu cho cả quãng đường (cần {p.fuel}, còn {v.fuel}). Xuống xe để đi bộ."
            return p
    if state.visible_enemies():
        p.ok, p.reason = False, "Không thể bỏ đi khi kẻ địch đang ở gần."
    elif state.player in state.immobilized:
        p.ok, p.reason = False, "Chân bị thương, chưa đi xa được."
    return p


def hours_text(hours: float) -> str:
    m = round(hours * 60)
    return f"{m // 60} giờ {m % 60:02d} phút" if m >= 60 else f"{m} phút"


def _snapshot(state) -> dict:
    c = state.player.character
    return {"hp": c.health, "res": c.resolve, "rads": state.rads, "scrap": state.scrap,
            "supplies": Counter({k: v for k, v in state.supplies.items() if v > 0}),
            "gear": [g.name for g in state.inventory], "statuses": [s.name for s in c.statuses],
            "fuel": state.vehicle.fuel if state.vehicle else None}


def _diff(state, before: dict, report: TravelReport) -> None:
    after = _snapshot(state)
    name = lambda iid: state.item_def(iid)["name"]
    for key, label in (("hp", "máu"), ("res", "Resolve"), ("scrap", "quan tiền")):
        d = after[key] - before[key]
        if d > 0:
            report.gained.append(f"{'hồi ' if key != 'scrap' else ''}{d} {label}")
        elif d < 0:
            report.lost.append(f"{-d} {label}")
    if after["rads"] > before["rads"]:
        report.lost.append(f"nhiễm thêm {after['rads'] - before['rads']} điểm lam chướng")
    for iid, n in (after["supplies"] - before["supplies"]).items():
        report.gained.append(f"{name(iid)}" + (f" x{n}" if n > 1 else ""))
    for iid, n in (before["supplies"] - after["supplies"]).items():
        report.lost.append(f"{name(iid)}" + (f" x{n}" if n > 1 else ""))
    for g in Counter(after["gear"]) - Counter(before["gear"]):
        report.gained.append(g)
    ended = [s for s in before["statuses"] if s not in after["statuses"]]
    if ended:
        report.lost.append("hết tác dụng: " + ", ".join(ended))
    started = [s for s in after["statuses"] if s not in before["statuses"]]
    if started:
        report.notes.append("trạng thái mới: " + ", ".join(started))
    if before["fuel"] is not None and after["fuel"] is not None and after["fuel"] < before["fuel"]:
        report.lost.append(f"{before['fuel'] - after['fuel']} nhiên liệu")


def _pass_time(state, turns: int, region_id: str) -> None:
    """Thời gian trôi khi đang trên đường (không có kẻ địch nào hành động)."""
    from game.items import tick_statuses
    rules = state.data.rules["world"]
    c = state.player.character
    level = state.world.radiation(region_id)
    for _ in range(turns):
        tick_statuses(c)
        state._regen += 1
        if state._regen >= rules["regen_every"]:
            state._regen = 0
            c.restore_health(1)
            c.restore_resolve(1)
        state.climate_turn()
        state.radiation_turn(level)
        state.turn += 1
        if not state.player.active:
            if not state.death_cause:
                state.death_cause = "kiệt sức trên đường"
            return


def _arrive(state, region_id: str, came_from: str | None) -> None:
    """Vào bản đồ vùng `region_id`. Có vùng trước thì đứng ở mép phía vùng đó (như đi bộ
    sang), không thì đứng giữa bản đồ."""
    first = region_id not in state.zones
    state._store_zone()
    state._enter_zone(region_id)
    w, h = state.map.width, state.map.height
    spot = (w // 2, h // 2)
    if came_from:
        a, b = state.data.regions[came_from], state.data.regions[region_id]
        dx, dy = (b["x"] > a["x"]) - (b["x"] < a["x"]), (b["y"] > a["y"]) - (b["y"] < a["y"])
        spot = (0 if dx > 0 else w - 1 if dx < 0 else w // 2, 0 if dy > 0 else h - 1 if dy < 0 else h // 2)
    occupied = {e.pos for e in state.enemies if e.active}
    state.player.x, state.player.y = nearest(state.zone_cells - occupied, spot)
    for ally in state.allies:
        occupied |= {state.player.pos} | {a.pos for a in state.allies if a is not ally}
        ally.x, ally.y = nearest(state.zone_cells - occupied, state.player.pos)
    if state.vehicle:
        state.vehicle.x, state.vehicle.y = state.player.pos
    state.update_fov()
    region = state.data.regions[region_id]
    if first:
        state.gain_xp(state.data.rules["progression"]["xp_new_region"], f"tới {region['name']}")


def _spot_near(state, lo: int, hi: int, rng: random.Random) -> Point | None:
    me = state.player.pos
    occupied = {a.pos for a in state.actors if a.active}
    cands = sorted(p for p in state.zone_cells if lo <= distance(p, me) <= hi and p not in occupied)
    return rng.choice(cands) if cands else None


def _stage_event(state, event: str, rng: random.Random) -> None:
    """Dựng chuyện vừa gặp ngay quanh người chơi."""
    from game.containers import Container
    from game.overworld import encounter_entries, place_group
    from game.world_map import Tile
    region = state.region
    if event in ("people", "beasts"):
        entries = encounter_entries(state.data, region["encounters"], state.climate.phase)
        human = lambda e: all("human" in state.data.enemies[m["enemy"]]["tags"] for m in e["group"])
        pool = [e for e in entries if human(e) == (event == "people")] or entries
        entry = weighted_choice(pool, rng)
        members = [m["enemy"] for m in entry["group"] for _ in range(rng.randint(*m["count"]))]
        me = state.player.pos
        occupied = {a.pos for a in state.actors if a.active}
        cands = sorted(p for p in state.zone_cells if 5 <= distance(p, me) <= 9 and p not in occupied)
        spots = place_group(len(members), cands, state.zone_cells, occupied, rng)
        new = [state._make_enemy(eid, *p) for eid, p in zip(members, spots)]
        for e in new:
            state._assign_faction(e)
        state._maybe_neutral(new, f"{state.world.seed}:{state.region_id}:{state.turn}:trip")
        for e in new:
            if state.hostile(e):
                e.last_seen_player = me
        state.enemies += new
    else:
        spot = _spot_near(state, 2, 4, rng)
        if spot is None:
            return
        kind, tile = ("cart_box", "cart") if event == "wreck" else ("jar", "jars")
        tiles = {t["id"]: t for t in state.data.tiles.values()}
        state.map.set_tile(*spot, Tile.from_data(tiles[tile]))
        state.zone_cells.discard(spot)
        state.containers[spot] = Container(kind, spot[0], spot[1], f"{state.world.seed}:{state.turn}:{spot}:trip")
        if event == "camp":
            extra = _spot_near(state, 1, 3, rng)
            if extra is not None:
                pile = roll_loot(state.data, region["loot"], rng)
                if not pile.empty:
                    from game.loot import Pile
                    state.piles.setdefault(extra, Pile()).merge(pile)
    state.update_fov()


def run(state, dest: str) -> TravelReport | None:
    """Đi nhanh tới `dest`. Trả về báo cáo (None nếu không đi được, lý do ghi vào nhật ký)."""
    p = plan(state, dest)
    if not p.ok:
        state.log(p.reason)
        return None
    t = state.data.travel
    rng = state.world_rng
    report = TravelReport(state.region_id, dest, p.path, p.hours)
    before = _snapshot(state)
    log_mark = len(state.messages)
    speed = state.vehicle.tiles if state.vehicle else 1
    per_hop_fuel = p.fuel // max(1, len(p.path) - 1)
    slow, fast = [], []
    prev = state.region_id
    for rid in p.path[1:]:
        region = state.data.regions[rid]
        base = hop_hours(state, rid) / speed * move_factor(state)
        mult = 1 + rng.uniform(-t["variance"], t["variance"])
        if state.climate.weather["rain"]:
            mult += t["rain_delay"]
            slow.append(state.climate.weather["name"].lower())
        if state.climate.is_night:
            mult += t["night_delay"]
        if mult > 1.1 and not slow:
            slow.append(rng.choice(t["slow_reasons"]))
        elif mult < 0.92:
            fast.append(rng.choice(t["fast_reasons"]))
        minutes = round(base * mult * 60)
        turns = max(1, minutes // state.data.rules["world"]["minutes_per_turn"])
        report.minutes += turns * state.data.rules["world"]["minutes_per_turn"]
        if state.vehicle:
            state.vehicle.fuel = max(0, state.vehicle.fuel - per_hop_fuel)
        chance = (t["event_chance"] + t["event_per_danger"] * region["danger"]) * \
            (t["night_event_mult"] if state.climate.is_night else 1)
        hit = rng.random() < chance * survival_factor(state)
        _pass_time(state, turns // 2 if hit else turns, rid)
        if not state.player.active:
            report.stop_region = state.region_id
            break
        if rng.random() < t["find_chance"] + state.fx("survival_find_per_level") * state.skill("survival"):
            found = roll_loot(state.data, t["find_table"], rng)
            state.scrap += found.scrap
            state.inventory += found.gear
            for s, n in found.items.items():
                state.supplies[s.id] += n
        if hit:
            ev = weighted_choice(t["events"], rng)
            report.event, report.stop_region = ev["id"], rid
            report.event_text = rng.choice(ev["texts"]).format(region=region["name"])
            _arrive(state, rid, prev)
            _stage_event(state, ev["id"], rng)
            break
        prev = rid
    else:
        report.arrived, report.stop_region = True, dest
        _arrive(state, dest, None)
    planned = round(p.hours * 60)
    if report.arrived:
        if report.minutes > planned * 1.1:
            report.pace = "chậm hơn dự kiến vì " + ", ".join(dict.fromkeys(slow or t["slow_reasons"][:1]))
        elif report.minutes < planned * 0.9:
            report.pace = "nhanh hơn dự kiến: " + ", ".join(dict.fromkeys(fast or t["fast_reasons"][:1]))
        else:
            report.pace = "đúng như dự kiến"
    _diff(state, before, report)
    # tin lặt vặt trong lúc đi (thời tiết đổi...) gom lại, chỉ giữ một dòng tóm tắt
    noise = state.messages[log_mark:]
    del state.messages[log_mark:]
    report.notes += [m for m in noise if "lành" in m or "Lam chướng" in m or "cai" in m.lower()][:4]
    dest_name = state.data.regions[report.stop_region]["name"]
    if report.arrived:
        state.log(f"Bạn đi nhanh tới {dest_name} sau {hours_text(report.minutes / 60)} ({report.pace}).")
    elif report.event:
        state.log(report.event_text)
    return report
