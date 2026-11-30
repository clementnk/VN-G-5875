"""Đạn, ném, phân rã / đập bể (workshop.py), xác nhận khi đánh người trung lập, tin đồn (rumors.py)."""

import random


from game import camps, rumors, workshop
from game.character import Character
from game.data import load_game_data
from game.gear import Weapon
from game.world import GameState
from game.world_map import Tile

DATA = load_game_data()
FAR = "." * 30
SIZE = (100, 34)


def hero(weapon="sung_kip"):
    c = Character(data=DATA, name="Bạn", attributes={"strength": 3, "agility": 3, "wits": 3, "empathy": 2},
                  skills={"shoot": 2, "tech": 2, "fight": 1})
    c.weapon = Weapon.from_data(DATA, weapon)
    return c


def state(rows, spawns=None, weapon="sung_kip"):
    s = GameState.from_rows(DATA, rows, spawns or {}, rng=random.Random(2), player_character=hero(weapon))
    s.world_rng = random.Random(4)
    s.player.character.immortal = True
    s.update_fov()
    return s


def world():
    s = GameState.new_world(DATA, 0, years=20, name="T")
    s.player.character.immortal = True
    return s


# --- đạn -------------------------------------------------------------------------------------

def test_player_starts_with_ammo_and_each_shot_uses_one():
    s = state(["@...r" + FAR], {"r": "glow_rat"})
    start = s.supplies["dan_chi"]
    assert start == DATA.workshop["ammo"]["start_rounds"]
    s.command("fire_at", (4, 0))
    assert s.supplies["dan_chi"] == start - 1


def test_no_ammo_means_fists():
    s = state(["@r" + FAR], {"r": "glow_rat"})
    s.supplies.clear()
    w, band = s.attack_option(s.player, s.active_actor_at(1, 0))
    assert w.id == "fists"
    s.command("fire_at", (1, 0))
    assert any("hết đạn" in m for m in s.messages)
    far = state(["@...r" + FAR], {"r": "glow_rat"})
    far.supplies.clear()
    assert far.attack_option(far.player, far.active_actor_at(4, 0)) is None     # tay không thì không với tới


def test_enemy_ammo_runs_out_and_drops():
    s = state(["@...s" + FAR], {"s": "scavver"})
    e = s.active_actor_at(4, 0)
    lo, hi = DATA.workshop["ammo"]["npc_rounds"]
    assert lo <= e.ammo <= hi
    e.ammo = 0
    assert s.attack_option(e, s.player) is None          # hết đạn: phải lại gần đánh tay không
    e.ammo = 3
    e.character.take_damage(99, s.rng)
    s._enemy_died(e)
    pile = s.piles[e.pos]
    assert sum(n for sup, n in pile.items.items() if sup.id == "dan_chi") == 3


def test_explosive_is_used_up():
    s = state(["@..r" + FAR], {"r": "glow_rat"}, weapon="hoa_cau")
    s.command("fire_at", (3, 0))
    assert s.player.character.weapon is None


def test_crafted_gun_needs_ammo():
    from game.crafting import SCRAP, plan_craft
    from collections import Counter
    plan = plan_craft(DATA, "súng ống thép", Counter({"ong_sat": 3, "lo_xo": 2, "thuoc_sung": 2, SCRAP: 20}))
    assert plan.result["type"] == "weapon" and plan.result["fields"]["ammo"] == "dan_ghem"


def test_ammo_and_tools_are_craftable():
    s = state(["@" + FAR])
    s.supplies.update({"thuoc_sung": 2, "ong_sat": 1})
    s.scrap = 10
    names = [p.name for p in s.craftable()]
    assert any("Đạn ghém" in n for n in names) and "Xà beng" in names
    plan = next(p for p in s.craftable() if p.name.startswith("Đạn ghém"))
    s.command("craft", plan)
    assert s.supplies["dan_ghem"] == 3


# --- ném -------------------------------------------------------------------------------------

def test_throw_knife_lands_at_target():
    s = state(["@..r" + FAR], {"r": "glow_rat"}, weapon="dao_rua")
    assert s.command("throw", (3, 0))
    assert s.player.character.weapon is None
    assert any(g.id == "dao_rua" for g in s.piles[(3, 0)].gear)


def test_thrown_gun_hurts_little():
    s = state(["@" + FAR])
    gun = s.thrown_weapon(Weapon.from_data(DATA, "sung_mat49"))
    knife = s.thrown_weapon(Weapon.from_data(DATA, "dao_rua"))
    assert gun.damage == DATA.workshop["throw"]["gun_damage"] and gun.ammo == "" and gun.skill == "shoot"
    assert knife.damage == DATA.weapons["dao_rua"]["damage"]


# --- phân rã ---------------------------------------------------------------------------------

def _put(s, pos, tile):
    s.map.set_tile(*pos, Tile.from_data(DATA.tiles[tile]))


def test_salvage_object_needs_tools():
    s = state(["@." + FAR])
    _put(s, (1, 0), "car_wreck")
    s.containers.pop((1, 0), None)
    assert "cần đồ" in workshop.object_check(s, (1, 0), False)
    s.supplies.update({"tua_vit": 1, "xa_beng": 1})
    assert workshop.object_check(s, (1, 0), False) is None
    before = sum(s.supplies.values())
    s.command("salvage", (1, 0), False)
    assert s.map.tile(1, 0).id == "rubble"
    assert sum(s.supplies.values()) > before


def test_weapons_count_as_tools():
    s = state(["@." + FAR], weapon="dao_rua")
    _put(s, (1, 0), "bamboo")
    assert workshop.object_check(s, (1, 0), False) is None          # rựa để chặt
    s.command("salvage", (1, 0), False)
    assert s.supplies["than_tre"] >= 2 and s.map.tile(1, 0).id == "weeds"


def test_smash_without_tools_is_noisy_and_poor():
    s = state(["@." + FAR, "#" * 32, "." * 6 + "r" + "." * 25], {"r": "glow_rat"}, weapon="fists")
    _put(s, (1, 0), "bike_wreck")
    s.containers.pop((1, 0), None)
    rat = s.active_actor_at(6, 2)
    s.command("salvage", (1, 0), True)
    assert s.map.tile(1, 0).id == "floor"
    assert rat.last_seen_player is not None                         # đập bể ồn: chuột nghe thấy


def test_big_things_need_something_to_smash_with():
    s = state(["@." + FAR], weapon="fists")
    _put(s, (1, 0), "car_wreck")
    s.containers.pop((1, 0), None)
    assert "đập" in workshop.object_check(s, (1, 0), True)
    s.player.character.weapon = Weapon.from_data(DATA, "bua_ta")
    assert workshop.object_check(s, (1, 0), True) is None


def test_container_must_be_emptied_first():
    s = world()
    pos = next(p for p in sorted(s.containers) if s.map.tile(*p).id in DATA.workshop["objects"])
    box = s.containers[pos]
    s.player.x, s.player.y = next((pos[0] + dx, pos[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                                  if s.map.walkable(pos[0] + dx, pos[1] + dy))
    box.found = True
    assert "Lục" in workshop.object_check(s, pos, False)


def test_salvage_items_in_bag(monkeypatch):
    monkeypatch.setitem(DATA.workshop["salvage"], "fail_keep", 1.0)    # tung hỏng cũng giữ đủ
    s = state(["@" + FAR])
    s.supplies.update({"dong_ho_qua_quyt": 1, "tua_vit": 1})
    entries = workshop.bag_entries(s)
    assert ("item", "dong_ho_qua_quyt") in [(k, r) for k, r, _ in entries]
    s.command("salvage_bag", "item", "dong_ho_qua_quyt", False)
    assert "dong_ho_qua_quyt" not in s.supplies and s.supplies["may_dong_ho"] >= 1


def test_everything_in_bag_has_a_recipe():
    s = state(["@" + FAR])
    for iid, it in DATA.items.items():
        if it["kind"] != "material":
            assert workshop.item_recipe(s, iid) is not None, iid
    for wid in DATA.weapons:
        if wid != "fists" and DATA.weapons[wid]["category"] != "natural":
            assert workshop.gear_recipe(s, Weapon.from_data(DATA, wid)) is not None, wid


def test_smash_held_gun():
    s = state(["@" + FAR], weapon="sung_mat49")
    s.command("salvage_bag", "held", "held", True)
    assert s.player.character.weapon is None


# --- xác nhận đánh người trung lập -------------------------------------------------------------

def _neutral_state():
    s = state(["@w" + FAR], {"w": "lu_khach"})
    w = s.active_actor_at(1, 0)
    w.attitude, w.faction = "neutral", ""
    return s, w


# --- tin đồn ----------------------------------------------------------------------------------

def _witnessed_world():
    s = world()
    cells = sorted(s.zone_cells, key=lambda p: (abs(p[0] - s.player.x) + abs(p[1] - s.player.y)))
    free = [p for p in cells if s.active_actor_at(*p) is None and p != s.player.pos]
    victim = s._make_enemy("lu_khach", *free[0])
    witness = s._make_enemy("lu_khach", *free[1])
    for e in (victim, witness):
        e.attitude, e.faction = "neutral", ""
        s.enemies.append(e)
    s.update_fov()
    return s, victim, witness


def test_people_have_names_and_activities():
    s, victim, witness = _witnessed_world()
    assert victim.name.startswith("Lữ khách ") and witness.name.startswith("Lữ khách ")
    assert victim.character.sex in ("male", "female")
    assert rumors.activity(s, victim).startswith("đang")
    rat = s._make_enemy("glow_rat", 0, 0)
    assert rumors.activity(s, rat) == "" and rat.name == DATA.enemies["glow_rat"]["name"]


def test_killing_neutral_in_front_of_witness_makes_rumor():
    s, victim, witness = _witnessed_world()
    victim.character.take_damage(99, s.rng)
    s._kill_deed(victim, True)
    r = rumors.all_rumors(s)[-1]
    assert r.deed == "kill_neutral" and victim.name in r.text and witness.name in r.witnesses
    assert rumors.knows(s, witness, r) and rumors.goodwill(s, witness) < 0


def test_no_witness_no_rumor():
    s = state(["@w" + FAR], {"w": "lu_khach"})
    s.world = None
    assert rumors.deed(s, "kill_neutral") is None
    s2 = world()
    for e in s2.enemies:
        e.character.dead = True
    assert rumors.deed(s2, "theft", what="tủ") is None


def test_rumor_spreads_to_neighbors_and_fades(monkeypatch):
    s, victim, witness = _witnessed_world()
    r = rumors.deed(s, "spare", victim=victim)
    for day in range(1, 15):
        monkeypatch.setattr(rumors, "today", lambda st, d=day: d)
        rumors.new_day(s)
    assert len(r.known) > 1
    monkeypatch.setattr(rumors, "today", lambda st: 200)
    rumors.new_day(s)
    assert r not in rumors.all_rumors(s)


def test_avenger_hunts_you():
    s, victim, witness = _witnessed_world()
    r = rumors.deed(s, "kill_neutral", victim=victim)
    before = len(s.enemies)
    assert rumors.start_event(s, r, "avenger", random.Random(1))
    new = s.enemies[before:]
    assert new and all(s.hostile(e) and e.last_seen_player == s.player.pos for e in new)
    assert victim.name in new[0].name


def test_grateful_visitor_brings_gift():
    s, victim, witness = _witnessed_world()
    r = rumors.deed(s, "spare", victim=victim)
    before = len(s.enemies)
    assert rumors.start_event(s, r, "gratitude", random.Random(2))
    guest = s.enemies[before]
    assert not s.hostile(guest) and guest.called > 0 and guest.gift
    scrap, items = s.scrap, sum(s.supplies.values())
    rumors.arrived(s, guest)
    assert s.scrap > scrap or sum(s.supplies.values()) > items
    assert not guest.gift


def test_theft_in_camp_is_seen():
    from game.containers import Container
    s = world()
    camp = camps.here(s)
    resident = next(e for e in camps.members(s, camp) if e.role == camps.RESIDENT)
    spots = [(resident.x + dx, resident.y + dy) for dx in (-2, -1, 1, 2) for dy in (-1, 0, 1)]
    box_pos = next(p for p in spots if p in s.zone_cells and s.active_actor_at(*p) is None)
    s.containers[box_pos] = Container("jar", *box_pos, "t")
    _put(s, box_pos, "jars")
    s.player.x, s.player.y = next((box_pos[0] + dx, box_pos[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                                  if s.map.walkable(box_pos[0] + dx, box_pos[1] + dy)
                                  and s.active_actor_at(box_pos[0] + dx, box_pos[1] + dy) is None)
    s.update_fov()
    assert rumors.witnesses(s, box_pos)                  # người dân đứng ngay đó
    s.command("search", box_pos)
    r = rumors.all_rumors(s)[-1]
    assert r.deed == "theft" and "chum vại" in r.text
    assert any("nhìn thấy bạn lục đồ" in m for m in s.messages)


def test_rumors_survive_save(tmp_path):
    from game import save
    s, victim, witness = _witnessed_world()
    rumors.deed(s, "spare", victim=victim)
    t = save.load_game(save.save_game(s, tmp_path / "r.sav"), DATA)
    assert [r.text for r in rumors.all_rumors(t)] == [r.text for r in rumors.all_rumors(s)]


def test_nothing_to_throw_with_bare_hands():
    s = state(["@.r" + FAR], {"r": "glow_rat"}, weapon="fists")
    assert not s.command("throw", (2, 0))


def test_talking_tells_you_the_rumor():
    s, victim, witness = _witnessed_world()
    r = rumors.deed(s, "spare", victim=victim)
    assert rumors.talk_line(s, witness) is not None and r.heard
    assert rumors.talk_line(s, witness) is None                     # không kể lại lần hai
    assert rumors.heard(s) == [r]
