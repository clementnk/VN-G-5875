import random

import pytest

from game.dice import (
    DicePool,
    PushError,
    RollResult,
    opposed,
    push,
    resolve_opposed,
    roll,
    success_chance,
)

# Bảng xác suất trong tài liệu Fallout_ASCII_MYZ.docx, mục 1.
DOC_TABLE = {
    1: 0.167, 2: 0.306, 3: 0.421, 4: 0.518, 5: 0.598,
    6: 0.665, 7: 0.721, 8: 0.767, 9: 0.806, 10: 0.838,
}


# --- DicePool ---------------------------------------------------------------

def test_pool_size():
    assert DicePool(base=3, skill=2, gear=1).size == 6
    assert DicePool().size == 0


@pytest.mark.parametrize("kwargs", [{"base": -1}, {"skill": -2}, {"gear": -1}])
def test_pool_rejects_negative(kwargs):
    with pytest.raises(ValueError):
        DicePool(**kwargs)


@pytest.mark.parametrize("value", [1.5, "2", True, None])
def test_pool_rejects_non_int(value):
    with pytest.raises(TypeError):
        DicePool(base=value)


# --- roll -------------------------------------------------------------------

def test_roll_uses_one_rng_call_per_die_in_color_order(scripted):
    rng = scripted([6, 1, 3, 2, 5, 4])
    r = roll(DicePool(base=2, skill=1, gear=3), rng)
    assert rng.exhausted
    assert r.base == (6, 1)
    assert r.skill == (3,)
    assert r.gear == (2, 5, 4)
    assert not r.pushed


def test_same_seed_same_result():
    pool = DicePool(base=3, skill=3, gear=2)
    assert roll(pool, random.Random(42)) == roll(pool, random.Random(42))


def test_all_faces_in_range():
    rng = random.Random(1)
    r = roll(DicePool(base=50, skill=50, gear=50), rng)
    assert set(r.all_dice) <= {1, 2, 3, 4, 5, 6}


def test_empty_pool_fails():
    r = roll(DicePool(), random.Random(0))
    assert r.all_dice == ()
    assert not r.success
    assert r.successes == 0


def test_success_counting():
    r = RollResult(base=(6, 2), skill=(6, 6), gear=(1,))
    assert r.successes == 3
    assert r.success
    assert r.extra_successes == 2


def test_no_six_is_failure():
    r = RollResult(base=(5, 4), skill=(3,), gear=(2,))
    assert not r.success
    assert r.extra_successes == 0


def test_ones_without_push_cause_nothing():
    r = RollResult(base=(1, 1), skill=(1,), gear=(1, 1))
    assert r.base_banes == 2
    assert r.gear_banes == 2
    assert r.trauma == 0
    assert r.gear_damage == 0


# --- push -------------------------------------------------------------------

def test_push_rerolls_only_dice_that_are_not_1_or_6(scripted):
    first = RollResult(base=(6, 1, 3), skill=(2,), gear=(1, 4))
    assert first.rerollable == 3  # 3, 2, 4
    rng = scripted([5, 6, 1])
    second = push(first, rng)
    assert rng.exhausted
    assert second.base == (6, 1, 5)
    assert second.skill == (6,)
    assert second.gear == (1, 1)
    assert second.pushed


def test_push_consequences_count_old_and_new_ones(scripted):
    first = RollResult(base=(1, 3), skill=(2,), gear=(1, 4))
    second = push(first, scripted([1, 6, 1]))
    assert second.trauma == 2       # 1 cũ + 1 mới trên xúc xắc vàng
    assert second.gear_damage == 2  # 1 cũ + 1 mới trên xúc xắc đen
    assert second.successes == 1    # con 6 trên xúc xắc xanh


def test_skill_ones_never_cause_harm(scripted):
    second = push(RollResult(base=(), skill=(1, 3), gear=()), scripted([1]))
    assert second.trauma == 0
    assert second.gear_damage == 0


def test_cannot_push_twice():
    first = push(RollResult(base=(3,), skill=(), gear=()), random.Random(0))
    assert not first.can_push
    with pytest.raises(PushError):
        push(first, random.Random(0))


def test_push_with_nothing_to_reroll(scripted):
    rng = scripted([])
    second = push(RollResult(base=(6, 1), skill=(), gear=()), rng)
    assert second.base == (6, 1)
    assert second.pushed


# --- opposed ----------------------------------------------------------------

def test_opposed_tie_goes_to_defender():
    res = resolve_opposed(
        RollResult(base=(6,), skill=(), gear=()),
        RollResult(base=(6,), skill=(), gear=()),
    )
    assert res.net_successes == 0
    assert not res.attacker_wins


def test_opposed_attacker_needs_more_successes():
    res = resolve_opposed(
        RollResult(base=(6, 6), skill=(), gear=()),
        RollResult(base=(6, 2), skill=(), gear=()),
    )
    assert res.net_successes == 1
    assert res.attacker_wins


def test_opposed_rolls_attacker_first(scripted):
    rng = scripted([6, 2, 3])
    res = opposed(DicePool(base=1, skill=1), DicePool(base=1), rng)
    assert rng.exhausted
    assert res.attacker.all_dice == (6, 2)
    assert res.defender.all_dice == (3,)
    assert res.attacker_wins


# --- xác suất ---------------------------------------------------------------

@pytest.mark.parametrize("n, expected", DOC_TABLE.items())
def test_formula_matches_doc_table(n, expected):
    assert round(success_chance(n), 3) == pytest.approx(expected, abs=0.001)


def test_success_chance_edges():
    assert success_chance(0) == 0
    with pytest.raises(ValueError):
        success_chance(-1)


@pytest.mark.slow
@pytest.mark.parametrize("n, expected", DOC_TABLE.items())
def test_monte_carlo_matches_doc_table(n, expected):
    trials = 100_000
    rng = random.Random(1000 + n)
    pool = DicePool(base=n)
    hits = sum(roll(pool, rng).success for _ in range(trials))
    assert abs(hits / trials - expected) < 0.005
