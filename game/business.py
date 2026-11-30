"""Kinh doanh của người chơi (economy.json mục `business`): cửa hàng, dịch vụ, xưởng, tuyến hàng,
lớn lên thành công ty, tập đoàn.

- Cửa hàng (`shop`): mở ở xóm (thuê sạp) hoặc khu định cư của bạn. Bạn để hàng vào (`deposit`).
  Mỗi ngày dân trong vùng mua hàng cần dùng, nhóm A-life ghé qua mua đồ tiếp tế, xưởng mua
  nguyên liệu: cửa hàng của bạn được chia phần theo lượng hàng so với chợ (`share_power`). Tiền
  bán hàng vào két (`till`).
- Dịch vụ: phòng khám (tốn băng gạc mỗi ca), tiệm sửa đồ (tốn ống thép mỗi việc). Số khách
  mỗi ngày theo dân số vùng (`demand`); hết vật tư thì mất khách.
- Xưởng (`factory`): xây một cơ sở sản xuất như của dân (economy.json `facilities`, phải đúng
  địa hình). Nguyên liệu lấy trong kho của xưởng, thiếu thì mua ở chợ bằng tiền trong két; hàng
  làm ra vào kho.
- Tuyến hàng (`route`): cứ vài ngày xuất một chuyến từ cơ sở này sang cơ sở khác, do một đoàn
  xe thật chở (alife.py, loại `company`, thuê người áp tải). Đoàn xe bị cướp thì mất hàng.
- Nhà tập thể (`dorm`): chỗ ở cho người làm thuê (`beds` giường), tốn tiền giữ nhà mỗi ngày.
- Người làm thuê là NPC thật (workers.py): người trông hàng, thợ xưởng, người áp tải. Mỗi ngày trả
  tiền thuê sạp, lương từng người. Không có người trông thì cửa hàng / dịch vụ đóng cửa (trừ khi
  bạn đang đứng ở vùng đó); xưởng không có thợ thì nghỉ; tuyến hàng không có người áp tải thì
  không xuất chuyến. Két âm `debt_days` ngày liền thì cơ sở vỡ nợ, đóng cửa.
- Đủ số cơ sở thì thành Công ty, rồi Tập đoàn (`tiers`): mua nguyên liệu rẻ hơn, có tiếng hơn
  (cộng vào xếp hạng của bạn theo giá trị tài sản).
Lấy hàng, rút tiền, gửi tiền phải đứng ở đúng vùng có cơ sở: hàng hoá và tiền không tự bay.
Lưu trong `GameState.company` (tạo khi cần).
"""

from __future__ import annotations

import math
import random
from collections import Counter
from dataclasses import dataclass, field

from game import economy
from game.climate import today
from game.items import take as take_supply


@dataclass
class Business:
    id: str
    kind: str                    # shop / clinic / repair / factory
    region: str
    name: str
    facility: str = ""           # factory: loại xưởng (economy.json facilities)
    stock: Counter = field(default_factory=Counter)
    till: float = 0.0
    staff: int = 0
    opened: int = 0
    profit: float = 0.0          # lãi / lỗ hôm qua
    sold: int = 0                # số món / số khách hôm qua
    debt_days: int = 0
    route: dict | None = None    # {"to": id, "items": [id], "every": ngày, "next": ngày}
    note: str = ""               # tình trạng hôm qua (đóng cửa, hết vật tư...)


@dataclass
class Company:
    name: str = ""
    businesses: list = field(default_factory=list)
    counter: int = 0
    closed: int = 0


def cfg(state) -> dict:
    return state.data.economy["business"]


def get(state) -> Company:
    co = state.__dict__.get("company")
    if co is None:
        co = state.company = Company()
    return co


def by_id(state, bid: str) -> Business | None:
    return next((b for b in get(state).businesses if b.id == bid), None)


def here(state) -> list[Business]:
    return [b for b in get(state).businesses if b.region == state.region_id]


def tier(state) -> dict | None:
    """Bậc doanh nghiệp hiện tại (None nếu chưa có cơ sở nào)."""
    bs = get(state).businesses
    regions = {b.region for b in bs}
    out = None
    for t in cfg(state)["tiers"]:
        if len(bs) >= t["businesses"] and len(regions) >= t["regions"]:
            out = t
    return out


def value(state) -> float:
    """Giá trị tài sản: tiền trong két + hàng trong kho theo giá chợ."""
    total = 0.0
    for b in get(state).businesses:
        total += b.till + sum(economy.price(state, iid, b.region) * n for iid, n in b.stock.items())
    return total


def _kind(state, b: Business) -> dict:
    return cfg(state)["kinds"][b.kind]


def open_here(state, kind: str, facility: str = "") -> Business | None:
    """Mở một cơ sở ở vùng đang đứng. Trả về cơ sở mới (None nếu không mở được, có lời báo)."""
    from game import camps
    if not state.world:
        state.log("Chỉ kinh doanh được trong thế giới mở.")
        return None
    k = cfg(state)["kinds"].get(kind)
    if k is None:
        return None
    camp = camps.here(state)
    settled = state.settlement_here() is not None
    if k["needs"] == "camp" and not settled and (camp is None or camp.angry):
        state.log("Cần mở ở một xóm (thuê sạp) hoặc ở khu định cư của bạn.")
        return None
    cost = k["cost"]
    if kind == "factory":
        f = state.data.economy["facilities"].get(facility)
        biome = state.data.regions[state.region_id]["biome"]
        if f is None or biome not in f["biomes"]:
            state.log("Địa hình vùng này không hợp với loại xưởng đó.")
            return None
        cost = f["build"]
    if state.scrap < cost:
        state.log(f"Không đủ quan tiền (cần {cost}).")
        return None
    state.scrap -= cost
    co = get(state)
    from game import workers
    workers.all_workers(state)                      # dựng danh sách người làm (ván cũ: đổi "người trông" cũ)
    co.counter += 1
    if not co.name:
        who = state.player.character.name
        co.name = f"Hãng {who if who != 'Bạn' else 'Vô Danh'}"
    title = state.data.economy["facilities"][facility]["name"] if kind == "factory" else k["name"]
    b = Business(f"b{co.counter}", kind, state.region_id, f"{title} ở {state.data.regions[state.region_id]['name']}",
                 facility=facility, staff=0, opened=today(state), till=float(cost // 2))   # nửa tiền mở là vốn lưu động
    co.businesses.append(b)
    state.log(f"Bạn mở {b.name} (tốn {cost} quan tiền).")
    t = tier(state)
    if t and (len(co.businesses) == t["businesses"]):
        state.log(f"{co.name} giờ là {t['name']}." + (f" Mua nguyên liệu rẻ hơn {round(t['discount'] * 100)}%."
                                                      if t["discount"] else ""))
    return b


def close(state, b: Business, why: str = "") -> None:
    co = get(state)
    if b in co.businesses:
        co.businesses.remove(b)
        co.closed += 1
        m = economy.market(state, b.region)
        if m is not None:                       # hàng tồn bán tống cho chợ, tiền về két rồi mất theo
            for iid, n in sorted(b.stock.items()):
                economy.sell(state, b.region, iid, n, economy.cfg(state)["wholesale"] / 2)
        state.log(f"{b.name} đóng cửa" + (f": {why}." if why else "."))


# --- quản lý (phải đứng ở vùng có cơ sở) ----------------------------------------------------------

def _present(state, b: Business) -> bool:
    if b.region != state.region_id:
        state.log(f"Phải tới {state.data.regions[b.region]['name']} mới làm được việc đó ở {b.name}.")
        return False
    return True


def deposit(state, b: Business, iid: str, n: int = 1) -> bool:
    if not _present(state, b) or state.supplies.get(iid, 0) < n:
        return False
    take_supply(state.supplies, iid, n)
    b.stock[iid] += n
    return True


def withdraw(state, b: Business, iid: str, n: int = 1) -> bool:
    if not _present(state, b) or b.stock.get(iid, 0) < n:
        return False
    take_supply(b.stock, iid, n)
    state.supplies[iid] += n
    return True


def collect(state, b: Business) -> int:
    if not _present(state, b) or b.till < 1:
        return 0
    got = int(b.till)
    b.till -= got
    state.scrap += got
    state.log(f"Bạn lấy {got} quan tiền từ két {b.name}.")
    return got


def fund(state, b: Business, amount: int) -> bool:
    if not _present(state, b) or state.scrap < amount or amount <= 0:
        return False
    state.scrap -= amount
    b.till += amount
    return True


def set_route(state, b: Business, to: Business | None, items: list[str], every: int = 3) -> None:
    b.route = {"to": to.id, "items": list(items), "every": max(1, every), "next": today(state) + 1} if to else None


# --- một ngày ----------------------------------------------------------------------------------------

def open_now(state, b: Business) -> bool:
    """Cơ sở có người trông (hoặc bạn đang đứng đó) thì mới làm ăn. Xưởng, nhà tập thể luôn mở."""
    from game import workers
    if not _kind(state, b)["staff"]:
        return True
    return workers.has_staff(state, b) or b.region == state.region_id


def day(state, rng: random.Random) -> None:
    """Một ngày của mọi cơ sở: chi phí, dịch vụ, sản xuất, tuyến hàng. (Bán lẻ ở `serve`/`supply`,
    gọi khi dân / NPC mua hàng.)"""
    from game import workers
    c = cfg(state)
    for b in get(state).businesses:
        b.sold, b.note = 0, ""
    starts = {b.id: b.till for b in get(state).businesses}
    workers.day(state, rng)                         # lương, chỗ ở, trung thành, bỏ việc (trừ vào két)
    for b in list(get(state).businesses):
        start = starts.get(b.id, b.till)
        rent = 0 if state.settlement_here_at(b.region) and b.kind != "dorm" else _kind(state, b)["rent"]
        b.till -= rent
        if not open_now(state, b):
            b.note = "không có người trông, đóng cửa"
        elif _kind(state, b).get("service"):
            _service(state, b)
        elif b.kind == "factory":
            _factory(state, b, rng)
        if b.route:
            _dispatch(state, b, rng)
        b.profit = b.till - start
        b.debt_days = b.debt_days + 1 if b.till < 0 else 0
        if b.debt_days >= c["debt_days"]:
            close(state, b, "vỡ nợ, không trả nổi tiền thuê và lương")


def _service(state, b: Business) -> None:
    from game import workers
    s = _kind(state, b)["service"]
    m = economy.market(state, b.region)
    jobs = math.floor(m.population * s["demand"] + 0.5)
    cap = workers.service_capacity(state, b) + (workers.cfg(state)["player_service"] if b.region == state.region_id else 0)
    if cap < jobs:
        b.note = "ít người tiếp khách, khách phải về" if cap else "không có người tiếp khách"
    for _ in range(min(jobs, cap)):
        if any(b.stock.get(iid, 0) < n for iid, n in s["uses"].items()):
            b.note = "hết vật tư, mất khách"
            break
        if m.cash < s["price"]:
            b.note = "dân hết tiền"
            break
        for iid, n in s["uses"].items():
            take_supply(b.stock, iid, n)
        m.cash -= s["price"]
        b.till += s["price"]
        b.sold += 1


def _factory(state, b: Business, rng: random.Random) -> None:
    from game import workers
    share = workers.factory_share(state, b)
    if share <= 0:
        b.note = "không có thợ, xưởng nghỉ"
        return
    if rng.random() >= share:                       # thiếu thợ: có ngày không đủ người chạy ca
        b.note = "thiếu thợ, hôm nay nghỉ ca"
        return
    disc = (tier(state) or {"discount": 0})["discount"]
    f = economy.Facility(b.id, b.facility, b.region, "player", cash=b.till)

    def can_buy(r: dict) -> bool:
        m = economy.market(state, b.region)
        cash = max(0.0, f.cash - r.get("scrap", 0))
        cost = 0.0
        for iid, n in r.get("inputs", {}).items():
            need = max(0, n - b.stock.get(iid, 0))
            if need <= 0:
                continue
            avail = m.stock.get(iid, 0) if m is not None else 0
            if avail < need:
                return False
            cost += economy.price(state, iid, b.region) * (1.0 - disc) * need
        return cost <= cash

    def take(iid: str, n: int) -> int:
        have = min(n, b.stock.get(iid, 0))
        if have:
            take_supply(b.stock, iid, have)
        if have < n:
            got, paid = economy.buy(state, b.region, iid, n - have, max(0.0, f.cash), disc)
            f.cash -= paid
            have += got
        return have

    made = economy.work(state, f, rng, buyer=take, can_buy=can_buy)
    b.till = f.cash
    b.stock.update(made)
    b.sold = sum(made.values())
    b.note = f.idle


def _dispatch(state, b: Business, rng: random.Random) -> None:
    from game import alife
    r = b.route
    to = by_id(state, r["to"])
    if to is None:
        b.route = None
        return
    if today(state) < r["next"]:
        return
    r["next"] = today(state) + r["every"]
    from game import workers
    crew = workers.working(state, b, "crew")
    if not crew:
        b.note = "tuyến hàng không có người áp tải, không xuất chuyến"
        return
    cargo = Counter()
    room = workers.crew_capacity(state, b)
    for iid in r["items"]:
        n = min(room - sum(cargo.values()), b.stock.get(iid, 0))
        if n > 0:
            take_supply(b.stock, iid, n)
            cargo[iid] += n
    if not cargo:
        b.note = "không có hàng để xuất"
        return
    sq = alife.spawn_convoy(state, b, to, cargo, rng, crew)
    if sq is not None:
        workers.start_trip(state, crew, sq.id)


# --- bán lẻ: dân và NPC mua ở cửa hàng của bạn -------------------------------------------------------

def _shops(state, region: str, iid: str) -> list[Business]:
    return [b for b in get(state).businesses
            if b.kind == "shop" and b.region == region and b.stock.get(iid, 0) > 0 and open_now(state, b)]


def _share(state, m, b: Business, iid: str) -> float:
    """Phần khách chọn cửa hàng của bạn: theo lượng hàng so với chợ (ai bày nhiều thì đông khách)."""
    from game import workers
    mine = b.stock.get(iid, 0) * workers.shop_boost(state, b)     # người trông giỏi thì đông khách hơn
    theirs = m.stock.get(iid, 0)
    k = cfg(state)["share_power"]
    return min(1.0, mine ** k / (mine ** k + theirs ** k)) if mine else 0.0


def serve(state, m, iid: str, need: int) -> int:
    """Dân trong vùng mua `need` món: phần của cửa hàng bạn. Trả về số bán được."""
    sold = 0
    for b in _shops(state, m.region, iid):
        p = economy.price(state, iid, m.region) * cfg(state)["markup"]
        n = min(b.stock[iid], math.ceil((need - sold) * _share(state, m, b, iid)), int(m.cash // p))
        if n <= 0:
            continue
        take_supply(b.stock, iid, n)
        m.cash -= n * p
        b.till += n * p
        b.sold += n
        sold += n
        if sold >= need:
            break
    return sold


def supply(state, region: str, iid: str, n: int, budget: float) -> tuple[int, float]:
    """NPC (nhóm A-life, xưởng, phe) mua `n` món: cửa hàng của bạn bán phần mình trước."""
    m = economy.market(state, region)
    got, paid = 0, 0.0
    if m is None:
        return 0, 0.0
    for b in _shops(state, region, iid):
        p = economy.price(state, iid, region) * cfg(state)["markup"]
        k = min(b.stock[iid], math.ceil((n - got) * _share(state, m, b, iid)), int((budget - paid) // p))
        if k <= 0:
            continue
        take_supply(b.stock, iid, k)
        b.till += k * p
        b.sold += k
        got, paid = got + k, paid + k * p
    return got, paid


def deliver(state, sq, to_id: str) -> None:
    """Đoàn xe của bạn tới nơi: dỡ hàng vào kho cơ sở nhận."""
    to = by_id(state, to_id)
    if to is None:
        return
    to.stock.update(sq.cargo)
    what = ", ".join(f"{n} {state.data.items[i]['name']}" for i, n in sorted(sq.cargo.items()))
    state.log(f"Đoàn xe của {get(state).name} tới {to.name}: {what}.")
    sq.cargo = Counter()
