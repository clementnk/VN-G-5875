"""Nhiệm vụ điều tra: án đời thường (suy luận thủ phạm) và vụ tâm linh (đồ trừ tà)."""

import random

import pytest

from game.cases import generate_case, matches, spirit_candidates
from game.data import load_game_data
from game.quests import Quest
from game.world import GameState

DATA = load_game_data()


def case_of(kind, seed=0):
    for i in range(seed, seed + 500):
        c, title, text = generate_case(DATA, random.Random(i), "Hóc Môn")
        if c.kind == kind:
            return c, title, text
    raise AssertionError


# --- sinh vụ án ----------------------------------------------------------------

@pytest.mark.parametrize("seed", range(0, 200, 7))
def test_real_case_has_exactly_one_culprit(seed):
    case, title, text = case_of("real", seed)
    assert "{" not in title + text and len(case.clues) == 3 and len(case.suspects) == DATA.cases["real"]["suspects"]
    for clue in case.clues:
        clue.found = True
    full = [i for i in range(len(case.suspects)) if matches(case, i) == 3]
    assert full == [case.culprit]
    assert len({tuple(sorted(s.traits.items())) for s in case.suspects}) == len(case.suspects)


@pytest.mark.parametrize("seed", range(0, 200, 9))
def test_spirit_signs_identify_one_spirit(seed):
    case, title, text = case_of("spirit", seed)
    assert spirit_candidates(DATA, case) == list(DATA.cases["spirit"]["types"])   # chưa có dấu hiệu: loại nào cũng được
    case.clues[0].found = True
    assert case.spirit in spirit_candidates(DATA, case)
    for c in case.clues:
        c.found = True
    assert spirit_candidates(DATA, case) == [case.spirit]


def test_every_sign_is_shared_so_one_clue_is_not_enough():
    types = list(DATA.cases["spirit"]["types"].values())
    used = {x for t in types for x in t["signs"]}
    for sign in used:                                           # mỗi dấu hiệu khớp đúng hai loại vong
        assert sum(sign in t["signs"] for t in types) == 2, sign


# --- trong game ------------------------------------------------------------------

def investigation(kind, seed=0):
    s = GameState.new_world(DATA, 42, years=40, name="An")
    s.enemies.clear()
    case, title, text = case_of(kind, seed)
    q = Quest("inv1", "investigate", title, text, s.region_id, 10, 14, "cache_rural", case=case,
              object_name=case.place, status="active")
    s.quests.append(q)
    s._quest_setup(q)
    return s, q


def stand_next_to(s, pos):
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            p = (pos[0] + dx, pos[1] + dy)
            if (dx or dy) and p in s.zone_cells:
                s.player.x, s.player.y = p
                s.update_fov()
                return
    raise AssertionError("không có chỗ đứng")


def test_examine_clue_needs_a_scout_roll(monkeypatch):
    import game.dice as dice
    s, q = investigation("real")
    stand_next_to(s, q.case.clues[0].pos)

    class R:
        def __init__(self, ok):
            self.success = ok
    monkeypatch.setattr(dice, "roll", lambda pool, rng: R(False))
    s.command("interact")
    assert not q.case.clues[0].found and "chưa nhận ra" in s.messages[-1]
    monkeypatch.setattr(dice, "roll", lambda pool, rng: R(True))
    s.command("interact")
    assert q.case.clues[0].found and q.case.clues[0].text in s.messages[-1]
    assert "1/3" in q.progress_text()


def test_accuse_right_and_wrong():
    s, q = investigation("real")
    scrap = s.scrap
    s.command("accuse", q.id, q.case.culprit)
    assert q.status == "done" and s.scrap > scrap
    s2, q2 = investigation("real", 50)
    wrong = (q2.case.culprit + 1) % len(q2.case.suspects)
    s2.command("accuse", q2.id, wrong)
    assert q2.status == "failed"


def test_ritual_recipes_show_in_craft_list():
    s, q = investigation("spirit")
    for mid, n in DATA.cases["rituals"][0]["needs"].items():
        s.supplies[mid] = n
    plans = [p for p in s.craftable() if p.form == "ritual"]
    assert [p.result["id"] for p in plans] == [DATA.cases["rituals"][0]["item"]]
    assert s.craft(plans[0]) and s.supplies[DATA.cases["rituals"][0]["item"]] == 1
    assert all(s.supplies.get(m, 0) == 0 for m in DATA.cases["rituals"][0]["needs"])


def test_ritual_only_at_night_and_needs_right_item():
    s, q = investigation("spirit")
    right = DATA.cases["spirit"]["types"][q.case.spirit]["item"]
    wrong = next(r["item"] for r in DATA.cases["rituals"] if r["item"] != right)
    s.supplies[right] = 1
    s.supplies[wrong] = 1
    stand_next_to(s, q.anchor)
    s.climate.minutes = 12 * 60                                # giữa trưa
    assert not s.command("ritual", right) and s.supplies[right] == 1
    s.climate.minutes = 23 * 60
    res = s.player.character.resolve
    s.command("ritual", wrong)
    assert wrong not in s.supplies and q.status == "active" and s.player.character.resolve < res
    s.command("ritual", right)
    assert q.status == "done"
    assert DATA.cases["spirit"]["types"][q.case.spirit]["finale"] in s.messages


def test_interact_without_ritual_items_explains():
    s, q = investigation("spirit")
    stand_next_to(s, q.anchor)
    for c in q.case.clues:                                       # để e không trúng manh mối
        c.found = True
    s.command("interact")
    assert "đồ trừ tà" in s.messages[-1]


def test_haunted_place_gets_creepy_at_night():
    s, q = investigation("spirit")
    stand_next_to(s, q.anchor)
    s.climate.minutes = 23 * 60
    before = len(s.messages)
    for _ in range(80):
        s.command("wait")
    creepy = DATA.cases["spirit"]["creepy"]
    said = s.messages[before:]
    assert any(any(c.split("{")[0][:20] in m for c in creepy) for m in said)


def test_investigation_quests_come_from_radio():
    from game.overworld import World
    from game.quests import generate_quest
    w = World(DATA, 1, 40)
    kinds = {generate_quest(DATA, w, "hoc_mon", random.Random(i), f"q{i}").template for i in range(60)}
    assert "investigate" in kinds


def test_clues_are_placed_near_scene_and_drawn():
    s, q = investigation("real")
    lo, hi = DATA.cases["clue_radius"]
    spots = [c.pos for c in q.case.clues]
    assert len(set(spots)) == 3 and all(p in s.zone_cells for p in spots)
    stand_next_to(s, spots[0])
    s.explored |= s.visible
