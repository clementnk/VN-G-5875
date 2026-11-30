"""Người trung lập, hấp hối: cứu hay kết liễu, người được cứu có khi đi theo."""

import random


from game.character import Character
from game.data import load_game_data
from game.gear import Weapon
from game.world import GameState

DATA = load_game_data()


def state(rows, spawns):
    c = Character(data=DATA, name="Bạn", attributes={"strength": 3, "agility": 3, "wits": 2, "empathy": 2})
    c.weapon = Weapon.from_data(DATA, "sung_kip")
    return GameState.from_rows(DATA, rows, spawns, rng=random.Random(0), player_character=c)


def knock_out(s, e):
    """Đánh tới khi gục (dùng đòn thật cho tới khi hết máu)."""
    e.character.health = 1
    for _ in range(60):
        if not e.active:
            return
        s.attack(s.player, e, s.player.character.active_weapon(), s.band_between(s.player, e))


def test_attacking_neutral_angers_the_whole_group():
    s = state(["@pp.......r"], {"p": "lu_khach", "r": "glow_rat"})
    a, b = s.enemies[0], s.enemies[1]
    a.group = b.group = s.new_group()
    a.attitude = b.attitude = "neutral"
    s.attack(s.player, a, s.player.character.active_weapon(), "melee")
    assert s.hostile(a) and s.hostile(b)


def test_machines_and_beasts_die_outright():
    s = state(["@r.........s"], {"r": "glow_rat", "s": "scavver"})
    e = s.enemies[0]
    knock_out(s, e)
    assert not e.dying and s.corpse_at(e.pos) is e


def test_dying_bleeds_out():
    s = state(["@s........r"], {"s": "scavver", "r": "glow_rat"})
    e = s.enemies[0]
    knock_out(s, e)
    e.dying = 2
    s.command("wait")
    s.command("wait")
    assert e.character.dead and not e.dying and s.corpse_at(e.pos) is e
    assert any("tắt thở" in m for m in s.messages)


def test_spare_with_medicine_makes_friend():
    s = state(["@s........r"], {"s": "scavver", "r": "glow_rat"})
    e = s.enemies[0]
    knock_out(s, e)
    s.supplies["bang_gac"] = 1
    assert s.command("spare", e.pos)
    assert "bang_gac" not in s.supplies
    assert e.active and e.attitude == "friendly" and not s.hostile(e) and not e.dying


def test_spare_without_medicine_rolls_heal(monkeypatch):
    s = state(["@s........r"], {"s": "scavver", "r": "glow_rat"})
    e = s.enemies[0]
    knock_out(s, e)
    left = e.dying
    import game.dice as dice

    class Fail:
        success = False
    monkeypatch.setattr(dice, "roll", lambda pool, rng: Fail())
    s.command("spare", e.pos)
    assert e.dying == left - 5 - 1 or e.dying == max(1, left - 5) - 1  # trừ 5, rồi hết lượt trừ 1
    assert not e.active


def test_spared_may_join_and_player_decides(monkeypatch):
    s = state(["@s........r"], {"s": "scavver", "r": "glow_rat"})
    e = s.enemies[0]
    knock_out(s, e)
    s.supplies["bang_gac"] = 1
    monkeypatch.setitem(DATA.rules["world"], "spare_join_chance", 1.0)
    s.command("spare", e.pos)
    assert s.pending_recruit is e
    s.command("recruit", True)
    assert e in s.allies and e.companion and e not in s.enemies and s.pending_recruit is None


def test_spared_refused_join_stays_friendly(monkeypatch):
    s = state(["@s........r"], {"s": "scavver", "r": "glow_rat"})
    e = s.enemies[0]
    knock_out(s, e)
    s.supplies["bang_gac"] = 1
    monkeypatch.setitem(DATA.rules["world"], "spare_join_chance", 0.0)
    s.command("spare", e.pos)
    assert s.pending_recruit is None and e in s.enemies and e.attitude == "friendly"


def test_execute_kills_and_drops_loot():
    s = state(["@s........r"], {"s": "scavver", "r": "glow_rat"})
    e = s.enemies[0]
    knock_out(s, e)
    kills = s.kills
    assert s.command("execute", e.pos)
    assert e.character.dead and s.corpse_at(e.pos) is e and s.kills == kills + 1
    assert e.pos in s.piles                                # vũ khí, giáp trên xác


def test_feral_humans_cannot_be_spared():
    s = state(["@z........r"], {"z": "nguoi_hoa_dai", "r": "glow_rat"})
    e = s.enemies[0]
    knock_out(s, e)
    assert not e.dying


def test_some_random_human_groups_are_neutral():
    s = GameState.new_world(DATA, 3, years=40, name="A")
    neutral = 0
    for i in range(80):
        group = [s._make_enemy("scavver", 0, 0) for _ in range(2)]
        s._maybe_neutral(group, f"t:{i}")
        assert len({e.attitude for e in group}) == 1 and len({e.group for e in group}) == 1
        neutral += group[0].attitude == "neutral"
    assert 10 < neutral < 40
    beasts = [s._make_enemy("glow_rat", 0, 0)]
    for i in range(30):
        s._maybe_neutral(beasts, f"b:{i}")
        assert beasts[0].attitude == ""


def test_neutral_types_do_not_attack_and_bump_warns():
    s = state(["@p........r"], {"p": "lu_khach", "r": "glow_rat"})
    p = s.enemies[0]
    assert p.attitude == "neutral" and not s.hostile(p)
    assert p not in s.visible_enemies()
    assert not s.command("move", 1, 0)                    # đâm lần đầu: chỉ cảnh báo
    assert "trung lập" in s.messages[-1]


def test_defeated_human_is_dying_not_dead_and_not_lootable():
    s = state(["@s........r"], {"s": "scavver", "r": "glow_rat"})
    e = s.enemies[0]
    knock_out(s, e)
    assert e.dying == DATA.rules["world"]["dying_turns"] and not e.character.dead
    assert s.corpse_at(e.pos) is None and e.pos not in s.piles
    assert s.dying_near() == [e]
