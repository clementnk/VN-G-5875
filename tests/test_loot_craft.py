"""Lục xác, chế tạo tự do, con trỏ xem, tự chọn mục tiêu."""
import random
from collections import Counter

import pytest

from game.crafting import SCRAP, normalize, plan_craft
from game.data import load_game_data
from game.gear import Armor, Weapon
from game.loot import Pile
from game.world import GameState
from tests.helpers import rookie

DATA = load_game_data()
FAR = "." * 30 + "#r"          # một con chuột ở xa sau tường, để bản đồ chưa "dọn sạch"


def hero():
    return rookie(DATA)


def state(rows, spawns):
    s = GameState.from_rows(DATA, rows, spawns, rng=random.Random(2), player_character=hero())
    s.world_rng = random.Random(4)
    return s


def kill(s, e):
    e.character.take_damage(99, s.rng)
    e.character.kill()
    s._enemy_down(e)


# --- lục xác ---------------------------------------------------------------------------

def test_human_corpse_keeps_its_damaged_gear():
    s = state(["@s" + FAR], {"s": "scavver", "r": "glow_rat"})
    scav = s.enemies[0]
    scav.character.armor.degrade(1)               # áo bị đánh hỏng trong trận
    kill(s, scav)
    gear = {g.id: g for g in s.piles[scav.pos].gear}
    assert "sung_kip" in gear and "ao_vai" in gear
    assert gear["ao_vai"] is scav.character.armor and gear["ao_vai"].broken


def test_critter_corpse_gives_body_parts_not_natural_weapons():
    seen = Counter()
    for seed in range(40):
        s = state(["@c" + FAR], {"c": "feral_hound", "r": "glow_rat"})
        s.world_rng = random.Random(seed)
        kill(s, s.enemies[0])
        pile = s.piles.get((1, 0), Pile())
        assert not any(g.id == "claws" for g in pile.gear)        # móng vuốt không nhặt được
        seen.update(sp.id for sp in pile.items)
    assert seen["thit_song"] == 40                                 # chance 1.0
    assert seen["da_thu"] and seen["xuong"] and seen["rang_nanh"]


def test_irradiated_corpses_follow_their_tags():
    glow = Counter()
    for seed in range(40):
        s = state(["@r" + FAR], {"r": "glow_rat"})
        s.world_rng = random.Random(seed)
        kill(s, s.enemies[0])
        glow.update(sp.id for sp in s.piles.get((1, 0), Pile()).items)
    assert glow["mat_tran"] > 0


def test_ballistic_only_drops_need_a_gun():
    rule = DATA.corpses["human"]
    gun_only = {d["id"] for d in rule["drops"] if d.get("weapon_category") == "ballistic"}
    s = state(["@z" + FAR], {"z": "nguoi_hoa_dai", "r": "glow_rat"})   # cầm dao, không có súng
    for seed in range(30):
        s.world_rng = random.Random(seed)
        pile = s.corpse_loot(s.enemies[0])
        assert not gun_only & {sp.id for sp in pile.items}


# --- chế tạo -----------------------------------------------------------------------------

BAG = Counter({"than_tre": 2, "rang_nanh": 2, "da_thu": 3, "xuong": 2, "thao_moc": 2, "vai_vun": 2,
               "dau_lua": 1, "thuoc_sung": 2, "ong_sat": 3, "lo_xo": 1, "diem_tieu": 1, "thit_song": 3,
               "luu_huynh": 1, "day_thep": 1, "mat_tran": 1, SCRAP: 10})


def test_normalize_strips_vietnamese_marks():
    assert normalize("Giáo TRE tẩm độc!!") == "giao tre tam doc"
    assert normalize("  Đường   đi ") == "duong di"


@pytest.mark.parametrize("text, form", [
    ("giáo tre tẩm khí độc", "melee"), ("áo giáp da", "armor"), ("khiên tôn", "shield"),
    ("bom xăng", "explosive"), ("súng trường ống thép", "gun"), ("cung tre", "bow"),
    ("thuốc thảo mộc", "medicine"), ("súp thịt", "food"), ("thuốc kích thích bắn", "chem"),
    ("thuốc chống xạ", "radmed"), ("dao bằng xương", "melee"),
])
def test_form_detection(text, form):
    plan = plan_craft(DATA, text, BAG)
    assert plan.form == form and plan.ok, plan.missing


def test_named_materials_are_used_and_make_it_stronger():
    plain = plan_craft(DATA, "áo giáp", BAG)
    leather = plan_craft(DATA, "áo giáp da thú", BAG)
    assert leather.parts["da_thu"] >= 2
    assert leather.result["fields"]["max_rating"] > plain.result["fields"]["max_rating"]


def test_elements_change_the_item_and_missing_ones_are_reported():
    poison = plan_craft(DATA, "giáo tre tẩm độc", BAG)
    plain = plan_craft(DATA, "giáo tre", BAG)
    assert poison.result["fields"]["damage"] >= plain.result["fields"]["damage"]
    assert any("độc" in l for l in poison.lines)
    no_poison = plan_craft(DATA, "giáo tre tẩm độc", Counter({"than_tre": 2, "rang_nanh": 1}))
    assert any("không tẩm độc" in l for l in no_poison.lines)


def test_far_gun_needs_long_barrel():
    assert plan_craft(DATA, "súng trường", BAG).result["fields"]["range"] == "far"
    short = plan_craft(DATA, "súng trường", Counter({"ong_sat": 1, "lo_xo": 1, "thuoc_sung": 1}))
    assert short.ok and short.result["fields"]["range"] == "near"
    assert any("Nòng chưa đủ dài" in l for l in short.lines)


def test_missing_materials_and_unknown_ideas():
    plan = plan_craft(DATA, "súng lục", Counter({SCRAP: 3}))
    assert not plan.ok and "làm nòng" in plan.missing and "Ống sắt" in plan.missing
    vague = plan_craft(DATA, "một điều kỳ diệu", BAG)
    assert vague.form is None and not vague.ok and "Thử:" in vague.missing


def test_crafted_stats_stay_within_game_caps():
    rich = Counter({k: 20 for k in BAG})
    for text in ["giáo tốt nặng tẩm độc điện", "áo giáp tốt", "khiên tốt", "súng trường tốt", "bom xăng tốt",
                 "thuốc tốt", "súp tốt", "thuốc kích thích bắn mạnh tốt", "thuốc chống xạ tốt"]:
        plan = plan_craft(DATA, text, rich)
        assert sum(plan.parts.values()) <= DATA.crafting["max_parts"], text
        r = plan.result
        if r["type"] == "weapon":
            assert r["fields"]["damage"] <= 3 and r["fields"]["max_rating"] <= 3, text
        elif r["type"] == "armor":
            assert r["fields"]["max_rating"] <= 4, text
        else:
            for e in r["def"]["effects"]:
                assert e.get("amount", 0) <= 15 and all(v <= 75 for v in e.get("modifiers", {}).values()), text


def test_chem_from_text_has_focus_and_addiction():
    plan = plan_craft(DATA, "thuốc kích thích bắn", BAG)
    d = plan.result["def"]
    assert d["kind"] == "chem" and "skill:shoot" in d["effects"][0]["modifiers"]
    assert 0 < d["addiction"]["chance"] < 1


def crafting_state(**supplies):
    s = state(["@...." + FAR], {"r": "glow_rat"})
    s.supplies.update(supplies)
    return s


def test_craft_consumes_materials_takes_time_and_makes_gear():
    s = crafting_state(than_tre=2, rang_nanh=1)
    plan = s.plan_craft("giáo tre")
    assert plan.ok
    turn = s.turn
    assert s.command("craft", plan)
    assert s.turn == turn + DATA.crafting["turns"]
    made = s.inventory[-1]
    assert isinstance(made, Weapon) and made.name == "Giáo tre" and made.skill == "fight"
    assert sum(s.supplies[m] for m in plan.parts) == 3 - sum(plan.parts.values())
    s.command("equip", len(s.inventory) - 1)
    assert s.player.character.weapon is made


def test_crafted_armor_can_be_worn():
    s = crafting_state(da_thu=2)
    s.command("craft", s.plan_craft("áo da"))
    assert isinstance(s.inventory[-1], Armor) and s.inventory[-1].slot == "body"


def test_crafted_consumables_stack_and_work():
    s = crafting_state(thit_song=4)
    for _ in range(2):
        s.command("craft", s.plan_craft("súp thịt"))
    ids = [i for i in s.supplies if i.startswith("craft_")]
    assert sum(s.supplies[i] for i in ids) == 2
    s.player.character.health = 1
    assert s.command("use", ids[0])
    assert s.player.character.health > 1


def test_craft_refused_without_materials_or_with_enemy_near():
    s = crafting_state()
    plan = s.plan_craft("giáo tre")
    turn = s.turn
    assert not s.command("craft", plan) and s.turn == turn
    near = state(["@.r"], {"r": "glow_rat"})
    near.supplies.update(than_tre=2, rang_nanh=1)
    plan = near.plan_craft("giáo tre")
    assert not near.command("craft", plan) and near.supplies["than_tre"] == 2
    assert "kẻ địch" in near.messages[-1]


def test_scrap_is_a_material():
    s = crafting_state()
    s.scrap = 4
    plan = s.plan_craft("khiên tôn")
    assert plan.ok and plan.parts[SCRAP] >= 2
    s.command("craft", plan)
    assert s.scrap == 4 - plan.parts[SCRAP] and s.inventory[-1].slot == "shield"


def test_materials_cannot_be_used_directly():
    s = crafting_state(xuong=1)
    assert not s.command("use", "xuong") and s.supplies["xuong"] == 1


# --- con trỏ xem -------------------------------------------------------------------------


# --- tự chọn mục tiêu ------------------------------------------------------------------------


def test_target_moves_on_when_it_dies_and_bump_targets():
    s = state(["@s.c" + FAR], {"s": "scavver", "c": "feral_hound", "r": "glow_rat"})
    s.command("move", 1, 0)                    # đâm vào kẻ nhặt rác
    first = s.enemies[0]
    assert s.target is first or not first.active
    kill(s, first)
    s.command("wait")
    assert s.target is not None and s.target is not first and s.target.active


# --- gõ chữ trong màn chế tạo --------------------------------------------------------


def test_loot_selected_entries_then_the_rest():
    s = state(["@s" + FAR], {"s": "scavver", "r": "glow_rat"})
    kill(s, s.enemies[0])
    s.command("move", 1, 0)
    assert "Xác" in s.messages[-1]
    entries = s.pile_entries()
    turn = s.turn
    assert s.command("loot", [0])                         # chỉ lấy món đầu
    assert s.turn == turn + 1 and s.inventory[-1] is entries[0][1]
    assert len(s.pile_entries()) == len(entries) - 1
    s.command("loot", None)                               # lấy hết phần còn lại
    assert s.pile_entries() == [] and (1, 0) not in s.piles


def test_nearest_enemy_is_auto_targeted_and_marked():
    s = state(["@..s..c" + FAR], {"s": "scavver", "c": "feral_hound", "r": "glow_rat"})
    s.command("wait")
    assert s.target is not None and s.target.kind in ("scavver", "feral_hound")
    nearest = s.visible_enemies()[0]
    assert s.target is nearest
