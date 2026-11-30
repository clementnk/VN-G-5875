"""Khu vực trong một vùng: bản đồ vùng chia thành nhiều mảng, bấm vào mảng là tới đó.

Mỗi vùng (huyện, tỉnh) vẫn có một bản đồ lưới bên dưới để luật cũ chạy đúng (tầm bắn,
tầm nhìn, người đi lại, xóm, chốt, chỗ chứa đồ...), nhưng người chơi không đi từng ô nữa:
bản đồ được chia thành lưới `grid` mảng (data/areas.json). Mỗi mảng có tên theo thứ chiếm
nhiều chỗ nhất trong đó (đồng lúa, rừng, dãy phố, bến sông...) hoặc theo thứ quan trọng
(xóm, quán, chốt của một phe, khu định cư của bạn). Mảng gần như không có chỗ đặt chân
(núi đá, sông lớn) thì không vào được.

- `areas(state)`: các mảng của vùng đang đứng.
- `enter(state, index)`: đi sang mảng khác. Tốn `turns_per_step` lượt cho mỗi mảng phải
  đi qua (đi xe thì nhanh hơn). Trên đường có thể bị phục kích (`ambush_chance`): một nhóm
  kẻ địch của vùng xuất hiện ngay quanh bạn và đã thấy bạn.
- Đang giao tranh mà bỏ đi thì phải tung Di chuyển; hỏng thì kẻ địch được đánh thêm một lượt.
- `approach(state, pos)`: tới sát một người, một chỗ chứa trong mảng (tự đi vài bước).
- `strike(state, actor)`: đánh / bắn một người; đánh gần mà chưa tới thì áp sát trước.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from game.overworld import DIRECTION_NAMES, place_group, roll_encounter
from game.world_map import Point, distance, next_step

# Loại ô -> kiểu khu vực
TILE_KIND = {
    "wall": "town", "indoor": "town", "door": "town", "road": "town", "tin_wall": "town", "cabinet": "town",
    "bike_wreck": "town", "car_wreck": "town", "container": "town", "jars": "town", "cart": "town",
    "paddy": "field", "dike": "field", "terrace": "terrace",
    "jungle_tree": "forest", "bamboo": "forest", "dead_tree": "forest", "waste_drum": "forest",
    "rubber_tree": "rubber", "mangrove": "mangrove",
    "canal": "water", "stream": "water", "toxic_water": "swamp", "mud": "swamp", "hot_ground": "swamp",
    "rock": "mountain", "plank_wall": "village",
    "citadel_wall": "citadel", "moat": "citadel", "gate": "citadel", "yard": "citadel",
    "earthwork": "trench", "rubble": "trench",
    "floor": "open", "weeds": "open", "settlement": "settlement",
}
ROW_NAMES = ("Bắc", "", "Nam")
COL_NAMES = ("Tây", "", "Đông")


@dataclass
class Area:
    index: int
    col: int
    row: int
    name: str
    kind: str
    rect: tuple[int, int, int, int]           # x0, y0, x1, y1 (x1, y1 không tính)
    cells: set[Point] = field(default_factory=set)
    anchor: Point | None = None               # chỗ đứng khi tới khu này
    features: list[str] = field(default_factory=list)   # xóm, quán, chốt... (để hiện trên thẻ)

    @property
    def blocked(self) -> bool:
        return self.anchor is None

    def contains(self, p: Point) -> bool:
        x0, y0, x1, y1 = self.rect
        return x0 <= p[0] < x1 and y0 <= p[1] < y1


def cfg(state) -> dict:
    return state.data.areas["areas"]


def grid(state) -> tuple[int, int]:
    cols, rows = cfg(state)["grid"]
    return cols, rows


def _bounds(n: int, size: int) -> list[int]:
    return [round(i * size / n) for i in range(n + 1)]


def position_name(col: int, row: int, cols: int, rows: int) -> str:
    """Tên hướng của một mảng trong lưới: Tây Bắc, Bắc, Trung tâm..."""
    r = ROW_NAMES[0] if row == 0 else ROW_NAMES[2] if row == rows - 1 else ""
    c = COL_NAMES[0] if col == 0 else COL_NAMES[2] if col == cols - 1 else ""
    if r and c:
        return f"{c} {r}"
    return r or c or "Trung tâm"


def _build(state) -> list[Area]:
    cols, rows = grid(state)
    gm = state.map
    xs, ys = _bounds(cols, gm.width), _bounds(rows, gm.height)
    names = cfg(state)["kinds"]
    reach = state.zone_cells or {(x, y) for x in range(gm.width) for y in range(gm.height) if gm.walkable(x, y)}
    out: list[Area] = []
    for row in range(rows):
        for col in range(cols):
            rect = (xs[col], ys[row], xs[col + 1], ys[row + 1])
            counts: dict[str, int] = {}
            cells = set()
            for x in range(rect[0], rect[2]):
                for y in range(rect[1], rect[3]):
                    kind = TILE_KIND.get(gm.tile(x, y).id, "open")
                    counts[kind] = counts.get(kind, 0) + 1
                    if (x, y) in reach:
                        cells.add((x, y))
            counts.pop("open", None)
            kind = max(counts, key=lambda k: (counts[k], k)) if counts else "open"
            if counts.get("settlement"):
                kind = "settlement"
            area = Area(len(out), col, row, "", kind, rect, cells)
            if len(cells) >= cfg(state)["min_cells"]:
                cx, cy = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
                area.anchor = min(sorted(cells), key=lambda p: (distance(p, (cx, cy)), p))
            elif not cells:
                kind = area.kind = "mountain" if counts.get("mountain") else "water" if counts.get("water") else kind
            area.name = names.get(kind, names["open"])
            out.append(area)
    _special(state, out)
    pos = position_name
    for a in out:
        a.name = f"{a.name} ({pos(a.col, a.row, cols, rows).lower()})" if not a.features else a.name
    return out


def _special(state, out: list[Area]) -> None:
    """Xóm, quán rượu, chốt của phe, khu định cư: đặt tên khu theo đó, đứng ở đó khi tới."""
    from game import bases, camps
    camp = camps.here(state)
    if camp is not None:
        a = _area_at(out, camp.center)
        if a is not None and a.cells:
            a.kind, a.name = "camp", camp.name
            a.features.append("xóm có người buôn bán")
            a.anchor = min(sorted(a.cells), key=lambda p: (distance(p, camp.center), p))
            if camp.tavern and camp.tavern_pos:
                t = _area_at(out, camp.tavern_pos)
                if t is not None:
                    t.features.append(camp.tavern[:1].lower() + camp.tavern[1:])
    base = bases.get_map(state).get(state.region_id)
    if base is not None and base.center:
        a = _area_at(out, base.center)
        if a is not None and a.cells:
            label = "Trụ sở" if base.kind == "hq" else "Chốt"
            a.features.append(f"{label.lower()} của {state.faction_name(base.faction)}")
            if a.kind != "camp":
                a.kind, a.name = "base", base.name or label
    s = state.settlement_here() if getattr(state, "world", None) else None
    if s is not None:
        a = _area_at(out, s.pos) if getattr(s, "pos", None) else None
        if a is not None:
            a.features.append("khu định cư của bạn")


def _area_at(out: list[Area], p: Point) -> Area | None:
    return next((a for a in out if a.contains(p)), None)


def areas(state) -> list[Area]:
    """Các mảng của vùng đang đứng (tính lại khi đổi vùng hoặc sau mỗi lượt)."""
    key = (state.region_id, state.turn, id(state.map), len(state.enemies))
    cache = state.__dict__.get("_area_cache")
    if cache is None or cache[0] != key:
        cache = (key, _build(state))
        state.__dict__["_area_cache"] = cache
    return cache[1]


def at(state, p: Point) -> Area | None:
    return _area_at(areas(state), p)


def current(state) -> Area:
    a = at(state, state.player.pos)
    assert a is not None
    return a


# --- ai, cái gì đang ở trong khu --------------------------------------------------------------

def people(state, area: Area | None = None) -> list:
    """Người, thú còn sống trong khu (kể cả người hấp hối), người chơi không tính."""
    area = area or current(state)
    return [e for e in state.enemies + state.allies
            if area.contains(e.pos) and (e.active or e.dying) and e is not state.player]


def corpses(state, area: Area | None = None) -> list:
    area = area or current(state)
    return [e for e in state.enemies if area.contains(e.pos) and not e.active and not e.dying]


def boxes(state, area: Area | None = None) -> list:
    """Chỗ chứa đồ đã phát hiện trong khu."""
    area = area or current(state)
    return [b for p, b in sorted(state.containers.items()) if b.found and area.contains(p)]


def piles(state, area: Area | None = None) -> list[Point]:
    """Đống đồ rơi trên đất (không phải trên xác) trong khu."""
    area = area or current(state)
    return [p for p, pile in sorted(state.piles.items())
            if area.contains(p) and not pile.empty and state.corpse_at(p) is None]


def foes(state) -> list:
    """Kẻ đang đánh bạn hoặc sắp đánh: thù địch, đã thấy bạn và ở gần, hoặc ngay trong khu này."""
    area = current(state)
    me = state.player.pos
    near = cfg(state)["combat_radius"]
    out = []
    for e in state.enemies:
        if not e.active or not state.hostile(e):
            continue
        aware = e.last_seen_player is not None and distance(e.pos, me) <= near
        if aware or (area.contains(e.pos) and e.pos in state.visible):
            out.append(e)
    return sorted(out, key=lambda e: distance(e.pos, me))


def in_combat(state) -> bool:
    return bool(state.player.active and foes(state))


def band_text(state, e) -> str:
    band = state.band_between(state.player, e)
    d = distance(state.player.pos, e.pos)
    return {"melee": "sát bên", "near": f"tầm gần ({d} bước)", "far": f"tầm xa ({d} bước)"}.get(
        band, f"ngoài tầm ({d} bước)")


# --- đi lại trong khu --------------------------------------------------------------------------

def _free_near(state, target: Point, cells: set[Point]) -> Point | None:
    taken = {a.pos for a in state.actors if a.active and a is not state.player}
    free = [p for p in cells if p not in taken]
    if not free:
        return None
    return min(sorted(free), key=lambda p: (distance(p, target), p))


def _place_player(state, p: Point) -> None:
    pl = state.player
    pl.x, pl.y = p
    taken = {pl.pos} | {a.pos for a in state.actors if a.active and a is not pl}
    for ally in state.allies:
        if not ally.active:
            continue
        spot = min(sorted(c for c in state.zone_cells if c not in taken and distance(c, p) <= 3) or [ally.pos],
                   key=lambda c: (distance(c, p), c))
        ally.x, ally.y = spot
        taken.add(spot)
    if state.vehicle is not None:
        state.vehicle.x, state.vehicle.y = pl.pos
    state.update_fov()


def approach(state, pos: Point, reach: int = 1, max_steps: int = 40, keep_area: bool = True) -> bool:
    """Đi tới trong vòng `reach` ô của `pos` (tự đi từng bước, kẻ địch vẫn hành động).
    Dừng khi bị đánh hoặc thấy kẻ địch mới. True nếu đã tới nơi."""
    seen = {id(e) for e in foes(state)}
    start_area = current(state) if (keep_area and getattr(state, "world", None)) else None
    target = pos
    # Nếu mục tiêu nằm sát mép khu và reach >= 1, ưu tiên đứng ở ô kề nằm TRONG cùng khu để không bị giật khu
    if start_area is not None and reach >= 1 and distance(state.player.pos, pos) > reach:
        same_area_adj = [
            (pos[0] + dx, pos[1] + dy)
            for dx in (-1, 0, 1) for dy in (-1, 0, 1)
            if (dx or dy) and start_area.contains((pos[0] + dx, pos[1] + dy))
            and (pos[0] + dx, pos[1] + dy) in start_area.cells
            and state.active_actor_at(pos[0] + dx, pos[1] + dy) is None
        ]
        if same_area_adj:
            target = min(same_area_adj, key=lambda p: (distance(state.player.pos, p), p))
            reach_goal = 0
        else:
            reach_goal = reach
    else:
        reach_goal = reach
    for _ in range(max_steps):
        if distance(state.player.pos, pos) <= reach:
            return True
        if state.game_over:
            return False
        blocked = {a.pos for a in state.actors if a.active and a is not state.player} - {target, pos}
        step = next_step(state.map, state.player.pos, target, blocked)
        if step is None and target != pos:
            target, reach_goal = pos, reach
            step = next_step(state.map, state.player.pos, pos, blocked)
        if step is None:
            state.log("Không tìm được đường tới đó.")
            return False
        hp = state.player.character.health
        before = state.player.pos
        if state.vehicle is not None:          # đi bộ cho gần: để xe lại chỗ cũ
            state.command("interact")
        state.command("move", step[0] - before[0], step[1] - before[1])
        if state.player.pos == before and distance(before, target) > reach_goal:
            return False
        if state.player.character.health < hp:
            state.log("Bạn dừng lại: bị tấn công!")
            return distance(state.player.pos, pos) <= reach
        if {id(e) for e in foes(state)} - seen:
            state.log("Bạn dừng lại: có kẻ địch!")
            return distance(state.player.pos, pos) <= reach
    return distance(state.player.pos, pos) <= reach


def approach_actor(state, actor, reach: int = 1, max_steps: int = 40) -> bool:
    """Đi tới sát một NPC đang di chuyển (cập nhật `actor.pos` mỗi bước để không hụt)."""
    seen = {id(e) for e in foes(state)}
    for _ in range(max_steps):
        if not actor.active or state.game_over:
            return False
        if distance(state.player.pos, actor.pos) <= reach:
            return True
        blocked = {a.pos for a in state.actors if a.active and a is not state.player} - {actor.pos}
        step = next_step(state.map, state.player.pos, actor.pos, blocked)
        if step is None:
            state.log("Không tìm được đường tới đó.")
            return False
        hp = state.player.character.health
        before = state.player.pos
        if state.vehicle is not None:
            state.command("interact")
        state.command("move", step[0] - before[0], step[1] - before[1])
        if state.player.pos == before and distance(before, actor.pos) > reach:
            return False
        if state.player.character.health < hp:
            state.log("Bạn dừng lại: bị tấn công!")
            return actor.active and distance(state.player.pos, actor.pos) <= reach
        if {id(e) for e in foes(state)} - seen:
            state.log("Bạn dừng lại: có kẻ địch!")
            return actor.active and distance(state.player.pos, actor.pos) <= reach
    return actor.active and distance(state.player.pos, actor.pos) <= reach


def steps_between(a: Area, b: Area) -> int:
    return max(abs(a.col - b.col), abs(a.row - b.row))


def travel_turns(state, a: Area, b: Area) -> int:
    turns = steps_between(a, b) * cfg(state)["turns_per_step"]
    if state.vehicle is not None:
        turns = max(1, turns // 2)
    return turns


def ambush_chance(state, dest: Area) -> float:
    """Xác suất bị phục kích trên đường tới `dest`."""
    c = cfg(state)
    if not getattr(state, "world", None) or not state.climate:
        return 0.0
    region = state.region
    chance = c["ambush_base"] + c["ambush_per_danger"] * region["danger"]
    chance *= c["kind_mult"].get(dest.kind, 1.0)
    chance *= state.climate.encounter_mult()          # đêm, mưa bão: dễ bị phục kích hơn
    chance -= c["sneak_per_level"] * state.skill("sneak")
    if state.vehicle is not None:
        chance *= c["vehicle_mult"]
    if state.companions():
        chance *= c["companion_mult"]
    return max(0.0, min(c["ambush_max"], chance))


def _ambush(state, dest: Area, rng: random.Random) -> list:
    """Một nhóm kẻ địch hiện ra quanh bạn, đã thấy bạn."""
    c = cfg(state)
    region = state.region
    members = roll_encounter(state.data, region["encounters"], state.climate.phase, rng)
    lo, hi = c["ambush_distance"]
    me = state.player.pos
    occupied = {a.pos for a in state.actors if a.active}
    pool = dest.cells or state.zone_cells
    candidates = sorted(p for p in pool if lo <= distance(p, me) <= hi) or \
        sorted(p for p in state.zone_cells if lo <= distance(p, me) <= hi)
    spots = place_group(len(members), candidates, state.zone_cells, occupied, rng)
    new = [state._make_enemy(eid, *p) for eid, p in zip(members, spots)]
    g = state.new_group()
    for e in new:
        e.group = g
        e.last_seen_player = me
    state.enemies += new
    return new


def enter(state, index: int) -> bool:
    """Đi sang mảng `index`. True nếu đã tới (kể cả khi bị phục kích dọc đường)."""
    all_areas = areas(state)
    if not 0 <= index < len(all_areas) or state.game_over:
        return False
    here, dest = current(state), all_areas[index]
    if dest.index == here.index:
        return False
    if dest.blocked:
        state.log(f"{dest.name}: không có lối đặt chân.")
        return False
    if in_combat(state):
        if not state.skill_roll("move"):
            state.log("Bạn tìm cách rút đi nhưng bị kẻ địch chặn lại!")
            state.command("wait")
            return False
        state.log("Bạn lách khỏi vòng vây.")
        for e in foes(state):
            if distance(e.pos, state.player.pos) > 1:
                e.last_seen_player = None          # thoát khỏi tầm mắt: chúng mất dấu
    spot = _free_near(state, dest.anchor, dest.cells)
    if spot is None:
        state.log(f"{dest.name} đông nghẹt, không chen vào được.")
        return False
    turns = travel_turns(state, here, dest)
    seed = state.world.seed if getattr(state, "world", None) else 0
    rng = random.Random(f"{seed}:{state.region_id}:{state.turn}:{dest.index}:ambush")
    ambushed = rng.random() < ambush_chance(state, dest)
    _place_player(state, spot)
    if ambushed:
        new = _ambush(state, dest, rng)
        if new:
            names = ", ".join(sorted({e.name for e in new}))
            state.log(f"Trên đường tới {dest.name}, bạn bị phục kích: {names}!")
            state.command("wait")
            return True
    state.log(f"Bạn tới {dest.name}.")
    for i in range(turns):                     # đường đi tốn thời gian; có chuyện thì dừng giữa chừng
        if state.game_over or (i and (in_combat(state) or getattr(state, "pending_event", None))):
            break
        state.command("wait")
    notice(state, dest)
    return True


def notice(state, area: Area) -> None:
    """Mới tới khu: có thể để ý thấy chỗ chứa ẩn trong khu (theo WITS)."""
    rules = state.data.containers["search"]
    wits = state.player.character.attributes["wits"]
    chance = rules["notice_chance"] + rules["notice_per_wits"] * wits
    for box in state.containers.values():
        if box.found or not area.contains(box.pos):
            continue
        if random.Random(f"{box.seed}:{state.turn}:area").random() < chance:
            box.found = True
            name = state.data.containers["kinds"][box.kind]["name"].lower()
            state.log(f"Bạn để ý thấy {name} ở góc khu này.")


def scout(state) -> bool:
    """Lùng sục khắp khu (tốn `scout_turns` lượt): dễ thấy chỗ chứa ẩn hơn, đọc dấu vết quanh đây."""
    area = current(state)
    for _ in range(cfg(state)["scout_turns"]):
        if state.game_over or in_combat(state) or getattr(state, "pending_event", None):
            return True
        state.command("wait")
        notice(state, area)
    state.log(f"Bạn đi một vòng quanh {area.name}.")
    return True


# --- đánh nhau -----------------------------------------------------------------------------

def command_attack(state, actor) -> bool:
    """Cơ chế Kingdom Two Crowns: người chơi KHÔNG tự đánh, mà ra lệnh cho đoàn hộ vệ tấn công `actor`."""
    if actor is None or not actor.active:
        return False
    guards = state.companions()
    if not guards:
        state.log("Bạn không thể tự tấn công! Hãy thuê hộ vệ trong làng để bảo vệ và chiến đấu thay bạn.")
        return False
    was_neutral = not state.hostile(actor) and not actor.is_player and actor not in state.allies
    if was_neutral:
        from game import camps as camps_mod, rumors as rumors_mod
        if rumors_mod.is_person(actor) and not actor.sized_up:
            rumors_mod.deed(state, "attack_neutral", victim=actor)
        if actor.camp:
            camps_mod.on_member_attacked(state, state.player, actor)
        if actor.faction:
            state.change_reputation(actor.faction, -40, f"hộ vệ của bạn tấn công {actor.name}")
        state.provoke(actor)
    state.target = actor
    # Bảo đảm mọi hộ vệ đang đi theo / phòng thủ đều nhắm vào mục tiêu trong lượt này
    prev_orders = []
    for g in guards:
        if g.mind is not None and not g.mind.fleeing and g.mind.order in ("follow", "defend"):
            prev_orders.append((g, g.mind.order))
            g.mind.order = "attack"
    state.log(f"Bạn ra lệnh cho {len(guards)} hộ vệ tập kích {actor.name}!")
    try:
        return state.command("wait")
    finally:
        for g, old in prev_orders:
            if g.mind is not None and g.mind.order == "attack":
                g.mind.order = old


def strike(state, actor, part: str | None = None, throw: bool = False) -> bool:
    """Đánh / bắn / ném vào `actor`. Chưa với tới thì áp sát một bước (tốn lượt)."""
    if not actor.active:
        return False
    if part:
        state.command("aim", part)
    if throw:
        return state.command("throw", actor.pos)
    if state.attack_option(state.player, actor) is not None and actor.pos in state.visible:
        return state.command("fire_at", actor.pos)
    if state.vehicle is not None:
        state.command("interact")
    blocked = {a.pos for a in state.actors if a.active and a is not state.player} - {actor.pos}
    step = next_step(state.map, state.player.pos, actor.pos, blocked)
    if step is None:
        state.log(f"Không tới gần {actor.name} được.")
        return False
    state._bump_warned = actor                   # đã xác nhận trong giao diện
    state.log(f"Bạn áp sát {actor.name}." if actor.pos in state.visible else
              f"{actor.name} khuất tầm nhìn, bạn lần tới gần.")
    return state.command("move", step[0] - state.player.x, step[1] - state.player.y)


def neighbors(state) -> list[tuple[tuple[int, int], dict]]:
    """Các vùng kề bên: ((dx, dy), vùng)."""
    if not getattr(state, "world", None):
        return []
    out = []
    for d in DIRECTION_NAMES:
        nb = state.world.neighbor(state.region_id, *d)
        if nb is not None and d != (0, 0):
            out.append((d, nb))
    return out


def leave(state, dx: int, dy: int) -> bool:
    """Sang vùng kề bên theo hướng (dx, dy). Có thể bị phục kích ngay khi tới."""
    if in_combat(state) and not state.skill_roll("move"):
        state.log("Bạn tìm cách rút đi nhưng bị kẻ địch chặn lại!")
        state.command("wait")
        return False
    if not state.travel(dx, dy):
        return False
    here = current(state)
    if here.blocked or not here.cells:
        target = next((a for a in areas(state) if not a.blocked), None)
        if target is not None:
            _place_player(state, _free_near(state, target.anchor, target.cells) or state.player.pos)
            here = current(state)
    seed = state.world.seed
    rng = random.Random(f"{seed}:{state.region_id}:{state.turn}:arrive")
    if rng.random() < ambush_chance(state, here):
        new = _ambush(state, here, rng)
        if new:
            state.log(f"Vừa đặt chân tới, bạn bị phục kích: {', '.join(sorted({e.name for e in new}))}!")
    for _ in range(cfg(state)["region_turns"]):
        if state.game_over or in_combat(state) or getattr(state, "pending_event", None):
            break
        state.command("wait")
    return True
