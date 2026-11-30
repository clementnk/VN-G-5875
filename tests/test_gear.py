import pytest

from game.data import load_game_data
from game.dice import RollResult
from game.gear import Armor, GearError, Weapon, apply_repair, repair_amount

DATA = load_game_data()


# --- tạo từ dữ liệu ---------------------------------------------------------

def test_weapon_from_data():
    w = Weapon.from_data(DATA, "sung_minie")
    assert (w.name, w.skill, w.damage, w.range) == ("Súng trường Minié", "shoot", 3, "far")
    assert w.gear_bonus == w.max_rating == 2
    assert w.usable and not w.needs_repair


def test_armor_from_data():
    a = Armor.from_data(DATA, "giap_tran")
    assert a.armor_value == a.max_rating == 3
    assert a.agility_penalty == 1


def test_unknown_ids():
    with pytest.raises(GearError):
        Weapon.from_data(DATA, "ghost_gun")
    with pytest.raises(GearError):
        Armor.from_data(DATA, "cape")


def test_instances_are_independent():
    a, b = Weapon.from_data(DATA, "sung_mat49"), Weapon.from_data(DATA, "sung_mat49")
    a.degrade(1)
    assert b.gear_bonus == 2
    assert DATA.weapons["sung_mat49"]["gear_bonus"] == 2


def test_invalid_rating():
    with pytest.raises(GearError):
        Armor(id="x", name="x", max_rating=2, rating=3)


# --- hỏng -------------------------------------------------------------------

def test_degrade_one_step():
    w = Weapon.from_data(DATA, "sung_chassepot")  # gear_bonus 3
    assert w.degrade(1) == 1
    assert w.gear_bonus == 2
    assert w.usable and w.needs_repair


def test_degrade_to_zero_breaks():
    w = Weapon.from_data(DATA, "sung_mat49")
    w.degrade(2)
    assert w.gear_bonus == 0
    assert w.broken and not w.usable


def test_degrade_clamps_and_reports_actual_loss():
    w = Weapon.from_data(DATA, "sung_mat49")
    assert w.degrade(5) == 2
    assert w.gear_bonus == 0
    assert w.degrade(1) == 0


def test_zero_rating_item_never_breaks():
    w = Weapon.from_data(DATA, "fists")
    assert w.degrade(3) == 0
    assert w.usable


def test_degrade_zero_steps_is_noop():
    a = Armor.from_data(DATA, "ao_vai")
    assert a.degrade(0) == 0
    assert a.usable


def test_armor_breaks_too():
    a = Armor.from_data(DATA, "ao_vai")
    a.degrade(1)
    assert a.armor_value == 0 and a.broken


def test_negative_steps_rejected():
    w = Weapon.from_data(DATA, "sung_mat49")
    with pytest.raises(GearError):
        w.degrade(-1)
    with pytest.raises(GearError):
        w.restore(-1)


# --- sửa --------------------------------------------------------------------

def test_restore_caps_and_unbreaks():
    w = Weapon.from_data(DATA, "sung_mat49")
    w.degrade(2)
    assert w.restore(5) == 2
    assert w.gear_bonus == 2
    assert w.usable and not w.needs_repair


def test_repair_amount_counts_sixes():
    assert repair_amount(RollResult(base=(5, 4), skill=(3,), gear=())) == 0
    assert repair_amount(RollResult(base=(6, 4), skill=(6,), gear=())) == 2


def test_apply_repair():
    a = Armor.from_data(DATA, "giap_tran")
    a.degrade(3)
    assert apply_repair(a, RollResult(base=(6,), skill=(2,), gear=())) == 1
    assert a.armor_value == 1 and a.usable
    assert apply_repair(a, RollResult(base=(3,), skill=(2,), gear=())) == 0
    assert a.armor_value == 1
