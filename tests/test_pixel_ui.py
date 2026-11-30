"""Kiểm thử giao diện pixel đi ngang kiểu Kingdom Two Crowns, bộ sprite và các bản sửa lỗi lõi."""

from __future__ import annotations

import random

from game import areas, bases, business, economy
from game.data import load_game_data
from game.ui.app import App
from game.vehicles import Vehicle
from game.world import GameState
from game.world_map import distance

DATA = load_game_data()


def _app(seed: int = 42, tmp_path=None):
    s = GameState.new_world(DATA, seed, name="Minh", hardcore=False)
    a = App(s, save_path=(tmp_path / "p.sav") if tmp_path else None, headless=True, size=(1280, 760))
    a.frame()
    return s, a


def test_all_biomes_and_banner_load(tmp_path):
    _, a = _app(42, tmp_path)
    assert a.pixel.atlas.banner() is not None
    for biome in ("rice", "urban", "urban_open", "forest", "citadel", "mountain", "mangrove", "rubber"):
        bg = a.pixel.atlas.biome_bg(biome)
        assert bg.get_width() == 960 and bg.get_height() == 164


def test_sprites_vehicles_landmarks_and_lighting(tmp_path):
    s, a = _app(42, tmp_path)
    atlas = a.pixel.atlas
    pstyle = atlas.actor_style(s, s.player)
    for pose in ("idle", "walk", "attack", "dying"):
        for f in range(4):
            assert atlas.actor_sprite(pstyle, pose, f, 1).get_size() == (26, 30)
            assert atlas.actor_sprite(pstyle, pose, f, -1).get_size() == (26, 30)
    for vdef in DATA.vehicles["vehicles"]:
        assert atlas.vehicle_sprite(vdef["id"], 1, 1, pstyle).get_size() == (46, 36)
    for lm in ("camp", "tavern", "base", "settlement", "market", "signpost"):
        assert atlas.landmark(lm, 1858, "night", 1).get_size() == (96, 68)
    for pk in ("container", "corpse", "pile", "clue", "haunt", "salvage"):
        assert atlas.prop(pk, highlight=True).get_size() == (20, 20)
    # Quầng sáng phải dùng nền đen (0,0,0) cho BLEND_RGB_ADD để không bị vòng vàng đặc
    g = atlas.glow(24, (255, 168, 64), 80)
    assert g.get_at((0, 0))[:3] == (0, 0, 0)
    assert g.get_at((24, 24))[0] > 30


def test_side_scroll_walk_area_crossing_and_cinematic(tmp_path, monkeypatch):
    monkeypatch.setitem(DATA.areas["areas"], "ambush_base", 0.0)
    monkeypatch.setitem(DATA.areas["areas"], "ambush_per_danger", 0.0)
    s, a = _app(42, tmp_path)
    assert not a.pixel.cinematic
    a.pixel.toggle_cinematic()
    assert a.pixel.cinematic
    a.frame()
    a.pixel.toggle_cinematic()

    # Cưỡi ngựa + đi ngang sang khu kế bên
    v = Vehicle.from_data(DATA, "xe_may", *s.player.pos, 30)
    s.vehicles.append(v)
    s.vehicle = v
    start_idx = areas.current(s).index
    cur_seg = a.pixel._seg_of_idx[start_idx]
    target_seg = cur_seg + 1 if cur_seg + 1 < len(a.pixel._area_order) else cur_seg - 1
    a.pixel.walk_target_x = target_seg * 260 + 130
    for _ in range(80):
        a.pixel.update(0.05)
    assert areas.current(s).index != start_idx


def test_combat_vfx_and_viewport_click(tmp_path):
    s, a = _app(42, tmp_path)
    s.player.character.immortal = True
    p = next(q for q in sorted(s.zone_cells) if distance(q, s.player.pos) == 1 and s.active_actor_at(*q) is None)
    e = s._make_enemy("feral_hound", *p)
    e.last_seen_player = s.player.pos
    s.enemies.append(e)
    s.update_fov()
    a.frame()
    assert areas.in_combat(s)
    # Tấn công sinh tracer + số sát thương nổi trên cảnh pixel
    verb = "Bắn" if "Bắn" in a.labels() else "Đánh"
    assert a.click_label(verb)
    a.pixel.update(0.02)
    assert a.pixel.tracers or a.pixel.floats


def test_bases_place_cover_bugfix():
    s = GameState.new_world(DATA, 42, name="T")
    bmap = bases.get_map(s)
    b = bmap.get(s.region_id)
    assert b is not None
    b.measures["cover"] = 1
    b.covered = 0
    bases._place_cover(s, b, random.Random(1))
    assert b.covered == 1


def test_player_multi_recipe_factory_requires_real_inputs():
    s = GameState.new_world(DATA, 42, name="T")
    # Dọn sạch chợ để xưởng đạn/dụng cụ không thể tạo hàng từ không khí
    m = economy.market(s, s.region_id)
    m.stock.clear()
    f = economy.Facility("test_f", "dan_duoc", s.region_id, "player", cash=500.0)
    # Tạo bản sao cơ sở dạng multi-recipe nếu có trong economy.json
    multi_kind = next(
        (k for k, d in DATA.economy["facilities"].items() if "recipes" in d or "workshop" in d),
        None,
    )
    if multi_kind is None:
        return
    f.kind = multi_kind
    made = economy.work(s, f, random.Random(1), buyer=lambda iid, n: 0, can_buy=lambda r: False)
    assert sum(made.values()) == 0


def test_display_settings_fps_cap_presets_and_persistence(tmp_path):
    from game.ui.settings import DisplaySettings

    p = tmp_path / "settings.json"
    cfg = DisplaySettings()
    assert cfg.fps_limit == 60 and cfg.current_preset() == "high"
    cfg.apply_preset("low")
    assert cfg.fps_limit == 30 and cfg.water_reflection == "off" and not cfg.lighting and cfg.weather_fx == "off"
    assert cfg.save(p)
    loaded = DisplaySettings.load(p)
    assert loaded.fps_limit == 30 and loaded.current_preset() == "low"

    # Cấu hình hỏng hoặc giá trị sai vẫn tự chuẩn hóa an toàn
    p.write_text('{"fps_limit": 9999, "water_reflection": "bad"}', encoding="utf-8")
    san = DisplaySettings.load(p)
    assert san.fps_limit == 60 and san.water_reflection == "wave"

    # Kiểm tra màn Hệ thống có đủ nút chỉnh đồ họa, khóa FPS và giảm 15 FPS khi ẩn cửa sổ
    s, a = _app(42, tmp_path)
    assert a.target_fps() == 60
    a._focused = False
    assert a.target_fps() == 15
    a._focused = True
    a.go("system")
    a.frame()
    assert a.click_label("Mức Thấp (30 FPS · siêu mát)")
    assert a.settings.fps_limit == 30 and a.target_fps() == 30
    assert a.click_label("Mức Trung bình (60 FPS · khuyên dùng)")
    assert a.settings.fps_limit == 60 and a.settings.water_reflection == "static"
    assert a.click_label("Hiện FPS: TẮT")
    assert a.settings.show_fps is True
    # Vẽ lại màn hub ở cả 3 mức để chắc chắn không lỗi
    a.go("hub")
    for preset in ("low", "medium", "high"):
        a.settings.apply_preset(preset)
        a.pixel.update(0.016)
        a.frame()

