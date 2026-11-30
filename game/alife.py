"""A-life: các nhóm người và thú sống thật trong thế giới, kể cả khi bạn không nhìn thấy.

Kiểu A-life của S.T.A.L.K.E.R.: thế giới có một quần thể nhóm (`Squad`) cố định
(`population` trong living.json), mỗi nhóm có loại, phe, mục tiêu và đi từ vùng này
sang vùng khác theo mục tiêu đó:

- đội tuần tra đi quanh địa bàn phe mình; đoàn buôn đi sang vùng phe bạn (tới nơi thì phe
  mình có thêm hàng, mạnh lên); toán đột kích đánh vào vùng của phe đang có chiến tranh;
- thợ săn đi tìm bầy thú; nhặt rác đi lang thang; cướp vô chủ rình đoàn buôn và dân tị nạn;
  bầy thú đi lung tung; dân tị nạn tìm vùng yên ổn;
- toán truy sát: khi hạng của bạn đủ cao (ranking.py) mà có phe thù bạn, phe đó treo thưởng
  và cử người lần theo bạn từ vùng này sang vùng khác.

Ngoài màn hình, cứ `tick_minutes` phút trong game, mọi nhóm bước một nhịp (`tick`): nghỉ,
đi sang vùng kề bên, tới đích thì chọn đích mới. Hai nhóm thù nhau cùng ở một vùng thì
đánh nhau (tính bằng sức mạnh, có thương vong thật, mất chỉ huy thì có khi tan rã). Đột
kích thắng thì phe bị đánh yếu đi, có khi mất vùng. Phe thiệt quân thì yếu đi (politics.py).
Thiếu nhóm thì nhóm mới xuất hiện ở các vùng khác.

Trong vùng bạn đang đứng, nhóm hiện thành người/thú thật (`enter_zone`, `arrive`): đi
ngang bản đồ tới mép phía đích rồi rời vùng, đánh nhau với nhóm thù địch ngay trước mắt
bạn (`fight_rivals`). Bạn rời vùng thì nhóm trở lại sống ngoài màn hình với đúng số
người và máu còn lại.

Thời tiết xấu (weather.json `shelter`): nhóm dừng lại trú, trừ khi có việc gấp (`urgent`:
truy sát, đột kích). Đi giữa thời tiết nguy hiểm (`hazard`) mà không có đồ bảo hộ (`gear`)
thì có người chết; xác nằm lại ở vùng đó (`Body`), nhóm nhặt rác / cướp đi ngang thì lục đồ.
Bạn tới vùng đó thì thấy xác (`enter_zone`). Nhóm đang nghỉ ở vùng có quán rượu thì hay ghé
quán (`at_tavern`, tavern.py), nhất là lúc trời mưa.

Trạng thái lưu trong `GameState.alife` (tạo khi cần). RNG riêng theo seed và giờ.
"""

from __future__ import annotations

import random
import weakref
from collections import Counter
from dataclasses import dataclass, field
from game import politics, regions
from game.climate import today
from game.loot import weighted_choice
from game import weather_ai
from game.history import person_name
from game.world_map import distance, has_los, next_step


@dataclass
class Member:
    kind: str                 # id trong enemies.json
    name: str
    sex: str = "male"
    health: int = -1          # -1 = đầy máu
    alive: bool = True


@dataclass
class Squad:
    id: str
    kind: str                 # khoá trong living.json alife.kinds
    faction: str              # id phe ("" = không phe)
    region: str
    goal: str
    members: list[Member] = field(default_factory=list)
    born_day: int = 0
    kills: int = 0
    wins: int = 0
    status: str = "travel"    # travel / rest / flee
    target: str = ""          # đột kích: phe bị nhắm tới
    came_from: str = ""       # vùng vừa đi qua (để vào bản đồ từ đúng mép)
    at_tavern: bool = False   # đang ngồi trong quán rượu của vùng (tavern.py)
    cargo: Counter = field(default_factory=Counter)   # hàng mang theo (gạo ăn đường, hàng buôn, đồ nhặt được)
    purse: float = 0.0        # tiền (quan tiền) của nhóm
    hungry: int = 0           # số ngày liền hết gạo (trade.py)
    deliver_to: str = ""      # đoàn xe của người chơi: id cơ sở nhận hàng (business.py)

    def alive(self) -> list[Member]:
        return [m for m in self.members if m.alive]

    @property
    def leader(self) -> Member | None:
        live = self.alive()
        return live[0] if live else None


@dataclass
class Missing:
    """Người của nhóm mất tích sau một trận (quán rượu đăng tin tìm, tavern.py)."""
    id: str
    member: Member
    squad: str
    squad_name: str
    region: str
    day: int


@dataclass
class Lost:
    """Hàng bị cướp khỏi một đoàn buôn (quán rượu đăng tin tìm lại)."""
    id: str
    what: str
    owner: str                # id phe chủ hàng
    squad_name: str
    region: str
    day: int
    guards: list[str] = field(default_factory=list)   # kẻ cướp còn quanh đó


@dataclass
class Body:
    """Một người chết ngoài màn hình (vì thời tiết...): xác nằm lại, có thể bị lục đồ."""
    kind: str
    name: str
    region: str
    day: int
    looted: bool = False


@dataclass
class ALife:
    squads: list[Squad] = field(default_factory=list)
    counter: int = 0
    last_tick: int = -1       # phút trong game của nhịp gần nhất
    missing: list[Missing] = field(default_factory=list)
    lost: list[Lost] = field(default_factory=list)
    bodies: list[Body] = field(default_factory=list)


# --- tiện ích ---------------------------------------------------------------------------

def cfg(state) -> dict:
    return state.data.living["alife"]


def get(state) -> ALife | None:
    if not state.world:
        return None
    al = state.__dict__.get("alife")
    if al is None:
        al = state.alife = ALife()
    return al


# Bộ đệm chỉ để chạy nhanh, không phải trạng thái game: để ngoài GameState / ALife (không vào
# file lưu, ván tải lại vẫn y hệt ván gốc), tự mất khi ván bị huỷ.
_CACHES: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()


def _cache(obj) -> dict:
    c = _CACHES.get(obj)
    if c is None:
        c = _CACHES[obj] = {}
    return c


def squad_by_id(state, sid: str) -> Squad | None:
    al = get(state)
    if al is None or not sid:
        return None
    c = _cache(state)
    index = c.get("index")
    if index is None or index[0] != len(al.squads) or index[1] is not al.squads:
        index = c["index"] = (len(al.squads), al.squads, {s.id: s for s in al.squads})
    return index[2].get(sid)


def kind_def(state, sq: Squad) -> dict:
    return cfg(state)["kinds"][sq.kind]


def squad_name(state, sq: Squad) -> str:
    base = kind_def(state, sq)["name"]
    return f"{base} {state.faction_name(sq.faction)}" if sq.faction else base


def _minutes(state) -> int:
    return state.climate.minutes if state.climate else 0


def _news(state, key: str, region: str, big: bool = False, **kw) -> None:
    text = cfg(state)["events"][key].format(region=state.data.regions[region]["name"], **kw)
    politics.chronicle(state, f"alife_{key}", text, near=(region,), big=big,
                       radius=politics.cfg(state)["news_radius"] - 1)


def threat(state, kind: str) -> int:
    return state.data.enemies[kind]["threat"]


def present(state, sq: Squad) -> list:
    """Actor của nhóm đang có mặt trên bản đồ vùng đang đứng."""
    return [e for e in state.enemies if e.squad == sq.id and e.active]


# --- ai thù ai ----------------------------------------------------------------------------

def side(state, a) -> tuple | None:
    """Phe "A-life" của một actor: ("faction", id), ("beasts",), ("bandits",), ("neutral",);
    None = không tham gia (người chơi, đồng đội, người trong xóm, người nổi tiếng, người của
    nhiệm vụ, thủ lĩnh lưu lạc)."""
    if a.is_player or a in state.allies or a.camp or a.famous or a.exile or (a.quest and not a.squad):
        return None
    if a.squad:
        sq = squad_by_id(state, a.squad)
        if sq is not None:
            if sq.kind in ("beasts", "bandits"):
                return (sq.kind,)
            if sq.faction:
                return ("faction", sq.faction)
            return ("neutral",)
    if a.faction:
        return ("faction", a.faction)
    if "human" not in a.tags:
        return ("beasts",)
    return ("neutral",) if a.attitude else ("bandits",)


def sides_hostile(state, sa: tuple, sb: tuple) -> bool:
    if sa == sb:
        return False
    if sa[0] == "faction" and sb[0] == "faction":
        from game.history import _pair
        return _pair(sa[1], sb[1]) in state.world.history.wars
    if "beasts" in (sa[0], sb[0]):
        return True
    if "bandits" in (sa[0], sb[0]):
        return True
    return False


def squads_hostile(state, a: Squad, b: Squad) -> bool:
    def s(sq):
        if sq.kind in ("beasts", "bandits"):
            return (sq.kind,)
        return ("faction", sq.faction) if sq.faction else ("neutral",)
    return sides_hostile(state, s(a), s(b))


def _side_cached(state, a) -> tuple | None:
    """`side` lưu đệm trong một lượt (fight_rivals hỏi lại cùng người nhiều lần mỗi lượt)."""
    c = _cache(state)
    cache = c.get("side")
    if cache is None or cache[0] != state.turn:
        cache = c["side"] = (state.turn, {})
    hit = cache[1].get(id(a))
    if hit is None or hit[0] is not a:               # id() có thể bị dùng lại cho actor mới
        hit = cache[1][id(a)] = (a, side(state, a))
    return hit[1]


def foe(state, a, b) -> bool:
    """`a` và `b` có đánh nhau trên bản đồ không. Ít nhất một bên phải là người của nhóm
    A-life hoặc lính chốt (người thường trong vùng giữ cách cư xử cũ)."""
    if not (a.squad or b.squad or a.base or b.base):
        return False
    sa, sb = _side_cached(state, a), _side_cached(state, b)
    if sa is None or sb is None or not sides_hostile(state, sa, sb):
        return False
    from game import tavern
    rule = tavern.brawl_rule(state, a, b)            # trong quán: chỉ đánh khi đã ẩu đả
    return True if rule is None else rule


def _fighters(state) -> tuple[list, list]:
    """Người trên bản đồ có thể đụng độ nhau (lập một lần mỗi lượt): (mọi người có phe A-life,
    riêng người của nhóm A-life và lính chốt)."""
    c = _cache(state)
    hit = c.get("fighters")
    if hit is None or hit[0] != state.turn or hit[1] != len(state.enemies):
        everyone = [x for x in state.enemies if x.active and _side_cached(state, x) is not None]
        organized = [x for x in everyone if x.squad or x.base]
        sides = {_side_cached(state, x) for x in everyone}
        mine = {_side_cached(state, x) for x in organized}
        if not any(sides_hostile(state, a, b) for a in mine for b in sides):
            everyone, organized = [], []              # không có hai phe nào thù nhau trong vùng: khỏi dò
        hit = c["fighters"] = (state.turn, len(state.enemies), everyone, organized)
    return hit[2], hit[3]


def fight_rivals(state, e) -> bool:
    """Lượt của `e`: thấy kẻ thù (không phải người chơi) thì đánh hoặc áp sát. True nếu đã làm gì."""
    if not state.world or e.dying or _side_cached(state, e) is None:
        return False
    fighters, organized = _fighters(state)
    pool = fighters if (e.squad or e.base) else organized     # người thường chỉ đụng độ người có nhóm / lính chốt
    if not pool:
        return False
    sight = state.enemy_sight_radius()
    ex, ey = e.x, e.y
    rivals = sorted((x for x in pool if x is not e and x.active and max(abs(x.x - ex), abs(x.y - ey)) <= sight
                     and foe(state, e, x) and has_los(state.map, e.pos, x.pos)),
                    key=lambda x: (distance(x.pos, e.pos), x.y, x.x))
    if not rivals:
        return False
    target = rivals[0]
    option = state.attack_option(e, target)
    if option is not None:
        state.attack(e, target, *option)
        return True
    if e in state.immobilized:
        return True
    blocked = {a.pos for a in state.actors if a.active and a is not e}
    step = next_step(state.map, e.pos, target.pos, blocked)
    if step is not None and state.active_actor_at(*step) is None and state.map.walkable(*step):
        e.x, e.y = step
    return True


# --- sinh nhóm -----------------------------------------------------------------------------

def _member_names(state, kind: str, n: int, rng: random.Random) -> list[Member]:
    from game import sex as sex_mod
    out = []
    for _ in range(n):
        e = state.data.enemies[kind]
        sex = sex_mod.random_sex(rng) if "human" in e["tags"] else "male"
        if "human" in e["tags"]:
            given = rng.choice(state.data.sex["sexes"][sex]["given"])
            name = f"{e['name']} {given}"
        else:
            name = e["name"]
        out.append(Member(kind, name, sex))
    return out


def spawn(state, kind: str, rng: random.Random, faction: str = "", region: str = "") -> Squad | None:
    """Một nhóm mới (loại `kind`). Không đặt ở vùng người chơi đang đứng."""
    al, c, h = get(state), cfg(state), state.world.history
    k = c["kinds"][kind]
    all_regions = sorted(r for r in state.data.regions if r != state.region_id)
    if k["faction"]:
        if not faction:
            options = [f for f in sorted(h.alive(), key=lambda f: f.id)
                       if not k.get("faction_kinds") or f.kind in k["faction_kinds"]]
            if kind == "raid":
                options = [f for f in options if any(f.id in w for w in h.wars)]
            if not options:
                return None
            faction = weighted_choice(options, rng, weight=lambda f: max(1, f.strength)).id
        f = h.factions[faction]
        own = [r for r in f.regions if r != state.region_id]
        region = region or (rng.choice(sorted(own)) if own else rng.choice(all_regions))
        kinds = politics.members(state, faction)
        members = []
        for _ in range(rng.randint(*k["size"])):
            members += _member_names(state, rng.choice(kinds), 1, rng)
    else:
        region = region or rng.choice(all_regions)
        members = []
        for _ in range(rng.randint(*k["size"])):
            members += _member_names(state, rng.choice(k["members"]), 1, rng)
    if members and "human" in state.data.enemies[members[0].kind]["tags"]:
        members[0].name = person_name(state.data.history, rng)            # chỉ huy có họ tên đầy đủ
    al.counter += 1
    sq = Squad(f"s{al.counter}", kind, faction, region, region, members, born_day=today(state))
    _outfit(state, sq, rng)
    sq.goal = choose_goal(state, sq, rng)
    al.squads.append(sq)
    return sq


def _outfit(state, sq: Squad, rng: random.Random) -> None:
    """Tiền và gạo ăn đường của nhóm mới lấy từ nguồn thật: phe cấp từ ngân khố, nhóm không phe
    mang theo tiền dành dụm từ chợ quê; gạo mua ở chợ nơi xuất phát (không tự sinh ra)."""
    from game import economy
    c = state.data.economy["squads"]
    want = float(rng.randint(*c["start_purse"]))
    eco = economy.get(state)
    m = economy.market(state, sq.region)
    if sq.faction and eco is not None:
        give = max(0.0, min(want, eco.treasury.get(sq.faction, 0.0)))
        eco.treasury[sq.faction] = eco.treasury.get(sq.faction, 0.0) - give
    elif m is not None:
        give = max(0.0, min(want, m.cash * 0.05))
        m.cash -= give
    else:
        give = want
    sq.purse = give
    food = round(c["eat"] * len(sq.members) * c["buy_days"])
    if m is not None and food:
        got, paid = economy.buy(state, sq.region, c["food"], food, sq.purse)
        sq.purse -= paid
        if got:
            sq.cargo[c["food"]] += got


def _spawn_some(state, rng: random.Random, limit: int) -> None:
    al, c = get(state), cfg(state)
    kinds = [(k, d["weight"]) for k, d in sorted(c["kinds"].items()) if d["weight"] > 0]
    made = 0
    tries = 0
    while len([s for s in al.squads if s.alive()]) < c["population"] and made < limit and tries < limit * 4:
        tries += 1
        kind = weighted_choice(kinds, rng, weight=lambda kw: kw[1])[0]
        if spawn(state, kind, rng) is not None:
            made += 1


# --- mục tiêu và đi lại ----------------------------------------------------------------------

def choose_goal(state, sq: Squad, rng: random.Random) -> str:
    h = state.world.history
    k = kind_def(state, sq)
    all_regions = sorted(state.data.regions)
    goal = k["goal"]
    near = [r for r in all_regions if 1 <= regions.distance(state.data, r, sq.region) <= 2] or all_regions
    if sq.faction and (sq.faction not in h.factions or not h.factions[sq.faction].alive):
        sq.kind, sq.faction = "bandits", ""            # phe mất: thành tàn quân vô chủ
        goal = "prey"
    f = h.factions.get(sq.faction) if sq.faction else None
    if goal == "own" and f:
        options = [r for r in f.regions if r != sq.region] or f.regions
        return rng.choice(sorted(options)) if options else rng.choice(near)
    if goal == "deliver":
        return sq.goal
    if goal == "trade" and f:
        from game import trade
        planned = trade.plan_caravan(state, sq)
        if planned:
            return planned
        friends = [r for o in h.alive() if o.id != f.id and h.relation(o.id, f.id) >= 0 for r in o.regions]
        options = [r for r in friends + list(f.regions) if r != sq.region]
        return rng.choice(sorted(options)) if options else rng.choice(near)
    if goal == "enemy" and f:
        foes = [o for o in h.alive() if o.id != f.id and any(set(w) == {o.id, f.id} for w in h.wars)]
        targets = [(r, o.id) for o in foes for r in o.regions]
        if targets:
            r, sq.target = min(targets, key=lambda t: (regions.distance(state.data, t[0], sq.region), t[0]))
            return r
        return rng.choice(sorted(f.regions)) if f.regions else rng.choice(near)
    if goal == "player":
        return state.region_id or rng.choice(near)
    if goal in ("beasts", "prey"):
        wanted = ("beasts",) if goal == "beasts" else ("caravan", "refugees", "scavengers")
        options = sorted({s.region for s in get(state).squads if s.kind in wanted and s.alive() and s is not sq})
        options = [r for r in options if regions.distance(state.data, r, sq.region) <= 3]
        return rng.choice(options) if options else rng.choice(near)
    if goal == "safe":
        calm = sorted(all_regions, key=lambda r: (state.data.regions[r]["danger"], r))[:4]
        return rng.choice(calm)
    return rng.choice(near)


def step_toward(state, here: str, goal: str, rng: random.Random) -> str:
    if here == goal:
        return here
    d = regions.distance(state.data, here, goal)
    options = [n for n in regions.neighbors(state.data, here) if regions.distance(state.data, n, goal) < d]
    return rng.choice(options) if options else here


# --- nhịp ngoài màn hình -------------------------------------------------------------------------

def turn(state) -> None:
    """Gọi mỗi lượt (climate_turn): đủ `tick_minutes` thì chạy một nhịp A-life."""
    al = get(state)
    if al is None:
        return
    now = _minutes(state)
    if al.last_tick < 0:
        al.last_tick = now
        _spawn_some(state, random.Random(f"{state.world.seed}:alife:start"), cfg(state)["population"])
        return
    if now - al.last_tick >= cfg(state)["tick_minutes"]:
        al.last_tick = now
        tick(state)


def tick(state) -> None:
    al, c = get(state), cfg(state)
    rng = random.Random(f"{state.world.seed}:alife:{_minutes(state)}")
    al.squads = [s for s in al.squads if s.alive()]
    from game import tavern
    tavern.expire(state)
    for sq in sorted(al.squads, key=lambda s: s.id):
        if not sq.alive():
            continue
        if sq.region == state.region_id and present(state, sq):
            continue                                   # đang ở trước mặt người chơi: tự đi trên bản đồ
        for m in sq.alive():                           # nghỉ ngơi hồi sức
            if m.health >= 0 and rng.random() < 0.3:
                m.health = -1
        if kind_def(state, sq)["goal"] == "player":
            sq.goal = state.region_id
        if sq.region == sq.goal:
            arrive_goal(state, sq, rng)
            if not sq.alive():
                continue
            sq.goal = choose_goal(state, sq, rng)
            sq.status = "rest"
            continue
        if rng.random() < c["rest_chance"]:
            sq.status = "rest"
            continue
        if weather_ai.level(state) and sq.kind not in c["urgent"]:
            sq.status = "rest"                         # trời xấu: dừng lại trú
            continue
        if weather_ai.hazard(state):
            _weather_toll(state, sq, rng)
            if not sq.alive():
                continue
        sq.status = "travel"
        if rng.random() < c["move_chance"]:
            nxt = step_toward(state, sq.region, sq.goal, rng)
            if nxt != sq.region:
                sq.came_from, sq.region = sq.region, nxt
                if nxt == state.region_id:
                    arrive(state, sq)
    _conflicts(state, rng)
    _scavenge_bodies(state, rng)
    _bounty(state, rng)
    _spawn_some(state, rng, c["spawn_per_tick"])
    al.squads = [s for s in al.squads if s.alive()]


def _conflicts(state, rng: random.Random) -> None:
    """Nhóm thù nhau cùng ở một vùng (ngoài vùng người chơi) thì đánh nhau."""
    al = get(state)
    by_region: dict[str, list[Squad]] = {}
    for sq in al.squads:
        if sq.alive() and sq.region != state.region_id:
            by_region.setdefault(sq.region, []).append(sq)
    for region in sorted(by_region):
        group = sorted(by_region[region], key=lambda s: s.id)
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                if a.alive() and b.alive() and squads_hostile(state, a, b):
                    battle(state, a, b, region, rng)


def power(state, sq: Squad) -> float:
    return sum(threat(state, m.kind) for m in sq.alive())


def battle(state, a: Squad, b: Squad, region: str, rng: random.Random) -> Squad:
    """Hai nhóm đánh nhau ngoài màn hình. Trả về nhóm thắng."""
    from game import ranking
    c = cfg(state)
    pa, pb = power(state, a) * rng.uniform(0.7, 1.3), power(state, b) * rng.uniform(0.7, 1.3)
    win, lose = (a, b) if pa >= pb else (b, a)
    n = len(lose.alive())
    lost = min(n, max(1, round(n * rng.uniform(*c["loser_losses"]))))
    kill_members(state, lose, lost, rng, region)
    if rng.random() < c["winner_loss_chance"] and len(win.alive()) > 1:
        kill_members(state, win, 1, rng, region, leader_safe=True)
    win.kills += lost
    win.wins += 1
    if lose.kind == "beasts" and win.kind != "beasts":
        meat = state.data.economy["squads"]["hunt_meat"]
        win.cargo["thit_song"] += meat * lost
        win.cargo["da_thu"] += lost // 2
    if not lose.alive():
        from game import trade
        trade.take_spoils(state, win, lose)
    if lose.kind == "caravan" and lose.faction:
        al = get(state)
        al.counter += 1
        what = rng.choice(state.data.quests["templates"][0]["objects"])
        al.lost.append(Lost(f"l{al.counter}", what, lose.faction, squad_name(state, lose), region,
                            today(state), [m.kind for m in win.alive()][:3]))
    ranking.add_renown(state, f"squad:{win.id}", ranking.cfg(state)["renown"]["wipe" if not lose.alive() else "battle_win"])
    if not lose.alive():
        _news(state, "wiped", region, a=squad_name(state, win), b=squad_name(state, lose))
    else:
        _news(state, "battle", region, a=squad_name(state, win), b=squad_name(state, lose), lost=lost)
        lose.goal = lose.came_from or step_toward(state, region, lose.goal, rng)   # rút lui
    return win


def kill_members(state, sq: Squad, n: int, rng: random.Random, region: str, leader_safe: bool = False) -> None:
    """`n` người của nhóm chết (ngoài màn hình). Mất chỉ huy thì có người lên thay, hoặc tan rã."""
    c = cfg(state)
    live = sq.alive()
    pool = live[1:] if leader_safe and len(live) > 1 else live
    dead = rng.sample(pool, min(n, len(pool)))
    leader = sq.leader
    for m in dead:
        m.alive = False
        if "human" in state.data.enemies[m.kind]["tags"] and rng.random() < state.data.living["tavern"]["missing_chance"]:
            al = get(state)
            al.counter += 1
            al.missing.append(Missing(f"m{al.counter}", Member(m.kind, m.name, m.sex, 3), sq.id,
                                      squad_name(state, sq), region, today(state)))
    dead_ids = {id(m) for m in dead}
    if sq.faction:
        politics.faction_losses(state, sq.faction, len(dead), c["squad_losses_per_strength"])
    if leader is not None and id(leader) in dead_ids and sq.alive():
        _news(state, "leader_dead", region, leader=leader.name, a=squad_name(state, sq))
        if rng.random() >= c["leader_promote_chance"]:
            _news(state, "scatter", region, a=squad_name(state, sq))
            for m in sq.alive():
                m.alive = False                         # tan tác: coi như không còn là nhóm
        else:
            sq.members.sort(key=lambda m: not m.alive)   # người còn sống đầu tiên lên làm chỉ huy


def arrive_goal(state, sq: Squad, rng: random.Random) -> None:
    """Tới đích: đoàn buôn làm phe mạnh thêm, đột kích đánh vào phe bị nhắm tới."""
    from game import bases, ranking
    h = state.world.history
    region = sq.region
    if sq.kind == "company":
        from game import business, workers
        business.deliver(state, sq, sq.deliver_to)
        workers.trip_done(state, sq)                    # người áp tải còn sống về lại chỗ làm
        for m in sq.members:
            m.alive = False                             # giao xong, người áp tải về nhà
    elif sq.kind == "caravan" and sq.faction in h.factions and h.factions[sq.faction].alive:
        from game import trade
        if trade.caravan_arrive(state, sq):
            politics.support(state, h.factions[sq.faction], 1)
            _news(state, "caravan", region, a=squad_name(state, sq), faction=state.faction_name(sq.faction))
    elif sq.kind == "raid" and sq.target:
        owner = h.owner(region)
        if owner != sq.target or owner not in h.factions:
            return
        target = h.factions[owner]
        base = bases.get_map(state).get(region)
        defense = target.strength * 1.5 + (base.garrison if base else 3) * 2
        attack = power(state, sq) * rng.uniform(0.6, 1.4)
        if attack > defense * rng.uniform(0.6, 1.2):
            _news(state, "raid_win", region, big=False, a=squad_name(state, sq), faction=target.name)
            kill_members(state, sq, max(0, len(sq.alive()) // 3), rng, region, leader_safe=True)
            ranking.add_renown(state, f"squad:{sq.id}", ranking.cfg(state)["renown"]["raid_win"])
            if base is not None:
                bases.record_raid(state, base)
            raider = h.factions.get(sq.faction)
            if not politics.weaken(state, target, 1, by=raider if raider and raider.alive else None) \
                    and raider and raider.alive and region != target.home and len(target.regions) > 1 \
                    and rng.random() < 0.4:
                politics.take(h, raider, region)
                politics.news(state, "take", near=(region,), a=raider.name, b=target.name,
                              region=state.data.regions[region]["name"])
        else:
            _news(state, "raid_lost", region, a=squad_name(state, sq), faction=target.name)
            kill_members(state, sq, max(1, len(sq.alive()) * 2 // 3), rng, region)
        sq.target = ""
        f = h.factions.get(sq.faction)
        sq.goal = f.home if f and f.alive else sq.goal
    elif sq.kind == "refugees" and rng.random() < 0.5:
        for m in sq.alive():
            m.alive = False                             # ở lại định cư, không đi nữa


def _weather_toll(state, sq: Squad, rng: random.Random) -> None:
    """Nhóm đi giữa thời tiết nguy hiểm: ai không có đồ bảo hộ thì có thể chết, xác nằm lại."""
    al, c = get(state), cfg(state)
    hz = weather_ai.hazard(state)
    for i, m in enumerate(sq.members):
        if not m.alive or weather_ai.kind_protected(state, m.kind) or rng.random() >= c["weather_risk"]:
            continue
        if i == 0 and len(sq.alive()) > 1:
            continue                                   # chỉ huy giữ mình kỹ hơn, lo cho cả nhóm trước
        m.alive = False
        al.bodies.append(Body(m.kind, m.name, sq.region, today(state)))
        if sq.faction:
            politics.faction_losses(state, sq.faction, 1, c["squad_losses_per_strength"])
        _news(state, "weather_dead", sq.region, name=m.name, a=squad_name(state, sq), cause=hz["cause"])


def _scavenge_bodies(state, rng: random.Random) -> None:
    """Nhóm hay nhặt nhạnh đi ngang vùng có xác: lục đồ (bạn tới sau thì chỉ còn xác trơ)."""
    al = get(state)
    who = state.data.living["scavenge"]["who"]
    day = today(state)
    al.bodies = [b for b in al.bodies if day - b.day <= cfg(state)["bodies_days"]]
    for b in al.bodies:
        if b.looted or b.region == state.region_id:
            continue
        sq = next((s for s in al.squads if s.region == b.region and s.alive() and s.kind in who), None)
        if sq is not None and rng.random() < 0.5:
            b.looted = True
            _news(state, "looted", b.region, a=squad_name(state, sq))


def spawn_convoy(state, b, to, cargo, rng: random.Random, crew=None) -> Squad | None:
    """Đoàn xe của người chơi chở hàng từ cơ sở `b` tới cơ sở `to` (business.py). `crew`: người
    làm thuê áp tải (workers.py) đi theo đoàn; không có thì thuê người dọc đường như cũ."""
    al = get(state)
    al.counter += 1
    k = cfg(state)["kinds"]["company"]
    members = []
    if crew:
        members = [Member(w.kind if w.kind in state.data.enemies else "thuong_lai", w.name, w.sex) for w in crew]
    for _ in range(0 if crew else rng.randint(*k["size"])):
        members += _member_names(state, rng.choice(k["members"]), 1, rng)
    sq = Squad(f"s{al.counter}", "company", "", b.region, to.region, members, born_day=today(state))
    sq.cargo, sq.deliver_to = Counter(cargo), to.id
    sq.cargo[state.data.economy["squads"]["food"]] += len(members) * 2
    if b.region == to.region:
        from game import business
        business.deliver(state, sq, to.id)
        return None
    al.squads.append(sq)
    if b.region == state.region_id:
        materialize(state, sq)
    return sq


def _bounty(state, rng: random.Random) -> None:
    """Hạng cao mà có phe thù bạn: phe đó cử toán truy sát lần theo bạn."""
    from game import ranking
    c = cfg(state)
    if not state.region_id or ranking.player_rank(state) > c["bounty_rank"] or rng.random() >= c["bounty_chance"]:
        return
    h = state.world.history
    hunters = {s.faction for s in get(state).squads if s.kind == "bounty" and s.alive()}
    foes = [f for f in sorted(h.alive(), key=lambda f: f.id) if state.faction_hostile(f.id) and f.id not in hunters]
    if not foes:
        return
    f = rng.choice(foes)
    far = [r for r in f.regions if r != state.region_id]
    sq = spawn(state, "bounty", rng, f.id, rng.choice(far) if far else "")
    if sq is not None:
        sq.goal = state.region_id
        _news(state, "bounty", sq.region, big=True, faction=f.name, a=squad_name(state, sq))


# --- trên bản đồ vùng đang đứng ------------------------------------------------------------------

def _edge_cells(state, direction: tuple[int, int]) -> list:
    cache = _cache(state).setdefault("edge", {})
    key = (state.region_id, direction, len(state.zone_cells))
    if key not in cache:
        cache[key] = _scan_edge(state, direction)
    return cache[key]


def _flow(state, direction: tuple[int, int]) -> dict:
    """Khoảng cách tới mép bản đồ theo hướng `direction` (để rời vùng)."""
    return flow_field(state, ("edge", direction), lambda: _edge_cells(state, direction))


def flow_field(state, key, sources) -> dict:
    """Khoảng cách (số bước) từ mỗi ô của vùng tới tập ô đích `sources()` (gọi khi chưa có
    trong đệm): BFS một lần từ mọi ô đích, lưu đệm theo vùng + `key`. Dùng cho rời vùng, tìm chỗ
    trú, vào quán: người chỉ cần bước sang ô kề có số nhỏ hơn (`step_down`)."""
    from collections import deque
    cache = _cache(state).setdefault("flow", {})
    full = (state.region_id, key, len(state.zone_cells))
    if full in cache:
        return cache[full]
    dist = {p: 0 for p in sources()}
    queue = deque(dist)
    while queue:
        x, y = queue.popleft()
        d = dist[(x, y)] + 1
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = (x + dx, y + dy)
                if n not in dist and n in state.zone_cells and state.map.walkable(*n):
                    dist[n] = d
                    queue.append(n)
    cache[full] = dist
    return dist


def step_down(state, e, flow: dict) -> bool:
    """Bước sang ô kề gần đích hơn theo `flow`. False nếu đã tới đích hoặc không có đường."""
    here = flow.get(e.pos)
    if not here:
        return False
    if e in state.immobilized:
        return True
    busy = {a.pos for a in state.actors if a.active and a is not e}
    options = sorted((flow[n], n) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                     for n in [(e.x + dx, e.y + dy)] if n in flow and flow[n] < here and n not in busy)
    if options:
        e.x, e.y = options[0][1]
    return True


def _scan_edge(state, direction: tuple[int, int]) -> list:
    w, hgt = state.map.width, state.map.height
    dx, dy = direction
    cells = []
    for p in state.zone_cells:
        x, y = p
        if (dx > 0 and x >= w - 2) or (dx < 0 and x <= 1) or (dy > 0 and y >= hgt - 2) or (dy < 0 and y <= 1):
            cells.append(p)
    return sorted(cells)


def _direction(state, a: str, b: str) -> tuple[int, int]:
    ra, rb = state.data.regions[a], state.data.regions[b]
    sx = (rb["x"] > ra["x"]) - (rb["x"] < ra["x"])
    sy = (rb["y"] > ra["y"]) - (rb["y"] < ra["y"])
    return (sx, 0) if sx else (0, sy)


def materialize(state, sq: Squad, from_edge: bool = False) -> list:
    """Dựng nhóm thành actor trong vùng đang đứng."""
    from game.overworld import place_group
    if not state.zone_cells or present(state, sq):
        return []
    rng = random.Random(f"{state.world.seed}:{sq.id}:{state.turn}:enter")
    occupied = {a.pos for a in state.actors if a.active}
    from game import tavern
    if from_edge and sq.came_from:
        candidates = [p for p in _edge_cells(state, _direction(state, state.region_id, sq.came_from))
                      if p not in state.visible]
    elif sq.status == "rest" and tavern.choose_patrons(state, sq, rng):
        candidates = [p for p in tavern.cells(state) if p not in occupied]
    else:
        candidates = []
    if not candidates:
        candidates = sorted(p for p in state.zone_cells if distance(p, state.player.pos) >= 10 and p not in state.visible)
    candidates = candidates or sorted(state.zone_cells)
    live = [(i, m) for i, m in enumerate(sq.members) if m.alive]
    spots = place_group(len(live), candidates, state.zone_cells, occupied, rng)
    group = state.new_group()
    k = kind_def(state, sq)
    made = []
    for i, ((slot, m), pos) in enumerate(zip(live, spots)):
        e = state._make_enemy(m.kind, *pos)
        e.character.name = m.name
        if "human" in e.tags:
            e.character.sex = m.sex
        e.named = True
        e.squad, e.squad_slot, e.faction, e.group = sq.id, slot, sq.faction, group
        e.attitude = "neutral" if k.get("attitude") == "neutral" else ""
        if i == 0 and len(live) > 1:
            state.make_important(e)
        if m.health >= 0:
            e.character.health = max(1, min(m.health, e.character.health_max))
        if sq.kind == "bounty":
            e.last_seen_player = state.player.pos      # toán truy sát biết bạn ở đâu
        state.enemies.append(e)
        made.append(e)
    return made


def arrive(state, sq: Squad) -> None:
    """Nhóm vừa đi vào vùng người chơi đang đứng: hiện ra từ mép phía họ tới."""
    from game.overworld import direction_name
    made = materialize(state, sq, from_edge=True)
    if made:
        hint = cfg(state)["arrive_hint"].format(dir=direction_name(state.player.pos, made[0].pos),
                                                squad=squad_name(state, sq))
        state.log(hint)


def enter_zone(state) -> None:
    """Người chơi vào vùng: nhóm đang ở vùng này hiện ra (ngoài tầm nhìn)."""
    al = get(state)
    if al is None or not state.zone_cells:
        return
    for sq in sorted(al.squads, key=lambda s: s.id):
        if sq.region == state.region_id and sq.alive():
            materialize(state, sq)
    place_bodies(state)


def place_bodies(state) -> None:
    """Xác người chết ngoài màn hình ở vùng này hiện ra (chưa ai lục thì còn đồ trên người)."""
    al = get(state)
    here = [b for b in al.bodies if b.region == state.region_id]
    if not here or not state.zone_cells:
        return
    rng = random.Random(f"{state.world.seed}:{state.region_id}:bodies:{today(state)}")
    for b in here:
        cells = state.free_cells(min_dist=6, hidden=True)
        if not cells:
            break
        e = state._make_enemy(b.kind, *rng.choice(cells))
        e.character.name, e.named = b.name, True
        e.character.dead = True
        e.character.health = 0
        state.enemies.append(e)
        if not b.looted:
            state._enemy_died(e)                        # rơi đồ trên người như mọi cái xác
        al.bodies.remove(b)


def leave_zone(state) -> None:
    """Người chơi rời vùng: nhóm trên bản đồ trở lại sống ngoài màn hình (giữ số người, máu)."""
    al = get(state)
    if al is None:
        return
    for e in list(state.enemies):
        if not e.squad:
            continue
        sq = squad_by_id(state, e.squad)
        if sq is None:
            continue
        m = sq.members[e.squad_slot] if 0 <= e.squad_slot < len(sq.members) else None
        if e.active and m is not None:
            m.health = e.character.health
            state.enemies.remove(e)
        elif m is not None and (e.dying or not e.active):
            m.alive = False


def squad_step(state, e) -> bool:
    """Người của nhóm không có việc gì gấp: đi về phía mép bản đồ hướng tới đích, tới mép thì rời
    vùng. Nghỉ thì đi loanh quanh. True nếu đã xử lý lượt này."""
    sq = squad_by_id(state, e.squad)
    if sq is None or not state.world:
        return False
    if sq.status == "rest" or sq.goal == state.region_id:
        rng = random.Random(f"{state.world.seed}:{sq.id}:{state.turn}:rest")
        if rng.random() < 0.01 and not weather_ai.level(state):     # nghỉ đủ, trời tạnh: lên đường
            if sq.goal == state.region_id:
                sq.goal = choose_goal(state, sq, rng)
            sq.status, sq.at_tavern = "travel", False
            return True
        if sq.at_tavern:
            from game import tavern
            return tavern.patron_step(state, e)
        return False                                     # đi loanh quanh như cũ
    nxt = step_toward(state, state.region_id, sq.goal, random.Random(f"{sq.id}:{sq.goal}"))
    if nxt == state.region_id:
        return False
    flow = _flow(state, _direction(state, state.region_id, nxt))
    here = flow.get(e.pos)
    if here is None:
        return False                                     # đứng chỗ không có đường ra mép: đi loanh quanh
    if here == 0:
        _leave(state, e, sq, nxt)
        return True
    return step_down(state, e, flow)


def _leave(state, e, sq: Squad, nxt: str) -> None:
    m = sq.members[e.squad_slot] if 0 <= e.squad_slot < len(sq.members) else None
    if m is not None:
        m.health = e.character.health
    e.energy = -10 ** 9                                 # đã rời vùng: hết lượt (con nhanh đi 2 bước/lượt)
    if e in state.enemies:
        state.enemies.remove(e)
    if state.target is e:
        state.target = None
    if not present(state, sq):
        for x in [x for x in state.enemies if x.squad == sq.id and x.dying]:
            if 0 <= x.squad_slot < len(sq.members):
                sq.members[x.squad_slot].alive = False
        sq.came_from, sq.region = state.region_id, nxt


def actor_died(state, e) -> None:
    sq = squad_by_id(state, getattr(e, "squad", ""))
    if sq is not None and 0 <= e.squad_slot < len(sq.members):
        sq.members[e.squad_slot].alive = False


def scatter(state, sq: Squad) -> None:
    """Mất chỉ huy ngay trước mặt người chơi: cả nhóm tan tác, bỏ chạy khỏi vùng."""
    sq.status, sq.goal = "travel", sq.came_from or sq.goal
    for e in present(state, sq):
        e.last_seen_player = None
        if e.attitude == "":
            e.attitude = "neutral"                      # mất tinh thần, không còn muốn đánh
