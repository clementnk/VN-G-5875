"""Khu dân cư trong vùng (data/camps.json): người buôn, dân thường, lính an ninh.

- Sinh vùng (`plan_camp`, gọi từ overworld.build_zone bằng RNG riêng): vùng càng ít nguy
  hiểm càng hay có xóm (`chance_by_danger`). Xóm là các ô đi được trong bán kính `radius`
  quanh một tâm, xa ô xuất phát và xa các nhóm kẻ địch ban đầu.
- Người buôn (`nguoi_buon`): đứng cố định ở sạp (`post`), mua bán bằng quan tiền (nút Mua bán).
  Thấy nguy hiểm thì bỏ sạp chạy; yên được `calm_turns` lượt thì quay về sạp.
- Dân thường (`dan_cu`): đi loanh quanh trong xóm; có báo động thì bỏ chạy, trừ người gan
  dạ (`brave_chance`) thì xông ra đánh.
- Lính an ninh (`linh_an_ninh`): đứng gác; có báo động thì xông ra đánh kẻ thù.
- Quán rượu (living.json `tavern`, có ở phần lớn các xóm): nhân viên quán đứng quầy như người
  buôn; nói chuyện thì mở bảng nhiệm vụ (tavern.py).
- Kẻ thù chung (`is_threat`): kẻ thù địch không thuộc phe nào (thú, quái, máy, người hoá
  dại, cướp vô chủ), hoặc chính người chơi và đồng đội nếu đã đánh người trong xóm
  (`Camp.angry`). Kẻ thù chung vào xóm (trong bán kính + `alarm_margin`) thì cả xóm báo
  động; kẻ thù chung cũng đánh người trong xóm (`prey_for`).
"""

from __future__ import annotations

from game.items import take as take_supply

import random
from dataclasses import dataclass, field

from game import sex as sex_mod
from game.eras import has
from game.world_map import Point, distance, has_los, next_step

MERCHANT, RESIDENT, GUARD, TAVERN = "merchant", "resident", "guard", "tavern"
KIND_OF = {MERCHANT: "nguoi_buon", RESIDENT: "dan_cu", GUARD: "linh_an_ninh", TAVERN: "dan_cu"}
STATIONARY = (MERCHANT, GUARD, TAVERN)        # đứng yên ở chỗ của mình khi không có chuyện


@dataclass
class CampPlan:
    """Khu dân cư lúc sinh vùng: tên, tâm, bán kính, và ai đứng ở đâu."""
    name: str
    center: Point
    radius: int
    members: list[dict] = field(default_factory=list)   # {role, pos, shop, sex, brave, seed}
    tavern: str = ""                                    # tên quán rượu ("" = xóm không có quán)


@dataclass
class Camp:
    """Khu dân cư đang có trong ván (GameState.camps, theo id vùng)."""
    region: str
    name: str
    center: Point
    radius: int
    angry: bool = False          # người chơi đã đánh người trong xóm: cả xóm coi là kẻ thù
    alarmed: bool = False
    last_threat: int = -10**9    # lượt gần nhất còn thấy kẻ thù chung trong xóm
    tavern: str = ""             # tên quán rượu trong xóm (tavern.py)
    tavern_pos: tuple | None = None  # quầy của quán (chỗ nhân viên đứng); quanh đó là phòng có mái

    def contains(self, p: Point, margin: int = 0) -> bool:
        return distance(p, self.center) <= self.radius + margin


def cfg(data) -> dict:
    return data.camps


# --- sinh vùng ---------------------------------------------------------------------------

def plan_camp(data, seed: int, region: dict, cells: set[Point], start: Point, taken: set[Point],
              busy: set[Point]) -> CampPlan | None:
    """Khu dân cư của vùng (hoặc None). Cố định theo seed + vùng, không dùng RNG của vùng."""
    c = cfg(data)
    rng = random.Random(f"{seed}:{region['id']}:camp")
    chances = c["chance_by_danger"]
    if rng.random() >= chances[min(region["danger"], len(chances) - 1)]:
        return None
    radius = rng.randint(*c["radius"])
    gap = radius + c["alarm_margin"] + 2
    options = [p for p in sorted(cells)
               if distance(p, start) >= c["start_gap"] and all(distance(p, t) > gap for t in taken if t != start)]
    rng.shuffle(options)
    for center in options[:60]:
        area = sorted(p for p in cells if distance(p, center) <= radius and p not in busy and p != start)
        if len(area) < c["min_cells"]:
            continue
        name = f"{rng.choice(c['names'])} {region['name']}"
        plan = CampPlan(name, center, radius)
        free = list(area)
        rng.shuffle(free)
        shops = list(c["shops"])
        rng.shuffle(shops)
        for role, key in ((MERCHANT, "merchants"), (GUARD, "guards"), (RESIDENT, "residents")):
            for i in range(rng.randint(*c[key])):
                if not free:
                    break
                plan.members.append({"role": role, "pos": free.pop(), "shop": shops[i % len(shops)] if role == MERCHANT else "",
                                     "sex": sex_mod.random_sex(rng),
                                     "brave": role == RESIDENT and rng.random() < c["brave_chance"],
                                     "seed": rng.randrange(10**9)})
        _plan_tavern(data, seed, region, plan, free)
        return plan
    return None


def _plan_tavern(data, seed: int, region: dict, plan: CampPlan, free: list) -> None:
    """Quán rượu của xóm (RNG riêng: không làm đổi người trong các xóm có sẵn)."""
    t = data.living["tavern"]
    rng = random.Random(f"{seed}:{region['id']}:tavern")
    if not free or rng.random() >= t["chance"]:
        return
    plan.tavern = rng.choice(t["names"]).format(region=region["name"])
    plan.members.append({"role": TAVERN, "pos": free.pop(), "shop": "", "sex": sex_mod.random_sex(rng),
                         "brave": False, "seed": rng.randrange(10**9), "tavern": plan.tavern})


def _build_tavern(state, camp: Camp, pos) -> None:
    """Phòng quán quanh quầy: các ô đi được trong bán kính `room` thành sàn có mái (chỗ ngồi, chỗ trú mưa)."""
    from game.world_map import Tile
    camp.tavern_pos = pos
    room = state.data.living["tavern"]["room"]
    floor = Tile.from_data(state.data.tiles["indoor"])
    for p in state.zone_cells:
        if distance(p, pos) <= room and state.map.walkable(*p) and not state.map.tile(*p).roof:
            state.map.set_tile(*p, floor)


def person_name(data, role: str, shop: str, sex: str, rng: random.Random, tavern: str = "",
                guard_title: str = "") -> str:
    c = cfg(data)
    given = rng.choice(data.sex["sexes"][sex]["given"])
    if role == TAVERN:
        return f"{data.living['tavern']['staff'][sex]} {given} ({tavern})"
    if role == GUARD:
        return f"{guard_title or c['guard_title']} {given}"
    title = c["titles"][sex]
    if role == MERCHANT:
        return f"{title} {given} bán {c['shops'][shop]['name']}"
    return f"{title} {given}"


def spawn_camp(state, plan: CampPlan | None, region_id: str) -> list:
    """Dựng người trong xóm thành actor (thêm vào state.enemies) và ghi Camp vào state.camps."""
    if plan is None:
        return []
    camps = state.camps_map()
    camps[region_id] = Camp(region_id, plan.name, plan.center, plan.radius, tavern=getattr(plan, "tavern", ""))
    group = state.new_group()
    made = []
    for m in plan.members:
        rng = random.Random(m["seed"])
        e = state._make_enemy(KIND_OF[m["role"]], *m["pos"])
        e.character.sex = m["sex"]
        from game import crime
        title = crime.guard_title(state, region_id) if getattr(state, "world", None) else ""
        e.character.name = person_name(state.data, m["role"], m["shop"], m["sex"], rng, m.get("tavern", ""),
                                       title[:1].upper() + title[1:])     # lính lệ, tuần đinh, tự vệ... theo thời kỳ
        e.camp, e.role, e.brave, e.post, e.group = region_id, m["role"], m["brave"], m["pos"], group
        e.attitude = "neutral"
        if m["role"] == MERCHANT:
            e.shop = m["shop"]
            restock(state, e, rng)
        if m["role"] == TAVERN:
            _build_tavern(state, camps[region_id], m["pos"])
        state._assign_faction(e)
        state.enemies.append(e)
        made.append(e)
    return made


# --- ai là kẻ thù của xóm -------------------------------------------------------------------

def camp_of(state, actor) -> Camp | None:
    cid = getattr(actor, "camp", "")
    return state.camps_map().get(cid) if cid else None


def here(state) -> Camp | None:
    """Khu dân cư của vùng đang đứng (nếu có)."""
    return state.camps_map().get(state.region_id)


def is_threat(state, camp: Camp, x) -> bool:
    if not x.active or getattr(x, "camp", "") == camp.region:
        return False
    if x.is_player or x in state.allies:
        return camp.angry
    if not state.hostile(x):
        return False
    return not x.faction or "human" not in x.tags or "feral" in x.tags


def threats(state, camp: Camp, margin: int | None = None) -> list:
    m = cfg(state.data)["alarm_margin"] if margin is None else margin
    return [x for x in state.actors if is_threat(state, camp, x) and camp.contains(x.pos, m)]


def members(state, camp: Camp) -> list:
    return [e for e in state.enemies if getattr(e, "camp", "") == camp.region and e.active]


def _say(state, e, key: str, **kw) -> None:
    lines = cfg(state.data)["lines"][key]
    text = random.Random(f"{e.name}:{state.turn}:{key}").choice(lines).format(**kw)
    text = text[:1].upper() + text[1:]
    if e.pos in state.visible or distance(e.pos, state.player.pos) <= 12:
        state.log(f"{e.name}: \"{text}\"")


def threat_name(x) -> str:
    """Tên kẻ thù trong câu la của dân (chữ thường đầu câu: "có chó dại")."""
    return "người lạ" if x.is_player else x.name[:1].lower() + x.name[1:]


def camp_turn(state) -> None:
    """Đầu mỗi lượt: xóm của vùng này có kẻ thù chung vào thì báo động, đi hết thì yên lại."""
    camp = here(state)
    if camp is None:
        return
    found = threats(state, camp)
    if found:
        camp.last_threat = state.turn
        if not camp.alarmed:
            camp.alarmed = True
            people = members(state, camp)
            if people:
                who = min(people, key=lambda e: distance(e.pos, found[0].pos))
                _say(state, who, "angry" if found[0].is_player or found[0] in state.allies else "alarm",
                     threat=threat_name(found[0]))
            for e in people:
                e.shouted = False
    elif camp.alarmed and state.turn - camp.last_threat >= cfg(state.data)["calm_turns"]:
        camp.alarmed = False
        people = members(state, camp)
        if people:
            _say(state, people[0], "calm")


# --- lượt của người trong xóm ---------------------------------------------------------------

def _step(state, e, goal: Point) -> bool:
    blocked = {a.pos for a in state.actors if a.active and a is not e}
    step = next_step(state.map, e.pos, goal, blocked)
    if step is not None and state.active_actor_at(*step) is None and state.map.walkable(*step):
        e.x, e.y = step
        return True
    return False


def _flee(state, e, danger: list) -> bool:
    """Bước tới ô xa kẻ thù nhất (tính kẻ gần nhất). Trả về False nếu bị dồn vào góc."""
    def score(p):
        return min(distance(p, d.pos) for d in danger)
    best, best_score = None, score(e.pos)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            p = (e.x + dx, e.y + dy)
            if (dx or dy) and state.map.walkable(*p) and state.active_actor_at(*p) is None and score(p) > best_score:
                best, best_score = p, score(p)
    if best is None:
        return False
    e.x, e.y = best
    return True


def _fight(state, e, target) -> None:
    option = state.attack_option(e, target)
    if option is not None:
        state.attack(e, target, *option)
    elif e not in state.immobilized:
        _step(state, e, target.pos)


def fighter(e) -> bool:
    return getattr(e, "role", "") == GUARD or getattr(e, "brave", False)


def member_turn(state, e) -> None:
    """Một người trong xóm hành động: chạy, đánh, hoặc về chỗ cũ."""
    camp = camp_of(state, e)
    if camp is None:
        return
    sight = state.enemy_sight_radius()
    seen = [x for x in state.actors if (is_threat(state, camp, x) or (x.is_player and getattr(e, "grudge", False)))
            and x.active and distance(e.pos, x.pos) <= sight and has_los(state.map, e.pos, x.pos)]
    danger = seen or (threats(state, camp) if camp.alarmed else [])
    c = cfg(state.data)
    if danger:
        e.panic = c["calm_turns"]
        nearest = min(danger, key=lambda x: distance(e.pos, x.pos))
        if fighter(e):
            if not getattr(e, "shouted", False):
                e.shouted = True
                _say(state, e, "guard_fight" if e.role == GUARD else "brave_fight", threat=threat_name(nearest))
            _fight(state, e, nearest)
            return
        if e.role == MERCHANT and not getattr(e, "shouted", False):
            e.shouted = True
            _say(state, e, "merchant_flee")
        if e in state.immobilized:
            return
        if not _flee(state, e, danger) and distance(e.pos, nearest.pos) <= 1:
            _fight(state, e, nearest)            # bị dồn vào góc thì liều đánh lại
        return
    e.shouted = False
    if getattr(e, "panic", 0) > 0:               # vừa chạy thoát: núp thêm một lúc
        e.panic -= 1
        return
    from game import weather_ai
    if weather_ai.seek(state, e):                 # trời mưa bão: vào nhà trú
        return
    post = getattr(e, "post", None) or e.home
    if e.role in STATIONARY:
        if e.pos != post and e not in state.immobilized:
            _step(state, e, post)
        return
    if not camp.contains(e.pos):
        _step(state, e, post)
        return
    _wander_inside(state, e, camp)


def _wander_inside(state, e, camp: Camp) -> None:
    """Đi loanh quanh nhưng không ra khỏi xóm (thỉnh thoảng một bước, như GameState.wander)."""
    world = state.data.rules["world"]
    if e in state.immobilized or state.world_rng.random() >= world["wander_chance"]:
        return
    options = [(e.x + dx, e.y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
    options = [p for p in options if camp.contains(p) and state.map.walkable(*p) and state.active_actor_at(*p) is None]
    if options:
        e.x, e.y = state.world_rng.choice(options)


def prey_for(state, e, sight: int):
    """Kẻ thù chung đang thấy người trong xóm nào gần nhất (để đánh), None nếu không."""
    camp = here(state)
    if camp is None or getattr(e, "camp", "") or not is_threat(state, camp, e):
        return None
    prey = [m for m in members(state, camp)
            if distance(e.pos, m.pos) <= sight and has_los(state.map, e.pos, m.pos)]
    return min(prey, key=lambda m: distance(e.pos, m.pos)) if prey else None


def on_member_attacked(state, attacker, defender) -> None:
    """Người chơi hoặc đồng đội đánh người trong xóm: người bị đánh đánh trả (hay bỏ chạy). Lính
    canh tận mắt thấy thì cả xóm nổi giận ngay; không thì người thấy chạy đi báo lính canh (crime.py)."""
    camp = camp_of(state, defender)
    if camp is None or camp.angry or not (attacker.is_player or attacker in state.allies):
        return
    if not getattr(defender, "grudge", False):
        defender.grudge = True
        _say(state, defender, "angry")
    from game import crime
    from game.rumors import witnesses
    if is_guard_role(defender) or any(crime.is_guard(w) for w in witnesses(state, attacker.pos)):
        camp.angry = True
        camp.alarmed, camp.last_threat = True, state.turn
        state.log(f"Lính canh thấy hết! Cả {camp.name} coi bạn là kẻ thù!")
    elif attacker is not state.player:
        crime.commit(state, "attack_neutral", f"đánh {defender.name}", attacker.pos, victim=defender)


def is_guard_role(e) -> bool:
    return getattr(e, "role", "") == GUARD


# --- mua bán --------------------------------------------------------------------------------

def restock(state, e, rng: random.Random | None = None) -> None:
    """Hàng và tiền vốn của người buôn. Thế giới mở: bày đúng hàng chợ vùng đang có (economy.py),
    vốn là tiền của chợ; hàng không tự sinh ra. Bản đồ vẽ tay (không có chợ): bày ngẫu nhiên."""
    from game import economy
    c = cfg(state.data)
    day = state.climate.day if state.climate else 0
    m = economy.market(state, getattr(e, "camp", "") or state.region_id)
    if m is not None:
        e.stock = {iid: m.stock[iid] for iid in c["shops"][e.shop]["stock"] if m.stock.get(iid, 0) > 0
                   and has(state.data, "item", iid)}                      # chỉ bày hàng đã có ở năm này
        e.purse = int(m.cash)
    else:
        rng = rng or random.Random(f"{state.world.seed if state.world else 0}:{e.name}:{day}:stock")
        e.stock = {iid: n for iid, (lo, hi) in c["shops"][e.shop]["stock"].items()
                   if (n := rng.randint(lo, hi)) > 0 and has(state.data, "item", iid)}
        e.purse = rng.randint(*c["trade"]["purse"])
    e.stock_day = day


def _settle(state, e, iid: str, n: int, cash: int) -> None:
    """Một lần mua bán với người chơi đổi hàng và tiền của chợ, rồi mọi sạp trong xóm bày lại."""
    from game import economy
    m = economy.market(state, getattr(e, "camp", "") or state.region_id)
    if m is None:
        return
    m.stock[iid] += n
    if m.stock[iid] <= 0:
        del m.stock[iid]
    m.cash += cash
    for x in state.enemies:
        if getattr(x, "role", "") == MERCHANT and x.camp == e.camp and x.active:
            restock(state, x)


def new_day(state) -> None:
    for e in state.enemies:
        if getattr(e, "role", "") == MERCHANT and e.active:
            restock(state, e)


def market_price(state, e, iid: str) -> int:
    """Giá ở chợ của xóm người buôn (theo cung cầu); không có chợ thì giá gốc."""
    from game import economy
    if economy.market(state, getattr(e, "camp", "") or state.region_id) is None:
        return base_price(state, iid)
    return economy.price(state, iid, getattr(e, "camp", "") or state.region_id)


def base_price(state, iid: str) -> int:
    t = cfg(state.data)["trade"]
    if iid in t["item_prices"]:
        return t["item_prices"][iid]
    return t["kind_prices"][state.item_def(iid)["kind"]]


def discount(state, e) -> float:
    """Giảm giá theo Thuyết phục, cộng thêm nếu người buôn có thiện cảm (kể cả theo giới tính)."""
    from game import speech
    t = cfg(state.data)["trade"]
    d = t["persuade_discount"] * state.skill("persuade")
    d += max(0, speech.goodwill(state, e)) / 1000
    return min(t["max_discount"], d)


def buy_price(state, e, iid: str) -> int:
    return max(1, round(market_price(state, e, iid) * (1 - discount(state, e))))


def sell_price(state, e, iid: str) -> int:
    t = cfg(state.data)["trade"]
    return max(1, round(market_price(state, e, iid) * t["sell_ratio"] * (1 + discount(state, e))))


def can_trade(state, e) -> str | None:
    """Lý do không mua bán được với người này (None = được)."""
    camp = camp_of(state, e)
    if getattr(e, "role", "") != MERCHANT or not e.active:
        return "Người này không buôn bán."
    if camp and camp.angry:
        return f"{e.name} không bán cho kẻ đánh người trong xóm."
    if (camp and camp.alarmed) or getattr(e, "panic", 0) > 0:
        return f"{e.name} đang lo chạy, buôn bán gì lúc này!"
    if distance(e.pos, state.player.pos) > 2:
        return f"{e.name} ở xa quá."
    return None


def buy(state, e, iid: str, tendered: int | None = None) -> bool:
    from game import currency
    why = can_trade(state, e)
    if why:
        state.log(why)
        return False
    if e.stock.get(iid, 0) <= 0:
        state.log("Món đó hết rồi.")
        return False
    price = buy_price(state, e, iid)
    if state.scrap < price:
        state.log(f"Không đủ tiền (cần {currency.fmt(price)}).")
        return False
    paid = price if (tendered is None or tendered < price or state.scrap < tendered) else int(tendered)
    change, change_parts = currency.make_change(paid, price)
    state.scrap -= price
    e.purse += price
    take_supply(e.stock, iid)
    state.supplies[iid] += 1
    _settle(state, e, iid, -1, price)
    item_name = state.item_def(iid)["name"]
    if change > 0:
        state.last_change = (e, change, change_parts, state.turn, "change", paid)
        state.log(f"Bạn đưa {currency.fmt(paid)} mua {item_name} ({currency.fmt(price)}). "
                  f"{e.name} thối lại {currency.fmt(change)}!")
    else:
        state.log(f"Mua {item_name} giá {currency.fmt(price)}.")
    return True


def sell(state, e, iid: str) -> bool:
    from game import currency
    why = can_trade(state, e)
    if why:
        state.log(why)
        return False
    if state.supplies.get(iid, 0) <= 0:
        state.log("Bạn không có món đó.")
        return False
    price = sell_price(state, e, iid)
    if e.purse < price:
        state.log(f"{e.name} hết tiền vốn, không mua nổi.")
        return False
    e.purse -= price
    state.scrap += price
    take_supply(state.supplies, iid)
    e.stock[iid] = e.stock.get(iid, 0) + 1
    _settle(state, e, iid, 1, -price)
    state.last_change = (e, price, currency.breakdown(price), state.turn, "sell", 0)
    state.log(f"Bán {state.item_def(iid)['name']} nhận {currency.fmt(price)}.")
    return True
