"""Phần 10: đồng đội và định cư."""
import random

import pytest

from game import settlement as st
from game.data import load_game_data
from game.world import GameState

DATA = load_game_data()
R = DATA.settlements


# --- mô phỏng kinh tế: không âm, không tăng vô hạn -----------------------------------------

def run_days(s, days, rng, danger, jobs=None, build=True):
    for day in range(2, days + 2):
        if jobs:
            for i, p in enumerate(s.settlers):
                p.job = jobs[i % len(jobs)]
        if build:
            for kind in ("beds", "storage", "walls"):
                try:
                    st.upgrade(DATA, s, kind)
                except ValueError:
                    pass
        st.settlement_day(DATA, s, rng, day, danger)
        cap = st.storage(DATA, s)
        assert 0 <= s.food <= cap and 0 <= s.materials <= cap
        assert 0 <= s.population <= st.beds(DATA, s)
        assert all(0 <= lv <= R["upgrades"][k]["max"] for k, lv in s.levels.items())


@pytest.mark.parametrize("jobs", [None, ["farm"], ["scavenge"], ["guard"], ["idle"],
                                  ["farm", "farm", "scavenge", "guard"], ["farm", "scavenge"]])
@pytest.mark.parametrize("danger", [1, 3, 5])
def test_economy_stays_in_bounds(jobs, danger):
    for seed in range(6):
        rng = random.Random(seed)
        s = st.found_settlement(DATA, "s1", "hoc_mon", (0, 0), 1, rng)
        run_days(s, 600, rng, danger, jobs)


def test_population_is_capped_by_beds():
    rng = random.Random(1)
    s = st.found_settlement(DATA, "s1", "hoc_mon", (0, 0), 1, rng)
    run_days(s, 1500, rng, 1, ["farm", "farm", "scavenge", "guard"])
    max_beds = R["base_beds"] + R["upgrades"]["beds"]["max"] * R["upgrades"]["beds"]["per_level"]
    assert s.population <= max_beds and s.population >= max_beds - 3   # quản lý tốt thì gần kín chỗ


def test_good_management_survives_bad_management_starves():
    managed = starved = 0
    for seed in range(20):
        rng = random.Random(seed)
        a = st.found_settlement(DATA, "a", "hoc_mon", (0, 0), 1, rng)
        run_days(a, 400, rng, 2, ["farm", "farm", "scavenge", "guard"])
        managed += a.population > 0
        rng = random.Random(seed)
        b = st.found_settlement(DATA, "b", "hoc_mon", (0, 0), 1, rng)
        run_days(b, 400, rng, 2, ["scavenge"], build=False)
        starved += b.population == 0
    assert managed >= 18 and starved >= 18


def test_starvation_and_growth_messages():
    rng = random.Random(0)
    s = st.found_settlement(DATA, "s1", "hoc_mon", (0, 0), 1, rng)
    s.food = 0
    for p in s.settlers:
        p.job = "idle"
    events = st.settlement_day(DATA, s, rng, 2, 0)
    assert any("bỏ đi" in e for e in events)
    s2 = st.found_settlement(DATA, "s2", "hoc_mon", (0, 0), 1, random.Random(0))
    s2.food = 15
    events = st.settlement_day(DATA, s2, random.Random(0), 2, 0)
    assert any("xin ở lại" in e for e in events) and s2.population == 3


def test_guards_and_walls_repel_raids():
    repelled = lost = 0
    for seed in range(300):
        rng = random.Random(seed)
        s = st.found_settlement(DATA, "s", "hoc_mon", (0, 0), 1, rng)
        s.levels["walls"] = 5
        for p in s.settlers:
            p.job = "guard"
        s.food = 10
        events = st.settlement_day(DATA, s, rng, 2, 5)
        repelled += any("đẩy lui" in e for e in events)
        lost += any("Bị đột kích" in e for e in events)
    assert repelled > 0 and repelled > lost


def test_upgrade_costs_and_limits():
    s = st.found_settlement(DATA, "s", "hoc_mon", (0, 0), 1, random.Random(0))
    with pytest.raises(ValueError, match="vật liệu"):
        st.upgrade(DATA, s, "beds")
    s.materials = 999
    for _ in range(R["upgrades"]["beds"]["max"]):
        st.upgrade(DATA, s, "beds")
    with pytest.raises(ValueError, match="cao nhất"):
        st.upgrade(DATA, s, "beds")


# --- trong game ---------------------------------------------------------------------------------

def world():
    s = GameState.new_world(DATA, 4, years=30, background="tho_may", name="Ba")
    s.enemies = []
    s.update_fov()
    return s


def test_kho_deposit_withdraw_food_and_upgrade():
    s = world()
    s.scrap = 40
    s.command("found")
    town = s.settlement_here()
    s.command("settle", "deposit", 20)
    assert town.materials == 20 and s.scrap == 10
    s.command("settle", "upgrade", "walls")
    assert town.levels["walls"] == 1 and town.materials == 10
    s.command("settle", "withdraw", 5)
    assert town.materials == 5 and s.scrap == 15
    s.supplies["thit_song"] = 2
    food = town.food
    s.command("settle", "food")
    assert town.food == food + 2 * R["food_items"]["thit_song"] and "thit_song" not in s.supplies


def test_jobs_cycle():
    s = world()
    s.scrap = 20
    s.command("found")
    p = s.settlement_here().settlers[0]
    first = p.job
    s.command("settle", "job", 0)
    assert p.job != first


def test_recruit_companion_helps_and_fights_and_dismiss():
    s = world()
    s.scrap = 20
    s.command("found")
    town = s.settlement_here()
    town.settlers[0].skills["tech"] = 2
    town.settlers[0].skills["fight"] = 2
    s.command("settle", "recruit", 0)
    assert len(s.companions()) == 1 and town.population == 1
    comp = s.companions()[0]
    comp.x, comp.y = s.player.x + 1, s.player.y
    assert s.help_dice("tech") == 1 and s.help_dice("heal") == 0
    s.command("settle", "recruit", 0)                           # phải có người ở lại
    assert len(s.companions()) == 1 and "ở lại" in s.messages[-1]
    rat = s._make_enemy("glow_rat", comp.x + 1, comp.y)
    s.enemies.append(rat)
    s.update_fov()
    hp = rat.character.health
    s.rng = random.Random(0)
    for _ in range(10):
        s.command("wait")
        if not rat.active or rat.character.health < hp:
            break
    assert not rat.active or rat.character.health < hp           # đồng đội tự đánh
    s.command("settle", "dismiss")
    assert not s.companions() and town.population == 2


def test_help_dice_are_added_to_attacks():
    s = world()
    s.scrap = 20
    s.command("found")
    s.settlement_here().settlers[0].skills["fight"] = 2
    s.command("settle", "recruit", 0)
    comp = s.companions()[0]
    comp.x, comp.y = s.player.x, s.player.y + 1
    assert s.help_dice("fight") == 1
    from game.combat import resolve_attack
    c = s.player.character
    seen = []
    real = c.attack_pool
    c.attack_pool = lambda modifier=0, weapon=None: seen.append(modifier) or real(modifier=modifier, weapon=weapon)
    rat = s._make_enemy("glow_rat", s.player.x + 1, s.player.y)
    resolve_attack(c, rat.character, random.Random(0), weapon=c.active_weapon())
    resolve_attack(c, rat.character, random.Random(0), weapon=c.active_weapon(), help=s.help_dice("fight"))
    assert seen[1] == seen[0] + 1                               # đồng đội đứng cạnh: +1 xúc xắc


def test_companion_death_is_permanent():
    s = world()
    s.scrap = 20
    s.command("found")
    s.command("settle", "recruit", 0)
    comp = s.companions()[0]
    comp.character.take_damage(99, s.rng)
    comp.character.kill()
    s.command("wait")
    assert comp not in s.allies and not s.companions()


def test_daily_tick_runs_settlements():
    s = world()
    s.scrap = 20
    s.command("found")
    town = s.settlement_here()
    s.climate.minutes = s.climate.day * 24 * 60 - 5
    for _ in range(3):
        s.command("wait")
    assert any(f"Ngày {s.climate.day}" in h for h in town.history) or town.food != 5


def test_escort_person_moves_into_settlement():
    s = world()
    s.scrap = 20
    s.command("found")
    town = s.settlement_here()
    from game.quests import generate_quest
    rng = random.Random(7)
    while True:
        q = generate_quest(DATA, s.world, s.region_id, rng, "e1")
        if q.template == "escort":
            break
    s.radio_offers()
    s.quest_offers = [q]
    s.command("accept_quest", 0)
    pop = town.population
    s.complete_quest(q)
    assert town.population == pop + 1 and q.person[:1].upper() + q.person[1:] in [p.name for p in town.settlers]


def test_found_settlement_rules():
    s = world()
    s.scrap = 3
    assert not s.command("found") and not s.settlements
    s.scrap = 30
    assert s.command("found")
    assert s.settlement_here() and s.scrap == 30 - R["found_cost"]
    assert s.map.tile(*s.player.pos).id == "settlement"
    assert not s.command("found")                               # một vùng một khu
