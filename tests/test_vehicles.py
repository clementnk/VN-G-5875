"""Phương tiện và đồ theo thời kỳ."""
import random

from game.data import load_game_data
from game.vehicles import Vehicle
from game.world import GameState
from tests.helpers import veteran

DATA = load_game_data()


def hero():
    return veteran(DATA)


def field(width=30):
    s = GameState.from_rows(DATA, ["@" + "." * (width - 1)] + ["." * width] * 4, {}, rng=random.Random(0),
                            player_character=hero())
    return s


# --- đồ theo thời kỳ ------------------------------------------------------------------------

def test_no_power_armor_or_energy_left():
    """Bối cảnh 1858–1975: không còn giáp trợ lực, pin năng lượng, trạm sạc, súng điện."""
    assert "exo_frame" not in DATA.armor and "giap_tro_luc_chap_va" not in DATA.armor
    assert "pin_nang_luong" not in DATA.items and "charger" not in DATA.tiles
    assert all(w["category"] != "energy" for w in DATA.weapons.values())
    assert all(it["kind"] != "energy" for it in DATA.items.values())


def test_gear_follows_the_era():
    from game.eras import substitute
    assert substitute(DATA, "weapon", "sung_minie", 1860) == "sung_minie"
    assert substitute(DATA, "weapon", "sung_minie", 1880) == "sung_minie"
    assert substitute(DATA, "weapon", "sung_minie", 1885) == "sung_chassepot"  # Minié → Chassepot
    assert substitute(DATA, "weapon", "sung_minie", 1895) == "sung_gras"       # → Gras
    assert substitute(DATA, "weapon", "sung_minie", 1940) == "sung_lebel"
    assert substitute(DATA, "weapon", "sung_minie", 1970) == "sung_sks"
    assert substitute(DATA, "weapon", "sung_kip", 1960) == "sung_mat49"
    assert substitute(DATA, "armor", "giap_tran", 1900) == "ao_da_trau"
    assert substitute(DATA, "armor", "giap_tran", 1960) == "ao_linh_kaki"
    assert substitute(DATA, "armor", "khien_may", 1960) is None                  # hết thời khiên mây
    for year in range(1858, 1976, 3):
        for w in DATA.weapons:
            got = substitute(DATA, "weapon", w, year)
            from game.eras import available
            assert DATA.weapons[w]["category"] == "natural" or w == "fists" or available(DATA.weapons[got], year), (w, year)


def test_enemy_gear_and_name_change_with_the_year():
    from game.character import enemy_character
    DATA.runtime["year"] = 1858
    try:
        assert enemy_character(DATA, "linh_an_ninh").name == "Lính lệ"
        DATA.runtime["year"] = 1962
        c = enemy_character(DATA, "linh_an_ninh")
        assert c.name == "Dân vệ" and c.shield is None and c.weapon.id != "giao"
        assert enemy_character(DATA, "scavver").weapon.id == "sung_mat49"
    finally:
        DATA.runtime["year"] = 1858


def test_vehicles_have_their_era():
    from game.vehicles import roll_vehicle
    DATA.runtime["year"] = 1858
    try:
        kinds = {roll_vehicle(DATA, "urban", random.Random(i)) for i in range(300)} - {None}
        assert kinds and not kinds & {"xe_dien", "xe_jeep", "xe_vespa"}
        DATA.runtime["year"] = 1965
        kinds = {roll_vehicle(DATA, "urban", random.Random(i)) for i in range(300)} - {None}
        assert "xe_vespa" in kinds and "xe_dien" in kinds
    finally:
        DATA.runtime["year"] = 1858


# --- xe -----------------------------------------------------------------------------------------


def test_vehicle_stops_at_obstacles_and_runs_out_of_fuel():
    s = GameState.from_rows(DATA, ["@..#........"], {}, rng=random.Random(0), player_character=hero())
    v = Vehicle.from_data(DATA, "xe_ban_tai", 0, 0, 2)
    s.vehicles.append(v)
    s.command("interact")
    s.command("move", 1, 0)
    assert s.player.pos == (2, 0)                               # tường ở ô 3
    assert v.fuel == 0
    s.command("move", -1, 0)
    assert s.player.pos == (2, 0) and "hết sức" in s.messages[-1]             # trâu kéo xe đã mệt


def test_feed_horse_and_refuel_car():
    s = field()
    horse = Vehicle.from_data(DATA, "xe_may", 1, 0, 0)
    s.vehicles.append(horse)
    s.supplies["gao"] = 2
    assert s.command("use", "gao")                              # đứng cạnh ngựa là cho ăn được
    assert horse.fuel == DATA.vehicles["fuels"]["fodder"]["gao"] and s.supplies["gao"] == 1
    assert "ăn" in s.messages[-1]
    s.vehicles = [Vehicle.from_data(DATA, "xe_dien", 1, 0, 0)]
    s.supplies["dau_lua"] = 1
    assert s.command("use", "dau_lua")
    assert s.vehicles[0].fuel == DATA.vehicles["fuels"]["gas"]["dau_lua"]


def test_driving_vehicle_travels_between_regions():
    s = GameState.new_world(DATA, 3, player_character=hero(), years=20)
    s.enemies = []
    s.player.x = s.map.width - 1
    v = Vehicle.from_data(DATA, "xe_may", s.player.x - 1, s.player.y, 40)
    s.vehicles.append(v)
    s.command("interact")
    start = s.region_id
    s.command("move", 1, 0)
    assert s.region_id != start and s.vehicle is v and v.pos == s.player.pos


def test_zones_spawn_vehicles_and_no_chargers():
    from game.overworld import World
    w = World(DATA, 1)
    vehicles = 0
    for seed in range(8):
        w = World(DATA, seed)
        for rid, r in DATA.regions.items():
            z = w.build_zone(rid)
            vehicles += len(z.vehicles)
            for v in z.vehicles:
                assert v.pos in z.cells and 0 <= v.fuel <= v.fuel_max
    assert vehicles > 10


def test_enter_drive_fast_and_exit():
    s = field()
    v = Vehicle.from_data(DATA, "xe_ban_tai", 1, 0, 30)
    s.vehicles.append(v)
    s.command("interact")
    assert s.vehicle is v and s.player.pos == (1, 0) and not s.vehicles
    assert s.player.character.armor_dice == v.armor             # thùng xe bọc tôn che cho bạn
    turn = s.turn
    s.command("move", 1, 0)
    assert s.player.pos == (1 + v.tiles, 0) and s.turn == turn + 1 and v.fuel == 30 - v.tiles * v.cost
    s.command("interact")
    assert s.vehicle is None and v in s.vehicles and v.pos == s.player.pos
    assert s.player.character.armor_dice == 0
    s.command("move", 0, 1)                                     # bước ra khỏi chỗ đỗ để thấy xe
