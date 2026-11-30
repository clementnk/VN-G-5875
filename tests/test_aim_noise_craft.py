"""Ngắm tay, tiếng động, danh sách chế tạo, mốc năm 2026."""
import random
from collections import Counter

from game.crafting import SCRAP, _signature, craftable, detect_form, normalize
from game.data import load_game_data
from game.history import calendar_year
from game.world import GameState
from tests.helpers import rookie

DATA = load_game_data()
FAR = "." * 30 + "#r"          # con chuột ở xa sau tường, để bản đồ chưa "dọn sạch"


def hero(weapon="sung_kip"):
    return rookie(DATA, weapon)


def state(rows, spawns, weapon="sung_kip"):
    s = GameState.from_rows(DATA, rows, spawns, rng=random.Random(2), player_character=hero(weapon))
    s.world_rng = random.Random(4)
    return s


# --- chế tạo: danh sách món ----------------------------------------------------------

def test_every_recipe_name_means_its_own_form():
    for form in DATA.crafting["forms"]:
        for name in form["recipes"]:
            assert detect_form(DATA, normalize(name)) == form["id"], name


def test_craftable_lists_only_affordable_distinct_items():
    assert craftable(DATA, Counter()) == []
    bag = Counter({"than_tre": 2, "rang_nanh": 1, SCRAP: 3})
    plans = craftable(DATA, bag)
    assert plans and all(p.ok and not p.missing for p in plans)
    assert all(n <= bag[m] for p in plans for m, n in p.parts.items())
    assert len({_signature(p) for p in plans}) == len(plans)          # không có hai dòng cùng một món
    assert {"melee", "bow"} <= {p.form for p in plans}


def test_rich_bag_offers_every_kind_of_item():
    rich = Counter({m: 3 for m, it in DATA.items.items() if it["kind"] == "material"})
    rich[SCRAP] = 10
    plans = craftable(DATA, rich)
    assert {p.form for p in plans} == {f["id"] for f in DATA.crafting["forms"]}
    ranges = {p.result["fields"]["range"] for p in plans if p.form == "gun"}
    assert ranges == {"near", "far"}                                   # cả súng lục lẫn súng trường
    assert len(plans) < 80                                             # đã bỏ món trùng / bị lấn át


# --- ngắm tay -----------------------------------------------------------------------------

def test_manual_aim_picks_any_visible_actor_and_fires():
    s = state(["@..r.f" + FAR], {"r": "glow_rat", "f": "feral_hound"})
    s.command("autoaim")
    assert not s.auto_aim
    s.command("wait")
    assert s.target is None                                    # không tự chọn nữa
    turn = s.turn
    assert not s.command("fire") and "Chưa chọn mục tiêu" in s.messages[-1]
    assert not s.command("fire_at", (1, 0)) and s.turn == turn   # ô trống: không tốn lượt
    hound = s.active_actor_at(5, 0)
    assert s.command("fire_at", (5, 0)) and s.target is hound and s.turn == turn + 1


def test_aim_info_and_path_follow_the_cursor():
    s = state(["@..r....#......." + FAR], {"r": "glow_rat"})
    assert s.aim_info((3, 0))[2] == "in"
    assert s.aim_info((7, 0))[2] == "out"                      # súng lục tầm gần 6 ô
    assert s.aim_info((0, 0))[2] == "self"
    path = s.aim_path((2, 0))
    assert path[0] == ((1, 0), "melee") and path[1] == ((2, 0), "near")
    melee = state(["@..r" + FAR], {"r": "glow_rat"}, weapon="gay_tre")
    assert melee.aim_info((3, 0))[2] == "melee_only" and melee.aim_path((3, 0)) == []


# --- tiếng động ----------------------------------------------------------------------------

WALLED = ["@.#....", "..#....", "..#...."]       # cột tường x=2 che hết phía đông


def test_seen_or_too_far_noises_are_ignored():
    s = state(["@......" + "." * 40], {})
    s.make_noise((3, 0), "gunshot")                        # thấy tận mắt: không cần dấu
    s.make_noise((45, 0), "footsteps")                     # bước chân quá xa
    s.command("wait")
    assert s.noises == []


def test_footsteps_of_unseen_enemy():
    s = state(["@.#....", "..#..r.", "..#...."], {"r": "glow_rat"})
    rat = s.enemies[0]
    rat.last_seen_player = (4, 0)                          # nó đang lần theo dấu cũ
    s.command("wait")
    assert any(n.kind == "footsteps" for n in s.noises)
    assert "Tiếng bước chân" in " ".join(s.messages)


# --- mốc năm ------------------------------------------------------------------------------

def test_war_year_and_years_range():
    h = DATA.history
    assert h["war_year"] + h["min_years"] == 1858 and h["min_years"] == h["max_years"]
    assert calendar_year(DATA, 20) == 1858


def test_craft_from_the_list():
    s = state(["@...." + FAR], {"r": "glow_rat"})
    s.supplies.update(than_tre=2, rang_nanh=1)
    plan = s.craftable()[0]
    assert s.command("craft", plan)
    assert s.inventory[-1].name == plan.name


def test_unseen_noise_is_heard_logged_and_fades():
    s = state(WALLED, {})
    s.make_noise((6, 1), "gunshot")
    s.command("wait")
    assert [n.pos for n in s.noises] == [(6, 1)] and s.fresh_noises
    assert "Tiếng súng nổ ở phía đông" in " ".join(s.messages)
    for _ in range(DATA.rules["noise"]["linger_turns"] + 1):
        s.command("wait")
    assert s.noises == []
