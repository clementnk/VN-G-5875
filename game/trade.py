"""NPC buôn bán và hậu cần (economy.json mục `squads`).

Mỗi nhóm A-life có túi tiền (`purse`), hàng mang theo (`cargo`) và phải ăn (`eat` gạo mỗi người
mỗi ngày). Mỗi ngày (`squads_day`, gọi từ economy.day_step):

- Lính của phe được phe trả lương từ ngân khố (phe nghèo thì lính đói).
- Ăn gạo mang theo; hết gạo `hungry_days` ngày liền thì có người bỏ nhóm.
- Ở vùng nào thì mua bán ở chợ vùng đó: nhặt rác đào phế tích rồi bán đồ nhặt được, thợ săn bán
  thịt và da, cướp tiêu thụ hàng cướp, ai cũng mua gạo đủ `buy_days` ngày nếu có tiền.
- Nhóm thù nhau thì đánh (alife.py); nhóm không thù nhau mà một bên đói, bên kia thừa gạo thì
  đổi chác với nhau (`barter`).

Đoàn buôn (`plan_caravan`): ở chợ hiện tại, tìm món chênh giá lớn nhất so với một chợ không thù
địch trong vòng 3 vùng, mua đầy xe trong khả năng túi tiền, đi tới đó bán (`caravan_arrive`),
rồi lại tính chuyến kế. Đó là cách hàng đi từ vùng làm ra tới vùng thiếu. Đoàn bị cướp thì
kẻ cướp lấy hết hàng và tiền (alife.battle).
"""

from __future__ import annotations

import math
import random
from collections import Counter

from game import economy, regions


def cfg(state) -> dict:
    return state.data.economy["squads"]


FOOD_EATERS = ("human",)


def _eaters(state, sq) -> list:
    return [m for m in sq.alive() if "human" in state.data.enemies[m.kind]["tags"]]


def squads_day(state, rng: random.Random) -> None:
    from game import alife
    al = alife.get(state)
    if al is None:
        return
    for sq in sorted(al.squads, key=lambda s: s.id):
        if not sq.alive() or sq.kind in ("beasts",):
            continue
        _wages(state, sq)
        _eat(state, sq)
        if sq.kind in ("caravan", "company"):
            _buy_food(state, sq)
        else:
            _scavenge(state, sq, rng)
            _sell_loot(state, sq)
            _buy_food(state, sq)
    barter(state)


def _wages(state, sq) -> None:
    if not sq.faction or sq.kind == "caravan":
        return
    eco = economy.get(state)
    pay = economy.cfg(state)["faction_wage"] * len(sq.alive())
    t = eco.treasury.get(sq.faction, 0.0)
    if t >= pay:
        eco.treasury[sq.faction] = t - pay
        sq.purse += pay


def _eat(state, sq) -> None:
    from game import alife
    c = cfg(state)
    people = _eaters(state, sq)
    if not people:
        return
    need = math.ceil(c["eat"] * len(people))
    have = sq.cargo.get(c["food"], 0)
    sq.cargo[c["food"]] = max(0, have - need)
    if not sq.cargo[c["food"]]:
        del sq.cargo[c["food"]]
    if have >= need:
        sq.hungry = 0
        return
    sq.hungry += 1
    if sq.hungry >= c["hungry_days"] and len(people) > 1:
        sq.hungry = 0
        quitter = people[-1]
        quitter.alive = False                         # đói quá, bỏ nhóm đi kiếm ăn chỗ khác
        alife._news(state, "deserted", sq.region, name=quitter.name, a=alife.squad_name(state, sq))


def _buy_food(state, sq) -> None:
    c = cfg(state)
    want = math.ceil(c["eat"] * len(_eaters(state, sq)) * c["buy_days"]) - sq.cargo.get(c["food"], 0)
    if want > 0 and sq.purse > 0:
        got, paid = economy.buy(state, sq.region, c["food"], want, sq.purse)
        sq.purse -= paid
        if got:
            sq.cargo[c["food"]] += got


def _scavenge(state, sq, rng: random.Random) -> None:
    """Nhặt rác: đào phế tích của vùng đang ở (phế tích cạn dần, chung với bãi quan tiền)."""
    if sq.kind != "scavengers":
        return
    m = economy.market(state, sq.region)
    c = economy.cfg(state)["ruins"]
    biome = state.data.regions[sq.region]["biome"]
    yields = sorted(c["yields"].get(biome, {}).items())
    n = min(cfg(state)["salvage_per_rest"] * len(sq.alive()), m.ruins) if yields else 0
    m.ruins -= n
    from game.loot import weighted_choice
    for _ in range(n):
        iid = weighted_choice(yields, rng, weight=lambda kv: kv[1])[0]
        sq.cargo[rng.choice(c["books"]) if iid == "sach" else iid] += 1


def _sell_loot(state, sq) -> None:
    """Bán hết đồ mang theo (trừ gạo để ăn) ở chợ vùng đang ở."""
    food = cfg(state)["food"]
    for iid in sorted(sq.cargo):
        if iid == food:
            continue
        n, got = economy.sell(state, sq.region, iid, sq.cargo[iid], economy.cfg(state)["wholesale"])
        sq.cargo[iid] -= n
        sq.purse += got
        if sq.cargo[iid] <= 0:
            del sq.cargo[iid]


def barter(state) -> None:
    """Nhóm đói mua gạo của nhóm thừa gạo cùng vùng (không thù nhau), theo giá chợ vùng đó."""
    from game import alife
    al = alife.get(state)
    c = cfg(state)
    food = c["food"]
    by_region: dict[str, list] = {}
    for sq in al.squads:
        if sq.alive():
            by_region.setdefault(sq.region, []).append(sq)
    for region in sorted(by_region):
        group = sorted(by_region[region], key=lambda s: s.id)
        for buyer in group:
            need = math.ceil(c["eat"] * len(_eaters(state, buyer)) * c["buy_days"]) - buyer.cargo.get(food, 0)
            if need <= 0 or buyer.purse <= 0:
                continue
            for seller in group:
                if seller is buyer or alife.squads_hostile(state, buyer, seller):
                    continue
                keep = math.ceil(c["eat"] * len(_eaters(state, seller)) * c["buy_days"])
                spare = seller.cargo.get(food, 0) - keep
                if spare <= 0:
                    continue
                p = economy.price(state, food, region)
                n = min(spare, need, int(buyer.purse // p))
                if n <= 0:
                    continue
                seller.cargo[food] -= n
                buyer.cargo[food] += n
                buyer.purse -= n * p
                seller.purse += n * p
                need -= n
                if need <= 0:
                    break


# --- đoàn buôn ---------------------------------------------------------------------------------------

def plan_caravan(state, sq) -> str | None:
    """Tìm chuyến hàng có lãi nhất từ chợ đang ở, mua hàng, trả về vùng sẽ tới (None nếu không có)."""
    h = state.world.history
    here = sq.region
    m = economy.market(state, here)
    if m is None:
        return None
    room = cfg(state)["capacity"] * len(sq.alive()) - sum(sq.cargo.values())
    dests = []
    for r in sorted(state.data.regions):
        if r == here or regions.distance(state.data, r, here) > 3:
            continue
        owner = h.owner(r)
        if owner and sq.faction and owner != sq.faction and h.relation(owner, sq.faction) < 0:
            continue                                   # không chở hàng vào đất kẻ thù
        dests.append(r)
    best = None
    for r in dests:
        gains = []
        for iid, n in m.stock.items():
            if n <= 0:
                continue
            buy_p = economy.price(state, iid, here)
            margin = economy.price(state, iid, r) * 0.9 - buy_p
            if margin >= max(2, buy_p * 0.2):
                gains.append((margin, iid, buy_p))
        gains.sort(reverse=True)
        score = sum(g[0] * min(m.stock[g[1]], room) for g in gains[:3]) / (1 + regions.distance(state.data, r, here))
        if gains and (best is None or score > best[0]):
            best = (score, r, gains[:3])
    if best is None:
        return None
    _, dest, gains = best
    bought = 0
    for margin, iid, _ in gains:
        n = min(room - sum(sq.cargo.values()), m.stock.get(iid, 0))
        got, paid = economy.buy(state, here, iid, n, sq.purse)
        sq.purse -= paid
        if got:
            sq.cargo[iid] += got
            bought += got
    return dest if bought else None


def _ration(state, sq) -> int:
    """Gạo cần giữ lại để ăn đường (`buy_days` ngày)."""
    c = cfg(state)
    return math.ceil(c["eat"] * len(_eaters(state, sq)) * c["buy_days"])


def caravan_arrive(state, sq) -> int:
    """Đoàn buôn tới nơi: bán hàng (trừ gạo ăn đường), lãi một phần nộp cho phe. Trả về số món bán."""
    food = cfg(state)["food"]
    sold, earned = 0, 0.0
    for iid in sorted(sq.cargo):
        keep = _ration(state, sq) if iid == food else 0          # gạo: bán phần dư, giữ phần ăn đường
        if sq.cargo[iid] <= keep:
            continue
        n, got = economy.sell(state, sq.region, iid, sq.cargo[iid] - keep, 0.9)
        sq.cargo[iid] -= n
        if sq.cargo[iid] <= 0:
            del sq.cargo[iid]
        sold, earned = sold + n, earned + got
    if sq.faction and earned:
        cut = earned * economy.cfg(state)["tax"]
        sq.purse += earned - cut
        eco = economy.get(state)
        eco.treasury[sq.faction] = eco.treasury.get(sq.faction, 0.0) + cut
    else:
        sq.purse += earned
    return sold


def take_spoils(state, win, lose) -> None:
    """Nhóm thắng xóa sổ nhóm thua: lấy hết hàng và tiền (hàng không biến mất, chỉ đổi chủ)."""
    win.cargo.update(lose.cargo)
    win.purse += lose.purse
    lose.cargo, lose.purse = Counter(), 0.0
    if lose.kind == "company":
        from game import business
        from game import alife
        state.log(f"Tin dữ: đoàn xe của {business.get(state).name} bị {alife.squad_name(state, win)} "
                  f"cướp sạch hàng ở {state.data.regions[lose.region]['name']}.")
