"""Người làm thuê là NPC thật (workers.py): thuê, chỗ ở, lương, trung thành, tay nghề, tuyến hàng."""

import random

import pytest

from game import alife, business, camps, economy, workers
from game.data import load_game_data
from game.regions import neighbors
from game.world import GameState
from game.world_map import distance

DATA = load_game_data()


@pytest.fixture(scope="module")
def camp_seed():
    for seed in range(40):
        s = GameState.new_world(DATA, seed, years=20, name="T")
        if camps.here(s) is not None:
            return seed
    pytest.skip("không có seed có xóm")


def world(seed):
    s = GameState.new_world(DATA, seed, years=20, name="T")
    s.player.character.immortal = True
    s.scrap = 2000
    return s


def next_day(s, n=1):
    for _ in range(n):
        s.climate.minutes += 24 * 60
        economy.new_day(s)


def test_hire_from_jobseekers_without_limit(camp_seed):
    s = world(camp_seed)
    shop = business.open_here(s, "shop")
    assert not workers.at(s, shop)                                 # mở cửa hiệu không tự có người
    pool = workers.candidates(s)
    assert pool and all(1 <= w.skill <= 5 and 0 <= w.loyalty <= 100 and w.wage >= 1 for w in pool)
    names = [w.name for w in pool]
    for _ in range(len(pool)):
        s.command("biz", "hire", shop.id, 0)                       # việc kinh doanh không tốn lượt
    hired = workers.at(s, shop)
    assert [w.name for w in hired] == names and len({w.id for w in hired}) == len(hired)
    assert not workers.candidates(s)                               # hết người tìm việc hôm nay
    next_day(s)
    assert workers.candidates(s)                                   # hôm sau có người mới
    s.command("biz", "hire", shop.id, 0)
    assert len(workers.at(s, shop)) == len(names) + 1


def test_workers_are_real_npcs_on_the_map(camp_seed):
    s = world(camp_seed)
    shop = business.open_here(s, "shop")
    w = workers.hire(s, shop, 0)
    e = next(e for e in s.enemies if getattr(e, "worker", "") == w.id)
    assert e.character.name == w.name and not s.hostile(e)
    from game import rumors
    assert shop.name in rumors.activity(s, e)
    s.player.x, s.player.y = next(p for p in sorted(s.zone_cells) if distance(p, e.pos) == 1
                                  and s.active_actor_at(*p) is None)
    s.update_fov()
    before = w.loyalty
    s.talk(e.pos)
    assert w.loyalty > before
    s.talk(e.pos)                                                  # hỏi han mỗi ngày chỉ tính một lần
    assert w.loyalty == pytest.approx(min(100, before + workers.cfg(s)["talk_loyalty"]))


def test_housing_needs_beds(camp_seed):
    s = world(camp_seed)
    shop = business.open_here(s, "shop")
    shop.till = 500
    for _ in range(3):
        workers.hire(s, shop, 0)
    homeless = [w for w in workers.at(s, shop) if not w.home]
    if s.settlement_here() is None:
        assert len(homeless) == 3
    start = {w.id: w.loyalty for w in homeless}
    next_day(s)
    assert all(w.loyalty < start[w.id] + 1 for w in homeless)
    dorm = business.open_here(s, "dorm")
    assert workers.beds(s, s.region_id) >= DATA.economy["business"]["kinds"]["dorm"]["beds"]
    workers.house(s)
    assert all(w.home == dorm.id for w in workers.at(s, shop))


def test_homeless_or_unpaid_workers_quit(camp_seed):
    s = world(camp_seed)
    shop = business.open_here(s, "shop")
    shop.till = 0
    w = workers.hire(s, shop, 0)
    business.open_here(s, "dorm")
    next_day(s, workers.cfg(s)["unpaid_quit"])
    assert w not in workers.all_workers(s)


def test_good_treatment_raises_loyalty_and_skill(camp_seed):
    s = world(camp_seed)
    shop = business.open_here(s, "shop")
    business.open_here(s, "dorm")
    shop.till = 5000
    w = workers.hire(s, shop, 0)
    w.loyalty, w.skill = 50.0, 1
    assert workers.bonus(s, w) and w.loyalty > 50
    workers.set_wage(s, w, 3)
    lo = w.loyalty
    next_day(s, 5)
    assert w.loyalty > lo
    next_day(s, 40)
    assert w.skill > 1
    workers.set_wage(s, w, -5)
    assert w.loyalty < 100


def test_disloyal_workers_steal(camp_seed, monkeypatch):
    s = world(camp_seed)
    shop = business.open_here(s, "shop")
    business.open_here(s, "dorm")
    shop.till = 1000
    w = workers.hire(s, shop, 0)
    w.loyalty = 15.0
    monkeypatch.setitem(workers.cfg(s), "steal_chance", 1.0)
    monkeypatch.setitem(workers.cfg(s), "quit_below", 0)
    s.region_id = neighbors(DATA, s.region_id)[0]
    next_day(s)
    assert "ăn cắp" in shop.note


def test_skilled_staff_sell_more(camp_seed):
    s = world(camp_seed)
    shop = business.open_here(s, "shop")
    assert workers.shop_boost(s, shop) == pytest.approx(workers.cfg(s)["shop_boost_base"])
    w = workers.hire(s, shop, 0)
    w.skill, w.loyalty = 5, 100.0
    assert workers.shop_boost(s, shop) > workers.cfg(s)["shop_boost_base"] + 0.9


def test_logistics_needs_many_porters_and_they_can_die(camp_seed):
    s = world(camp_seed)
    a = business.open_here(s, "shop")
    business.open_here(s, "dorm")
    a.till = 500
    far = neighbors(DATA, s.region_id)[0]
    b = business.Business("bX", "shop", far, "Cửa hàng xa", till=50.0)
    business.get(s).businesses.append(b)
    crew = []
    for _ in range(3):
        w = workers.hire(s, a, 0)
        workers.set_role(s, w, "crew")
        crew.append(w)
    assert workers.crew_capacity(s, a) == 3 * workers.cfg(s)["crew_capacity"]
    a.stock["gao"] = 100
    business.set_route(s, a, b, ["gao"], every=1)
    next_day(s, 2)
    convoy = next(q for q in alife.get(s).squads if q.kind == "company")
    assert {m.name for m in convoy.members} == {w.name for w in crew}
    assert all(w.trip == convoy.id for w in crew)
    assert not any(getattr(e, "worker", "") == crew[0].id for e in s.enemies)   # đi áp tải: không có mặt ở đây
    convoy.members[0].alive = False                                # một người bỏ mạng dọc đường
    convoy.region = convoy.goal
    alife.arrive_goal(s, convoy, random.Random(0))
    assert crew[0] not in workers.all_workers(s)
    assert all(not w.trip for w in crew[1:])
    assert b.stock["gao"] >= 3 * workers.cfg(s)["crew_capacity"]          # cộng gạo ăn đường còn thừa


def test_closing_a_business_lets_its_workers_go(camp_seed):
    s = world(camp_seed)
    shop = business.open_here(s, "shop")
    w = workers.hire(s, shop, 0)
    business.close(s, shop)
    next_day(s)
    assert w not in workers.all_workers(s)
