"""Phần 9 nửa sau: lịch sử, phe phái, cốt truyện sinh ngẫu nhiên."""

import pytest

from game.data import load_game_data
from game.history import CHOICES, STORY_STEPS, Story, generate_history
from game.world import GameState
from tests.helpers import veteran

DATA = load_game_data()
H = DATA.history


def hero():
    return veteran(DATA)


# --- sinh lịch sử ---------------------------------------------------------------------

def test_same_seed_and_years_same_history():
    a, b = generate_history(DATA, 7, 60), generate_history(DATA, 7, 60)
    assert [e.text for e in a.events] == [e.text for e in b.events]
    assert generate_history(DATA, 8, 60).events != a.events


def test_prehistory_is_fixed_twenty_years_ending_in_1858():
    from game.history import calendar_year
    assert generate_history(DATA, 1, 5).years == H["min_years"] == H["max_years"]
    assert calendar_year(DATA, H["min_years"]) == 1858
    h = generate_history(DATA, 1, 20)
    assert {"h_nguyen", "h_tau_o", "h_ngu_bang"} <= set(h.factions)        # phe có thật từ trước 1858
    assert h.factions["h_nguyen"].alive and h.factions["h_nguyen"].historical
    assert "h_phap" not in h.factions                                        # Pháp tới ngày 1/9/1858


def test_history_records_wars_and_destruction_over_time():
    kinds = set()
    for seed in range(30):
        kinds |= {e.kind for e in generate_history(DATA, seed, 150).events}
    assert {"found", "war_start", "battle", "destroyed", "relic_found", "leader_dies"} <= kinds


# --- bảng cờ cốt truyện: mọi kết thúc tới được, không kẹt -----------------------------------

def fresh_story():
    return Story("cổ vật", "quan_1", "f1", "manh mối", "hoc_mon", "f1", "f2")


@pytest.mark.parametrize("choice, ending", [("side_ally", "side"), ("side_enemy", "side"),
                                            ("destroy", "destroy"), ("keep", "keep")])
def test_every_ending_is_reachable(choice, ending):
    s = fresh_story()
    seen = [s.step]
    while s.step != "ended":
        if s.step == "choice":
            s.choose(choice)
        else:
            s.advance()
        seen.append(s.step)
        assert len(seen) < 10                                     # không kẹt
    assert seen == list(STORY_STEPS) and s.ending == ending


def test_point_of_no_return_cannot_be_redone():
    s = fresh_story()
    s.advance()
    s.advance()
    s.choose("side_enemy")
    assert (s.ally, s.enemy) == ("f2", "f1")                     # trao cho phe B: vai đổi chỗ
    with pytest.raises(ValueError):
        s.choose("keep")
    with pytest.raises(ValueError):
        fresh_story().choose("keep")                             # chưa tới lúc chọn


# --- trong game: phe phái ---------------------------------------------------------------------

def world(seed=3, years=40):
    s = GameState.new_world(DATA, seed, player_character=hero(), years=years)
    s.enemies = []
    s.update_fov()
    return s


def test_new_world_uses_years_and_starts_story():
    s = world(years=77)                                     # bối cảnh lịch sử: luôn bắt đầu 1/9/1858
    assert s.world.years == DATA.history["min_years"] and any("1/9/1858" in m for m in s.messages)
    story = [q for q in s.active_quests() if q.story]
    assert len(story) == 1 and story[0].id == "story_clue"
    assert set(s.reputation) == set(s.world.history.factions)


def neutral_faction(s):
    return next(f.id for f in s.world.history.alive() if not s.faction_hostile(f.id))


def place_human(s, fid, dx=1):
    e = s._make_enemy("scavver", s.player.x + dx, s.player.y)
    e.faction = fid
    s.enemies.append(e)
    s.update_fov()
    return e


def test_neutral_faction_members_do_not_attack_or_block_rest():
    s = world()
    fid = neutral_faction(s)
    s.reputation[fid] = 0
    e = place_human(s, fid)
    assert not s.hostile(e) and s.visible_enemies() == []
    hp = s.player.character.health
    for _ in range(10):
        s.command("wait")
    assert s.player.character.health == hp


def test_attacking_neutral_needs_confirmation_and_makes_them_hostile():
    s = world()
    fid = neutral_faction(s)
    s.reputation[fid] = 0
    e = place_human(s, fid)
    turn = s.turn
    assert not s.command("move", 1, 0) and s.turn == turn and "Bấm Tấn công" in s.messages[-1]
    s.command("move", 1, 0)
    assert s.faction_hostile(fid) and s.hostile(e)
    assert any("kẻ thù" in m for m in s.messages)


def test_hostile_faction_quests_fail():
    s = world()
    fid = neutral_faction(s)
    s.radio_offers()
    q = next(q for q in s.radio_offers())
    q.faction = fid
    s.quest_offers = [q]
    s.command("accept_quest", 0)
    s.reputation[fid] = -100
    s.command("wait")
    assert q.status == "failed" and "kẻ thù" in " ".join(s.messages[-3:])


def test_radio_quests_have_givers_and_raise_reputation():
    s = world()
    offers = s.radio_offers()
    assert all(q.faction and not s.faction_hostile(q.faction) for q in offers)
    q = offers[0]
    rep = s.reputation[q.faction]
    s.quest_offers = [q]
    s.command("accept_quest", 0)
    s.complete_quest(q)
    assert s.reputation[q.faction] == min(100, rep + 10)


def test_humans_in_owned_regions_belong_to_owner():
    for seed in range(20):
        s = GameState.new_world(DATA, seed, player_character=hero(), years=60)
        owner = s.world.history.owner(s.region_id)
        humans = [e for e in s.enemies if "human" in e.tags and e.kind]     # bỏ người nổi tiếng (không thuộc phe)
        if owner and humans:
            assert all(e.faction == owner for e in humans)
            return
    pytest.skip("không có vùng xuất phát nào có người của phe")


# --- trong game: cốt truyện từ đầu tới kết thúc -----------------------------------------------


def test_final_defend_waves_belong_to_enemy_faction():
    s = world(seed=5, years=60)
    s.complete_quest(s.quest_by_id("story_clue"))
    s.complete_quest(s.quest_by_id("story_relic"))
    s.command("story_choice", "side_ally")
    final = s.quest_by_id("story_final")
    assert final.template == "defend" and final.wave_factions == [s.world.history.story.enemy] * 2


def test_story_quests_do_not_count_toward_radio_limit():
    s = world()
    assert len(s.side_quests()) == 0 and len(s.active_quests()) == 1
    s.command("abandon_quest", 0)                              # không bỏ được cốt truyện
    assert s.quest_by_id("story_clue").status == "active"


# --- hiển thị -----------------------------------------------------------------------------------


@pytest.mark.parametrize("choice", CHOICES)
def test_story_plays_through_to_an_ending(choice):
    s = world(seed=5, years=60)
    story = s.world.history.story
    clue = s.quest_by_id("story_clue")
    s.complete_quest(clue)
    relic = s.quest_by_id("story_relic")
    assert story.step == "relic" and relic.status == "active"
    if story.holder:
        assert relic.guards and relic.enemy_faction == story.holder
    s.complete_quest(relic)
    assert story.step == "choice" and len(s.story_options()) == 4
    s.command("story_choice", choice)
    assert story.step == "final" and s.story_options() == []
    final = s.quest_by_id("story_final")
    assert final.status == "active" and s.faction_hostile(story.enemy)
    s.complete_quest(final)
    assert story.step == "ended" and s.ending_text and "{" not in s.ending_text
    assert s.world.history.factions[story.enemy].name in s.ending_text or story.ending == "destroy"
    assert not s.ending_shown
