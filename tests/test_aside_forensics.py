"""Nhờ người chắn đường tránh sang bên (aside.py) và phân tích dấu vết, truy vết (forensics.py)."""

import pytest

from game import camps, forensics
from game.containers import Container
from game.data import load_game_data
from game.world import GameState
from game.world_map import Tile, distance

DATA = load_game_data()


def world(seed=0):
    s = GameState.new_world(DATA, seed, years=20, name="T")
    s.player.character.immortal = True
    return s


def _next_to(s, who):
    s.player.x, s.player.y = next(p for p in sorted(s.zone_cells) if distance(p, who.pos) == 1
                                  and s.active_actor_at(*p) is None)
    s.update_fov()


def _resident(s):
    return [e for e in camps.members(s, camps.here(s)) if e.role == camps.RESIDENT][0]


# --- nhờ tránh đường --------------------------------------------------------------------------------


# --- dấu vết ----------------------------------------------------------------------------------------

def test_npcs_leave_footprints_and_fights_leave_blood():
    s = world()
    for _ in range(30):
        s.command("wait")
    feet = [t for t in forensics.traces(s) if t.kind == "foot"]
    assert feet and all(s.map.tile(*t.pos).id not in DATA.living["forensics"]["no_prints"] for t in feet)
    r = _resident(s)
    thug = s._make_enemy("scavver", *next(p for p in sorted(s.zone_cells) if distance(p, r.pos) == 1
                                          and s.active_actor_at(*p) is None))
    s.enemies.append(thug)
    s.attack(thug, r, *s.attack_option(thug, r))
    kinds = {t.kind for t in forensics.traces(s) if t.pos == r.pos}
    assert "fight" in kinds


def test_traces_fade_and_rain_washes_footprints():
    s = world()
    s.turn = 1000
    t = forensics.Trace(1, 1, "foot", 1000 - 200, "A", "dan_cu")
    forensics.traces(s).append(t)
    s.turn = 1000 - 1000 % 10 + 10
    forensics.tick(s)
    assert t in forensics.traces(s)
    s.climate.weather_id = "mua_rao"
    forensics.tick(s)
    assert t not in forensics.traces(s)                 # mưa: dấu chân mất nhanh gấp rain_mult


def _scene(s):
    """Một vụ ẩu đả có dấu chân kẻ gây chuyện dẫn đi."""
    r = _resident(s)
    thug = s._make_enemy("scavver", *next(p for p in sorted(s.zone_cells) if distance(p, r.pos) == 1
                                          and s.active_actor_at(*p) is None))
    s.enemies.append(thug)
    s.attack(thug, r, *s.attack_option(thug, r))
    forensics.footprint(s, thug, r.pos)
    _next_to(s, r)
    return r, thug


@pytest.mark.parametrize("level,expect", [(0, "chẳng hiểu"), (1, "nhận ra"), (2, "khá rõ"), (3, "như đọc sách")])
def test_analysis_depends_on_skill(monkeypatch, level, expect):
    s = world()
    r, thug = _scene(s)
    monkeypatch.setattr(forensics, "insight", lambda st: level)
    monkeypatch.setattr(forensics, "pool", lambda st, corpse=False: forensics.DicePool())
    assert s.command("analyze", r.pos)
    lines = s.analysis
    assert expect in lines[0]
    text = " ".join(lines)
    if level >= 1:
        assert "ẩu đả" in text or "súng" in text
    if level >= 3:
        assert thug.name in text and forensics.tracking(s)["ref"] is thug
        assert forensics.track_line(s).startswith(f"Truy vết {thug.name}")
        assert forensics.track_cells(s)
    else:
        assert thug.name not in text and forensics.tracking(s) is None


def test_skill_and_wits_give_insight():
    s = world()
    c = s.player.character
    c.attributes["wits"], c.skills["scout"] = 2, 0
    c.talents = {}
    low = forensics.insight(s)
    c.attributes["wits"], c.skills["scout"] = 4, 4
    assert forensics.insight(s) == low + 3
    assert DATA.skills["scout"]["name"] == "Quan sát" and len(DATA.skills) == 12


def test_keen_eyes_find_hidden_nooks_and_buried_things(monkeypatch):
    s = world()
    r = _resident(s)
    _next_to(s, r)
    spot = next(p for p in sorted(s.zone_cells) if distance(p, s.player.pos) == 2 and s.active_actor_at(*p) is None)
    s.containers[spot] = Container("wall_cache", *spot, "t", found=False)
    s.map.set_tile(*spot, Tile.from_data(DATA.tiles["wall"]))
    s.zone_cells.discard(spot)
    monkeypatch.setattr(forensics, "insight", lambda st: 3)
    monkeypatch.setitem(DATA.living["forensics"], "cache_chance", 1.0)
    s.command("analyze")
    assert s.containers[spot].found
    assert any("đào lên" in x or "đánh rơi" in x for x in s.analysis)
    before = sum(not p.empty for p in s.piles.values())
    s.command("analyze")                                  # cùng chỗ: không đào ra thêm lần nữa
    assert sum(not p.empty for p in s.piles.values()) == before


def test_corpse_tells_how_and_who(monkeypatch):
    s = world()
    r = _resident(s)
    thug = s._make_enemy("scavver", *next(p for p in sorted(s.zone_cells) if distance(p, r.pos) == 1
                                          and s.active_actor_at(*p) is None))
    s.enemies.append(thug)
    r.character.health = 1
    for _ in range(20):
        if not r.active:
            break
        s.attack(thug, r, *s.attack_option(thug, r))
    if r.dying:
        r.dying = 0
        r.character.dead = True
        s._enemy_down(r)
    assert not r.active
    _next_to(s, r)
    monkeypatch.setattr(forensics, "insight", lambda st: 3)
    s.command("analyze", r.pos)
    text = " ".join(s.analysis)
    assert "chết vì" in text and thug.name in text
