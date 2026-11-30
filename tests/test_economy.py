"""Kinh tế thật (economy.py), NPC buôn bán (trade.py), kinh doanh của người chơi (business.py)."""
import json
import random
import shutil
from collections import Counter

import pytest

from game import alife, business, camps, economy, politics, ranking, trade
from game.data import DATA_DIR, load_game_data, validate
from game.regions import neighbors
from tests.helpers import open_world

DATA = load_game_data()


def world(seed=0):
    s = open_world(DATA, seed)
    alife.turn(s)
    return s


def next_day(s, n=1):
    for _ in range(n):
        s.climate.minutes += 24 * 60
        economy.new_day(s)


def money(s):
    eco = economy.get(s)
    return (sum(m.cash for m in eco.markets.values()) + sum(f.cash for f in eco.facilities)
            + sum(eco.treasury.values()) + sum(q.purse for q in alife.get(s).squads)
            + sum(b.till for b in business.get(s).businesses))


@pytest.fixture(scope="module")
def camp_seed():
    for seed in range(40):
        s = open_world(DATA, seed)
        if s.camps_map().get(s.region_id):
            return seed
    pytest.skip("không có xóm ở vùng xuất phát")


def test_economy_data_is_checked(tmp_path):
    d = tmp_path / "data"
    shutil.copytree(DATA_DIR, d)
    e = json.loads((d / "economy.json").read_text(encoding="utf-8"))
    e["facilities"]["ruong_lua"]["outputs"] = {"khong_co": 1}
    (d / "economy.json").write_text(json.dumps(e, ensure_ascii=False), encoding="utf-8")
    assert any("khong_co" in p for p in validate(d))


def test_every_region_has_a_market_with_local_industry():
    s = world()
    eco = economy.get(s)
    assert set(eco.markets) == set(DATA.regions)
    rice = [r for r, v in DATA.regions.items() if v["biome"] == "rice"]
    assert all(any(f.kind == "ruong_lua" and f.region == r for f in eco.facilities) for r in rice)


def test_merchants_sell_only_what_the_market_has(camp_seed):
    s = world(camp_seed)
    m = economy.market(s)
    trader = next(e for e in s.enemies if getattr(e, "role", "") == camps.MERCHANT)
    camps.restock(s, trader)
    assert all(m.stock[i] == n for i, n in trader.stock.items())
    iid = next(iter(trader.stock), None)
    if iid is None:
        pytest.skip("sạp trống")
    trader.x, trader.y = s.player.pos[0] + 1, s.player.pos[1]
    before, cash = m.stock[iid], m.cash
    s.scrap = 500
    assert camps.buy(s, trader, iid)
    assert m.stock.get(iid, 0) == before - 1 and m.cash > cash
    assert camps.sell(s, trader, iid)
    assert m.stock[iid] == before


def test_prices_follow_supply_and_demand():
    s = world()
    m = economy.market(s)
    m.stock["gao"] = 0
    m.shortage["gao"] = 1.0
    scarce = economy.price(s, "gao")
    m.stock["gao"] = 500
    m.shortage["gao"] = 0.0
    glut = economy.price(s, "gao")
    assert scarce > glut


def test_workshops_need_real_inputs_and_ruins_run_out():
    s = world()
    eco = economy.get(s)
    lab = economy.Facility("t:lab", "lo_bao_che", s.region_id, cash=500.0)
    m = economy.market(s)
    for i in ("thao_moc", "vai_vun", "bang_gac", "cao_thuoc_nam"):
        m.stock.pop(i, None)
    made = economy.work(s, lab, random.Random(0))
    assert not made and lab.idle == "thiếu nguyên liệu"
    m.stock["thao_moc"] = 4
    made = economy.work(s, lab, random.Random(0))
    assert made["cao_thuoc_nam"] >= 1 and m.stock.get("thao_moc", 0) < 4
    dump = economy.Facility("t:dump", "bai_phe_lieu", s.region_id, cash=500.0)
    m.ruins = 3
    economy.work(s, dump, random.Random(0))
    assert m.ruins == 0
    economy.work(s, dump, random.Random(0))
    assert dump.idle == "đồ cũ đã nhặt hết"
    del eco


def test_money_is_not_created_from_nothing():
    s = world(2)
    before = money(s)
    next_day(s, 15)
    assert money(s) <= before + 1


def test_hunger_drives_people_to_fed_neighbors():
    s = world()
    eco = economy.get(s)
    r = s.region_id
    m = eco.markets[r]
    m.stock["gao"] = 0
    m.shortage["gao"] = 1.0
    for nb in neighbors(DATA, r):
        eco.markets[nb].shortage["gao"] = 0.0
    total = sum(x.population for x in eco.markets.values())
    economy._people(s, m)
    assert sum(x.population for x in eco.markets.values()) == pytest.approx(total)


def test_caravan_buys_cheap_and_sells_dear():
    s = world()
    eco = economy.get(s)
    h = s.world.history
    here = s.region_id
    there = neighbors(DATA, here)[0]
    eco.markets[here].stock["gao"] = 300
    eco.markets[there].stock["gao"] = 0
    eco.markets[there].shortage["gao"] = 1.0
    eco.markets[there].cash = 2000
    f = h.factions[h.owner(here)] if h.owner(here) else next(iter(h.alive()))
    if h.owner(there) and h.owner(there) != f.id:
        h.relations[tuple(sorted((f.id, h.owner(there))))] = 50     # không chở hàng vào đất kẻ thù
    sq = alife.spawn(s, "caravan", random.Random(1), f.id, here)
    sq.region, sq.purse, sq.cargo = here, 200.0, Counter()
    dest = trade.plan_caravan(s, sq)
    assert dest is not None and sq.cargo.get("gao", 0) > 0 and sq.purse < 200
    sq.region = dest
    before = eco.markets[dest].stock.get("gao", 0)
    purse = sq.purse
    assert trade.caravan_arrive(s, sq) > 0
    assert eco.markets[dest].stock.get("gao", 0) > before and sq.purse > purse


def test_squads_eat_starve_desert_and_barter():
    s = world()
    hungry = alife.spawn(s, "travelers", random.Random(3), region=neighbors(DATA, s.region_id)[0])
    while len(hungry.alive()) < 2:
        hungry.members.append(alife.Member("lu_khach", "Lữ khách Út"))
    hungry.cargo, hungry.purse = Counter(), 0.0
    n = len(hungry.alive())
    for _ in range(DATA.economy["squads"]["hungry_days"]):
        trade._eat(s, hungry)
    assert len(hungry.alive()) == n - 1
    rich = alife.spawn(s, "scavengers", random.Random(4), region=hungry.region)
    rich.cargo["gao"] = 50
    hungry.purse = 100.0
    trade.barter(s)
    assert hungry.cargo.get("gao", 0) > 0 and rich.purse > 0 and hungry.purse < 100


def test_bandits_take_the_spoils():
    s = world()
    region = neighbors(DATA, s.region_id)[0]
    carav = alife.spawn(s, "travelers", random.Random(5), region=region)
    carav.cargo["thuong_son"], carav.purse = 5, 40.0
    robbers = alife.spawn(s, "bandits", random.Random(6), region=region)
    robbers.members = robbers.members * 5
    alife.kill_members(s, carav, len(carav.alive()), random.Random(0), region)
    trade.take_spoils(s, robbers, carav)
    assert robbers.cargo["thuong_son"] == 5 and robbers.purse >= 40 and not carav.cargo


def test_fallen_faction_treasury_goes_to_the_winner():
    s = world()
    h = s.world.history
    eco = economy.get(s)
    loser, winner = sorted(h.alive(), key=lambda f: f.id)[:2]
    eco.treasury[loser.id], eco.treasury[winner.id] = 300.0, 10.0
    politics.collapse(s, loser, winner)
    assert eco.treasury[winner.id] == pytest.approx(310.0) and loser.id not in eco.treasury


def test_tavern_delivery_asks_for_what_is_really_short(camp_seed):
    s = world(camp_seed)
    m = economy.market(s)
    items = DATA.living["tavern"]["deliver_items"]
    for i in items:
        m.shortage[i] = 0.0
    m.shortage[items[-1]] = 0.9
    assert economy.scarcest(s, s.region_id, items) == items[-1]


# --- kinh doanh của người chơi ---------------------------------------------------------------------

def test_open_shop_and_sell_to_locals(camp_seed):
    s = world(camp_seed)
    s.scrap = 200
    assert business.open_here(s, "shop") is not None
    b = business.get(s).businesses[0]
    assert s.scrap == 160 and b.till == 20
    m = economy.market(s)
    m.stock["bang_gac"] = 0
    m.cash = 5000
    s.supplies["bang_gac"] = 20
    assert business.deposit(s, b, "bang_gac", 20)
    next_day(s, 3)
    assert b.stock["bang_gac"] < 20 and b.till > 20


def test_business_needs_a_proper_place():
    for seed in range(40):
        s = world(seed)
        if not s.camps_map().get(s.region_id) and s.settlement_here() is None:
            break
    s.scrap = 500
    assert business.open_here(s, "shop") is None
    biome = DATA.regions[s.region_id]["biome"]
    wrong = next(k for k, f in DATA.economy["facilities"].items() if biome not in f["biomes"])
    assert business.open_here(s, "factory", wrong) is None and s.scrap == 500


def test_goods_and_cash_do_not_teleport(camp_seed):
    s = world(camp_seed)
    s.scrap = 200
    b = business.open_here(s, "clinic")
    s.supplies["bang_gac"] = 5
    s.region_id = neighbors(DATA, s.region_id)[0]                  # đi chỗ khác
    assert not business.deposit(s, b, "bang_gac", 1) and not business.collect(s, b)


def test_clinic_uses_supplies_and_factory_produces(camp_seed):
    s = world(camp_seed)
    s.scrap = 500
    clinic = business.open_here(s, "clinic")
    clinic.stock["bang_gac"] = 10
    economy.market(s).cash = 5000
    next_day(s)
    assert clinic.stock["bang_gac"] < 10 and clinic.sold > 0
    biome = DATA.regions[s.region_id]["biome"]
    kind = next((k for k, f in DATA.economy["facilities"].items() if biome in f["biomes"] and "outputs" in f
                 and not f.get("inputs")), None)
    if kind is None:
        pytest.skip("vùng không có xưởng tự làm ra hàng")
    plant = business.open_here(s, "factory", kind)
    next_day(s)
    assert sum(plant.stock.values()) == 0 and "thợ" in plant.note       # chưa có thợ thì xưởng nghỉ
    plant.till = 300
    from game import workers
    for _ in range(4):
        workers.hire(s, plant, 0)
    for w in workers.at(s, plant):
        w.skill, w.loyalty = 5, 100.0
    next_day(s, 2)
    assert sum(plant.stock.values()) > 0


def test_route_ships_goods_by_a_real_convoy(camp_seed):
    s = world(camp_seed)
    s.scrap = 500
    a = business.open_here(s, "shop")
    far = neighbors(DATA, s.region_id)[0]
    b = business.Business("bX", "shop", far, "Cửa hàng xa", staff=1, till=50.0)
    business.get(s).businesses.append(b)
    a.stock["gao"] = 8
    a.till = 100
    from game import workers
    business.set_route(s, a, b, ["gao"], every=1)
    next_day(s, 2)
    assert not [q for q in alife.get(s).squads if q.kind == "company"]      # chưa có người áp tải: không xuất
    for _ in range(2):
        w = workers.hire(s, a, 0)
        workers.set_role(s, w, "crew")
    a.route["next"] = 0
    next_day(s, 1)
    convoys = [q for q in alife.get(s).squads if q.kind == "company"]
    assert convoys and convoys[0].cargo["gao"] >= 8 and a.stock.get("gao", 0) == 0
    convoy = convoys[0]
    convoy.region = convoy.goal
    alife.arrive_goal(s, convoy, random.Random(0))
    assert b.stock["gao"] >= 8 and not convoy.alive()


def test_company_tiers_and_ranking(camp_seed):
    s = world(camp_seed)
    s.scrap = 1000
    before = ranking.player_score(s)
    for kind in ("shop", "clinic", "repair"):
        business.open_here(s, kind)
    assert business.tier(s)["name"] == "Thương hội"
    business.get(s).businesses[0].till = 2000
    assert ranking.player_score(s) > before


def test_debt_closes_a_business(camp_seed):
    s = world(camp_seed)
    s.scrap = 200
    b = business.open_here(s, "shop")
    b.till = -100
    s.region_id = neighbors(DATA, s.region_id)[0]
    next_day(s, DATA.economy["business"]["debt_days"])
    assert b not in business.get(s).businesses


def test_old_saves_get_an_economy_lazily():
    s = world()
    for k in ("economy", "company"):
        s.__dict__.pop(k, None)
    next_day(s)
    assert economy.get(s) is not None and business.tier(s) is None
