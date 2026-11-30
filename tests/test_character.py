import random

import pytest

from game.character import (
    Character,
    CharacterError,
    create_character,
    enemy_character,
    random_character,
)
from game.data import load_game_data
from game.dice import RollResult, push
from game.gear import Armor, Weapon

DATA = load_game_data()

ATTRS = {"strength": 4, "agility": 4, "wits": 3, "empathy": 3}
SKILLS = {"shoot": 3, "fight": 2, "tech": 2, "heal": 1, "sneak": 2}


def hero(**kwargs) -> Character:
    args = {"attributes": ATTRS, "skills": SKILLS}
    args.update(kwargs)
    return create_character(DATA, "Thử nghiệm", **args)


def problems_of(**kwargs) -> str:
    with pytest.raises(CharacterError) as exc:
        hero(**kwargs)
    return "\n".join(exc.value.problems)


# --- tạo nhân vật -----------------------------------------------------------

def test_create_valid():
    c = hero()
    assert c.health_max == 8 and c.health == 8      # STR + AGI
    assert c.resolve_max == 6 and c.resolve == 6    # WITS + EMP
    assert c.skill_level("shoot") == 3
    assert c.skill_level("scout") == 0
    assert not c.broken


def test_create_drops_zero_skills():
    c = hero(skills={**SKILLS, "lead": 0})
    assert "lead" not in c.skills


@pytest.mark.parametrize("attrs, fragment", [
    ({**ATTRS, "strength": 5, "agility": 3}, "strength=5"),
    ({**ATTRS, "strength": 0, "agility": 4, "wits": 4, "empathy": 4}, "strength=0"),
    ({**ATTRS, "empathy": 2}, "Tổng chỉ số là 13"),
    ({"strength": 4, "agility": 4, "wits": 3}, "Thiếu chỉ số"),
    ({**ATTRS, "luck": 1}, "Chỉ số không tồn tại"),
])
def test_bad_attributes(attrs, fragment):
    assert fragment in problems_of(attributes=attrs)


@pytest.mark.parametrize("skills, fragment", [
    ({**SKILLS, "hacking": 1, "sneak": 1}, "Kỹ năng không tồn tại: 'hacking'"),
    ({"shoot": 4, "fight": 3, "tech": 3}, "shoot=4"),
    ({"shoot": 3}, "Tổng điểm kỹ năng phải bằng 10"),
])
def test_bad_skills(skills, fragment):
    assert fragment in problems_of(skills=skills)


def test_bad_mutations():
    assert "Mutation không tồn tại" in problems_of(mutations=["wings"])
    assert "Mutation bị trùng" in problems_of(mutations=["night_eyes", "night_eyes"])


def test_all_problems_reported_at_once():
    text = problems_of(attributes={**ATTRS, "strength": 9}, skills={"x": 1})
    assert "strength=9" in text and "'x'" in text


def test_random_character_always_valid_and_reproducible():
    cc = DATA.rules["character_creation"]
    for seed in range(300):
        c = random_character(DATA, random.Random(seed))
        assert sum(c.attributes.values()) == cc["attribute_total"]
        assert all(cc["attribute_min"] <= v <= cc["attribute_max"] for v in c.attributes.values())
        assert sum(c.skills.values()) == cc["skill_points"]
        assert all(1 <= v <= cc["skill_max_at_creation"] for v in c.skills.values())
    a, b = random_character(DATA, random.Random(7)), random_character(DATA, random.Random(7))
    assert (a.attributes, a.skills) == (b.attributes, b.skills)


# --- pool -------------------------------------------------------------------

def test_pool_uses_attribute_skill_and_gear():
    p = hero().pool("shoot", gear=2)
    assert (p.base, p.skill, p.gear) == (4, 3, 2)


def test_pool_modifier_clamps_at_zero():
    c = hero()
    assert c.pool("shoot", modifier=1).skill == 4
    assert c.pool("heal", modifier=-3).skill == 0


def test_unknown_skill():
    with pytest.raises(CharacterError):
        hero().pool("hacking")


def test_mutation_bonuses():
    c = hero(mutations=["steady_hands", "hulking_frame"])
    assert c.pool("shoot").skill == 4           # +1 xúc xắc Bắn
    assert c.effective_attribute("strength") == 5
    assert c.health_max == 9 and c.health == 9


def test_add_mutation_later_raises_bars():
    c = hero()
    c.take_damage(3, random.Random(0))
    c.add_mutation("hulking_frame")
    assert c.health_max == 9 and c.health == 6
    with pytest.raises(CharacterError):
        c.add_mutation("hulking_frame")
    with pytest.raises(CharacterError):
        c.add_mutation("wings")


# --- trauma -----------------------------------------------------------------

def test_trauma_reduces_pool_and_recovers():
    c = hero()
    assert c.apply_trauma("agility", 2) == 2
    assert c.pool("shoot").base == 2
    assert c.recover_trauma("agility", 1) == 1
    assert c.pool("shoot").base == 3
    assert c.recover_trauma("agility") == 1
    assert c.pool("shoot").base == 4


def test_trauma_capped_at_attribute():
    c = hero()
    assert c.apply_trauma("wits", 10) == 3
    assert c.effective_attribute("wits") == 0
    assert c.apply_trauma("wits", 1) == 0


def test_trauma_does_not_change_health():
    c = hero()
    c.apply_trauma("strength", 2)
    assert c.health == 8 and c.health_max == 8


def test_push_consequences_hit_skill_attribute_and_gear(scripted):
    c = hero()
    rifle = Weapon.from_data(DATA, "sung_minie")
    first = RollResult(base=(1, 3), skill=(2,), gear=(1, 4))
    second = push(first, scripted([1, 5, 1]))
    assert c.apply_roll_consequences(second, "shoot", rifle) == (2, 2)
    assert c.trauma["agility"] == 2
    assert rifle.gear_bonus == 0 and rifle.broken


def test_unpushed_roll_has_no_consequences():
    c = hero()
    rifle = Weapon.from_data(DATA, "sung_minie")
    result = RollResult(base=(1, 1), skill=(), gear=(1,))
    assert c.apply_roll_consequences(result, "shoot", rifle) == (0, 0)
    assert rifle.gear_bonus == 2


# --- trang bị trên người ----------------------------------------------------

def test_armor_agility_penalty():
    c = hero()
    c.armor = Armor.from_data(DATA, "giap_tran")
    assert c.effective_attribute("agility") == 3
    assert c.pool("sneak").base == 3
    assert c.health_max == 8  # phạt giáp không làm giảm máu


def test_armor_dice():
    c = hero(mutations=["tough_hide"])
    assert c.armor_dice == 1
    c.armor = Armor.from_data(DATA, "ao_da_trau")
    assert c.armor_dice == 3
    c.armor.degrade(2)
    assert c.armor_dice == 1  # giáp hỏng, còn giáp tự nhiên


def test_attack_pool_unarmed_and_armed():
    c = hero()
    p = c.attack_pool()
    assert (p.base, p.skill, p.gear) == (4, 2, 0)  # tay không: STR + fight
    c.weapon = Weapon.from_data(DATA, "sung_minie")
    p = c.attack_pool()
    assert (p.base, p.skill, p.gear) == (4, 3, 2)


def test_broken_weapon_cannot_attack():
    c = hero()
    c.weapon = Weapon.from_data(DATA, "sung_mat49")
    c.weapon.degrade(2)
    with pytest.raises(CharacterError):
        c.attack_pool()


def test_damaged_weapon_gives_fewer_gear_dice():
    c = hero()
    c.weapon = Weapon.from_data(DATA, "sung_minie")
    c.weapon.degrade(1)
    assert c.attack_pool().gear == 1


# --- Health, Resolve, Broken -------------------------------------------------

def test_damage_to_zero_breaks_and_rolls_injury(scripted):
    c = hero()
    assert c.take_damage(5, scripted([])) is None
    assert c.health == 3
    injury = c.take_damage(10, scripted([3]))
    assert c.health == 0 and c.physically_broken and c.broken
    assert injury.name == "Gãy xương sườn"
    assert c.effective_attribute("strength") == 3  # bị phạt -1


def test_damage_while_broken_does_not_reroll(scripted):
    c = hero()
    c.take_damage(8, scripted([1]))
    assert c.take_damage(2, scripted([])) is None
    assert len(c.injuries) == 1


def test_lethal_injury_sets_dying(scripted):
    c = hero()
    injury = c.take_damage(8, scripted([6]))
    assert injury.lethal and c.dying


def test_stress_uses_mental_table(scripted):
    c = hero()
    injury = c.take_stress(6, scripted([5]))
    assert c.mentally_broken
    assert injury.table == "mental" and injury.penalty_target == "persuade"
    assert c.effective_skill("persuade") == 0  # phạt -2 nhưng không âm


def test_restore_clears_broken_and_caps():
    c = hero()
    c.take_damage(8, random.Random(0))
    assert c.restore_health(20) == 8
    assert not c.broken
    c.take_stress(2, random.Random(0))
    assert c.restore_resolve(5) == 2


def test_negative_amounts_rejected():
    c = hero()
    with pytest.raises(CharacterError):
        c.take_damage(-1, random.Random(0))
    with pytest.raises(CharacterError):
        c.apply_trauma("strength", -1)


def test_injuries_heal_over_days(scripted):
    c = hero()
    c.take_damage(8, scripted([3]))  # Gãy xương sườn, 3 ngày
    assert c.tick_day() == [] and c.tick_day() == []
    healed = c.tick_day()
    assert [i.name for i in healed] == ["Gãy xương sườn"]
    assert c.effective_attribute("strength") == 4


def test_dying_cleared_when_lethal_injury_heals(scripted):
    c = hero()
    c.take_damage(8, scripted([4]))  # Chảy máu nặng, 2 ngày
    c.tick_day()
    assert c.dying
    c.tick_day()
    assert not c.dying


# --- sửa đồ -----------------------------------------------------------------

def test_repair_success(scripted):
    c = hero()  # WITS 3, tech 2 -> 5 xúc xắc
    rifle = Weapon.from_data(DATA, "sung_minie")
    rifle.degrade(2)
    out = c.repair(rifle, scripted([6, 2, 3, 6, 4]))
    assert out.restored == 2 and rifle.usable


def test_repair_failure_without_push(scripted):
    c = hero()
    rifle = Weapon.from_data(DATA, "sung_minie")
    rifle.degrade(2)
    out = c.repair(rifle, scripted([2, 2, 3, 4, 5]))
    assert out.restored == 0 and not out.result.pushed and rifle.broken


def test_repair_push_applies_trauma(scripted):
    c = hero()
    rifle = Weapon.from_data(DATA, "sung_minie")
    rifle.degrade(1)
    # Lần đầu: vàng 1,2,3 xanh 4,5 -> thất bại. Push tung lại 4 con: 6,1,2,2
    out = c.repair(rifle, scripted([1, 2, 3, 4, 5, 6, 1, 2, 2]), push_if_failed=True)
    assert out.result.pushed and out.restored == 1
    assert out.result.base == (1, 6, 1)
    assert c.trauma["wits"] == 2


# --- kẻ địch ----------------------------------------------------------------

def test_enemy_character():
    brute = enemy_character(DATA, "hulk_brute")
    assert brute.health_max == 7  # STR 5 + AGI 2
    assert brute.weapon.id == "bua_ta" and brute.armor.id == "giap_tran"
    p = brute.attack_pool()
    assert (p.base, p.skill, p.gear) == (5, 3, 2)


def test_enemy_without_armor():
    rat = enemy_character(DATA, "glow_rat")
    assert rat.armor is None and rat.armor_dice == 0


def test_unknown_enemy():
    with pytest.raises(CharacterError):
        enemy_character(DATA, "dragon")
