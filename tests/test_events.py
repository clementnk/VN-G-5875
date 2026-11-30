"""Sự kiện ngẫu nhiên mỗi ngày (events.py): hai cơ hội mỗi ngày, lựa chọn, kết quả."""

import pytest

from game import events, rest
from game.data import load_game_data
from game.world import GameState

DATA = load_game_data()
pytestmark = pytest.mark.daily_events


def world(seed=3):
    s = GameState.new_world(DATA, seed, name="T")
    s.player.character.immortal = True
    return s


def test_every_event_is_valid_data():
    ids = [e["id"] for e in DATA.areas["daily"]["events"]]
    assert len(ids) == len(set(ids)) >= 20
    for e in DATA.areas["daily"]["events"]:
        for ch in e["choices"]:
            outs = [ch[k] for k in ("result", "success", "fail") if k in ch]
            assert outs and all(o["text"] for o in outs)


def test_two_chances_a_day_never_more(monkeypatch):
    monkeypatch.setitem(DATA.areas["daily"], "chance", 1.0)
    s = world()
    slots = DATA.areas["daily"]["slots"]
    assert len(slots) == 2
    got = 0
    for _ in range(24 * 12 * 3):                     # ba ngày, từng lượt 5 phút
        s.command("wait")
        if s.pending_event is not None:
            got += 1
            events.choose(s, len(events.current(s)["choices"]) - 1)
    assert 5 <= got <= 6                           # ngày đầu bắt đầu lúc 6 giờ: đủ cả hai cơ hội
    assert all(v for v in s.event_slots.values())


def test_no_event_when_chance_is_zero(monkeypatch):
    monkeypatch.setitem(DATA.areas["daily"], "chance", 0.0)
    s = world()
    for _ in range(24 * 12):
        s.command("wait")
    assert s.pending_event is None


def test_eligible_respects_era_place_and_time():
    s = world()
    pool = {e["id"] for e in events.eligible(s)}
    assert "linh_tay_kham" not in pool and "truyen_don" not in pool      # năm 1858: chưa có
    for e in events.eligible(s):
        lo, hi = e.get("years", (0, 9999))
        assert lo <= 1858 <= hi
        assert e.get("time", "any") != "night"                          # 6 giờ sáng
    s.data.runtime["year"] = 1930
    import game.dates as dates
    real = dates.year
    try:
        dates.year = lambda state: 1930
        assert "truyen_don" in {e["id"] for e in events.eligible(s)}
    finally:
        dates.year = real


def _force(s, event_id):
    from game.events import Pending
    s.pending_event = Pending(event_id, s.climate.day, 0)


def test_paying_costs_money_and_logs():
    s = world()
    s.scrap = 10
    _force(s, "hanh_khat")
    lines = events.choose(s, 0)
    assert s.scrap == 8 and s.pending_event is None and lines[0] in s.messages


def test_choice_blocked_without_money_or_item():
    s = world()
    s.scrap = 0
    s.supplies.pop("gao", None)
    _force(s, "hanh_khat")
    ev = events.current(s)
    assert events.choice_block(s, ev["choices"][0])
    assert events.choice_block(s, ev["choices"][1])
    assert events.choose(s, 0) == [] and s.pending_event is not None
    assert events.choose(s, 2) and s.pending_event is None


def test_item_choice_takes_the_item():
    s = world()
    s.supplies["gao"] = 1
    _force(s, "hanh_khat")
    events.choose(s, 1)
    assert s.supplies.get("gao", 0) == 0


def test_skill_check_picks_success_or_fail(monkeypatch):
    s = world()
    s.scrap = 10
    monkeypatch.setattr(s, "skill_roll", lambda skill, mod=0: True)
    _force(s, "moc_tui")
    events.choose(s, 0)
    assert s.scrap == 12
    monkeypatch.setattr(s, "skill_roll", lambda skill, mod=0: False)
    _force(s, "moc_tui")
    events.choose(s, 0)
    assert s.scrap == 8


def test_fight_outcome_spawns_hostiles_next_to_you():
    from game import areas
    s = world()
    before = len(s.enemies)
    _force(s, "cuop_duong")
    events.choose(s, 2)
    new = s.enemies[before:]
    assert [e.kind for e in new] == ["tho_phi", "tho_phi"]
    assert all(e.last_seen_player is not None and s.hostile(e) for e in new)
    assert areas.in_combat(s)


def test_living_through_days_stops_for_an_event(monkeypatch):
    monkeypatch.setitem(DATA.areas["daily"], "chance", 1.0)
    monkeypatch.setitem(DATA.rules["live"], "event_chance", 0.0)
    monkeypatch.setitem(DATA.rules["live"], "event_per_danger", 0.0)
    s = world()
    s.event_slots = {f"{s.climate.day}:0": True, f"{s.climate.day}:1": True}
    report = rest.live(s, 7)
    assert report.days == 2 and report.stop.startswith("Có chuyện")   # ngày 1 đã tung đủ hai cơ hội
    assert s.pending_event is not None


def test_events_survive_save_and_load(tmp_path, monkeypatch):
    from game import save
    monkeypatch.setitem(DATA.areas["daily"], "chance", 1.0)
    s = world()
    for _ in range(60):
        s.command("wait")
        if s.pending_event is not None:
            break
    assert s.pending_event is not None
    back = save.load_game(save.save_game(s, tmp_path / "e.sav"), DATA)
    assert back.pending_event.event_id == s.pending_event.event_id
    a, b = events.choose(s, 0), events.choose(back, 0)
    assert a == b
