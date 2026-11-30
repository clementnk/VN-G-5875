import pytest

from game import sim
from game.data import load_game_data

DATA = load_game_data()


def hero():
    return sim.make_hero("sung_kip", "ao_da_trau")


def test_simulate_counts_add_up_and_is_reproducible():
    s1 = sim.simulate(DATA, hero(), sim.make_enemy("scavver"), 100, seed=3)
    s2 = sim.simulate(DATA, hero(), sim.make_enemy("scavver"), 100, seed=3)
    assert s1 == s2
    assert s1.wins_a + s1.wins_b + s1.draws == 100
    assert s1.avg_rounds >= 1


@pytest.mark.slow
def test_threat_ordering():
    """Kẻ địch threat cao phải khó hơn kẻ địch threat thấp."""
    rates = {
        e: sim.simulate(DATA, hero(), sim.make_enemy(e), 400, seed=1).win_rate_a
        for e in ("glow_rat", "scavver", "bandit_chief", "hulk_brute")
    }
    assert rates["glow_rat"] >= rates["scavver"] > rates["bandit_chief"] > rates["hulk_brute"]


@pytest.mark.slow
def test_simulated_duels_finish_before_round_limit():
    for enemy_id in DATA.enemies:
        s = sim.simulate(DATA, hero(), sim.make_enemy(enemy_id), 200, seed=2)
        assert s.draws == 0, enemy_id


def test_sim_cli_prints_table(capsys):
    assert sim.main(["5", "0"]) == 0
    out = capsys.readouterr().out
    assert "Hảo hán giang hồ" in out and "Vòng TB" in out


def bot(answers_seen):
    """Người chơi tự động: không di chuyển, luôn đánh vào thân, luôn push."""
    def answer(prompt):
        answers_seen.append(prompt)
        if prompt.startswith("Di chuyển"):
            return ""
        if prompt.startswith("Tấn công"):
            return "t"
        if prompt.startswith("Push"):
            return "y"
        raise AssertionError(f"Câu hỏi lạ: {prompt}")
    return answer


