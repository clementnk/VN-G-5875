"""Chế độ dev: nhân vật không chết, Health/Resolve dừng ở 1, chỉ hồi lên được."""
import random

from game.character import Character
from game.data import load_game_data
from game.gear import Weapon
from game.morgue import morgue_text
from game.play import main
from game.world import GameState

DATA = load_game_data()


def state(rows=("@.h" + "." * 10,), spawns=None):
    c = Character(data=DATA, name="Bạn", attributes={"strength": 2, "agility": 2, "wits": 2, "empathy": 2})
    c.weapon = Weapon.from_data(DATA, "fists")
    s = GameState.from_rows(DATA, list(rows), spawns or {"h": "feral_hound"}, rng=random.Random(3), player_character=c)
    s.world_rng = random.Random(5)
    return s


def test_damage_stops_at_one_and_healing_still_works():
    s = state()
    c = s.player.character
    s.command("dev")
    assert s.dev_mode and s.dev_used
    assert c.take_damage(999, s.rng) is None and c.health == 1
    assert c.take_stress(999, s.rng) is None and c.resolve == 1
    c.kill()
    assert not c.dead and s.player.active
    c.restore_health(2)
    assert c.health == 3
    c.take_damage(1, s.rng)
    assert c.health == 2                    # sát thương nhỏ vẫn trừ bình thường khi còn trên 1


def test_player_survives_a_long_fight():
    s = state()
    s.command("dev")
    for _ in range(200):
        s.command("wait")                     # đứng yên cho chó cắn
    c = s.player.character
    assert s.player.active and not s.game_over and c.health >= 1 and not c.dead


def test_dev_mode_toggles_off_and_is_remembered():
    s = state()
    s.command("dev")
    s.command("dev")
    assert not s.dev_mode and s.dev_used
    c = s.player.character
    c.take_damage(999, s.rng)
    assert c.health == 0                      # tắt rồi thì chết được như thường
    assert "chế độ dev" in morgue_text(s)


def test_cli_dev_flag(monkeypatch):
    seen = {}

    class FakeApp:
        def __init__(self, state=None, dev=False, data=None, new=False):
            seen.update(state=state, dev=dev, new=new)
            self.start = type("Start", (), {"seed": None})()
            self.state = None
            self.pg = type("Pg", (), {"quit": staticmethod(lambda: None)})

        def run(self):
            seen["seed"] = self.start.seed
            raise KeyboardInterrupt

    monkeypatch.setattr("game.ui.app.App", FakeApp)
    main(["world", "42", "--dev"])
    assert seen == {"state": None, "dev": True, "new": False, "seed": 42}
    main(["--new", "world", "7"])
    assert seen == {"state": None, "dev": False, "new": True, "seed": 7}
