"""Bản đồ tổng Nam Bộ (phím m) và đi nhanh."""


from game import fast_travel as ft
from game.data import load_game_data
from game.world import GameState

DATA = load_game_data()


def world(seed=42):
    s = GameState.new_world(DATA, seed, years=40, name="An")
    s.enemies.clear()
    return s


# --- địa lý ------------------------------------------------------------------


def test_whole_country_is_one_connected_grid():
    """Đi bộ được từ Lạng Sơn tới Cà Mau qua các vùng kề nhau."""
    from collections import deque
    pos = {(r["x"], r["y"]): rid for rid, r in DATA.regions.items()}
    assert len(pos) == len(DATA.regions)                        # không hai vùng trùng ô
    seen, todo = {"lang_son"}, deque(["lang_son"])
    while todo:
        r = DATA.regions[todo.popleft()]
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = pos.get((r["x"] + dx, r["y"] + dy))
                if n and n not in seen:
                    seen.add(n)
                    todo.append(n)
    assert seen == set(DATA.regions)


# --- bản đồ ------------------------------------------------------------------


# --- đi nhanh ------------------------------------------------------------------

def test_route_and_plan():
    s = world()
    path = ft.route(s, "can_gio")
    assert path[0] == s.region_id and path[-1] == "can_gio"
    for a, b in zip(path, path[1:]):
        ra, rb = DATA.regions[a], DATA.regions[b]
        assert max(abs(ra["x"] - rb["x"]), abs(ra["y"] - rb["y"])) == 1
    p = ft.plan(s, "can_gio")
    assert p.ok and abs(p.hours - sum(ft.hop_hours(s, r) for r in path[1:]) * ft.move_factor(s)) < 1e-9
    assert not ft.plan(s, s.region_id).ok


def test_cannot_leave_with_enemies_near():
    s = GameState.new_world(DATA, 42, years=40, name="An")
    e = s._make_enemy("scavver", s.player.x + 2, s.player.y)
    s.enemies.append(e)
    s.update_fov()
    if e.pos in s.visible:
        assert not ft.plan(s, "can_gio").ok


def test_vehicle_needs_fuel():
    from game.vehicles import Vehicle
    s = world()
    v = Vehicle.from_data(DATA, "xe_may", *s.player.pos, 1)
    s.vehicle = v
    p = ft.plan(s, "can_gio")
    assert not p.ok and "nhiên liệu" in p.reason
    v.fuel = v.fuel_max
    far = ft.plan(s, "thu_dau_mot")
    assert far.hours < ft.plan(world(), "thu_dau_mot").hours   # đi xe nhanh hơn


def test_travel_is_deterministic(monkeypatch):
    a, b = world(9), world(9)
    a.command("fast_travel", "nhon_trach")
    b.command("fast_travel", "nhon_trach")
    ra, rb = a.last_travel, b.last_travel
    assert (ra.arrived, ra.stop_region, ra.event, ra.minutes) == (rb.arrived, rb.stop_region, rb.event, rb.minutes)


def test_arrival_report(monkeypatch):
    monkeypatch.setitem(DATA.travel, "event_chance", 0.0)
    monkeypatch.setitem(DATA.travel, "event_per_danger", 0.0)
    s = world()
    turn, day_clock = s.turn, (s.climate.day, s.climate.clock)
    assert s.command("fast_travel", "can_gio") is False      # đi nhanh không tính là lượt thường
    r = s.last_travel
    assert r.arrived and s.region_id == "can_gio" and r.stop_region == "can_gio"
    assert s.turn - turn == r.minutes // DATA.rules["world"]["minutes_per_turn"]
    assert (s.climate.day, s.climate.clock) != day_clock
    assert r.pace and "dự kiến" in r.pace or "như" in r.pace
    assert s.player.pos in s.zone_cells


def test_event_stops_trip_midway(monkeypatch):
    monkeypatch.setitem(DATA.travel, "event_chance", 1.0)
    s = world()
    path = ft.route(s, "can_gio")
    s.command("fast_travel", "can_gio")
    r = s.last_travel
    assert not r.arrived and r.event and r.stop_region == path[1] and s.region_id == path[1]
    assert r.event_text and "{" not in r.event_text
    if r.event in ("people", "beasts"):
        assert any(e.active for e in s.enemies)
    else:
        assert any(b.kind in ("car_trunk", "drum") for b in s.containers.values())
