"""Kinh tế thật (data/economy.json): chợ mỗi vùng, xưởng, tiêu thụ, ngân khố các phe.

Không có món hàng nào tự sinh ra. Mỗi vùng có một chợ (`Market`): dân số, tiền của dân và
người buôn (`cash`), hàng đang có (`stock`), mức thiếu hàng (`shortage`), trữ lượng phế tích
còn lại (`ruins`). Mỗi ngày (`new_day`):

1. Xưởng (`Facility`) làm việc: ruộng, vườn, ruộng muối, bãi săn lấy từ đất; bãi quan tiền đào
   phế tích (cạn dần, chỉ hồi chậm); xưởng chế biến mua nguyên liệu ngay ở chợ (thiếu thì nghỉ
   việc), làm theo công thức (economy.json hoặc workshop.json). Hàng làm ra bán buôn cho chợ
   (`wholesale` × giá), chợ hết tiền thì xưởng giữ hàng lại. Xưởng trả lương công nhân (tiền về
   lại dân). Phe giữ vùng thu thuế (`tax`) trên tiền bán hàng; xưởng của phe nộp lãi cho phe.
2. Dân tiêu thụ (`consumption` × dân số): mua ở cửa hàng của người chơi trước nếu có
   (business.py), rồi ở chợ. Thiếu thì ghi vào `shortage`; thiếu gạo lâu thì dân bỏ đi, đủ ăn
   thì dân đông dần.
3. Các phe nuôi quân ở vùng gốc (`faction_upkeep` × sức mạnh) bằng ngân khố (thuế, đất). Hết
   tiền mấy ngày liền thì yếu đi; giàu thì chiêu mộ thêm (politics.py).
4. Giá (`price`) theo cung cầu: hàng ít so với nhu cầu và đang thiếu thì đắt, ế thì rẻ.
5. Buôn gánh bán bưng (`peddlers`): giữa hai vùng kề nhau, món nào chênh giá gấp `ratio` thì vài
   món đi từ chợ rẻ sang chợ đắt (tiền đi ngược lại), hao hụt theo độ nguy hiểm đường đi.
Xưởng không làm khi hàng mình làm ra đã ế (`overstock_days` ngày nhu cầu). Lãi của xưởng dân
địa phương về lại tay dân; phe trả lương lính đồn trú ở mỗi vùng mình giữ (`garrison_wage`).

Hàng đi giữa các vùng chỉ nhờ người: đoàn buôn A-life mua chỗ rẻ bán chỗ đắt, nhóm nhặt rác
bán đồ nhặt được, thợ săn bán thịt, cướp tiêu thụ hàng cướp (alife.py, hàm `squad_*` ở đây),
và người chơi. Người buôn trong xóm (camps.py) bày bán đúng hàng đang có ở chợ.
Lưu trong `GameState.economy` (tạo khi cần). RNG riêng theo seed và ngày.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from dataclasses import dataclass, field

from game.climate import today
from game.loot import weighted_choice


@dataclass
class Facility:
    id: str
    kind: str
    region: str
    owner: str = ""                     # "" dân địa phương, id phe, hoặc "player" (business.py)
    cash: float = 0.0
    stock: Counter = field(default_factory=Counter)   # hàng làm ra chưa bán được
    made: int = 0                       # số món làm ra hôm qua
    idle: str = ""                      # vì sao hôm qua không làm được (thiếu nguyên liệu...)


@dataclass
class Market:
    region: str
    population: float
    cash: float
    stock: Counter = field(default_factory=Counter)
    shortage: dict = field(default_factory=dict)      # món -> mức thiếu (0..1, trung bình trượt)
    carry: dict = field(default_factory=dict)         # phần lẻ nhu cầu cộng dồn qua ngày
    ruins: int = 0
    sold: Counter = field(default_factory=Counter)    # dân mua hôm qua


@dataclass
class Economy:
    markets: dict = field(default_factory=dict)
    facilities: list = field(default_factory=list)
    treasury: dict = field(default_factory=dict)      # id phe -> tiền
    broke: dict = field(default_factory=dict)         # id phe -> số ngày liền hết tiền
    last_day: int = 0


def cfg(state) -> dict:
    return state.data.economy


def get(state) -> Economy | None:
    if not state.world:
        return None
    eco = state.__dict__.get("economy")
    if eco is None:
        eco = state.economy = _found(state)
    return eco


def market(state, region: str | None = None) -> Market | None:
    eco = get(state)
    return eco.markets.get(region or state.region_id) if eco else None


# --- dựng kinh tế lúc đầu ván ------------------------------------------------------------------

def _found(state) -> Economy:
    c = cfg(state)
    eco = Economy(last_day=today(state))
    h = state.world.history
    for rid in sorted(state.data.regions):
        reg = state.data.regions[rid]
        rng = random.Random(f"{state.world.seed}:economy:{rid}")
        pop = c["population_by_danger"][min(reg["danger"], len(c["population_by_danger"]) - 1)]
        m = Market(rid, float(pop), float(pop * c["start_cash_per_person"]),
                   ruins=c["ruins"].get(reg["biome"], 0))
        owner = h.owner(rid)
        for kind, f in sorted(c["facilities"].items()):
            if reg["biome"] not in f["biomes"]:
                continue
            for i in range(rng.randint(*f["count"])):
                eco.facilities.append(Facility(f"{rid}:{kind}:{i}", kind, rid, owner if rng.random() < 0.5 else "",
                                               cash=20.0))
        eco.markets[rid] = m
    # hàng tồn ban đầu: vài ngày sản lượng của chính vùng, cộng đồ lặt vặt dân để dành
    for f in eco.facilities:
        for iid, n in _nominal_outputs(state, f).items():
            eco.markets[f.region].stock[iid] += n * c["start_stock_days"]
    for m in eco.markets.values():
        for iid, rate in c["consumption"].items():
            m.stock[iid] += int(rate * m.population * c["start_stock_days"] / 2)
    for fid in h.factions:
        eco.treasury[fid] = float(c["faction_start_treasury"])
    return eco


def _nominal_outputs(state, f: Facility) -> Counter:
    d = cfg(state)["facilities"][f.kind]
    out = Counter(d.get("outputs", {}))
    for r in d.get("recipes", [])[:1]:
        out.update(r["outputs"])
    return out


# --- giá ----------------------------------------------------------------------------------------

def base_price(state, iid: str) -> int:
    from game import camps
    return camps.base_price(state, iid)


def wealth(state, m: Market, iid: str) -> float:
    """Hệ số mua sắm theo mức giàu của dân (tiền mỗi người so với lúc đầu): gạo, muối thì ai cũng
    ăn như nhau; hàng khác thì dân giàu mua nhiều, dân nghèo nhịn."""
    c = cfg(state)
    if iid in c["staples"]:
        return 1.0
    lo, hi = c["wealth_demand"]
    per_head = m.cash / max(1.0, m.population) / c["start_cash_per_person"]
    return max(lo, min(hi, per_head))


def daily_need(state, m: Market, iid: str) -> float:
    c = cfg(state)
    need = c["consumption"].get(iid, 0) * m.population * wealth(state, m, iid)
    upkeep = c["faction_upkeep"].get(iid, 0)
    if upkeep:
        owner = state.world.history.owner(m.region)
        if owner and state.world.history.factions[owner].home == m.region:
            need += upkeep * state.world.history.factions[owner].strength
    return need


def price(state, iid: str, region: str | None = None) -> int:
    """Giá bán lẻ ở chợ của vùng: theo hàng tồn so với nhu cầu và mức thiếu hàng."""
    c = cfg(state)
    m = market(state, region)
    base = base_price(state, iid)
    if m is None:
        return base
    target = max(c["base_target"], daily_need(state, m, iid) * c["target_days"])
    ratio = (target + 1) / (m.stock.get(iid, 0) + 1)
    mult = ratio ** c["elasticity"] * (1 + c["shortage_weight"] * m.shortage.get(iid, 0))
    return max(1, round(base * min(c["price_max"], max(c["price_min"], mult))))


# --- mua bán ở chợ (người chơi, nhóm A-life, xưởng) -----------------------------------------------------

def buy(state, region: str, iid: str, n: int, budget: float, discount: float = 0.0) -> tuple[int, float]:
    """Mua tối đa `n` món ở chợ với `budget` tiền. Trả về (số mua được, tiền đã trả)."""
    from game import business
    m = market(state, region)
    if m is None or n <= 0:
        return 0, 0.0
    got, paid = business.supply(state, region, iid, n, budget)      # cửa hàng của người chơi bán phần mình
    while got < n and m.stock.get(iid, 0) > 0:
        p = price(state, iid, region) * (1 - discount)
        if paid + p > budget:
            break
        m.stock[iid] -= 1
        m.cash += p
        got, paid = got + 1, paid + p
    if m.stock.get(iid, 0) <= 0:
        m.stock.pop(iid, None)
    return got, paid


def sell(state, region: str, iid: str, n: int, ratio: float = 1.0) -> tuple[int, float]:
    """Bán `n` món cho chợ ở `ratio` × giá (chợ hết tiền thì thôi). Trả về (số bán được, tiền nhận)."""
    m = market(state, region)
    if m is None or n <= 0:
        return 0, 0.0
    done, got = 0, 0.0
    while done < n:
        p = price(state, iid, region) * ratio
        if m.cash < p:
            break
        m.stock[iid] += 1
        m.cash -= p
        done, got = done + 1, got + p
    return done, got


# --- một ngày ----------------------------------------------------------------------------------------

def new_day(state) -> None:
    """Gọi khi qua ngày (climate_turn): chạy bù những ngày đã qua (đi nhanh, nghỉ lâu)."""
    eco = get(state)
    if eco is None:
        return
    day = today(state)
    for d in range(max(eco.last_day + 1, day - 30), day + 1):
        day_step(state, d)
    eco.last_day = day


def day_step(state, day: int) -> None:
    from game import business
    eco = get(state)
    c = cfg(state)
    rng = random.Random(f"{state.world.seed}:economy:day{day}")
    for m in eco.markets.values():
        m.sold = Counter()
    for f in eco.facilities:
        work(state, f, rng)
    business.day(state, rng)                        # cửa hàng, dịch vụ, xưởng, tuyến hàng của người chơi
    for m in sorted(eco.markets.values(), key=lambda m: m.region):
        _consume(state, m)
        _people(state, m)
        m.ruins = min(m.ruins + c["ruins"]["regrow"], c["ruins"].get(state.data.regions[m.region]["biome"], 0))
    _factions(state)
    every = cfg(state)["peddlers"].get("every_days", 1)
    if day % every == 0:                            # cả nước nhiều chợ: buôn gánh vài ngày một chuyến
        _peddlers(state, every)
    from game import trade
    trade.squads_day(state, rng)
    from game import camps
    for e in state.enemies:                         # người buôn trong xóm bày đúng hàng chợ đang có
        if getattr(e, "role", "") == camps.MERCHANT and e.active:
            camps.restock(state, e)


def work(state, f: Facility, rng: random.Random, buyer=None, can_buy=None) -> Counter:
    """Một ngày làm việc của xưởng. `buyer(iid, n) -> số có được`: lấy nguyên liệu (mặc định mua
    ở chợ bằng tiền của xưởng). Hàng làm ra bán buôn cho chợ (trừ xưởng của người chơi: vào kho).
    Trả về hàng làm ra."""
    c = cfg(state)
    d = c["facilities"][f.kind]
    m = market(state, f.region)
    made: Counter = Counter()
    take = buyer or (lambda iid, n: _facility_buy(state, f, iid, n))
    from game.eras import available, current_year
    if not available(d, current_year(state.data)):   # đồn điền cao su trước 1905...: chưa có
        f.idle, f.made = "chưa có ở thời này", 0
        return made
    if f.owner != "player" and _glut(state, m, d):
        f.idle, f.made = "hàng ế, tạm nghỉ", 0
        return made
    if "salvage" in d:
        biome = state.data.regions[f.region]["biome"]
        n = min(d["salvage"], m.ruins)
        m.ruins -= n
        yields = c["ruins"]["yields"].get(biome, {})
        for _ in range(n):
            iid = weighted_choice(sorted(yields.items()), rng, weight=lambda kv: kv[1])[0]
            if iid == "sach":
                iid = rng.choice(c["ruins"]["books"])
            made[iid] += 1
        f.idle = "" if n else "đồ cũ đã nhặt hết"
    elif "outputs" in d:
        inputs = d.get("inputs", {})
        ready = _can_make(state, m, {"inputs": inputs}, f, buyer, can_buy)        # đủ hết rồi mới mua, khỏi mua dở
        if ready and all(take(iid, n) >= n for iid, n in inputs.items()):
            made.update(d["outputs"])
            f.idle = ""
        else:
            f.idle = "thiếu nguyên liệu"
    else:
        recipes = d.get("recipes") or _workshop(state, d.get("workshop", ""))
        batches = 0
        for r in recipes:
            for _ in range(d["workers"] - batches):
                if not _can_make(state, m, r, f, buyer, can_buy):
                    break
                if not all(take(iid, n) >= n for iid, n in r["inputs"].items()):
                    break
                if r.get("scrap"):
                    f.cash -= r["scrap"]
                made.update(r["outputs"])
                batches += 1
        f.idle = "" if batches else "thiếu nguyên liệu"
    f.made = sum(made.values())
    wages = d["workers"] * c["wage"] if f.owner != "player" else 0    # xưởng của bạn: thợ là người làm thuê thật
    paid = min(wages, max(0.0, f.cash))
    f.cash -= paid
    m.cash += paid                                    # lương về tay dân
    if f.owner != "player":
        f.stock.update(made)
        _sell_output(state, f, m)
    return made


def _glut(state, m: Market, d: dict) -> bool:
    """Mọi món xưởng làm ra đều đang ế ở chợ (quá `overstock_days` ngày nhu cầu)."""
    c = cfg(state)
    if "salvage" in d:
        outs = [i for i in c["ruins"]["yields"].get(state.data.regions[m.region]["biome"], {}) if i != "sach"]
    else:
        outs = list(d.get("outputs", {})) + [i for r in d.get("recipes", []) for i in r["outputs"]]
    if not outs:
        return False
    cap = sum(max(c["base_target"], daily_need(state, m, i)) * c["overstock_days"] for i in set(outs))
    return sum(m.stock.get(i, 0) for i in set(outs)) >= cap


def _workshop(state, which: str) -> list:
    """Công thức của xưởng lấy từ workshop.json (nạp đạn / rèn dụng cụ): không chép lại công thức."""
    if not which:
        return []
    kind = "ammo" if which == "ammo" else "tool"
    return [{"inputs": r["needs"], "outputs": {r["item"]: r["count"]}, "scrap": r.get("scrap", 0)}
            for r in state.data.workshop["recipes"] if state.data.items[r["item"]]["kind"] == kind]


def _can_make(state, m: Market, r: dict, f: Facility, buyer, can_buy=None) -> bool:
    if r.get("scrap", 0) > f.cash:
        return False
    if buyer is not None:
        return True if can_buy is None else bool(can_buy(r))    # người chơi: kiểm tra kho + chợ trước khi mua
    cost = sum(price(state, iid, m.region) * n for iid, n in r["inputs"].items())
    return all(m.stock.get(iid, 0) >= n for iid, n in r["inputs"].items()) and cost <= f.cash


def _facility_buy(state, f: Facility, iid: str, n: int) -> int:
    got, paid = buy(state, f.region, iid, n, f.cash)
    f.cash -= paid
    return got


def _sell_output(state, f: Facility, m: Market) -> None:
    c = cfg(state)
    h = state.world.history
    owner = h.owner(f.region)
    for iid in sorted(f.stock):
        n, got = sell(state, f.region, iid, f.stock[iid], c["wholesale"])
        f.stock[iid] -= n
        if f.stock[iid] <= 0:
            del f.stock[iid]
        tax = got * c["tax"] if owner else 0.0
        f.cash += got - tax
        if owner:
            eco = get(state)
            eco.treasury[owner] = eco.treasury.get(owner, 0.0) + tax
    keep = c["facility_reserve"]
    if f.cash > keep:
        if f.owner and f.owner in h.factions and h.factions[f.owner].alive:   # xưởng của phe nộp lãi
            eco = get(state)
            eco.treasury[f.owner] = eco.treasury.get(f.owner, 0.0) + (f.cash - keep)
        else:
            m.cash += f.cash - keep                     # xưởng của dân: lãi về tay chủ xưởng trong vùng
        f.cash = float(keep)


def _consume(state, m: Market) -> None:
    from game import business
    c = cfg(state)
    for iid, rate in sorted(c["consumption"].items()):
        want = rate * m.population * wealth(state, m, iid) + m.carry.get(iid, 0.0)
        need = int(want)
        m.carry[iid] = want - need
        if need <= 0:
            continue
        got = business.serve(state, m, iid, need)      # cửa hàng của người chơi bán trước
        here = min(need - got, m.stock.get(iid, 0))
        if here:
            m.stock[iid] -= here
        got += here
        m.sold[iid] += got
        miss = (need - got) / need
        m.shortage[iid] = 0.7 * m.shortage.get(iid, 0.0) + 0.3 * miss


def _people(state, m: Market) -> None:
    """Thiếu gạo lâu thì dân bỏ đi nơi khác; đủ ăn thì dân đông dần (tới gấp rưỡi ban đầu)."""
    c = cfg(state)
    reg = state.data.regions[m.region]
    base = c["population_by_danger"][min(reg["danger"], len(c["population_by_danger"]) - 1)]
    if m.shortage.get("gao", 0) > 0.5 and m.population > 2:
        from game import regions
        eco = get(state)
        fed = [r for r in regions.neighbors(state.data, m.region) if eco.markets[r].shortage.get("gao", 0) < 0.3]
        leave = m.population * 0.02
        m.population -= leave
        if fed:                                     # chạy sang vùng còn gạo, mang theo ít tiền
            dest = eco.markets[min(fed, key=lambda r: (eco.markets[r].shortage.get("gao", 0), r))]
            dest.population += leave
            moved = m.cash * leave / (m.population + leave)
            m.cash -= moved
            dest.cash += moved
    elif m.shortage.get("gao", 0) < 0.1:
        m.population = min(base * 1.5, m.population * 1.002)


def _factions(state) -> None:
    from game import politics
    c = cfg(state)
    eco = get(state)
    h = state.world.history
    for f in sorted(h.alive(), key=lambda f: f.id):
        t = eco.treasury.get(f.id, float(c["faction_start_treasury"]))
        home = f.home if f.home in f.regions else (f.regions[0] if f.regions else "")
        short = False
        if home:
            for iid, rate in sorted(c["faction_upkeep"].items()):
                need = math.ceil(rate * f.strength)
                got, paid = buy(state, home, iid, need, max(0.0, t))
                t -= paid
                short = short or got < need
        for r in sorted(f.regions):                   # lính đồn trú tiêu tiền lương ở chợ vùng đó
            pay = min(max(0.0, t), c["garrison_wage"])
            t -= pay
            eco.markets[r].cash += pay
        t -= _spend(state, f, t - c["treasury_reserve"], c["spend_rate"])
        eco.treasury[f.id] = t
        if t < 0 or short:
            eco.broke[f.id] = eco.broke.get(f.id, 0) + 1
            if eco.broke[f.id] >= c["broke_days"]:
                eco.broke[f.id] = 0
                politics.chronicle(state, "broke", f"{f.name} cạn tiền, thiếu lương thực, quân lính bỏ đi.",
                                   near=(f.home,))
                politics.weaken(state, f, 1)
        else:
            eco.broke[f.id] = 0
            if t > c["rich_treasury"]:
                eco.treasury[f.id] = t - _spend(state, f, c["rich_treasury"] / 2, 1.0)   # tiền chiêu mộ trả cho dân
                politics.support(state, f, politics.cfg(state)["quests_per_strength"])   # chiêu mộ thêm quân


def _spend(state, f, amount: float, rate: float) -> float:
    """Phe chi tiền ra các vùng mình giữ (lương, công việc, mua sắm), chia theo dân số. Trả về số đã chi."""
    eco = get(state)
    pay = max(0.0, amount) * rate
    if pay <= 0 or not f.regions:
        return 0.0
    people = sum(eco.markets[r].population for r in f.regions) or 1.0
    for r in sorted(f.regions):
        eco.markets[r].cash += pay * eco.markets[r].population / people
    return pay


def _peddlers(state, trips: int = 1) -> None:
    """Buôn gánh giữa hai vùng kề nhau: hàng từ chợ rẻ sang chợ đắt, tiền đi ngược lại.
    `trips`: số ngày gộp lại (mỗi chuyến chở gấp chừng ấy lần)."""
    from game import regions
    c = cfg(state)["peddlers"]
    eco = get(state)
    h = state.world.history
    # giá đầu ngày của mỗi chợ (cả nước 61 vùng: tính lại giá sau từng chuyến buôn quá chậm)
    prices = {(r, iid): price(state, iid, r) for r, m in eco.markets.items() for iid in m.stock}
    owners = {r: h.owner(r) for r in eco.markets}
    for a in sorted(eco.markets):
        for b in regions.neighbors(state.data, a):
            if b <= a:
                continue
            oa, ob = owners.get(a), owners.get(b)
            if oa and ob and oa != ob and tuple(sorted((oa, ob))) in h.wars:
                continue                                    # hai phe đang đánh nhau: đường buôn bị chặn
            ma, mb = eco.markets[a], eco.markets[b]
            danger = max(state.data.regions[a]["danger"], state.data.regions[b]["danger"])
            for iid in sorted(set(ma.stock) | set(mb.stock)):
                pa = prices.get((a, iid)) or price(state, iid, a)
                pb = prices.get((b, iid)) or price(state, iid, b)
                src, dst, p_src, p_dst = (ma, mb, pa, pb) if pa < pb else (mb, ma, pb, pa)
                if p_dst < p_src * c["ratio"]:
                    continue
                n = min(c["units"] * trips, src.stock.get(iid, 0), int(dst.cash // p_dst))
                if n <= 0:
                    continue
                arrive = n - round(n * c["loss_per_danger"] * danger)
                src.stock[iid] -= n
                if src.stock[iid] <= 0:
                    del src.stock[iid]
                dst.stock[iid] += arrive
                dst.cash -= arrive * p_dst
                src.cash += arrive * p_dst


# --- tiện ích cho nơi khác ----------------------------------------------------------------------------

def faction_fell(state, f, by) -> None:
    """Phe sụp đổ: kho bạc về tay phe thắng; tự tan rã thì dân vùng gốc hôi của. Xưởng của phe
    về tay dân địa phương."""
    eco = state.__dict__.get("economy")
    if eco is None:
        return
    t = eco.treasury.pop(f.id, 0.0)
    if by is not None and by.alive:
        eco.treasury[by.id] = eco.treasury.get(by.id, 0.0) + t
    elif f.home in eco.markets:
        eco.markets[f.home].cash += max(0.0, t)
    for fac in eco.facilities:
        if fac.owner == f.id:
            fac.owner = by.id if by is not None and by.alive else ""


def scarcest(state, region: str, items) -> str | None:
    """Món đang thiếu nhất ở chợ trong `items` (cho tin giao hàng của quán rượu)."""
    m = market(state, region)
    if m is None:
        return None
    ranked = sorted(items, key=lambda i: (-m.shortage.get(i, 0.0), m.stock.get(i, 0), i))
    return ranked[0] if ranked else None


def total_goods(state) -> int:
    """Tổng hàng đang có trong mọi chợ, xưởng, nhóm A-life (để kiểm tra hàng không tự sinh)."""
    from game import alife
    eco = get(state)
    n = sum(sum(m.stock.values()) for m in eco.markets.values())
    n += sum(sum(f.stock.values()) for f in eco.facilities)
    al = alife.get(state)
    n += sum(sum(sq.cargo.values()) for sq in al.squads) if al else 0
    return n
