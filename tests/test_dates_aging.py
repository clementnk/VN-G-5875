"""Lịch thật từ 1858 (dates.py), tuổi tác (aging.py), Sống qua ngày (rest.py)."""

import random
from datetime import date

import pytest

from game import aging, dates, rest
from game.character import CharacterError, create_character, random_character
from game.data import load_game_data
from tests.helpers import open_world

DATA = load_game_data()


def test_day_one_is_first_of_september_1858():
    assert dates.start_date(DATA) == date(1858, 9, 1)
    assert dates.date_of_day(DATA, 1) == date(1858, 9, 1)
    assert dates.date_of_day(DATA, 31) == date(1858, 10, 1)
    assert dates.day_of_date(DATA, date(1859, 2, 17)) == (date(1859, 2, 17) - date(1858, 9, 1)).days + 1
    assert dates.text(date(1858, 9, 1)) == "ngày 1 tháng 9 năm 1858"
    assert dates.short(date(1975, 4, 30)) == "30/4/1975"


def test_age_and_birthdays():
    assert dates.age_on("1828-09-02", date(1858, 9, 1)) == 29
    assert dates.age_on("1828-09-01", date(1858, 9, 1)) == 30
    b = dates.birth_for_age(30, date(1858, 9, 1), 200)
    assert dates.age_on(b, date(1858, 9, 1)) == 30
    for doy in (1, 100, 244, 245, 365):
        assert dates.age_on(dates.birth_for_age(18, date(1858, 9, 1), doy), date(1858, 9, 1)) == 18
    assert dates.is_birthday("1840-02-29", date(1859, 2, 28))
    assert not dates.is_birthday("1840-02-29", date(1860, 2, 28))


def test_seasons():
    assert dates.season(date(1858, 9, 1)) == "mùa mưa"
    assert dates.season(date(1859, 1, 10)) == "mùa khô"
    assert dates.season(date(1859, 1, 10), north=True) == "Đông"


def test_age_bands_trade_attributes_for_skills():
    young, prime, old = (aging.creation_rules(DATA, a) for a in (18, 30, 60))
    assert young["attribute_total"] > prime["attribute_total"] > old["attribute_total"]
    assert young["skill_points"] < prime["skill_points"] < old["skill_points"]
    assert young["caps"]["strength"] > old["caps"]["strength"]
    assert old["caps"]["wits"] > young["caps"]["wits"]
    assert old["talents"] >= 1 and young["reputation"] < old["reputation"]
    assert prime["attribute_total"] == DATA.rules["character_creation"]["attribute_total"]
    assert aging.clamp_age(DATA, 5) == 18 and aging.clamp_age(DATA, 99) == 60


def test_creation_obeys_age_band():
    young = {"strength": 5, "agility": 5, "wits": 3, "empathy": 2}       # 15 điểm, Sức 5: chỉ người trẻ
    skills7 = {"fight": 3, "move": 2, "shoot": 2}
    create_character(DATA, "Trẻ", young, skills7, age=20)
    with pytest.raises(CharacterError):
        create_character(DATA, "Già", young, skills7, age=55)
    for age in (18, 24, 33, 45, 60):
        c = random_character(DATA, random.Random(age), age=age)
        r = aging.creation_rules(DATA, age)
        assert sum(c.attributes.values()) == r["attribute_total"]
        assert all(v <= r["caps"][a] for a, v in c.attributes.items())
        assert sum(c.skills.values()) == r["skill_points"]


def test_new_world_has_birth_date_and_calendar():
    state = open_world(DATA, seed=3)
    assert dates.today(state) == date(1858, 9, 1)
    assert aging.age_of(state) == DATA.rules["age"]["default"]


def test_birthday_decline_and_old_age_death():
    state = open_world(DATA, seed=4)
    c = state.player.character
    today = dates.today(state)
    c.birth = date(today.year - 70, today.month, today.day).isoformat()
    before = 14
    lost = died = 0
    for i in range(200):
        c.dead = False
        c.attributes = {"strength": 4, "agility": 4, "wits": 3, "empathy": 3}
        lines = aging.birthday(state, random.Random(i))
        assert lines[0] == "Hôm nay bạn tròn 70 tuổi."
        lost += sum(c.attributes.values()) < before
        died += c.dead
    a = DATA.rules["age"]
    assert 0.2 < lost / 200 < 0.5
    expected = a["death_chance"] + a["death_step"] * (70 - a["death_from"])
    assert 0 < died / 200 < expected * 3
    c.dead = False
    c.birth = "1830-01-01"
    assert aging.birthday(state) == []          # hôm nay không phải sinh nhật


def test_live_passes_days_and_reports():
    state = open_world(DATA, seed=5)
    state.enemies = [e for e in state.enemies if e.camp]
    state.data.rules["live"]["event_chance"] = 0.0
    state.data.rules["live"]["event_per_danger"] = 0.0
    state.data.rules["live"]["stop_on_big_news"] = False
    try:
        day = state.climate.day
        report = rest.live(state, 7)
        if not report.stop:
            assert report.days == 7
            assert state.climate.day == day + 7
            assert dates.today(state) == date(1858, 9, 8)
        assert any("Bạn sống qua" in m for m in state.messages)
    finally:
        DATA.rules.update(load_game_data().rules)


def test_live_refuses_with_enemies_in_sight(monkeypatch):
    state = open_world(DATA, seed=6)
    monkeypatch.setattr(state, "visible_enemies", lambda: [object()])
    report = rest.live(state, 30)
    assert report.days == 0 and "kẻ địch" in report.stop


def test_live_stops_on_event():
    state = open_world(DATA, seed=7)
    state.enemies = [e for e in state.enemies if e.camp]
    state.data.rules["live"]["event_chance"] = 1.0
    try:
        report = rest.live(state, 30)
        assert report.days <= 1 and report.stop
    finally:
        DATA.rules.update(load_game_data().rules)


def test_live_is_deterministic():
    a, b = open_world(DATA, seed=8), open_world(DATA, seed=8)
    ra, rb = rest.live(a, 30), rest.live(b, 30)
    assert (ra.days, ra.stop, a.climate.day) == (rb.days, rb.stop, b.climate.day)
