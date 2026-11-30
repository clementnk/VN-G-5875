import random

import pytest

from game.character import Character
from game.combat import (
    CombatError,
    Duel,
    ai_turn,
    describe,
    reach_modifier,
    resolve_attack,
)
from game.data import load_game_data
from game.gear import Armor, Weapon

DATA = load_game_data()


def fighter(name="X", strength=1, agility=1, skills=None, weapon=None, armor=None,
            shield=None, mutations=None) -> Character:
    """Nhân vật tự do (bỏ qua luật tạo nhân vật) để dễ đếm xúc xắc."""
    c = Character(
        data=DATA, name=name,
        attributes={"strength": strength, "agility": agility, "wits": 1, "empathy": 1},
        skills=dict(skills or {}), mutations=list(mutations or []),
    )
    c.weapon = Weapon.from_data(DATA, weapon) if weapon else None
    c.armor = Armor.from_data(DATA, armor) if armor else None
    c.shield = Armor.from_data(DATA, shield) if shield else None
    return c


# --- tầm --------------------------------------------------------------------

@pytest.mark.parametrize("weapon, band, expected", [
    ("gay_tre", "melee", 0),
    ("gay_tre", "near", None),
    ("sung_kip", "near", 0),
    ("sung_kip", "far", None),
    ("sung_kip", "melee", -1),
    ("sung_minie", "far", 0),
    ("sung_minie", "near", 0),
])
def test_reach(weapon, band, expected):
    c = fighter()
    assert reach_modifier(c, Weapon.from_data(DATA, weapon), band) == expected


def test_invalid_band():
    with pytest.raises(CombatError):
        reach_modifier(fighter(), Weapon.from_data(DATA, "fists"), "orbit")


# --- trúng / trượt ----------------------------------------------------------

def test_miss_deals_no_damage(scripted):
    a, d = fighter(weapon="dao_gam"), fighter(strength=2, agility=2)
    rng = scripted([3, 2])  # 1 vàng + 1 đen
    out = resolve_attack(a, d, rng)
    assert rng.exhausted
    assert not out.hit and out.damage == 0 and d.health == 4


def test_hit_damage_includes_extra_sixes(scripted):
    a, d = fighter(weapon="dao_gam"), fighter(strength=2, agility=2)
    out = resolve_attack(a, d, scripted([6, 6]))
    assert out.raw_damage == 3  # sát thương 2 + 1 con 6 thừa
    assert out.damage == 3 and d.health == 1


def test_head_shot_costs_dice_adds_damage(scripted):
    a, d = fighter(skills={"fight": 2}), fighter(strength=3, agility=3)
    rng = scripted([6])  # xanh 2 - 2 = 0, chỉ còn 1 vàng
    out = resolve_attack(a, d, rng, part="head")
    assert rng.exhausted
    assert out.raw_damage == 3  # tay không 1 + đầu 2


def test_unknown_body_part():
    with pytest.raises(CombatError):
        resolve_attack(fighter(), fighter(), random.Random(0), part="tail")


# --- phòng thủ --------------------------------------------------------------

def test_armor_blocks_and_degrades(scripted):
    a = fighter(weapon="dao_gam")
    d = fighter(strength=3, agility=3, armor="ao_da_trau")
    out = resolve_attack(a, d, scripted([6, 2, 6, 1]))  # đánh: 6,2 | giáp: 6,1
    assert out.raw_damage == 2
    assert [(x.layer, x.blocked, x.degraded) for x in out.defenses] == [("armor", 1, 1)]
    assert out.damage == 1 and d.armor.armor_value == 1


def test_shield_rolls_before_armor(scripted):
    a = fighter(weapon="dao_gam")
    d = fighter(strength=3, agility=3, armor="ao_da_trau", shield="khien_may")
    out = resolve_attack(a, d, scripted([6, 3, 6, 6, 6]))
    assert [x.layer for x in out.defenses] == ["shield", "armor"]
    assert out.damage == 0 and d.health == 6


def test_armor_not_rolled_when_shield_stops_everything(scripted):
    a = fighter()
    d = fighter(armor="ao_da_trau", shield="khien_may")
    rng = scripted([6, 6])  # đánh: 6 | khiên: 6
    out = resolve_attack(a, d, rng)
    assert rng.exhausted
    assert [x.layer for x in out.defenses] == ["shield"]
    assert d.armor.armor_value == 2


def test_cover_ignored_by_melee(scripted):
    a, d = fighter(), fighter(strength=2, agility=2)
    rng = scripted([6])
    out = resolve_attack(a, d, rng, cover=3)
    assert rng.exhausted and out.defenses == [] and out.cover_left == 3


def test_cover_blocks_ranged_and_can_be_destroyed(scripted):
    a, d = fighter(weapon="sung_kip"), fighter(strength=2, agility=2)
    out = resolve_attack(a, d, scripted([6, 2, 6, 1]), band="near", cover=2)
    assert [(x.layer, x.blocked, x.degraded) for x in out.defenses] == [("cover", 1, 1)]
    assert out.cover_left == 1 and out.damage == 1


def test_armor_piercing_halves_armor_dice(scripted):
    a = fighter(weapon="no_than")
    d = fighter(strength=3, agility=3, armor="giap_tran")
    rng = scripted([6, 2, 2, 3])  # đánh 3 xúc xắc | giáp 3 // 2 = 1 xúc xắc
    out = resolve_attack(a, d, rng, band="near")
    assert rng.exhausted
    assert out.defenses[0].result.all_dice == (3,)
    assert out.damage == 2


def test_natural_armor_never_degrades(scripted):
    a = fighter(weapon="dao_gam")
    d = fighter(strength=3, agility=3, mutations=["tough_hide"])
    out = resolve_attack(a, d, scripted([6, 2, 1]))
    assert out.defenses[0].degraded == 0
    assert out.damage == 2


# --- kết liễu, push, hiệu ứng ------------------------------------------------

def test_coup_de_grace_kills_broken_target(scripted):
    a, d = fighter(), fighter()
    d.take_damage(2, scripted([1]))
    assert d.broken and not d.dead
    out = resolve_attack(a, d, scripted([6]))
    assert out.coup_de_grace and d.dead and not d.can_act


def test_missed_attack_on_broken_target_does_not_kill(scripted):
    a, d = fighter(), fighter()
    d.take_damage(2, scripted([1]))
    resolve_attack(a, d, scripted([4]))
    assert not d.dead


def test_push_on_failure_with_trauma(scripted):
    a, d = fighter(strength=2), fighter(strength=3, agility=3)
    out = resolve_attack(a, d, scripted([1, 3, 6]), push_if_failed=True)
    assert out.roll.pushed and out.hit
    assert out.trauma == 1 and a.trauma["strength"] == 1


def test_push_decider_callable(scripted):
    seen = []
    a, d = fighter(), fighter()
    out = resolve_attack(a, d, scripted([3]), push_if_failed=lambda r: seen.append(r) or False)
    assert len(seen) == 1 and not out.roll.pushed


def test_pushed_gear_ones_damage_attacker_weapon(scripted):
    a, d = fighter(weapon="gay_tre"), fighter(strength=3, agility=3)
    out = resolve_attack(a, d, scripted([3, 1, 2, 4, 4]), push_if_failed=True)
    assert out.weapon_lost == 1 and a.weapon.gear_bonus == 1


def test_arm_hit_damages_defender_weapon(scripted):
    a = fighter(skills={"fight": 1})
    d = fighter(strength=3, agility=3, weapon="gay_tre")
    out = resolve_attack(a, d, scripted([6]), part="arms")
    assert out.effect == "weapon_damage" and d.weapon.gear_bonus == 1


def test_leg_hit_immobilizes(scripted):
    a, d = fighter(skills={"fight": 1}), fighter(strength=3, agility=3)
    out = resolve_attack(a, d, scripted([6]), part="legs")
    assert out.effect == "immobilize"


def test_no_effect_when_damage_fully_blocked(scripted):
    a = fighter(skills={"fight": 1})
    d = fighter(strength=3, agility=3, weapon="gay_tre", armor="ao_da_trau")
    out = resolve_attack(a, d, scripted([6, 6, 2]), part="arms")
    assert out.damage == 0 and out.effect is None and d.weapon.gear_bonus == 2


# --- hành động không hợp lệ -------------------------------------------------

def test_broken_attacker_cannot_act(scripted):
    a, d = fighter(), fighter()
    a.take_damage(2, scripted([1]))
    with pytest.raises(CombatError):
        resolve_attack(a, d, scripted([]))


def test_cannot_attack_dead(scripted):
    a, d = fighter(), fighter()
    d.kill()
    with pytest.raises(CombatError):
        resolve_attack(a, d, scripted([]))


def test_out_of_reach(scripted):
    with pytest.raises(CombatError):
        resolve_attack(fighter(), fighter(), scripted([]), band="near")


def test_broken_weapon(scripted):
    a = fighter(weapon="sung_mat49")
    a.weapon.degrade(2)
    with pytest.raises(CombatError):
        resolve_attack(a, fighter(), scripted([]), band="near")


def test_describe_mentions_key_facts(scripted):
    a = fighter(name="An", weapon="dao_gam")
    d = fighter(name="Bình", strength=3, agility=3, armor="ao_da_trau")
    text = "\n".join(describe(resolve_attack(a, d, scripted([6, 2, 6, 1]))))
    assert "An dùng Dao găm" in text and "[6]" in text
    assert "Giáp chặn 1, giáp mất 1 bậc" in text and "Bình mất 1 Health" in text


# --- Duel -------------------------------------------------------------------

def test_initiative_uses_rng(scripted):
    a, b = fighter("A"), fighter("B")
    assert Duel(a, b, scripted([1])).initiative() == [a, b]
    assert Duel(a, b, scripted([0])).initiative() == [b, a]


def test_move_changes_band_and_respects_limits():
    a, b = fighter("A"), fighter("B")
    duel = Duel(a, b, random.Random(0), band="near")
    duel.move(a, "closer")
    assert duel.band == "melee"
    with pytest.raises(CombatError):
        duel.move(a, "closer")
    duel.move(b, "away")
    duel.move(b, "away")
    assert duel.band == "far"
    with pytest.raises(CombatError):
        duel.move(b, "away")


def test_immobilized_cannot_move_until_turn_ends():
    a, b = fighter("A"), fighter("B")
    duel = Duel(a, b, random.Random(0))
    duel.immobilized.add(a)
    with pytest.raises(CombatError):
        duel.move(a, "closer")
    duel.play_round({a: lambda d, c: None, b: lambda d, c: None})
    assert a not in duel.immobilized


def test_ai_melee_closes_in_then_attacks(scripted):
    a = fighter("A", weapon="gay_tre")
    b = fighter("B", strength=3, agility=3)
    duel = Duel(a, b, scripted([2, 2, 2]), band="near")  # 1 vàng + 2 đen, trượt
    ai_turn(duel, a)
    assert duel.band == "melee"
    assert any("A dùng Gậy tre đực" in line for line in duel.log)


def test_ai_ranged_backs_off_from_melee(scripted):
    a = fighter("A", weapon="sung_kip")
    b = fighter("B", strength=3, agility=3)
    duel = Duel(a, b, scripted([2, 2]), band="melee")
    ai_turn(duel, a)
    assert duel.band == "near"


def test_ai_falls_back_to_fists_when_weapon_broken(scripted):
    a = fighter("A", weapon="sung_mat49")
    a.weapon.degrade(2)
    b = fighter("B", strength=3, agility=3)
    duel = Duel(a, b, scripted([2]), band="melee")
    ai_turn(duel, a)
    assert any("Tay không" in line for line in duel.log)


def test_duel_ends_with_one_survivor():
    for seed in range(50):
        a = fighter("A", strength=3, agility=3, skills={"fight": 2}, weapon="gay_tre")
        b = fighter("B", strength=3, agility=3, skills={"shoot": 2}, weapon="sung_kip")
        res = Duel(a, b, random.Random(seed)).run()
        assert res.winner is not None
        loser = b if res.winner is a else a
        assert res.winner.can_act and not loser.can_act


def test_duel_is_reproducible():
    def run(seed):
        a = fighter("A", strength=3, agility=3, weapon="gay_tre")
        b = fighter("B", strength=3, agility=3, weapon="sung_kip")
        return Duel(a, b, random.Random(seed)).run().log
    assert run(5) == run(5)


def test_duel_draw_at_round_limit():
    a, b = fighter("A"), fighter("B")
    idle = lambda d, c: None  # noqa: E731
    res = Duel(a, b, random.Random(0)).run({a: idle, b: idle}, max_rounds=3)
    assert res.winner is None and res.rounds == 3
    assert "Hòa" in res.log[-1]
