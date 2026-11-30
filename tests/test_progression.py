"""Phần 8: tiến triển (XP, lên cấp, điểm chỉ số/kỹ năng, bảng talent)."""
import random
from collections import Counter

import pytest

from game.character import Character
from game.data import load_game_data
from game.gear import Weapon
from game.progression import (
    ProgressError,
    gain_xp,
    level_for_xp,
    raise_attribute,
    raise_skill,
    talent_block,
    unlock_talent,
    unspent,
    xp_for_level,
)
from game.world import GameState

DATA = load_game_data()
P = DATA.rules["progression"]
CAPS = DATA.rules["items"]


def hero(**attrs):
    a = {"strength": 2, "agility": 2, "wits": 2, "empathy": 2} | attrs
    c = Character(data=DATA, name="Bạn", attributes=a, skills={"fight": 1, "shoot": 1})
    c.weapon = Weapon.from_data(DATA, "sung_kip")
    return c


def to_level(c, level):
    gain_xp(c, xp_for_level(DATA, level) - c.xp)


# --- XP và lên cấp ---------------------------------------------------------------------

def test_xp_table_and_beyond():
    table = P["level_xp"]
    assert xp_for_level(DATA, 1) == 0 and xp_for_level(DATA, 2) == table[1]
    assert xp_for_level(DATA, len(table) + 2) == table[-1] + 2 * P["xp_after_table"]
    assert level_for_xp(DATA, table[1] - 1) == 1 and level_for_xp(DATA, table[1]) == 2


def test_level_up_gives_points_not_mutations():
    c = hero()
    msgs = gain_xp(c, P["level_xp"][3])                 # lên thẳng cấp 4
    assert c.level == 4 and len(msgs) == 3 and all("LÊN CẤP" in m for m in msgs)
    assert c.mutations == []                            # không còn đột biến ngẫu nhiên
    assert c.attribute_points == 3 * P["attribute_points_per_level"]
    assert c.skill_points == 3 * P["skill_points_per_level"]
    assert c.talent_points == 3 * P["talent_points_per_level"]
    assert unspent(c) == c.attribute_points + c.skill_points + c.talent_points


def test_level_up_is_deterministic():
    a, b = hero(), hero()
    gain_xp(a, 300)
    gain_xp(b, 300)
    assert (a.level, a.attribute_points, a.skill_points, a.talent_points) == \
           (b.level, b.attribute_points, b.skill_points, b.talent_points)


# --- điểm chỉ số / kỹ năng -------------------------------------------------------------------

def test_raise_attribute_uses_point_and_grows_bars():
    c = hero()
    to_level(c, 2)
    hmax, h = c.health_max, c.health
    raise_attribute(c, "strength")
    assert c.attributes["strength"] == 3 and c.attribute_points == 0
    assert c.health_max == hmax + 1 and c.health == h + 1
    with pytest.raises(ProgressError, match="Hết điểm"):
        raise_attribute(c, "strength")


def test_attribute_and_skill_caps():
    c = hero(strength=CAPS["permanent_attribute_max"])
    c.attribute_points, c.skill_points = 5, 5
    with pytest.raises(ProgressError, match="cao nhất"):
        raise_attribute(c, "strength")
    c.skills["fight"] = CAPS["permanent_skill_max"]
    with pytest.raises(ProgressError, match="cao nhất"):
        raise_skill(c, "fight")
    assert c.attribute_points == 5 and c.skill_points == 5   # không mất điểm khi bị từ chối


def test_raise_skill_adds_a_die():
    c = hero()
    c.skill_points = 2
    before = c.effective_skill("tech")
    raise_skill(c, "tech")
    assert c.effective_skill("tech") == before + 1 and c.skill_points == 1


# --- bảng talent -------------------------------------------------------------------------------

def test_talent_needs_attribute_level_and_points():
    c = hero()
    c.talent_points = 5
    assert "Cần STR 4" in talent_block(c, "da_trau")         # STR 2 < 4
    c.attributes["strength"] = 4
    assert "Cần cấp 2" in talent_block(c, "da_trau")         # bậc 1 cần cấp 2
    to_level(c, 2)
    assert talent_block(c, "da_trau") is None
    c.talent_points = 0
    assert "Hết điểm talent" in talent_block(c, "da_trau")


def test_talent_ranks_stack_and_gate_by_level():
    c = hero()
    c.talent_points = 10
    base = c.effective_skill("shoot")
    unlock_talent(c, "xa_thu")
    assert c.talents["xa_thu"] == 1 and c.effective_skill("shoot") == base + 1
    assert "Cần cấp 4" in talent_block(c, "xa_thu")
    to_level(c, 4)
    unlock_talent(c, "xa_thu")
    assert c.effective_skill("shoot") == base + 2
    to_level(c, 8)
    unlock_talent(c, "xa_thu")
    assert c.effective_skill("shoot") == base + 3
    assert "bậc cao nhất" in talent_block(c, "xa_thu")


def test_every_talent_is_reachable():
    c = hero(strength=5, agility=5, wits=5, empathy=5)
    to_level(c, max(r["level"] for t in DATA.talents.values() for r in t["ranks"]))
    c.talent_points = 999
    for tid, t in DATA.talents.items():
        for _ in t["ranks"]:
            unlock_talent(c, tid)
        assert c.talents[tid] == len(t["ranks"])


def test_health_talent_raises_current_too():
    c = hero(strength=3)
    c.talent_points = 1
    hmax, h = c.health_max, c.health
    unlock_talent(c, "chiu_don")
    assert c.health_max == hmax + 2 and c.health == h + 2


def test_heal_and_craft_perks():
    from game.items import use_item
    c = hero()
    c.talent_points = 2
    unlock_talent(c, "lang_y")
    unlock_talent(c, "tho_ren")
    c.health = 1
    use_item(c, "bang_gac", random.Random(0))
    assert c.health >= 3
    assert c.pool("tech", modifier=c.perk("craft_dice")).skill == c.effective_skill("tech") + 1


def test_addiction_resist_lowers_risk():
    from game.items import use_item
    n = 10_000
    rng = random.Random(5)

    def rate(with_talent):
        hits = 0
        for _ in range(n):
            c = hero(empathy=3)
            if with_talent:
                c.talents["than_tinh"] = 1
            hits += use_item(c, "nha_phien", rng).addicted
        return hits / n
    base, resisted = rate(False), rate(True)
    assert abs(resisted - base * 0.7) < 0.02


# --- khả năng đặc biệt (talent bậc cao) --------------------------------------------------------

def test_iron_stomach_ignores_bad_food():
    from game.items import use_item
    bad = {"id": "x", "name": "Thịt ôi", "kind": "medicine", "description": "",
           "effects": [{"type": "heal_health", "amount": 1}, {"type": "lose_resolve", "amount": 1},
                       {"type": "gain_rads", "amount": 4}]}
    c = hero()
    assert use_item(c, bad, random.Random(0)).rads_removed == -4 and c.resolve == c.resolve_max - 1
    c2 = hero()
    c2.talents["da_day_sat"] = 1
    assert use_item(c2, bad, random.Random(0)).rads_removed == 0 and c2.resolve == c2.resolve_max


def state(rows, spawns, **kw):
    return GameState.from_rows(DATA, rows, spawns, rng=random.Random(1), player_character=hero(**kw))


def gas_damage(talent):
    s = state(["@...", "...."], {})
    if talent:
        s.player.character.talents[talent] = 1
    s.env.gas = {(0, 0): 9}
    s.env.rules = dict(s.env.rules, harm_chance=1.0, decay_chance=0.0, spread_chance=0.0)
    hp = s.player.character.health
    s.command("wait")
    return hp - s.player.character.health


def test_iron_lungs_ignore_gas():
    assert gas_damage(None) > 0 and gas_damage("phoi_thep") == 0


def world(seed=1):
    return GameState.new_world(DATA, seed, player_character=hero())


def test_rad_absorb_heals_instead_of_hurting():
    s = world()
    s.enemies = []
    s.radiation_level = lambda p: 10
    s.player.character.talents["hap_thu_xa"] = 1
    s.player.character.health = 1
    for _ in range(300):
        s.radiation_turn()
    assert s.rads >= DATA.rules["world"]["rads_per_damage"] and s.player.character.health > 1


def test_night_owl_extends_sight_only_when_dark():
    s = world()
    s.climate.minutes = 23 * 60
    night = s.fov_radius()
    s.player.character.talents["cu_dem"] = 2
    assert s.fov_radius() == night + 2
    s.climate.minutes = 12 * 60
    day_with = s.fov_radius()
    del s.player.character.talents["cu_dem"]
    assert s.fov_radius() == day_with


def test_loot_bonus_raises_corpse_drop_rate():
    def drops(rank):
        seen = Counter()
        for seed in range(150):
            s = state(["@c" + "." * 30 + "#r"], {"c": "feral_hound", "r": "glow_rat"})
            if rank:
                s.player.character.talents["tay_mo"] = rank
            s.world_rng = random.Random(seed)
            seen.update(sp.id for sp in s.corpse_loot(s.enemies[0]).items)
        return seen["rang_nanh"]
    assert drops(2) > drops(0)


# --- trong game -------------------------------------------------------------------------------------

def test_new_player_starts_with_a_talent_point():
    s = state(["@..."], {})
    assert s.player.character.talent_points == P["start_talent_points"]


def test_spend_points_is_free_and_updates_speed():
    s = state(["@..."], {}, agility=3)
    s.gain_xp(xp_for_level(DATA, 2), "thử")
    turn = s.turn
    assert s.command("spend", "talent", "nhe_chan") is False   # không tốn lượt
    assert s.player.character.talents["nhe_chan"] == 1 and s.turn == turn
    assert s.player.speed == DATA.rules["world"]["player_speed"] + 10
    s.command("spend", "attribute", "wits")
    s.command("spend", "skill", "tech")
    c = s.player.character
    assert c.attributes["wits"] == 3 and c.skills["tech"] == 1
    s.command("spend", "talent", "da_trau")                    # STR 2: chưa đủ
    assert "Cần STR" in s.messages[-1] and "da_trau" not in c.talents


def test_xp_from_kill_by_player_only():
    s = state(["@r" + "." * 30 + "#c"], {"r": "glow_rat", "c": "feral_hound"})
    rat = s.enemies[0]
    rat.character.health = 1
    s.player.character.anatomy = "none"     # test này về XP, không để vết thương chảy máu làm người thử chết
    s.rng = random.Random(0)
    for _ in range(30):
        if not rat.active:
            break
        s.command("fire")
    assert not rat.active
    assert s.player.character.xp == DATA.enemies["glow_rat"]["threat"] * P["xp_per_threat"]


def test_xp_from_new_region_and_crafting():
    s = world()
    s.enemies = []
    x0 = s.player.character.xp
    s.player.x = s.map.width - 1
    s.command("move", 1, 0)
    assert s.player.character.xp == x0 + P["xp_new_region"]
    s.enemies = []
    s.update_fov()
    s.supplies.update(than_tre=2, rang_nanh=1)
    s.command("craft", s.plan_craft("giáo tre"))
    assert s.player.character.xp == x0 + P["xp_new_region"] + P["xp_craft"]


# --- hiển thị ---------------------------------------------------------------------------------------

