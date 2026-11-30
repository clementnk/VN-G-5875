"""Rà soát roguelike: hồi phục, thương tích lành, xuất thân, bia mộ, nguyên nhân chết."""
import random

import pytest

from game.data import load_game_data
from game.morgue import morgue_text, score, top_scores, write_morgue
from game.world import GameState, make_background_character

DATA = load_game_data()


def field(rows=("@" + "." * 20,), spawns=None):
    return GameState.from_rows(DATA, list(rows), spawns or {}, rng=random.Random(0))


def test_natural_recovery_only_when_safe():
    s = field()
    c = s.player.character
    c.health, c.resolve = 1, 1
    for _ in range(DATA.rules["world"]["regen_every"]):
        s.command("wait")
    assert c.health == 2 and c.resolve == 2
    s2 = field(["@.r"], {"r": "glow_rat"})
    s2.player.character.health = 1
    s2.enemies[0].speed = 0                       # chuột đứng yên, chỉ để "có địch trong tầm nhìn"
    for _ in range(DATA.rules["world"]["regen_every"] * 2):
        s2.command("wait")
    assert s2.player.character.health == 1


def test_injuries_heal_over_days():
    s = GameState.new_world(DATA, 2, years=20)
    s.enemies = []
    c = s.player.character
    injury = c.roll_injury("physical", random.Random(3))
    days = injury.days_left
    for _ in range(days):                         # mỗi ngày: nhảy tới sát nửa đêm rồi chờ qua mốc
        s.climate.minutes = s.climate.day * 24 * 60 - 5
        for _ in range(3):
            s.command("wait")
    assert injury not in c.injuries and any("đã lành" in m for m in s.messages)


@pytest.mark.parametrize("bg", list(DATA.backgrounds))
def test_every_background_makes_a_valid_hero(bg):
    s = GameState.new_world(DATA, 1, years=20, background=bg, name="Út")
    b = DATA.backgrounds[bg]
    c = s.player.character
    assert c.name == "Út" and s.background_name == b["name"]
    assert c.attributes == b["attributes"] and c.weapon.id == b["weapon"] and c.armor.id == b["armor"]
    non_mat = {i: n for i, n in b["items"].items() if DATA.items[i]["kind"] != "material"}
    assert all(s.supplies[i] >= n for i, n in non_mat.items()) and s.scrap >= b["scrap"]


def test_background_reputation_bonus():
    plain = GameState.new_world(DATA, 1, years=20, background="linh_cu")
    friendly = GameState.new_world(DATA, 1, years=20, background="nguoi_dua_tin")
    bonus = DATA.backgrounds["nguoi_dua_tin"]["reputation"]
    assert all(friendly.reputation[f] == plain.reputation[f] + bonus for f in plain.reputation)


def test_random_hero_still_available():
    s = GameState.new_world(DATA, 1, years=20, name="Bảy")
    assert s.player.character.name == "Bảy" and s.background_name == "lang thang"


def test_gas_death_cause():
    s = field(["@...", "...."])
    s.player.character.health = 1
    s.env.gas = {(0, 0): 9}
    s.env.rules = dict(s.env.rules, harm_chance=1.0, decay_chance=0.0, spread_chance=0.0)
    s.command("wait")
    assert not s.player.active and s.death_cause == "chết ngạt trong khí độc"


def test_background_character_helper():
    c = make_background_character(DATA, "tho_may", "Ba")
    assert c.skills["tech"] == 3 and c.weapon.id == "bua_ta"


def test_death_cause_kills_and_morgue(tmp_path):
    s = field(["@r" + "." * 30 + "#c"], {"r": "glow_rat", "c": "feral_hound"})
    rat = s.enemies[0]
    rat.character.health = 1
    s.rng = random.Random(0)
    while rat.active:
        s.command("fire")
    assert s.kills == 1
    hound = s.enemies[1]
    hound.x, hound.y = 1, 0
    s.player.character.health = 1
    s.update_fov()
    while s.player.active:
        s.command("wait")
    assert "Chó dại" in s.death_cause
    text = morgue_text(s)
    assert "ĐÃ CHẾT" in text and "Chó dại" in text and "Hạ 1 kẻ địch" in text and "STR" in text
    path = write_morgue(s, tmp_path)
    assert path.exists() and top_scores(tmp_path)[0].split()[0] == str(score(s))
