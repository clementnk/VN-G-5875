import pytest

from game.data import load_game_data
from game.world_map import (
    GameMap,
    MapError,
    Tile,
    band_for_distance,
    distance,
    field_of_view,
    has_los,
    line,
    next_step,
)

DATA = load_game_data()


def gmap(*rows):
    return GameMap.from_rows(DATA, list(rows))


# --- nạp bản đồ -------------------------------------------------------------

def test_load_ruins():
    m, start, spawns = GameMap.load(DATA, "ruins")
    assert (m.width, m.height) == (40, 15)
    assert start == (2, 2)
    assert {s.enemy_id for s in spawns} == set(DATA.maps["ruins"]["spawns"].values())
    for s in spawns:
        assert m.tile(s.x, s.y).id == "floor"
    assert m.tile(*start).id == "floor"


def test_unknown_map():
    with pytest.raises(MapError):
        GameMap.load(DATA, "atlantis")


@pytest.mark.parametrize("rows", [["###", "#.#", "###"], ["@@.", "...", "..."]])
def test_parse_requires_exactly_one_start(rows):
    with pytest.raises(MapError):
        GameMap.parse(DATA, rows, {})


def test_ragged_rows_rejected():
    with pytest.raises(MapError):
        gmap("###", "##", "###")


def test_tile_access():
    m = gmap("#.,", "+~=", "...")
    assert m.tile(0, 0).id == "wall" and m.tile(2, 0).id == "rubble"
    assert not m.walkable(0, 0) and m.walkable(1, 0)
    assert not m.walkable(1, 1) and m.transparent(1, 1)  # nước độc: không đi được, nhìn xuyên được
    assert m.walkable(0, 1) and not m.transparent(0, 1)  # cửa: đi được, chắn tầm nhìn
    assert not m.walkable(-1, 0) and not m.transparent(5, 5)
    with pytest.raises(MapError):
        m.tile(3, 0)


def test_set_tile():
    m = gmap("...", "...", "...")
    m.set_tile(1, 1, Tile.from_data(DATA.tiles["wall"]))
    assert m.rows()[1] == ".#."


# --- hình học ---------------------------------------------------------------

def test_distance_is_chebyshev():
    assert distance((0, 0), (3, 1)) == 3
    assert distance((2, 2), (2, 2)) == 0


def test_line_includes_both_ends():
    pts = line((0, 0), (4, 2))
    assert pts[0] == (0, 0) and pts[-1] == (4, 2)
    assert len(pts) == 5
    assert line((1, 1), (1, 1)) == [(1, 1)]


def test_los_blocked_by_wall_between():
    m = gmap(".....", "..#..", ".....")
    assert not has_los(m, (0, 1), (4, 1))
    assert has_los(m, (0, 0), (4, 0))
    assert has_los(m, (0, 1), (2, 1))  # nhìn thấy chính bức tường


def test_fov_open_room_and_radius():
    m = gmap(*["." * 21] * 21)
    seen = field_of_view(m, (10, 10), 3)
    assert (10, 7) in seen and (13, 10) in seen
    assert (10, 6) not in seen and (14, 10) not in seen


def test_fov_aspect_stretches_sideways():
    m = gmap(*["." * 31] * 21)
    seen = field_of_view(m, (15, 10), 3, aspect=2.0)
    assert (21, 10) in seen and (15, 7) in seen     # ngang 3*2 ô, dọc 3 ô
    assert (23, 10) not in seen and (15, 6) not in seen


def test_fov_wall_hides_what_is_behind():
    m = gmap(
        "#######",
        "#.....#",
        "#..#..#",
        "#.....#",
        "#######",
    )
    seen = field_of_view(m, (1, 2), 10)
    assert (3, 2) in seen       # thấy bức tường
    assert (5, 2) not in seen   # không thấy sau tường
    assert (0, 0) in seen       # góc tường cạnh ô nền đang thấy


@pytest.mark.parametrize("dist, band", [(1, "melee"), (2, "near"), (6, "near"), (7, "far"), (12, "far"), (13, None)])
def test_band_for_distance(dist, band):
    assert band_for_distance(DATA, dist) == band


# --- tìm đường --------------------------------------------------------------

def test_next_step_goes_around_wall():
    m = gmap(
        ".....",
        ".###.",
        ".....",
    )
    step = next_step(m, (2, 0), (2, 2))
    assert step in {(1, 0), (3, 0)}


def test_next_step_avoids_blocked_cells_but_goal_may_be_occupied():
    m = gmap("....", "....")
    assert next_step(m, (0, 0), (2, 0), blocked={(1, 0), (1, 1)}) is None
    assert next_step(m, (0, 0), (1, 0), blocked={(1, 0)}) == (1, 0)


def test_next_step_unreachable_and_same_cell():
    m = gmap(".#.", ".#.", ".#.")
    assert next_step(m, (0, 1), (2, 1)) is None
    assert next_step(m, (0, 1), (0, 1)) is None
