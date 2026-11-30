"""Xem kỹ đồ vật theo trí thông minh, đồ thời trước chiến tranh, kẻ địch nghe tiếng súng."""
import random
from collections import Counter

import pytest

from game.character import Character
from game.data import load_game_data
from game.gear import Weapon
from game.loot import Pile, roll_loot
from game.items import Supply
from game.world import GameState

DATA = load_game_data()
FAR = "." * 30 + "#r"
PREWAR = [iid for iid, it in DATA.items.items() if it["kind"] == "prewar"]


def hero(wits=3, weapon="sung_kip"):
    c = Character(data=DATA, name="Bạn", attributes={"strength": 4, "agility": 3, "wits": wits, "empathy": 3})
    c.weapon = Weapon.from_data(DATA, weapon)
    return c


def state(rows, spawns=None, wits=3, weapon="sung_kip"):
    s = GameState.from_rows(DATA, rows, spawns or {}, rng=random.Random(2), player_character=hero(wits, weapon))
    s.world_rng = random.Random(4)
    return s


# --- xem kỹ đồ vật -------------------------------------------------------------------------

@pytest.mark.parametrize("wits, level", [(1, "low"), (2, "mid"), (3, "mid"), (4, "high")])
def test_examine_level_follows_wits(wits, level):
    s = state(["@." + FAR], {"r": "glow_rat"}, wits=wits)
    assert s.examine(s.player.character.weapon).level == level


def test_low_wits_only_guesses():
    s = state(["@." + FAR], {"r": "glow_rat"}, wits=1)
    exam = s.examine(s.player.character.weapon)
    assert exam.title == DATA.examine["unknown_name"]
    text = " ".join(exam.lines)
    assert "Súng lục" not in text and "Sát thương" not in text
    assert exam.lines == s.examine(s.player.character.weapon).lines    # cùng một món: cùng một câu đoán


def test_high_wits_knows_stats_and_risks():
    s = state(["@." + FAR], {"r": "glow_rat"}, wits=4)
    gun = " ".join(s.examine(s.player.character.weapon).lines)
    assert "Sát thương 2" in gun and "độ bền" in gun
    chem = " ".join(s.examine("trau_cau").lines)
    pct = round(DATA.items["trau_cau"]["addiction"]["chance"] * 100)
    assert f"{pct}%" in chem
    bone = " ".join(s.examine("xuong").lines)
    assert "sắc 1" in bone
    mid = state(["@." + FAR], {"r": "glow_rat"}, wits=3)
    assert "%" not in " ".join(mid.examine("trau_cau").lines)          # biết là nghiện, không biết bao nhiêu
    assert "sắc 1" not in " ".join(mid.examine("xuong").lines)


def test_prewar_items_have_lore_for_every_level():
    assert len(PREWAR) >= 10
    for wits, level in ((1, "low"), (3, "mid"), (4, "high")):
        s = state(["@." + FAR], {"r": "glow_rat"}, wits=wits)
        for iid in PREWAR:
            exam = s.examine(iid)
            assert exam.lines == [DATA.items[iid]["lore"][level]]
            assert (exam.title == DATA.items[iid]["name"]) == (level != "low")


# --- đồ thời trước chiến tranh ---------------------------------------------------------------

def test_prewar_keepsake_lifts_spirit_once_and_is_kept():
    s = state(["@." + FAR], {"r": "glow_rat"})
    c = s.player.character
    c.resolve = 1
    s.supplies["ao_dai_gam"] = 1
    assert s.command("use", "ao_dai_gam")
    assert c.resolve == 2 and s.supplies["ao_dai_gam"] == 1
    assert not s.command("use", "ao_dai_gam") and c.resolve == 2


def test_prewar_items_turn_up_in_caches():
    rng = random.Random(7)
    found = Counter()
    for _ in range(600):
        for sup in roll_loot(DATA, "cache_city", rng).items:
            if sup.id in PREWAR:
                found[sup.id] += 1
    from game.eras import has
    assert len(found) >= len([p for p in PREWAR if has(DATA, "item", p)]) - 1     # rải đều mọi món đã có ở năm này


# --- kẻ địch nghe tiếng súng -------------------------------------------------------------------

WALLED = ["@..r#.....", "....#..h..", "....#....."]


def test_gunfire_draws_unseen_enemies():
    s = state(WALLED, {"r": "glow_rat", "h": "feral_hound"})
    rat, hound = s.enemies
    assert hound.pos not in s.visible and hound.last_seen_player is None
    s.command("fire_at", rat.pos)
    assert hound.last_seen_player == s.player.pos           # nghe tiếng súng, lần tới
    reach = DATA.rules["noise"]["kinds"]["gunshot"]["radius"] * DATA.rules["noise"]["enemy_hearing"]
    assert reach >= 7


def test_quiet_or_far_enemies_do_not_come():
    far_row = "@..r" + "." * 30 + "#h"
    s = state([far_row], {"r": "glow_rat", "h": "feral_hound"})
    hound = s.enemies[1]
    s.command("fire_at", (3, 0))
    assert hound.last_seen_player is None                    # quá xa, không nghe thấy
    s2 = state(WALLED, {"r": "glow_rat", "h": "feral_hound"}, weapon="dao_gam")
    hound = s2.enemies[1]                                     # cách chỗ đánh (3, 0) đúng 4 ô
    assert hound not in s2.alert_enemies((0, 0), "melee")     # đâm dao: tiếng nhỏ, chó cách 7 ô không nghe
    assert hound in s2.alert_enemies((3, 0), "melee")


def test_examine_entries_cover_gear_bag_and_ground():
    s = state(["@." + FAR], {"r": "glow_rat"})
    s.supplies["tranh_dong_ho"] = 1
    s.piles[s.player.pos] = Pile(scrap=4, items=Counter({Supply.from_data(DATA, "tien_minh_mang"): 1}))
    groups = [(g, label) for g, label, _ in s.examine_entries()]
    assert groups[0][0] == "Đang dùng"
    assert ("Trong túi", "Tranh Đông Hồ") in groups
    assert ("Dưới chân", "Tiền Minh Mạng thông bảo") in groups and ("Dưới chân", "4 quan tiền") in groups
    for _, _, thing in s.examine_entries():
        assert s.examine(thing).lines
