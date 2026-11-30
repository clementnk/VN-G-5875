"""Các kỹ năng phụ: Lén lút, Di chuyển, Chịu đựng, Dùng sức, Thuyết phục, Chỉ huy, Sinh tồn."""

import random

import pytest

from game import fast_travel as ft
from game.character import Character
from game.containers import entry_turns
from game.data import load_game_data
from game.gear import Weapon
from game.world import GameState

DATA = load_game_data()


def state(rows, spawns=None, skills=None, rng=None):
    c = Character(data=DATA, name="Bạn", attributes={"strength": 3, "agility": 3, "wits": 2, "empathy": 2},
                  skills=dict(skills or {}))
    c.weapon = Weapon.from_data(DATA, "sung_kip")
    return GameState.from_rows(DATA, rows, spawns or {}, rng=rng or random.Random(0), player_character=c)


def test_sneak_shrinks_enemy_sight():
    rows = ["@" + "." * 14 + "r"]
    loud = state(rows, {"r": "glow_rat"})
    quiet = state(rows, {"r": "glow_rat"}, {"sneak": 5})
    for s in (loud, quiet):
        rat = s.enemies[0]
        rat.x = 6                                   # cách 6 ô: trong tầm nhìn mặc định (7)
        s.enemy_turn(rat)
    assert loud.enemies[0].last_seen_player is not None
    assert quiet.enemies[0].last_seen_player is None


def test_sneak_attack_bonus_dice(monkeypatch):
    s = state(["@.r......r"], {"r": "glow_rat"}, {"sneak": 2})
    seen = {}
    import game.world as w

    def fake(attacker, defender, rng, **kw):
        seen["help"] = kw["help"]
        raise RuntimeError("stop")
    monkeypatch.setattr(w, "resolve_attack", fake)
    rat = s.enemies[0]
    with pytest.raises(RuntimeError):
        s.attack(s.player, rat, s.player.character.active_weapon(), "near")
    assert seen["help"] == DATA.rules["skill_effects"]["sneak_attack_dice"] + 1
    assert any("Đánh lén" in m for m in s.messages)


def test_move_makes_enemies_lose_dice(monkeypatch):
    s = state(["@r........r"], {"r": "glow_rat"}, {"move": 4})
    seen = {}
    import game.world as w

    def fake(attacker, defender, rng, **kw):
        seen["help"] = kw["help"]
        raise RuntimeError("stop")
    monkeypatch.setattr(w, "resolve_attack", fake)
    rat = s.enemies[0]
    with pytest.raises(RuntimeError):
        s.attack(rat, s.player, rat.character.active_weapon(), "melee")
    assert seen["help"] == -2


def test_endure_cuts_radiation():
    weak = state(["@."], skills={})
    tough = state(["@."], skills={"endure": 5})
    for s in (weak, tough):
        s.world_rng = random.Random(1)
        for _ in range(400):
            s.radiation_turn(3)
    assert tough.rads < weak.rads


def test_force_opens_heavy_containers_faster():
    entry = ("scrap", 5)
    assert entry_turns(DATA, "shipping", entry, 2, force=4) < entry_turns(DATA, "shipping", entry, 2, force=0)
    assert entry_turns(DATA, "cabinet", entry, 2, force=4) == entry_turns(DATA, "cabinet", entry, 2, force=0)


def test_persuade_calms_hostile_people(monkeypatch):
    import game.dice as dice
    s = state(["@.s.......r"], {"s": "scavver", "r": "glow_rat"}, {"persuade": 3})
    e = s.enemies[0]
    assert s.hostile(e)

    class R:
        success = True
    monkeypatch.setattr(dice, "roll", lambda pool, rng: R())
    s.command("talk")
    assert not s.hostile(e) and e.attitude == "neutral"


def test_talk_to_neutral_gives_a_hint():
    s = state(["@.p.......r"], {"p": "lu_khach", "r": "glow_rat"})
    s.command("talk")
    assert s.messages[-1].startswith("Lữ khách ")         # người có tên riêng: "Lữ khách Hằng: ..."


def test_persuade_raises_quest_reward():
    from game.quests import Quest
    s = state(["@.."], skills={"persuade": 2})
    q = Quest("q", "fetch", "T", "t", "x", 20, 1, "critter_drop", status="active")
    s.quests.append(q)
    scrap = s.scrap
    s.complete_quest(q)
    assert s.scrap - scrap >= 20 + 4


def test_survival_and_move_change_fast_travel():
    a = GameState.new_world(DATA, 42, years=40, name="A")
    b = GameState.new_world(DATA, 42, years=40, name="A")
    b.player.character.skills["survival"] = 4
    b.player.character.skills["move"] = 4
    assert ft.survival_factor(b) < ft.survival_factor(a)
    assert ft.plan(b, "can_gio").hours < ft.plan(a, "can_gio").hours


def test_lead_helps_companions():
    s = state(["@.&"], skills={"lead": 4})
    from game.world import Actor
    from game.character import enemy_character
    mate = Actor(enemy_character(DATA, "scavver"), 2, 0, "&", companion=True)
    s.allies.append(mate)
    s.make_companion(mate)
    assert s.companion_attack_bonus(mate) == 2
