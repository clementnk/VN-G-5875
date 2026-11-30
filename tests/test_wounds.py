"""Vết thương theo bộ phận: dữ liệu, trúng đòn, giáp bao bọc, đứt lìa, chết ngay, chảy máu,
chữa trị, lành và di chứng vĩnh viễn."""

import random
from collections import Counter

from game import wounds as wr
from game.character import enemy_character
from game.combat import resolve_attack
from game.data import load_game_data
from game.gear import Armor, Weapon
from game.world import GameState

DATA = load_game_data()


def _world(seed=7):
    return GameState.new_world(DATA, seed, years=20, name="T", hardcore=False)


def _give(c, wid, loc):
    w = wr.Wound(wid, loc)
    wr.apply(DATA, c, w)
    return w


# --- dữ liệu ---------------------------------------------------------------------------------

def test_twenty_wounds_per_part_all_severities():
    by_part = Counter(d["part"] for d in DATA.wounds["wounds"])
    assert by_part == {"head": 20, "torso": 20, "arm": 20, "leg": 20}
    for part in by_part:
        assert {d["sev"] for d in DATA.wounds["wounds"] if d["part"] == part} == {1, 2, 3, 4, 5}


def test_lethal_and_sever_rules():
    lethal = [d for d in DATA.wounds["wounds"] if d.get("lethal")]
    assert lethal and all(d["part"] in ("head", "torso") and d["sev"] == 5 for d in lethal)
    limbs = [d for d in DATA.wounds["wounds"] if d.get("sever") and d["part"] in ("arm", "leg")]
    assert len(limbs) == 4 and all(not d.get("lethal") and d["perm"]["chance"] == 1.0 for d in limbs)
    assert sum(1 for d in DATA.wounds["wounds"] if d.get("perm")) >= 40


def test_every_weapon_has_a_wound_type():
    for wid in DATA.weapons:
        w = Weapon.from_data(DATA, wid)
        assert wr.weapon_type(DATA, w) in DATA.wounds["rules"]["type_severity"]


# --- trúng đòn -------------------------------------------------------------------------------

def test_heavy_hit_leaves_wound_on_the_hit_location():
    seen = set()
    for seed in range(200):
        c = enemy_character(DATA, "scavver")
        w = wr.roll_wound(DATA, c, "arm_l", "cut", 4, False, random.Random(seed))
        if w:
            assert w.location == "arm_l" and wr.wound_def(DATA, w)["part"] == "arm"
            assert "cut" in wr.wound_def(DATA, w)["types"]
            seen.add(wr.wound_def(DATA, w)["sev"])
    assert len(seen) >= 3


def test_armor_cover_prevents_severing():
    c = enemy_character(DATA, "scavver")
    c.armor = Armor(id="giap_kin", name="Giáp kín", max_rating=3, covers=("head", "torso", "arm", "leg"))
    for loc in DATA.wounds["rules"]["locations"]:
        assert wr.covered(DATA, c, loc)
    for seed in range(300):
        w = wr.roll_wound(DATA, c, "head", "cut", 9, True, random.Random(seed))
        if w:
            d = wr.wound_def(DATA, w)
            assert not d.get("sever") and d["sev"] <= DATA.wounds["rules"]["covered_max"]
    vest = enemy_character(DATA, "scavver")
    vest.armor = Armor.from_data(DATA, "giap_tran")             # áo chống đạn: chỉ thân
    assert wr.covered(DATA, vest, "torso") and not wr.covered(DATA, vest, "leg_l")


def test_uncovered_limb_can_be_severed_and_head_can_kill():
    severed = killed = False
    for seed in range(400):
        c = enemy_character(DATA, "scavver")
        c.armor = None
        w = wr.roll_wound(DATA, c, "arm_r", "cut", 6, True, random.Random(seed))
        if w and wr.wound_def(DATA, w).get("sever"):
            severed = True
        h = enemy_character(DATA, "scavver")
        h.armor = None
        w2 = wr.roll_wound(DATA, h, "head", "blunt", 6, True, random.Random(seed))
        if w2 and wr.apply(DATA, h, w2):
            killed = True
            assert h.dead and h.killed_outright
    assert severed and killed


def test_combat_without_wound_rng_has_no_wounds_and_with_it_can_wound():
    a, d = enemy_character(DATA, "bandit_chief"), enemy_character(DATA, "scavver")
    out = resolve_attack(a, d, random.Random(1), band="far")
    assert out.wound is None and not d.wounds
    got = False
    for seed in range(60):
        a, d = enemy_character(DATA, "bandit_chief"), enemy_character(DATA, "scavver")
        out = resolve_attack(a, d, random.Random(seed), band="far", wound_rng=random.Random(seed))
        if out.wound is not None:
            got = True
            assert out.location and out.wound in d.wounds
    assert got


def test_machines_and_beasts_have_no_wounds():
    assert enemy_character(DATA, "doi_quy").anatomy == "none"
    assert enemy_character(DATA, "glow_rat").anatomy == "none"
    assert enemy_character(DATA, "scavver").anatomy == "human"


# --- ảnh hưởng ---------------------------------------------------------------------------------

def test_wound_penalties_hit_related_skills():
    c = enemy_character(DATA, "scavver")
    shoot, move = c.effective_skill("shoot"), c.effective_skill("move")
    _give(c, "tay_gay_cang", "arm_r")                 # gãy tay: bắn -2
    assert c.effective_skill("shoot") == max(0, shoot - 2)
    _give(c, "chan_gay_ong", "leg_l")                 # gãy chân: di chuyển -2, tốc độ -50%
    assert c.effective_skill("move") == max(0, move - 2)
    assert wr.speed_percent(DATA, c) == -50


def test_severed_limb_not_hit_again_and_drops_weapon():
    s = _world()
    e = s._make_enemy("scavver", s.player.x + 1, s.player.y)
    s.enemies.append(e)
    w = _give(e.character, "tay_dut_canh_tay", "arm_r")
    s._after_wound(e, w)
    assert e.character.weapon is None
    assert any(g.name for g in s.piles[e.pos].gear)
    for seed in range(30):
        assert wr.hit_location(DATA, "arms", e.character, random.Random(seed)) == "arm_l"


def test_bleeding_drains_health_and_npc_goes_dying():
    s = _world()
    e = s._make_enemy("scavver", s.player.x + 3, s.player.y)
    s.enemies.append(e)
    _give(e.character, "tay_dong_mach", "arm_l")      # chảy máu 3
    start = e.character.health
    for _ in range(200):
        s.bleed_turn()
        s.turn += 1
        if not e.active:
            break
    assert e.character.health < start
    assert not e.active and (e.dying or e.character.dead)


def test_player_killed_outright_cannot_revive():
    from game.downed import is_downed
    s = _world()
    _give(s.player.character, "dau_vo_so", "head")
    assert s.game_over and not is_downed(s)


# --- chữa trị, lành, di chứng ------------------------------------------------------------------

def test_treat_needs_items_and_heals_over_days(monkeypatch):
    s = _world()
    c = s.player.character
    w = _give(c, "tay_gay_cang", "arm_l")
    assert s.wounds_treatable() == [w]
    assert not s.treat_wound(0)                      # thiếu nẹp tre, khăn rằn, bông băng
    assert "thiếu" in s.messages[-1]
    for iid, n in wr.wound_def(DATA, w)["treat"]["items"].items():
        s.supplies[iid] += n
    monkeypatch.setattr(s, "skill_roll", lambda *a, **k: True)
    s.enemies = []
    turn = s.turn
    assert s.treat_wound(0)
    assert w.stage == "treated" and s.wounds_treatable() == []
    assert s.turn - turn >= 1
    assert all(s.supplies.get(i, 0) == 0 for i in wr.wound_def(DATA, w)["treat"]["items"])
    for _ in range(wr.wound_def(DATA, w)["days"]):
        s.wounds_day()
    assert w not in c.wounds


def test_failed_treatment_wastes_an_item(monkeypatch):
    s = _world()
    w = _give(s.player.character, "chan_dan_xuyen", "leg_r")
    for iid, n in wr.wound_def(DATA, w)["treat"]["items"].items():
        s.supplies[iid] += n
    before = sum(s.supplies.values())
    monkeypatch.setattr(s, "skill_roll", lambda *a, **k: False)
    s.enemies = []
    s.treat_wound(0)
    assert w.stage == "fresh" and sum(s.supplies.values()) == before - 1


def test_severed_limb_leaves_permanent_disability():
    c = enemy_character(DATA, "scavver")
    w = _give(c, "chan_dut_cang", "leg_l")
    wr.mark_treated(DATA, w)
    for _ in range(wr.wound_def(DATA, w)["days"]):
        healed, scars = wr.tick_day(DATA, c)
    assert not c.wounds and c.scars and c.scars[0].name == "Cụt một chân"
    assert wr.severed(DATA, c, "leg_l")
    assert wr.speed_percent(DATA, c) < 0             # vẫn đi chậm dù đã lành


def test_minor_wound_heals_without_treatment():
    c = enemy_character(DATA, "scavver")
    w = _give(c, "dau_tray_xuoc", "head")
    assert not wr.needs_treatment(DATA, w)
    wr.tick_day(DATA, c)
    assert not c.wounds


def test_revive_stops_bleeding_but_wound_still_needs_care():
    from game.downed import revive
    s = _world()
    c = s.player.character
    w = _give(c, "than_dam_sau", "torso")
    c.health, c.dead = 0, True
    revive(s, random.Random(1))
    assert wr.bleeding(DATA, c) == 0 and wr.needs_treatment(DATA, w)


def test_old_character_without_wound_fields_loads():
    import pickle
    c = enemy_character(DATA, "scavver")
    state = c.__getstate__() if hasattr(c, "__getstate__") and c.__getstate__() else dict(c.__dict__)
    state = dict(state)
    state.pop("wounds", None)
    state.pop("scars", None)
    fresh = object.__new__(type(c))
    fresh.__setstate__(state)
    assert fresh.wounds == [] and fresh.scars == []
    pickle.loads(pickle.dumps(fresh))
