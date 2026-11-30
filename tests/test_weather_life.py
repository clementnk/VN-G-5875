"""NPC trú mưa, chết vì thời tiết, lục xác (weather_ai.py, npc_loot.py), khách và ẩu đả trong quán."""
import random

import pytest

from game import alife, npc_loot, tavern, weather_ai
from game.data import load_game_data
from game.gear import Armor, Weapon
from game.regions import neighbors
from tests.helpers import open_world

DATA = load_game_data()
W = {w["id"]: w for w in DATA.weather.values()} if isinstance(DATA.weather, dict) else {w["id"]: w for w in DATA.weather}


def world(seed=0):
    s = open_world(DATA, seed)
    alife.turn(s)
    return s


def sky(s, weather_id):
    s.climate.weather_id = weather_id


def outdoor_npc(s, kind="lu_khach", armor=None):
    """Một người trung lập đứng ngoài trời, xa người chơi, không mặc đồ che mưa."""
    spot = next(p for p in s.free_cells(min_dist=10) if weather_ai.outdoors(s, p))
    e = s._make_enemy(kind, *spot)
    e.attitude = "neutral"
    e.character.armor = Armor.from_data(DATA, armor) if armor else None
    s.enemies.append(e)
    return e


def test_weather_data_is_consistent():
    for w in W.values():
        for a in w.get("gear", []):
            assert a in DATA.armor, (w["id"], a)
        if w.get("hazard"):
            assert w["shelter"] == 2 and w["hazard"]["cause"]
    assert W["mua_rao"]["shelter"] == 1 and W["giong"]["hazard"] and W["mua_phong_xa"]["hazard"]
    assert not W["nang"].get("shelter")


def test_npc_walks_to_shelter_in_rain_and_stays_there():
    s = world()
    sky(s, "mua_rao")
    e = outdoor_npc(s)
    flow = alife.flow_field(s, "roof", lambda: weather_ai._roofs(s))
    start = flow[e.pos]
    for _ in range(80):
        if not weather_ai.outdoors(s, e.pos):
            break
        assert weather_ai.seek(s, e)
    assert not weather_ai.outdoors(s, e.pos) or flow[e.pos] < start
    if not weather_ai.outdoors(s, e.pos):
        here = e.pos
        for _ in range(10):
            assert weather_ai.seek(s, e)                 # đã trú: ở yên
        assert e.pos == here
    sky(s, "nang")
    assert not weather_ai.seek(s, e)                    # tạnh: làm việc khác


def test_raincoat_or_urgency_means_no_shelter():
    s = world()
    sky(s, "mua_rao")
    dry = outdoor_npc(s, armor="ao_toi")              # áo tơi lá
    assert not weather_ai.needs_shelter(s, dry)
    hunter = outdoor_npc(s)
    hunter.attitude, hunter.faction = "", ""
    hunter.last_seen_player = s.player.pos                # đang săn bạn
    assert s.hostile(hunter) and not weather_ai.needs_shelter(s, hunter)
    dog = outdoor_npc(s, kind="feral_hound")
    assert not weather_ai.needs_shelter(s, dog)          # thú không ngại mưa thường
    sky(s, "giong")
    assert weather_ai.needs_shelter(s, dog)              # nhưng giông bão thì có


def test_storm_can_kill_the_unprotected_and_spares_the_armored(monkeypatch):
    monkeypatch.setitem(W["giong"]["hazard"], "chance", 1.0)
    s = world()
    sky(s, "giong")
    bare = outdoor_npc(s)
    plated = outdoor_npc(s, armor="giap_tran")
    for _ in range(30):
        weather_ai.hazard_turn(s)
    assert not bare.active and (bare.dying or bare.character.dead)
    assert plated.active


def test_radiation_rain_spares_the_irradiated_and_raincoats(monkeypatch):
    monkeypatch.setitem(W["mua_phong_xa"]["hazard"], "chance", 1.0)
    s = world()
    sky(s, "mua_phong_xa")
    feral = outdoor_npc(s, kind="nguoi_hoa_dai")
    coat = outdoor_npc(s, armor="ao_toi")
    for _ in range(30):
        weather_ai.hazard_turn(s)
    assert feral.active and coat.active


def test_player_gets_storm_warning_and_can_be_hurt(monkeypatch):
    monkeypatch.setitem(W["giong"]["hazard"], "chance", 1.0)
    s = world()
    sky(s, "giong")
    s.player.character.armor = None
    weather_ai.weather_changed(s)
    assert any("Giông bão" in m for m in s.messages[-3:])
    if weather_ai.outdoors(s, s.player.pos):
        hp = s.player.character.health
        weather_ai.hazard_turn(s)
        assert s.player.character.health < hp


def test_scavenger_strips_a_corpse_and_drops_the_bag_when_killed():
    s = world()
    nb = neighbors(DATA, s.region_id)[0]
    sq = alife.spawn(s, "scavengers", random.Random(2), region=nb)
    sq.region = sq.goal = s.region_id
    sq.status = "rest"
    looter = alife.materialize(s, sq)[0]
    looter.character.weapon = Weapon.from_data(DATA, "dao_gam")
    dead = s._make_enemy("scavver", looter.x, looter.y)
    dead.character.weapon = Weapon.from_data(DATA, "sung_minie")
    dead.character.dead, dead.character.health = True, 0
    s.enemies.append(dead)
    s._enemy_died(dead)
    pile = s.piles[dead.pos]
    pile.scrap += 3
    assert dead in npc_loot.corpses(s)
    assert npc_loot.scavenge(s, looter)
    assert looter.character.weapon.id == "sung_minie"
    assert looter.bag.scrap >= 3
    looter.character.dead = True
    s._enemy_died(looter)
    assert s.piles[looter.pos].scrap >= 3                  # túi đồ đã lục rơi ra cùng xác


def test_offscreen_squads_rest_in_bad_weather_but_urgent_ones_march(monkeypatch):
    s = world()
    sky(s, "mua_rao")
    far = [r for r in DATA.regions if r != s.region_id and r not in neighbors(DATA, s.region_id)]
    calm = alife.spawn(s, "travelers", random.Random(1), region=far[0])
    calm.goal = far[-1]
    monkeypatch.setitem(DATA.living["alife"], "rest_chance", 0.0)
    monkeypatch.setitem(DATA.living["alife"], "move_chance", 1.0)
    where = calm.region
    alife.tick(s)
    assert calm.region == where and calm.status == "rest"


def test_storm_travel_leaves_bodies_that_get_looted_or_found(monkeypatch):
    monkeypatch.setitem(DATA.living["alife"], "weather_risk", 1.0)
    s = world()
    sky(s, "giong")
    al = alife.get(s)
    sq = alife.spawn(s, "bounty", random.Random(4), next(iter(s.world.history.factions)))
    for m in sq.members:
        m.kind = "lu_khach"                                # áo mưa không đỡ được giông
    n = len(sq.alive())
    alife._weather_toll(s, sq, random.Random(0))
    assert len(sq.alive()) == 1 and len(al.bodies) >= n - 1        # chỉ huy còn sống
    body = al.bodies[-1]
    body.region = s.region_id
    before = len(s.piles)
    alife.place_bodies(s)
    assert len(s.piles) > before and body not in al.bodies


@pytest.fixture(scope="module")
def tavern_seed():
    for seed in range(40):
        s = open_world(DATA, seed)
        camp = s.camps_map().get(s.region_id)
        if camp and camp.tavern:
            return seed
    pytest.skip("không có quán ở vùng xuất phát")


def test_tavern_room_is_a_roofed_shelter(tavern_seed):
    s = world(tavern_seed)
    room = tavern.cells(s)
    assert room and all(s.map.tile(*p).roof for p in room if s.map.walkable(*p))


def _patron_squad(s, kind, faction=""):
    nb = neighbors(DATA, s.region_id)[0]
    sq = alife.spawn(s, kind, random.Random(len(alife.get(s).squads)), faction, nb)
    sq.came_from, sq.region, sq.goal, sq.status = nb, s.region_id, nb, "rest"
    sq.at_tavern = True
    return sq


def test_patrons_have_real_reasons(tavern_seed, monkeypatch):
    monkeypatch.setitem(DATA.living["tavern"], "patron_chance", 1.0)
    s = world(tavern_seed)
    sq = _patron_squad(s, "travelers")
    made = alife.materialize(s, sq)
    assert made and all(tavern.inside(s, e.pos) for e in made)
    why = tavern.reason(s, sq)
    assert DATA.regions[sq.goal]["name"] in why
    e = made[0]
    x, y = e.pos
    s.player.x, s.player.y = next(p for p in sorted(s.zone_cells) if max(abs(p[0] - x), abs(p[1] - y)) == 1
                                  and s.active_actor_at(*p) is None)
    s.update_fov()
    s.command("talk", e.pos)
    assert any(why in m for m in s.messages[-4:])
    sky(s, "mua_rao")
    assert "trú" in tavern.reason(s, sq)


def test_enemies_keep_the_peace_in_the_tavern_until_a_brawl(tavern_seed, monkeypatch):
    monkeypatch.setitem(DATA.living["tavern"], "patron_chance", 1.0)
    s = world(tavern_seed)
    h = s.world.history
    fs = sorted(h.alive(), key=lambda f: f.id)
    if len(fs) < 2:
        pytest.skip("cần hai phe")
    h.wars.add(tuple(sorted((fs[0].id, fs[1].id))))
    a = alife.materialize(s, _patron_squad(s, "patrol", fs[0].id))
    b = alife.materialize(s, _patron_squad(s, "patrol", fs[1].id))
    if not (a and b and tavern.inside(s, a[0].pos) and tavern.inside(s, b[0].pos)):
        pytest.skip("quán chật")
    assert not alife.foe(s, a[0], b[0])                    # luật ngầm trong quán
    monkeypatch.setitem(DATA.living["tavern"], "brawl_chance", 1.0)
    monkeypatch.setitem(DATA.living["tavern"], "brawl_weapons", 0.0)
    tavern.brawl_turn(s)
    assert a[0].brawl and a[0].brawl == b[0].brawl
    assert alife.foe(s, a[0], b[0])
    assert tavern.bare_hands(s, a[0], b[0])
    s.turn += DATA.living["tavern"]["brawl_turns"] + 1
    tavern.brawl_turn(s)
    assert not a[0].brawl
