"""Mô phỏng nhiều trận 1v1 để cân bằng số liệu (Phần 4).

Chạy: python -m game.sim [số_trận] [seed]
"""

from __future__ import annotations

import random
import sys
from dataclasses import dataclass
from typing import Callable

from game.character import Character, create_character, enemy_character
from game.combat import Duel
from game.data import GameData, load_game_data
from game.gear import Armor, Weapon

Factory = Callable[[GameData], Character]

HERO_ATTRS = {"strength": 4, "agility": 4, "wits": 3, "empathy": 3}
HERO_SKILLS = {"shoot": 3, "fight": 3, "move": 2, "heal": 1, "tech": 1}

LOADOUTS = {
    "súng lục + áo da": ("sung_kip", "ao_da_trau"),
    "gậy thép + áo da": ("gay_tre", "ao_da_trau"),
    "súng trường + giáp sắt": ("sung_minie", "giap_tran"),
}


def make_hero(weapon_id: str | None, armor_id: str | None) -> Factory:
    def factory(data: GameData) -> Character:
        c = create_character(data, "Người chơi", HERO_ATTRS, HERO_SKILLS)
        c.weapon = Weapon.from_data(data, weapon_id) if weapon_id else None
        c.armor = Armor.from_data(data, armor_id) if armor_id else None
        return c
    return factory


def make_enemy(enemy_id: str) -> Factory:
    return lambda data: enemy_character(data, enemy_id)


@dataclass
class SimStats:
    trials: int
    wins_a: int
    wins_b: int
    draws: int
    total_rounds: int

    @property
    def win_rate_a(self) -> float:
        return self.wins_a / self.trials

    @property
    def avg_rounds(self) -> float:
        return self.total_rounds / self.trials


def simulate(
    data: GameData, make_a: Factory, make_b: Factory, trials: int, seed: int = 0, band: str = "near"
) -> SimStats:
    rng = random.Random(seed)
    stats = SimStats(trials, 0, 0, 0, 0)
    for _ in range(trials):
        a, b = make_a(data), make_b(data)
        result = Duel(a, b, rng, band=band).run()
        stats.total_rounds += result.rounds
        if result.winner is a:
            stats.wins_a += 1
        elif result.winner is b:
            stats.wins_b += 1
        else:
            stats.draws += 1
    return stats


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    trials = int(argv[0]) if argv else 1000
    seed = int(argv[1]) if len(argv) > 1 else 0
    data = load_game_data()
    print(f"Người chơi (STR 4, AGI 4, WITS 3, EMP 3) đấu từng kẻ địch, {trials} trận mỗi cặp, seed {seed}")
    print(f"{'Trang bị':<24} {'Kẻ địch':<24} {'Thắng':>7} {'Thua':>7} {'Hòa':>6} {'Vòng TB':>8}")
    for label, (w, a) in LOADOUTS.items():
        for enemy_id, enemy in data.enemies.items():
            s = simulate(data, make_hero(w, a), make_enemy(enemy_id), trials, seed)
            print(
                f"{label:<24} {enemy['name']:<24} {s.win_rate_a:>7.1%} "
                f"{s.wins_b / trials:>7.1%} {s.draws / trials:>6.1%} {s.avg_rounds:>8.1f}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
