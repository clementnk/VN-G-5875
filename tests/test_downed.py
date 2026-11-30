"""Hardcore hay không, gượng dậy sau khi bị hạ gục, NPC hấp hối (cả đồng đội và người nổi tiếng),
người quan trọng cứng cáp hơn."""

import random

from game import famous
from game import save as saves
from game.data import load_game_data
from game.downed import is_downed, revive
from game.world import GameState

DATA = load_game_data()


def _world(hardcore=True, seed=7, start="quan_1", years=20):
    return GameState.new_world(DATA, seed, years=years, name="T", start_region=start, hardcore=hardcore)


def _down(s):
    s.player.character.health = 0
    s.player.character.dead = True
    s.death_cause = "bị thử hạ gục"


def test_hardcore_flag():
    assert _world().hardcore is True
    assert _world(hardcore=False).hardcore is False
    assert saves.summary(_world(hardcore=False))["hardcore"] is False


def test_revive_with_item_loss(monkeypatch):
    s = _world(False)
    s.supplies["thao_moc"] = 2
    before_turn, before_min = s.turn, s.climate.minutes
    _down(s)
    assert s.game_over and is_downed(s)
    monkeypatch.setitem(DATA.rules["revive"], "item_loss_chance", 1.0)
    rep = revive(s, random.Random(1))
    assert s.player.active and not s.game_over and s.revives == 1
    lo, hi = DATA.rules["revive"]["hours"]
    assert lo <= rep.hours <= hi and s.climate.minutes - before_min == rep.hours * 60
    assert s.turn > before_turn or rep.hours == 0
    assert rep.lost and rep.debuff_turns == 0
    assert s.player.character.health >= 1


def test_revive_with_debuff(monkeypatch):
    s = _world(False)
    _down(s)
    monkeypatch.setitem(DATA.rules["revive"], "item_loss_chance", 0.0)
    rep = revive(s, random.Random(2))
    assert rep.debuff_turns > 0 and not rep.lost
    weak = [st for st in s.player.character.statuses if st.id == "revive_weak"]
    assert weak and weak[0].turns_left == rep.debuff_turns
    assert s.player.character.status_modifier("attribute:strength") < 0


def test_revive_enemies_forget_player():
    s = _world(False)
    e = next(x for x in s.enemies if s.hostile(x)) if any(s.hostile(x) for x in s.enemies) else None
    if e is None:
        e = s._make_enemy("scavver", *s.player.pos)
        s.enemies.append(e)
    e.last_seen_player = s.player.pos
    _down(s)
    revive(s, random.Random(3))
    assert e.last_seen_player is None


class _Keys:
    """Terminal giả tối thiểu cho các menu."""
    is_a_tty = True
    width, height = 100, 34
    home = clear = normal = ""

    def __init__(self, keys):
        from test_save_ui import Key
        self.keys = [Key(k) for k in keys]

    def inkey(self, timeout=None):
        from test_save_ui import Key
        if timeout is not None and timeout < 0.3:
            return Key("")
        assert self.keys, "hết phím"
        return self.keys.pop(0)

    def kbhit(self, timeout=None):
        return False

    def move_xy(self, x, y):
        return ""

    def color_rgb(self, *rgb):
        return ""

    on_color_rgb = color_rgb


# --- NPC hấp hối, người quan trọng -------------------------------------------------------

def _famous_here():
    for seed in range(1, 60):
        s = _world(False, seed, "quan_1", 20)
        here = [e for e in s.enemies if e.famous]
        if here:
            return s, here[0]
    raise AssertionError("không gặp người nổi tiếng nào")


def test_famous_is_tough_and_can_die():
    s, e = _famous_here()
    normal = s._make_enemy("lu_khach", 0, 0)
    assert e.character.health_max > normal.character.health_max
    assert e.character.armor_dice >= 3
    # bị hạ: hấp hối, không cứu thì chết hẳn và đi vào lịch sử
    e.character.health = 0
    e.character.dead = False
    assert s.can_spare(e)
    e.dying = 2
    s.dying_turn()
    s.dying_turn()
    assert e.character.dead
    assert e.famous not in s.world.history.famous_alive()
    assert any(ev.kind == "famous_death" and e.name in ev.text for ev in s.world.history.events[-3:])


def test_famous_can_be_attacked():
    s, e = _famous_here()
    e.x, e.y = s.player.x + 1, s.player.y
    n = len(s.events)
    s.try_attack(s.player, e)
    assert len(s.events) > n                 # đòn đánh thật sự diễn ra, không bị từ chối


def test_ally_goes_dying_and_can_be_saved():
    s = _world(False)
    e = s._make_enemy("lu_khach", s.player.x + 1, s.player.y)
    e.companion, e.attitude = True, ""
    s.allies.append(e)
    e.character.health = 0
    assert s.can_spare(e)
    e.dying = DATA.rules["world"]["dying_turns"]
    assert e in s.dying_near()
    s.supplies["bang_gac"] = 1
    assert s.spare(e.pos)
    assert e.active and e.dying == 0 and e in s.allies


def test_leaders_and_escorts_are_important():
    s = _world()
    chief = s._make_enemy("bandit_chief", 0, 0)
    base = DATA.enemies["bandit_chief"]
    assert chief.character.armor is not None
    assert chief.character.health_max >= sum(base["attributes"].get(a, 0) for a in ("strength", "agility")) + 3


def test_historical_figures_data():
    people = DATA.famous["people"]
    assert len(people) >= 20
    for p in people:
        assert p["born"] < p["died"] and all(spot[1] in DATA.regions for spot in p["places"])
        if p.get("faction"):
            assert any(f["id"] == p["faction"] for f in DATA.history["historical_factions"])
    assert famous.person(DATA, "tu_duc")["died"] == 1883