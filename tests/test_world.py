import random

import pytest

from game.character import Character
from game.combat import CombatError
from game.data import load_game_data
from game.gear import Weapon
from game.world import GameState
from game.world_map import distance

DATA = load_game_data()


def player(agility=1, strength=1, weapon="sung_kip") -> Character:
    c = Character(
        data=DATA, name="Bạn",
        attributes={"strength": strength, "agility": agility, "wits": 1, "empathy": 1},
    )
    c.weapon = Weapon.from_data(DATA, weapon) if weapon else None
    return c


def state(rows, spawns=None, rng=None, pc=None) -> GameState:
    return GameState.from_rows(DATA, rows, spawns or {}, rng=rng or random.Random(0),
                               player_character=pc or player())


ROOM = [
    "#######",
    "#.....#",
    "#.@...#",
    "#.....#",
    "#######",
]


# --- di chuyển --------------------------------------------------------------

def test_move_into_floor_takes_a_turn():
    s = state(ROOM)
    assert s.command("move", 1, 0) is True
    assert s.player.pos == (3, 2) and s.turn == 1


def test_move_into_wall_is_free_and_logged():
    s = state(ROOM)
    assert s.command("move", -1, -1) is True   # (1, 1) là nền
    assert s.command("move", -1, 0) is False   # (0, 1) là tường
    assert s.player.pos == (1, 1) and s.turn == 1
    assert "Tường gạch chắn đường." in s.messages[-1]


def test_map_edge_blocks():
    s = state(["@..", "...", "..."])
    assert s.command("move", -1, 0) is False
    assert "Rìa bản đồ" in s.messages[-1]


def test_bump_attacks_adjacent_enemy():
    s = state(["@r.", "...", "..."], {"r": "glow_rat"})
    assert s.command("move", 1, 0) is True
    assert s.player.pos == (0, 0)
    assert any(m.startswith("Bạn dùng Súng kíp") for m in s.messages)


def test_immobilized_player_cannot_move_but_can_fire():
    s = state(["@...r", ".....", "....."], {"r": "glow_rat"})
    s.immobilized.add(s.player)
    assert s.command("move", 0, 1) is False
    assert s.command("fire") is True
    assert s.player not in s.immobilized


# --- bắn và mục tiêu ---------------------------------------------------------

def test_fire_without_targets():
    s = state(ROOM)
    assert s.command("fire") is False
    assert "Không có mục tiêu" in s.messages[-1]


def test_fire_picks_nearest_visible_enemy():
    s = state(["@..r....s"], {"r": "glow_rat", "s": "scavver"})
    s.command("fire")
    assert s.target is s.enemies[0]


def test_target_out_of_weapon_reach():
    # khoảng cách 8: vẫn trong tầm nhìn (8) nhưng súng lục chỉ tới 'near' (6)
    s = state(["@" + "." * 7 + "r"], {"r": "glow_rat"})
    assert s.command("fire") is False
    assert "không với tới" in s.messages[-1]


def test_no_line_of_sight():
    s = state(["@.#.r"], {"r": "glow_rat"})
    assert s.try_attack(s.player, s.enemies[0]) is False
    assert "Không có đường ngắm" in s.messages[-1]


def test_cycle_target_by_distance():
    s = state(["@.r..s"], {"r": "glow_rat", "s": "scavver"})
    rat, scav = s.enemies
    s.command("target")
    assert s.target is rat
    s.command("target")
    assert s.target is scav
    s.command("target")
    assert s.target is rat
    assert s.turn == 0  # đổi mục tiêu không tốn lượt


def test_aim_and_push_are_free():
    s = state(ROOM)
    s.command("aim", "head")
    s.command("push")
    assert s.aim_part == "head" and s.auto_push and s.turn == 0
    with pytest.raises(CombatError):
        s.command("aim", "tail")


def test_cover_tile_destroyed(scripted):
    s = state(["@.,..", ".....", "...r."], {"r": "glow_rat"}, rng=scripted([6, 2, 1]))
    rat = s.enemies[0]
    rat.x, rat.y = 2, 0  # đứng trên đống đổ nát
    rat.last_seen_player = (0, 0)  # đã thấy người chơi: không tính đánh lén
    s.update_fov()
    assert s.command("fire") is True
    assert s.map.tile(2, 0).id == "floor"
    assert rat.character.health == rat.character.health_max - 2
    assert any("bị phá tan" in m for m in s.messages)


# --- kẻ địch ----------------------------------------------------------------

def test_unaware_enemy_wanders_near_home():
    s = state(["@.####" + "." * 12, "..####" + "." * 12, "..####" + "......r....."],
              {"r": "glow_rat"})
    rat = s.enemies[0]
    seen = set()
    for _ in range(40):
        s.command("wait")
        seen.add(rat.pos)
        assert distance(rat.pos, rat.home) <= DATA.rules["world"]["wander_radius"]
    assert len(seen) > 1 and rat.last_seen_player is None


def test_no_wander_when_chance_zero(monkeypatch):
    monkeypatch.setitem(DATA.rules["world"], "wander_chance", 0)
    s = state(["@.#####...r"], {"r": "glow_rat"})
    for _ in range(5):
        s.command("wait")
    assert s.enemies[0].pos == (10, 0)


# --- tốc độ -----------------------------------------------------------------

def test_fast_enemy_sometimes_moves_twice():
    s = state(["@" + "." * 6 + "f"], {"f": "feral_hound"})   # speed 150, thấy người chơi
    hound = s.enemies[0]
    s.command("wait")
    assert hound.pos == (6, 0)      # 150 năng lượng: 1 bước, dư 50
    s.command("wait")
    assert hound.pos == (4, 0)      # 50 + 150 = 200: 2 bước


def test_slow_enemy_sometimes_skips():
    s = state(["@" + "." * 6 + "h"], {"h": "hulk_brute"})    # speed 75, thấy người chơi
    hulk = s.enemies[0]
    xs = []
    for _ in range(4):
        s.command("wait")
        xs.append(hulk.x)
    assert xs == [7, 6, 5, 4]       # năng lượng 75 (đứng), 150, 125, 100 (mỗi lần 1 bước)


def test_world_rng_does_not_touch_combat_rng(scripted):
    # Lang thang và khí độc không được tiêu số của RNG xúc xắc.
    s = state(["@.####" + "." * 12, "..####" + "......r....."], {"r": "glow_rat"}, rng=scripted([]))
    for _ in range(10):
        s.command("wait")


# --- môi trường -------------------------------------------------------------

GAS_ROOM = [
    "##########",
    "#@.......#",
    "#..~~~...#",
    "#........#",
    "##########",
]


def test_toxic_water_emits_gas_that_drifts_and_fades(monkeypatch):
    gas = DATA.rules["world"]["gas"]
    monkeypatch.setitem(gas, "emit_chance", 1.0)
    s = state(GAS_ROOM)
    s.command("wait")
    assert {(3, 2), (4, 2), (5, 2)} <= set(s.env.gas)
    monkeypatch.setitem(gas, "emit_chance", 0.0)
    monkeypatch.setitem(gas, "decay_chance", 1.0)
    for _ in range(12):
        s.command("wait")
    assert not s.env.gas
    assert all(s.map.transparent(*p) for p in s.env.gas)


def test_gas_never_enters_walls(monkeypatch):
    monkeypatch.setitem(DATA.rules["world"]["gas"], "emit_chance", 1.0)
    s = state(GAS_ROOM)
    for _ in range(30):
        s.env.tick()
        assert all(s.map.transparent(*p) for p in s.env.gas)


def test_wind_pushes_gas():
    s = state(GAS_ROOM)
    s.env.rules = dict(s.env.rules, wind_change_chance=0, emit_chance=0, spread_chance=0, decay_chance=0)
    s.env.wind = (1, 0)
    s.env.gas = {(2, 3): 3}
    s.env.tick()
    assert s.env.gas == {(3, 3): 3}
    s.env.gas = {(8, 3): 3}   # sát tường: đứng yên
    s.env.tick()
    assert s.env.gas == {(8, 3): 3}


def test_dense_gas_hurts_player_but_not_immune_enemy(monkeypatch):
    gas = DATA.rules["world"]["gas"]
    for k, v in {"harm_chance": 1.0, "emit_chance": 0.0, "decay_chance": 0.0,
                 "spread_chance": 0.0, "wind_change_chance": 0.0}.items():
        monkeypatch.setitem(gas, k, v)
    s = state(["@r#", "..#", "###"], {"r": "glow_rat"})   # chuột 'irradiated' miễn nhiễm
    s.env.wind = (0, 0)
    s.env.gas = {(0, 0): 5, (1, 0): 5}
    hp, rat_hp = s.player.character.health, s.enemies[0].character.health
    s.player.speed = 10_000   # chuột không kịp đánh
    s.command("wait")
    assert s.player.character.health == hp - 1
    assert s.enemies[0].character.health == rat_hp
    assert "Khí độc" in " ".join(s.messages)


def test_enemy_approaches_then_attacks():
    s = state(["@....r"], {"r": "glow_rat"})
    for _ in range(4):
        s.command("wait")
    assert s.enemies[0].pos == (1, 0)
    s.command("wait")
    assert any(m.startswith("Chuột cống dùng Răng nanh") for m in s.messages)


def test_ranged_enemy_shoots_from_distance():
    s = state(["@...s"], {"s": "scavver"})
    s.command("wait")
    assert s.enemies[0].pos == (4, 0)
    assert any(m.startswith("Giặc cỏ") and " dùng Súng kíp" in m for m in s.messages)


def test_enemy_chases_last_seen_position_then_gives_up():
    s = state(["r....", ".###.", "....@"], {"r": "glow_rat"})
    rat = s.enemies[0]
    rat.last_seen_player = (4, 0)
    s.player.x, s.player.y = 4, 2
    s.update_fov()
    # chuột không thấy người chơi (tường chắn) nên đi tới chỗ thấy lần cuối
    for _ in range(10):
        if rat.last_seen_player in (None, s.player.pos):
            break
        s.command("wait")
    assert rat.last_seen_player in (None, s.player.pos)


# --- kết thúc ---------------------------------------------------------------

def test_win_when_all_enemies_down():
    s = state(["@r"], {"r": "glow_rat"})
    s.enemies[0].character.kill()
    assert s.won and s.game_over
    assert s.command("wait") is False


def test_lose_when_player_broken():
    s = state(ROOM)
    s.player.character.take_damage(99, random.Random(0))
    assert s.game_over and not s.won


def test_quit():
    s = state(ROOM)
    s.command("quit")
    assert s.game_over and s.quit


def test_unknown_command():
    with pytest.raises(ValueError):
        state(ROOM).command("dance")


def test_load_real_map_and_reproducible():
    def play(seed):
        s = GameState.load(DATA, "ruins", random.Random(seed))
        for cmd in [("move", 1, 0)] * 8 + [("fire",)] * 5:
            s.command(*cmd)
        return s.messages, s.player.pos
    assert play(3) == play(3)


@pytest.mark.slow
def test_random_play_never_crashes():
    commands = [("move", dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
    commands += [("fire",), ("wait",), ("target",), ("push",), ("aim", "head"), ("aim", "torso")]
    for seed in range(15):
        rng = random.Random(seed)
        s = GameState.load(DATA, "ruins", random.Random(seed))
        for _ in range(400):
            if s.game_over:
                break
            s.command(*rng.choice(commands))
        assert s.player.active or not s.player.character.can_act


# --- sự kiện cho hiệu ứng ----------------------------------------------------

def test_attack_records_event_for_effects():
    s = state(["@...r", ".....", "....."], {"r": "glow_rat"})
    s.command("fire")
    ev = s.events[0]
    assert (ev.source, ev.target, ev.ranged, ev.by_player) == ((0, 0), (4, 0), True, True)
    assert ev.damage >= 0 and (ev.damage == 0 or ev.hit)


def test_melee_event_and_events_reset_each_command():
    s = state(["@r.", "...", "..."], {"r": "glow_rat"})
    s.command("move", 1, 0)
    # cầm súng lục nên đâm vào là bắn sát nòng; chuột cắn lại là cận chiến
    assert [(e.ranged, e.by_player) for e in s.events] == [(True, True), (False, False)]
    s.command("aim", "head")
    assert s.events == []


def test_enemy_shot_is_recorded():
    s = state(["@...s"], {"s": "scavver"})
    s.command("wait")
    assert [(e.source, e.target, e.ranged, e.by_player) for e in s.events] == [((4, 0), (0, 0), True, False)]


def test_moving_nowhere_does_not_attack_yourself():
    from game.data import load_game_data
    from game.world import GameState
    import random as _r
    s = GameState.from_rows(load_game_data(), ["@.."], {}, rng=_r.Random(0))
    hp, turn = s.player.character.health, s.turn
    assert s.command("move", 0, 0) is False
    assert s.player.character.health == hp and s.turn == turn
