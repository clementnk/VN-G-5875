"""Phần 6: thế giới random (loot, gặp gỡ, ngày/đêm, thời tiết, lam chướng, sinh bản đồ, đi giữa các vùng)."""

import random
from collections import Counter

import pytest

from game.character import Character
from game.climate import Climate
from game.data import load_game_data
from game.gear import Weapon
from game.loot import Pile, roll_entries, roll_loot, weighted_choice
from game.mapgen import BIOMES, generate_rows, reachable
from game.overworld import (
    START_SAFE_DISTANCE, World, direction_name, encounter_entries, roll_encounter, roll_encounter_entry,
)
from game.world import GameState
from game.world_map import GameMap, distance

DATA = load_game_data()
N = 20000
TOLERANCE = 0.015  # sai số tần suất cho phép (tuyệt đối)


def assert_matches_weights(counts: Counter, entries: list[dict], n: int, key=id) -> None:
    total = sum(e["weight"] for e in entries)
    for e in entries:
        expected = e["weight"] / total
        actual = counts[key(e)] / n
        assert abs(actual - expected) < TOLERANCE, (e, expected, actual)


def player() -> Character:
    c = Character(data=DATA, name="Bạn", attributes={"strength": 2, "agility": 2, "wits": 2, "empathy": 2})
    c.weapon = Weapon.from_data(DATA, "sung_kip")
    return c


def world_state(seed=1) -> GameState:
    return GameState.new_world(DATA, seed, player_character=player())


# --- loot --------------------------------------------------------------------

@pytest.mark.parametrize("table", sorted(DATA.loot_tables))
def test_loot_frequency_matches_weights(table):
    rng = random.Random(42)
    counts = Counter()
    rolls = 0
    for _ in range(N // DATA.loot_tables[table]["rolls"]):
        for entry in roll_entries(DATA, table, rng):
            counts[id(entry)] += 1
            rolls += 1
    from game.eras import entry_ok
    live = [e for e in DATA.loot_tables[table]["entries"] if entry_ok(DATA, e)]   # đồ chưa tới thời kỳ: không rơi
    assert_matches_weights(counts, live, rolls)
    assert all(counts[id(e)] == 0 for e in DATA.loot_tables[table]["entries"] if not entry_ok(DATA, e))


def test_weighted_choice_needs_positive_total():
    with pytest.raises(ValueError):
        weighted_choice([{"weight": 0}], random.Random(0))


def test_loot_is_reproducible_and_gear_is_worn():
    a = roll_loot(DATA, "cache_rare", random.Random(3))
    b = roll_loot(DATA, "cache_rare", random.Random(3))
    assert a.describe() == b.describe() and not a.empty
    for seed in range(200):
        for g in roll_loot(DATA, "cache_city", random.Random(seed)).gear:
            assert 1 <= g.rating <= g.max_rating or g.max_rating == 0


def test_pile_merge_and_describe():
    p = Pile(3, [Weapon.from_data(DATA, "dao_rua")])
    p.merge(Pile(2))
    assert p.scrap == 5 and "Dao rựa" in p.describe() and not p.empty
    assert Pile().empty and Pile().describe() == "không có gì"


# --- gặp gỡ ------------------------------------------------------------------

@pytest.mark.parametrize("table", sorted(DATA.encounters))
@pytest.mark.parametrize("phase", ["day", "night"])
def test_encounter_frequency_matches_weights(table, phase):
    rng = random.Random(7)
    entries = encounter_entries(DATA, table, phase)
    counts = Counter(id(roll_encounter_entry(DATA, table, phase, rng)) for _ in range(N))
    assert_matches_weights(counts, entries, N)


def test_encounter_time_filter():
    day = encounter_entries(DATA, "rural", "day")
    night = encounter_entries(DATA, "rural", "night")
    assert all(e["time"] != "night" for e in day)
    assert all(e["time"] != "day" for e in night)
    assert encounter_entries(DATA, "rural", "dawn") == day  # bình minh tính là ngày


def test_encounter_group_size_in_range():
    rng = random.Random(1)
    for _ in range(500):
        members = roll_encounter(DATA, "city", "day", rng)
        assert 1 <= len(members) <= 5 and all(m in DATA.enemies for m in members)


def test_direction_name():
    assert direction_name((5, 5), (5, 0)) == "bắc"
    assert direction_name((5, 5), (9, 9)) == "đông nam"
    assert direction_name((5, 5), (0, 4)) == "tây"


# --- ngày/đêm, thời tiết --------------------------------------------------------

def test_clock_and_phases():
    c = Climate(DATA)
    assert (c.day, c.clock, c.phase) == (1, "06:00", "dawn")
    for hour, phase in [(3, "night"), (5, "dawn"), (12, "day"), (17, "dusk"), (19, "night"), (23, "night")]:
        c.minutes = hour * 60
        assert c.phase == phase, hour
    c.minutes = 24 * 60 + 30
    assert (c.day, c.clock) == (2, "00:30")


def test_night_and_weather_shrink_sight():
    c = Climate(DATA, minutes=12 * 60, weather_id="nang")
    day_fov = c.fov_radius()
    c.minutes = 22 * 60
    assert c.fov_radius() < day_fov and c.enemy_sight_radius() < DATA.rules["world"]["enemy_sight_radius"]
    c.minutes, c.weather_id = 12 * 60, "giong"
    assert c.fov_radius() == day_fov - 3
    c.minutes = 22 * 60
    assert c.fov_radius() == DATA.rules["world"]["min_fov_radius"]  # không nhỏ hơn mức tối thiểu
    assert c.encounter_mult() == pytest.approx(DATA.rules["world"]["night_encounter_mult"] * 0.5)


def test_tick_announces_nightfall():
    c = Climate(DATA, minutes=19 * 60 - 1)
    assert any("Màn đêm" in m for m in c.tick(random.Random(0)))
    assert c.is_night


@pytest.mark.parametrize("weather_id", sorted(DATA.weather))
def test_weather_transition_matches_weights(weather_id):
    rng = random.Random(5)
    c = Climate(DATA, weather_id=weather_id)
    counts = Counter(c.next_weather(rng) for _ in range(N))
    nxt = DATA.weather[weather_id]["next"]
    total = sum(nxt.values())
    for wid, weight in nxt.items():
        assert abs(counts[wid] / N - weight / total) < TOLERANCE


def test_weather_changes_only_every_n_turns():
    every = DATA.rules["world"]["weather_change_every"]
    c = Climate(DATA, weather_id="giong")
    rng = random.Random(0)
    for _ in range(every - 1):
        c.tick(rng)
        assert c.weather_id == "giong"
    seen = set()
    for _ in range(every * 50):
        c.tick(rng)
        seen.add(c.weather_id)
    assert len(seen) > 2


# --- sinh bản đồ ---------------------------------------------------------------

@pytest.mark.parametrize("biome", sorted(BIOMES))
@pytest.mark.parametrize("seed", range(6))
def test_generated_map_is_valid_and_connected(biome, seed):
    w, h = DATA.rules["world"]["zone_size"]
    rows = generate_rows(biome, w, h, random.Random(seed), radiation=1)
    assert len(rows) == h and all(len(r) == w for r in rows)
    glyphs = {t["glyph"] for t in DATA.tiles.values()}
    assert {c for r in rows for c in r} <= glyphs
    gmap = GameMap.from_rows(DATA, rows)
    cells = reachable(gmap, (w // 2, h // 2))
    # đi được từ giữa bản đồ ra cả 4 mép (để sang vùng bên cạnh)
    assert any(y == 0 for _, y in cells) and any(y == h - 1 for _, y in cells)
    assert any(x == 0 for x, _ in cells) and any(x == w - 1 for x, _ in cells)
    assert len(cells) > w * h // 5


def test_same_seed_same_map_other_seed_other_map():
    a = generate_rows("urban", 64, 32, random.Random(9))
    assert a == generate_rows("urban", 64, 32, random.Random(9))
    assert a != generate_rows("urban", 64, 32, random.Random(10))


def test_unknown_biome():
    with pytest.raises(ValueError):
        generate_rows("moon", 40, 20, random.Random(0))


# --- thế giới -------------------------------------------------------------------

def test_world_grid_neighbors():
    world = World(DATA, 1)
    assert world.neighbor("hoc_mon", 1, 0)["id"] == "thu_dau_mot"
    assert world.neighbor("hoc_mon", 0, 1)["id"] == "tan_son_nhat"
    assert world.neighbor("hoc_mon", 0, -1) is None
    assert world.neighbor("nha_be", 0, 1)["id"] == "can_gio"


def test_zone_is_reproducible_per_seed():
    def fingerprint(seed, region):
        z = World(DATA, seed).build_zone(region)
        return z.game_map.rows(), sorted((p, pile.describe()) for p, pile in z.piles.items()), z.groups
    assert fingerprint(4, "quan_1") == fingerprint(4, "quan_1")
    assert fingerprint(4, "quan_1") != fingerprint(5, "quan_1")
    assert fingerprint(4, "quan_1")[0] != fingerprint(4, "cho_lon")[0]


@pytest.mark.parametrize("region", sorted(DATA.regions))
def test_zone_content_is_reachable(region):
    z = World(DATA, 2).build_zone(region)
    assert z.start in z.cells
    assert all(p in z.cells for p in z.piles)
    assert len(z.groups) >= 1
    for group in z.groups:
        assert distance(group[0][1], z.start) >= START_SAFE_DISTANCE
        for _, p in group:
            assert p in z.cells
    spots = [p for g in z.groups for _, p in g]
    assert len(spots) == len(set(spots))


def test_new_world_is_reproducible():
    a, b = world_state(11), world_state(11)
    assert a.map.rows() == b.map.rows()
    assert [(e.kind, e.pos) for e in a.enemies] == [(e.kind, e.pos) for e in b.enemies]
    assert a.region_id == "hoc_mon" and a.climate.clock == "06:00"
    assert not a.won and any("1/9/1858" in m for m in a.messages)


def walk_to_edge(s: GameState, dx: int) -> None:
    """Đặt người chơi ở mép bản đồ trên một ô đi được."""
    x = s.map.width - 1 if dx > 0 else 0
    s.player.x, s.player.y = min((p for p in s.zone_cells if p[0] == x), key=lambda p: p[1])
    s.enemies = [e for e in s.enemies if distance(e.pos, s.player.pos) > 3]


def test_travel_east_and_back():
    s = world_state(3)
    home_map = s.map
    walk_to_edge(s, 1)
    assert s.command("move", 1, 0) is True
    assert s.region_id == "thu_dau_mot" and s.player.x <= 2
    assert s.player.pos in s.zone_cells
    assert any("Thủ Dầu Một" in m for m in s.messages)
    walk_to_edge(s, -1)
    s.command("move", -1, 0)
    assert s.region_id == "hoc_mon" and s.map is home_map   # vùng cũ được giữ nguyên
    assert s.player.x >= s.map.width - 3


def test_cannot_leave_world_grid():
    s = world_state(3)
    s.player.x, s.player.y = min((p for p in s.zone_cells if p[1] == 0), key=lambda p: p[0])
    turn = s.turn
    assert s.command("move", 0, -1) is False
    assert s.turn == turn and s.region_id == "hoc_mon"
    assert "vùng hoang" in s.messages[-1]


def test_fixed_map_has_no_clock_or_encounters():
    s = GameState.load(DATA, "ruins", random.Random(1))
    assert s.climate is None and s.world is None
    assert s.fov_radius() == DATA.rules["world"]["fov_radius"]


def test_time_passes_and_night_shrinks_view():
    s = world_state(1)
    s.command("wait")
    assert s.climate.minutes == 6 * 60 + DATA.rules["world"]["minutes_per_turn"]
    day = len(s.visible)
    s.climate.minutes = 23 * 60
    s.update_fov()
    assert len(s.visible) < day


def test_light_fades_gradually_at_dawn_and_dusk():
    c = Climate(DATA)
    dark = DATA.rules["world"]["night_light"]
    levels = []
    for minute in range(4 * 60, 8 * 60, 15):       # 04:00 -> 08:00
        c.minutes = minute
        levels.append(c.light)
    assert levels[0] == dark and levels[-1] == 100
    assert levels == sorted(levels) and len(set(levels)) > 4   # sáng dần, nhiều nấc
    c.minutes = 18 * 60
    assert dark < c.light < 100                     # chạng vạng: đang tối dần
    c.minutes, day_icon = 12 * 60, c.sky_icon
    c.minutes = 22 * 60
    assert c.sky_icon != day_icon


def test_rest_waits_until_next_phase():
    s = world_state(1)
    s.enemies = []
    s.climate.minutes = 12 * 60                     # ban ngày -> chạng vạng lúc 17:00
    assert s.command("rest")
    assert s.climate.phase == "dusk"
    assert "Bạn nghỉ" in s.messages[-1]


def test_rest_refused_with_enemy_in_sight():
    s = GameState.from_rows(DATA, ["@.r"], {"r": "glow_rat"}, rng=random.Random(0))
    s.climate = Climate(DATA)
    minutes = s.climate.minutes
    assert not s.command("rest")
    assert s.climate.minutes == minutes and "kẻ địch" in s.messages[-1]
    s.climate = None
    assert not s.command("rest")                    # bản đồ vẽ tay: không có ngày đêm


# --- lam chướng ------------------------------------------------------------------

def test_radiation_builds_up_and_hurts(monkeypatch):
    monkeypatch.setitem(DATA.rules["world"], "rad_gain_chance", 1.0)
    s = GameState.from_rows(DATA, ["@X..", "...."], {}, rng=random.Random(0), player_character=player())
    assert s.radiation_level(s.player.pos) == 3      # ô bên cạnh nóng cũng tính
    hp = s.player.character.health
    s.command("wait")
    assert s.rads == 3 and any("Geiger" in m for m in s.messages)
    for _ in range(3):
        s.command("wait")
    assert s.rads == 12 and s.player.character.health == hp - 1


def test_roof_blocks_weather_radiation():
    s = world_state(1)
    s.climate.weather_id = "mua_phong_xa"
    outdoor = next(p for p in sorted(s.zone_cells) if not s.map.tile(*p).roof
                   and all(s.map.tile(*q).radiation == 0 for q in [(p[0] + dx, p[1] + dy)
                           for dx in (-1, 0, 1) for dy in (-1, 0, 1)] if s.map.in_bounds(*q)))
    assert s.radiation_level(outdoor) == DATA.weather["mua_phong_xa"]["radiation"]
    indoor = [p for p in s.zone_cells if s.map.tile(*p).roof]
    if indoor:
        assert s.radiation_level(indoor[0]) <= 2


# --- loot khi hạ địch, nhặt, trang bị ---------------------------------------------

def test_kill_drops_loot_then_pickup_and_equip():
    # thêm một con chuột ở xa để bản đồ chưa "thắng" khi thủ lĩnh gục
    s = GameState.from_rows(DATA, ["@.b" + "#" * 20 + "r"], {"b": "bandit_chief", "r": "glow_rat"},
                            rng=random.Random(0), player_character=player())
    boss = s.enemies[0]
    boss.character.take_damage(99, random.Random(0))
    s._enemy_down(boss)
    assert (2, 0) in s.piles and not s.piles[(2, 0)].empty   # cache_rare luôn có đồ
    s.player.x = 2
    s.command("pickup")
    assert (2, 0) not in s.piles and (s.inventory or s.scrap)
    assert s.command("pickup") is False
    s.inventory.insert(0, Weapon.from_data(DATA, "dao_rua"))
    s.command("equip", 0)
    assert s.player.character.weapon.id == "dao_rua"
    assert s.inventory[0].id == "sung_kip"
    assert s.command("equip", 99) is False


def test_world_random_play_never_crashes():
    for seed in range(3):
        s = world_state(seed)
        rng = random.Random(seed)
        for i in range(400):
            if s.game_over:
                break
            r = rng.random()
            if r < 0.75:
                d = [(1, 0), (0, 1), (-1, 0), (0, -1)][(i // 100) % 4]
                s.command("move", *(d if rng.random() < 0.6 else rng.choice([(1, 1), (-1, 1), (0, 1)])))
            elif r < 0.9:
                s.command("fire")
            else:
                s.command("pickup")
        assert s.turn > 0
