"""Khu vực trong vùng (areas.py): chia mảng, đi lại bằng một cú bấm, phục kích, giao tranh."""

import pytest

from game import areas
from game.data import load_game_data
from game.world import GameState
from game.world_map import distance

DATA = load_game_data()


def world(seed=42):
    s = GameState.new_world(DATA, seed, name="T")
    s.player.character.immortal = True
    return s


def other_area(s):
    here = areas.current(s)
    return next(a for a in areas.areas(s) if not a.blocked and a.index != here.index)


def test_areas_cover_the_whole_map_once():
    s = world()
    cols, rows = areas.grid(s)
    all_areas = areas.areas(s)
    assert len(all_areas) == cols * rows
    for x in range(s.map.width):
        for y in range(s.map.height):
            assert sum(a.contains((x, y)) for a in all_areas) == 1
    for a in all_areas:
        assert a.name
        if not a.blocked:
            assert a.anchor in a.cells and a.contains(a.anchor) and a.anchor in s.zone_cells


def test_player_starts_inside_a_reachable_area():
    s = world()
    here = areas.current(s)
    assert not here.blocked and here.contains(s.player.pos)


def test_camp_area_is_named_after_the_village():
    from game import camps
    for seed in range(20):
        s = world(seed)
        camp = camps.here(s)
        if camp is None:
            continue
        a = areas.at(s, camp.center)
        assert a.kind == "camp" and a.name == camp.name and "xóm có người buôn bán" in a.features
        return
    pytest.skip("không seed nào có xóm")


def test_position_names():
    assert areas.position_name(0, 0, 3, 3) == "Tây Bắc"
    assert areas.position_name(1, 1, 3, 3) == "Trung tâm"
    assert areas.position_name(2, 1, 3, 3) == "Đông"
    assert areas.position_name(1, 2, 3, 3) == "Nam"


def test_enter_moves_player_and_spends_travel_time(monkeypatch):
    monkeypatch.setitem(DATA.areas["areas"], "ambush_base", 0.0)
    monkeypatch.setitem(DATA.areas["areas"], "ambush_per_danger", 0.0)
    s = world()
    dest = other_area(s)
    turn = s.turn
    here = areas.current(s)
    assert areas.enter(s, dest.index)
    assert areas.current(s).index == dest.index
    assert s.turn >= turn + 1
    assert s.turn - turn <= areas.travel_turns(s, here, dest) + 1
    assert "Bạn tới" in " ".join(s.messages[-5:])


def test_enter_same_or_blocked_area_does_nothing():
    s = world()
    here = areas.current(s)
    assert not areas.enter(s, here.index)
    assert not areas.enter(s, 99)
    blocked = next((a for a in areas.areas(s) if a.blocked), None)
    if blocked is not None:
        turn = s.turn
        assert not areas.enter(s, blocked.index) and s.turn == turn


def test_ambush_on_the_road(monkeypatch):
    monkeypatch.setitem(DATA.areas["areas"], "ambush_base", 1.0)
    monkeypatch.setitem(DATA.areas["areas"], "ambush_max", 1.0)
    monkeypatch.setitem(DATA.areas["areas"], "sneak_per_level", 0.0)
    s = world()
    before = len(s.enemies)
    dest = other_area(s)
    assert areas.ambush_chance(s, dest) == 1.0
    assert areas.enter(s, dest.index)
    new = s.enemies[before:]
    assert new and "phục kích" in " ".join(s.messages[-6:])
    lo, hi = DATA.areas["areas"]["ambush_distance"]
    for e in new:
        assert e.last_seen_player is not None and s.hostile(e)
        assert distance(e.pos, s.player.pos) <= hi + 2
    assert areas.in_combat(s)
    assert set(areas.foes(s)) & set(new)


def test_no_ambush_when_chance_is_zero(monkeypatch):
    monkeypatch.setitem(DATA.areas["areas"], "ambush_base", 0.0)
    monkeypatch.setitem(DATA.areas["areas"], "ambush_per_danger", 0.0)
    s = world()
    before = len(s.enemies)
    areas.enter(s, other_area(s).index)
    assert not any("phục kích" in m for m in s.messages)
    assert all(not e.last_seen_player or e in s.enemies[:before] for e in s.enemies)


def test_ambush_is_more_likely_at_night_and_in_the_forest(monkeypatch):
    s = world()
    a = other_area(s)
    a.kind = "camp"
    calm = areas.ambush_chance(s, a)
    a.kind = "forest"
    wild = areas.ambush_chance(s, a)
    assert wild > calm
    s.climate.minutes += 15 * 60                   # 21 giờ: ban đêm
    assert areas.ambush_chance(s, a) >= wild


def test_fleeing_needs_a_move_roll(monkeypatch):
    monkeypatch.setitem(DATA.areas["areas"], "ambush_base", 0.0)
    monkeypatch.setitem(DATA.areas["areas"], "ambush_per_danger", 0.0)
    s = world()
    foe = s._make_enemy("feral_hound", *next(p for p in sorted(s.zone_cells) if distance(p, s.player.pos) == 2))
    foe.last_seen_player = s.player.pos
    s.enemies.append(foe)
    s.update_fov()
    assert areas.in_combat(s)
    dest = other_area(s)
    monkeypatch.setattr(s, "skill_roll", lambda skill, mod=0: False)
    turn = s.turn
    assert not areas.enter(s, dest.index)
    assert s.turn == turn + 1 and "chặn lại" in " ".join(s.messages[-4:])
    monkeypatch.setattr(s, "skill_roll", lambda skill, mod=0: True)
    assert areas.enter(s, dest.index) and areas.current(s).index == dest.index


def test_strike_closes_in_then_hits(monkeypatch):
    s = world()
    p = next(q for q in sorted(s.zone_cells) if distance(q, s.player.pos) == 3 and s.active_actor_at(*q) is None)
    foe = s._make_enemy("feral_hound", *p)
    foe.last_seen_player = s.player.pos
    s.enemies.append(foe)
    from game.gear import Weapon
    s.player.character.weapon = Weapon.from_data(DATA, "fists")
    d0 = distance(s.player.pos, foe.pos)
    turn = s.turn
    areas.strike(s, foe)
    assert s.turn == turn + 1
    assert distance(s.player.pos, foe.pos) < d0 or not foe.active


def test_approach_walks_next_to_a_person():
    s = world()
    target = next(p for p in sorted(s.zone_cells) if 4 <= distance(p, s.player.pos) <= 6)
    assert areas.approach(s, target, 1)
    assert distance(s.player.pos, target) <= 1


def test_leave_goes_to_the_neighbouring_region(monkeypatch):
    monkeypatch.setitem(DATA.areas["areas"], "ambush_base", 0.0)
    monkeypatch.setitem(DATA.areas["areas"], "ambush_per_danger", 0.0)
    s = world()
    (d, nb), *_ = areas.neighbors(s)
    assert areas.leave(s, *d)
    assert s.region_id == nb["id"] and not areas.current(s).blocked


def test_scout_finds_hidden_containers(monkeypatch):
    monkeypatch.setitem(DATA.containers["search"], "notice_chance", 1.0)
    s = world()
    here = areas.current(s)
    for b in s.containers.values():
        b.found = False
    areas.scout(s)
    assert all(b.found for b in s.containers.values() if here.contains(b.pos))


def test_area_cards_badges_show_travel_time():
    from game.ui import hub
    from game.ui.app import App
    s = world()
    app = App(s, headless=True, size=(1280, 760))
    cards = hub.area_cards(app)
    assert len(cards) == len(areas.areas(s))
    assert any(c.selected for c in cards)
    assert all("phút" in c.badge for c in cards if not c.selected and c.enabled)
