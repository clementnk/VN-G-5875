"""Giao diện toàn màn hình Kingdom Two Crowns và 5 ngăn kéo gọn (game/ui)."""

import pytest

from game import areas, camps
from game.data import load_game_data
from game.ui.app import App
from game.ui.screens import DRAWERS
from game.world import GameState
from game.world_map import distance

DATA = load_game_data()


def world(seed=42, hardcore=True):
    return GameState.new_world(DATA, seed, name="T", hardcore=hardcore)


def app_for(s, tmp_path):
    a = App(s, save_path=tmp_path / "ui.sav", headless=True, size=(1280, 720))
    a.frame()
    return a


def test_every_kingdom_drawer_and_tab_draws(tmp_path):
    s = world()
    a = app_for(s, tmp_path)
    for key in DRAWERS:
        assert f"nav:{key}" in a.labels()
    for key in DRAWERS:
        a.go(key)
        a.frame()
        assert "×" in a.labels()
    for tab in ("inv", "health", "char", "craft"):
        a.go("bag", tab=tab)
        a.frame()
    for tab in ("team", "settle", "family"):
        a.go("camp", tab=tab)
        a.frame()
    for tab in ("quests", "factions", "chronicle", "ranking", "rumors", "log"):
        a.go("world", tab=tab)
        a.frame()
    for part in ("bac", "trung", "nam"):
        a.go("map", part=part)
        a.frame()


def test_nav_click_and_close_drawer(tmp_path):
    a = app_for(world(), tmp_path)
    assert a.click_label("nav:bag") and a.view == "bag"
    assert a.click_label("×") and a.view == "hub"
    assert a.click_label("nav:world") and a.view == "world"
    assert a.click_label("×") and a.view == "hub"


def test_clicking_area_dot_travels_there(tmp_path, monkeypatch):
    monkeypatch.setitem(DATA.areas["areas"], "ambush_base", 0.0)
    monkeypatch.setitem(DATA.areas["areas"], "ambush_per_danger", 0.0)
    s = world()
    a = app_for(s, tmp_path)
    here = areas.current(s)
    dest = next(x for x in areas.areas(s) if not x.blocked and x.index != here.index)
    assert a.click_label(dest.name)
    assert areas.current(s).index == dest.index


def test_merchant_trade_from_diegetic_world_prompt(tmp_path):
    s = world()
    camp = camps.here(s)
    assert camp is not None
    merchant = next(e for e in camps.members(s, camp) if e.role == camps.MERCHANT)
    merchant.stock = {"gao": 3, "bang_gac": 2}
    a = app_for(s, tmp_path)
    areas.enter(s, areas.at(s, merchant.pos).index)
    a.after()
    a.frame()
    # Đứng sát thương nhân -> chỉ hiện phím [E] trên đầu -> bấm mở popup đối thoại -> chọn Mua bán
    a.pixel.player_x = a.pixel._actor_x[id(merchant)]
    a.frame()
    assert a.click_label("interact:e")
    assert any(getattr(m, "key", "").startswith("person:") for m in a.modals)
    assert a.click_label("Mua bán")
    assert any(getattr(m, "key", "").startswith("trade:") for m in a.modals)
    s.scrap = 500
    a.frame()
    buys = [t for t in a.labels() if t.startswith("Mua ")]
    assert buys
    before = sum(s.supplies.values())
    a.click_label(buys[0])
    assert sum(s.supplies.values()) == before + 1


def _hound_next_to(s, d=2):
    p = next(q for q in sorted(s.zone_cells) if distance(q, s.player.pos) == d and s.active_actor_at(*q) is None)
    e = s._make_enemy("feral_hound", *p)
    e.last_seen_player = s.player.pos
    s.enemies.append(e)
    s.update_fov()
    return e


def test_combat_floating_bar_and_attack(tmp_path):
    from game import companions as comp_mod
    s = world()
    s.player.character.immortal = True
    # Không có hộ vệ: không thể tự tấn công
    _hound_next_to(s, 1)
    a = app_for(s, tmp_path)
    labels = a.labels()
    assert "Thủ thế, chờ một lượt" in labels and "Bỏ chạy sang khu khác" in labels
    assert "Đánh" not in labels and "Bắn" not in labels and "Nhắm…" not in labels
    assert not areas.command_attack(s, areas.foes(s)[0])
    # Có hộ vệ: ra lệnh hộ vệ tấn công!
    guard = s._make_enemy("scavver", s.player.x, s.player.y)
    s.allies.append(guard)
    guard.companion = True
    s.make_companion(guard)
    comp_mod._equip_for_role(s, guard, 1, 0)
    a.frame()
    turn = s.turn
    assert a.click_label("Ra lệnh hộ vệ đánh")
    assert s.turn == turn + 1


def test_attacking_neutral_via_person_modal_asks_first(tmp_path):
    from game.ui import modals
    s = world()
    camp = camps.here(s)
    resident = next(e for e in camps.members(s, camp) if e.role != camps.GUARD)
    areas.enter(s, areas.at(s, resident.pos).index)
    # Cấp 1 hộ vệ để nút "Ra lệnh đánh" sáng và hỏi xác nhận trước khi đánh người trung lập
    guard = s._make_enemy("scavver", s.player.x, s.player.y)
    s.allies.append(guard)
    guard.companion = True
    s.make_companion(guard)
    a = app_for(s, tmp_path)
    if areas.in_combat(s):
        pytest.skip("có kẻ địch chen vào")
    a.modal(modals.person(resident))
    a.frame()
    turn = s.turn
    assert a.click_label("Ra lệnh đánh")
    assert s.turn == turn and "Thôi" in a.labels()
    a.click_label("Thôi")
    assert len(a.modals) == 1 and s.turn == turn


def test_daily_event_window(tmp_path):
    from game.events import Pending
    s = world()
    s.scrap = 10
    s.pending_event = Pending("hanh_khat", s.climate.day, 0)
    a = app_for(s, tmp_path)
    a.after()
    a.frame()
    assert "Chọn" in a.labels() and "×" not in a.labels()
    assert a.click_label("Chọn")
    assert s.pending_event is None and s.scrap == 8
    assert a.click_label("Tiếp tục") and not a.modals


def test_live_through_days_runs_and_reports(tmp_path):
    from game.ui import modals
    s = world()
    a = app_for(s, tmp_path)
    day = s.climate.day
    modals.start_live(a, 1)
    assert s.climate.day == day + 1 and a.task is None
    a.frame()
    assert "Tiếp tục" in a.labels()


def test_hardcore_death_deletes_save_and_quits(tmp_path):
    s = world()
    a = app_for(s, tmp_path)
    a.try_save()
    assert (tmp_path / "ui.sav").exists()
    s.player.character.dead = True
    s.death_cause = "thử"
    a.after()
    a.frame()
    assert not (tmp_path / "ui.sav").exists()
    assert a.click_label("Thoát game") and not a.running


def test_downed_without_hardcore_can_get_up(tmp_path):
    s = world(hardcore=False)
    a = app_for(s, tmp_path)
    c = s.player.character
    c.take_damage(c.health, __import__("random").Random(1))
    assert s.game_over
    a.after()
    a.frame()
    assert a.click_label("Gượng dậy")
    assert not s.game_over


def test_save_and_quit_from_system(tmp_path):
    s = world()
    a = app_for(s, tmp_path)
    a.go("system")
    a.frame()
    assert a.click_label("Lưu và thoát")
    assert not a.running and (tmp_path / "ui.sav").exists() and a.result is s


def test_new_game_flow(tmp_path):
    a = App(None, save_path=tmp_path / "none.sav", headless=True, size=(1280, 720), data=DATA, new=True)
    a.start.seed = 5
    a.frame()
    assert a.start.step == "world"
    assert a.click_label("Bắt đầu ở đây ▸") and a.start.step == "hardcore"
    assert a.click_label("Không Hardcore") and a.start.step == "age"
    assert a.click_label("+5") and a.start.age == 35
    assert a.click_label("Tiếp ▸") and a.start.step == "sex"
    assert a.click_label("Nữ") and a.start.step == "background"
    assert a.click_label("Chọn") and a.start.step == "name"
    a.values["name"] = "Lan"
    assert a.click_label("Bắt đầu")
    s = a.state
    assert s is not None and a.start is None
    assert s.player.character.name == "Lan" and s.player.character.sex == "female" and not s.hardcore


def test_continue_screen_loads_the_save(tmp_path):
    from game import save
    s = world()
    save.save_game(s, tmp_path / "c.sav")
    a = App(None, save_path=tmp_path / "c.sav", headless=True, size=(1280, 720), data=DATA)
    a.frame()
    assert a.start.step == "continue"
    assert a.click_label("Chơi tiếp")
    assert a.state is not None and a.state.player.pos == s.player.pos


def test_escape_closes_modal_then_drawer_then_opens_system(tmp_path):
    import pygame
    s = world()
    a = app_for(s, tmp_path)
    a.go("bag")
    a.modal(lambda app: __import__("game.ui.widgets", fromlist=["Page"]).Page("x"))
    a.key(type("E", (), {"key": pygame.K_ESCAPE})())
    assert not a.modals and a.view == "bag"
    a.key(type("E", (), {"key": pygame.K_ESCAPE})())
    assert a.view == "hub"
    a.key(type("E", (), {"key": pygame.K_ESCAPE})())
    assert a.view == "system"
