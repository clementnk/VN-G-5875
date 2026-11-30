"""Kiểm thử thế giới pixel toàn màn hình Kingdom Two Crowns, nhân vật Not Tonight,
cài đặt FPS và bộ test hồi quy cho toàn bộ lỗi di chuyển / loot đồ / NPC / bản đồ local."""

from __future__ import annotations

import random

from game import areas, bases, economy
from game.data import load_game_data
from game.ui import modals
from game.ui.app import App
from game.ui.pixel_world import SEG_W
from game.ui.settings import DisplaySettings
from game.vehicles import Vehicle
from game.world import GameState
from game.world_map import distance

DATA = load_game_data()


def _app(seed: int = 42, tmp_path=None):
    s = GameState.new_world(DATA, seed, name="Minh", hardcore=False)
    a = App(s, save_path=(tmp_path / "p.sav") if tmp_path else None, headless=True, size=(1280, 720))
    a.frame()
    return s, a


def test_all_biomes_buildings_and_banner_load(tmp_path):
    _, a = _app(42, tmp_path)
    atlas = a.pixel.atlas
    assert atlas.banner() is not None
    for biome in ("rice", "urban", "urban_open", "forest", "citadel", "mountain", "mangrove", "rubber"):
        bg = atlas.biome_bg(biome)
        assert bg.get_width() == 864 and bg.get_height() == 198
    for lm in ("camp", "tavern", "base", "settlement"):
        surf = atlas.landmark(lm, 1858, "day", 0)
        assert surf.get_width() >= 90 and surf.get_height() >= 70


def test_not_tonight_sprites_kingdom_mounts_coin_pouch_and_lighting(tmp_path):
    s, a = _app(42, tmp_path)
    atlas = a.pixel.atlas
    pstyle = atlas.actor_style(s, s.player)
    for pose in ("idle", "walk", "attack", "dying"):
        for f in range(8):
            assert atlas.actor_sprite(pstyle, pose, f, 1).get_size() == (30, 44)
            assert atlas.actor_sprite(pstyle, pose, f, -1).get_size() == (30, 44)
    for vdef in DATA.vehicles["vehicles"]:
        for f in range(8):
            assert atlas.vehicle_sprite(vdef["id"], f, 1, pstyle).get_size() == (64, 56)
    for coins in (0, 10, 50, 260, 512):
        assert atlas.coin_pouch(coins).get_size() == (38, 44)
    for d in ("copper", "silver", "gold", "diamond"):
        for f in range(4):
            assert atlas.coin_sprite(d, f).get_size() == (10, 10)
    for icon in ("coin", "heart", "crown", "sword"):
        assert atlas.icon(icon).get_size() == (16, 16)
    for pk in ("container", "corpse", "pile", "clue", "haunt", "campfire_site"):
        assert atlas.prop(pk, highlight=True).get_size() == (22, 22)
    g = atlas.glow(24, (255, 168, 64), 80)
    assert g.get_at((0, 0))[:3] == (0, 0, 0)
    assert g.get_at((24, 24))[0] > 30


def test_new_game_clears_focus_and_ad_arrows_move(tmp_path):
    """Hồi quy lỗi 1: tạo game mới từ màn đặt tên phải xóa focus để A/D và mũi tên di chuyển ngay."""
    a = App(None, save_path=tmp_path / "new.sav", headless=True, size=(1280, 720), data=DATA, new=True)
    a.frame()
    a.start.go("name")
    assert a.focus == "name"
    a.start.finish()
    a.frame()
    assert a.focus == ""
    assert a.view == "hub"

    pg = a.pg
    x0 = a.pixel.player_x
    a.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_d, scancode=getattr(pg, "KSCAN_D", 7)))
    for _ in range(15):
        a.pixel.update(0.03)
    a.handle(pg.event.Event(pg.KEYUP, key=pg.K_d, scancode=getattr(pg, "KSCAN_D", 7)))
    x1 = a.pixel.player_x
    assert x1 > x0 + 25.0

    a.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_LEFT, scancode=getattr(pg, "KSCAN_LEFT", 80)))
    for _ in range(15):
        a.pixel.update(0.03)
    a.handle(pg.event.Event(pg.KEYUP, key=pg.K_LEFT, scancode=getattr(pg, "KSCAN_LEFT", 80)))
    assert a.pixel.player_x < x1 - 20.0


def test_looting_near_border_never_teleports_player(tmp_path):
    """Hồi quy lỗi 2: lục hòm / nhặt đồ sát mép khu vực không bao giờ giật camera sang khu khác."""
    s, a = _app(42, tmp_path)
    box_area = next(ar for ar in areas.areas(s) if not ar.blocked and areas.boxes(s, ar))
    areas.enter(s, box_area.index)
    a.pixel._sync_layout(s, snap=True)
    a.frame()
    box = areas.boxes(s, box_area)[0]
    start_x = a.pixel.player_x
    start_cam = a.pixel.cam_x

    # Giả lập mở modal lục đồ và mô phỏng areas.approach bước lỡ sang mép khu kề bên
    a.pixel._run_interaction(lambda: a.modal(modals.search(box.pos)))
    a.frame()
    other = next(ar for ar in a.pixel._area_order if ar.index != box_area.index)
    s.player.x, s.player.y = other.anchor
    a.pixel.update(0.02)
    a.frame()
    assert abs(a.pixel.player_x - start_x) < 1.0
    assert abs(a.pixel.cam_x - start_cam) < 15.0

    a.close_modal()
    a.pixel.update(0.02)
    a.frame()
    assert abs(a.pixel.player_x - start_x) < 1.0


def test_npc_stops_and_faces_player_for_stable_interaction(tmp_path, monkeypatch):
    """Hồi quy lỗi 3: khi lại gần NPC, NPC dừng tản bộ, quay mặt lại và [E] tương tác ổn định."""
    monkeypatch.setitem(DATA.areas["areas"], "ambush_base", 0.0)
    monkeypatch.setitem(DATA.areas["areas"], "ambush_per_danger", 0.0)
    s, a = _app(42, tmp_path)
    npc_area = next(
        ar for ar in areas.areas(s)
        if not ar.blocked and any(e not in s.allies and not e.dying and not s.hostile(e) for e in areas.people(s, ar))
    )
    areas.enter(s, npc_area.index)
    a.modals.clear()
    a.pixel._sync_layout(s, snap=True)
    a.frame()
    npc = next(e for e in areas.people(s, npc_area) if e not in s.allies and not e.dying and not s.hostile(e))
    nx = a.pixel._actor_x[id(npc)]
    a.pixel.player_x = nx - 28.0
    a.pixel.cam_x = a.pixel._clamp_cam(a.pixel.player_x - 240.0)
    a.frame()
    for _ in range(10):
        a.pixel.update(0.04)
    slot = a.pixel._npc_vis[id(npc)]
    assert slot[3] == 0.0           # Đứng yên không chạy trốn khi người chơi ở gần
    assert slot[1] < 0              # Quay mặt về bên trái (hướng người chơi)
    assert abs(slot[0] - nx) < 1.0  # Vị trí ổn định tuyệt đối


def test_local_map_snake_order_contiguous_and_clickable(tmp_path, monkeypatch):
    """Hồi quy lỗi 4: đường local xếp liên tục hình rắn và bấm node bản đồ local chuyển khu chính xác."""
    monkeypatch.setitem(DATA.areas["areas"], "ambush_base", 0.0)
    monkeypatch.setitem(DATA.areas["areas"], "ambush_per_danger", 0.0)
    s, a = _app(42, tmp_path)
    order = a.pixel._area_order
    assert len(order) >= 2
    if len(order) == 9:
        for u, v in zip(order, order[1:]):
            assert abs(u.col - v.col) + abs(u.row - v.row) == 1
    here = areas.current(s)
    target = next(ar for ar in order if ar.index != here.index)
    assert a.click_label(target.name)
    assert areas.current(s).index == target.index


def test_drawer_hotkeys_and_quick_switcher_sync(tmp_path):
    """Hồi quy lỗi 5: phím tắt I/T/N/M và các nút chuyển ngăn kéo hoạt động đồng bộ, khóa di chuyển khi mở."""
    _, a = _app(42, tmp_path)
    pg = a.pg
    a.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_i, scancode=getattr(pg, "KSCAN_I", 12)))
    assert a.view == "bag"
    a.frame()
    assert a.click_label("Trại")
    assert a.view == "camp"
    a.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_d, scancode=getattr(pg, "KSCAN_D", 7)))
    x_before = a.pixel.player_x
    a.pixel.update(0.05)
    assert a.pixel.player_x == x_before  # Mở ngăn kéo thì nhân vật không tự trôi
    a.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE))
    assert a.view == "hub"


def test_side_scroll_walk_area_crossing_and_dust_puffs(tmp_path, monkeypatch):
    monkeypatch.setitem(DATA.areas["areas"], "ambush_base", 0.0)
    monkeypatch.setitem(DATA.areas["areas"], "ambush_per_danger", 0.0)
    s, a = _app(42, tmp_path)
    v = Vehicle.from_data(DATA, "xe_may", *s.player.pos, 30)
    s.vehicles.append(v)
    s.vehicle = v
    start_idx = areas.current(s).index
    cur_seg = a.pixel._seg_of_idx[start_idx]
    target_seg = cur_seg + 1 if cur_seg + 1 < len(a.pixel._area_order) else cur_seg - 1
    a.pixel.walk_target_x = target_seg * SEG_W + SEG_W * 0.5
    for _ in range(100):
        a.pixel.update(0.05)
    assert areas.current(s).index != start_idx


def test_combat_vfx_and_floating_bar(tmp_path):
    from game import companions as comp_mod
    s, a = _app(42, tmp_path)
    s.player.character.immortal = True
    p = next(q for q in sorted(s.zone_cells) if distance(q, s.player.pos) == 1 and s.active_actor_at(*q) is None)
    e = s._make_enemy("feral_hound", *p)
    e.last_seen_player = s.player.pos
    s.enemies.append(e)
    # Thuê/gắn 1 hộ vệ cận chiến đứng sát địch để kiểm thử ra lệnh hộ vệ đánh
    gpos = next(q for q in sorted(s.zone_cells) if distance(q, p) == 1 and q != s.player.pos and s.active_actor_at(*q) is None)
    guard = s._make_enemy("scavver", *gpos)
    guard.companion = True
    s.allies.append(guard)
    s.make_companion(guard)
    guard.mind.courage = 90
    guard.mind.base_courage = 90
    comp_mod._equip_for_role(s, guard, 2, 2)
    s.update_fov()
    a.frame()
    assert areas.in_combat(s)
    assert "Ra lệnh hộ vệ đánh" in a.labels()
    assert "Đánh" not in a.labels() and "Bắn" not in a.labels()
    assert a.click_label("Ra lệnh hộ vệ đánh")
    a.pixel.update(0.02)
    assert a.pixel.tracers or a.pixel.floats


def test_kingdom_hire_and_upgrade_guard_in_ui(tmp_path, monkeypatch):
    """Kiểm thử cơ chế Kingdom: người chơi không cầm vũ khí tự đánh, thuê hộ vệ trên đường & nâng cấp."""
    from game import camps, companions as comp_mod
    monkeypatch.setitem(DATA.areas["areas"], "ambush_base", 0.0)
    monkeypatch.setitem(DATA.areas["areas"], "ambush_per_danger", 0.0)
    s, a = _app(42, tmp_path)
    # Người chơi luôn bắt đầu với đủ tiền thuê hộ vệ & tạo hình không cầm vũ khí
    assert s.scrap >= 25
    assert a.pixel.atlas.actor_style(s, s.player).weapon == "none"

    camp = camps.here(s)
    assert camp is not None
    areas.enter(s, areas.at(s, camp.center).index)
    a.modals.clear()
    a.pixel._sync_layout(s, snap=True)
    hireable = next(e for e in areas.people(s, areas.current(s)) if comp_mod.can_hire_guard(s, e))
    s.scrap = 300
    assert s.command("hire", hireable) is False
    assert len(s.companions()) == 1
    guard = s.companions()[0]
    hp0 = guard.character.health_max
    courage0 = guard.mind.courage

    # Nâng cấp Võ nghệ, Giáp & Thể lực, Bản lĩnh rồi Thăng bậc lên Bậc II
    assert s.upgrade_companion(0, "combat")
    assert s.upgrade_companion(0, "vitality")
    assert guard.character.health_max >= hp0 + 2
    assert s.upgrade_companion(0, "morale")
    assert guard.mind.courage > courage0
    assert s.upgrade_companion(0, "promote")
    assert comp_mod.tier_of(guard) == 2
    assert comp_mod.attack_bonus(s, guard) >= 1

    # Kiểm tra màn Đoàn hộ vệ vẽ trơn tru mọi nút nâng cấp
    a.go("camp", tab="team")
    a.frame()
    assert any("Nâng cấp (" in lbl for lbl in a.labels())


def test_currency_rates_and_overpay_change_return(tmp_path, monkeypatch):
    """Kiểm thử quy ước 1 KC = 5 Vàng, 1 Vàng = 5 Bạc, 1 Bạc = 10 Đồng, túi tiền Kingdom & thối tiền dư."""
    from game import camps, companions as comp_mod, currency
    monkeypatch.setitem(DATA.areas["areas"], "ambush_base", 0.0)
    monkeypatch.setitem(DATA.areas["areas"], "ambush_per_danger", 0.0)

    # 1. Quy ước tỷ giá chuẩn xác
    assert currency.SILVER == 10 * currency.COPPER
    assert currency.GOLD == 5 * currency.SILVER == 50
    assert currency.DIAMOND == 5 * currency.GOLD == 250
    assert currency.breakdown(317) == {"diamond": 1, "gold": 1, "silver": 1, "copper": 7}
    assert currency.value_of(currency.breakdown(789)) == 789
    ch, parts = currency.make_change(paid=50, price=12)
    assert ch == 38 and parts == {"diamond": 0, "gold": 0, "silver": 3, "copper": 8}
    ch2, parts2 = currency.make_change(paid=250, price=12)
    assert ch2 == 238 and parts2 == {"diamond": 0, "gold": 4, "silver": 3, "copper": 8}

    # 2. Mua hàng ở thương nhân đưa dư 1 đồng vàng (50) -> người bán thối lại tiền & tạo hoạt họa xu bay về túi
    s, a = _app(42, tmp_path)
    camp = camps.here(s)
    assert camp is not None
    areas.enter(s, areas.at(s, camp.center).index)
    a.modals.clear()
    a.pixel._sync_layout(s, snap=True)
    merchant = next(e for e in camps.members(s, camp) if e.role == camps.MERCHANT)
    merchant.stock = {"gao": 3}
    s.player.x, s.player.y = merchant.pos
    s.scrap = 300
    price = camps.buy_price(s, merchant, "gao")
    assert price < 50
    assert camps.buy(s, merchant, "gao", tendered=50)
    assert s.scrap == 300 - price
    assert "thối lại" in s.messages[-1]
    a.pixel.update(0.02)
    assert any(fc.to_pouch for fc in a.pixel.flying_coins)

    # 3. Đứng gần dân làng thuê được -> chọn Vàng (phím 3) và nhấn [S] thả 1 đồng vàng -> thuê hộ vệ & thối lại tiền!
    hireable = next(e for e in areas.people(s, areas.current(s)) if comp_mod.can_hire_guard(s, e))
    a.frame()
    nx = a.pixel._actor_x[id(hireable)]
    a.pixel.player_x = nx
    a.pixel.cam_x = a.pixel._clamp_cam(a.pixel.player_x - 240.0)
    a.frame()
    hcost = a.pixel.nearest.cost
    assert hcost < 50
    before = s.scrap
    pg = a.pg
    a.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_3))
    assert a.pixel.selected_denom == "gold"
    a.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_s, scancode=getattr(pg, "KSCAN_S", 22)))
    assert len(s.companions()) == 1
    assert s.scrap == before - hcost
    assert any(fc.to_pouch for fc in a.pixel.flying_coins)

    # 4. Bấm mở khay túi tiền 4 mệnh giá & thả xu ra đường trống -> tự nhặt lại khi đi ngang
    assert a.click_label("pouch:toggle") and a.pixel.pouch_open
    a.frame()
    assert "coin:diamond" in a.labels() and "coin:gold" in a.labels() and "coin:silver" in a.labels() and "coin:copper" in a.labels()
    a.pixel.nearest = None
    a.pixel.select_denom("copper")
    before_drop = s.scrap
    assert a.pixel.toss_coin()
    assert s.scrap == before_drop - 1 and len(a.pixel.ground_coins) == 1
    for _ in range(30):
        a.pixel.update(0.05)
    a.pixel.player_x = a.pixel.ground_coins[0].wx
    a.pixel.update(0.05)
    assert s.scrap == before_drop and len(a.pixel.ground_coins) == 0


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
    m = economy.market(s, s.region_id)
    m.stock.clear()
    multi_kind = next(
        (k for k, d in DATA.economy["facilities"].items() if "recipes" in d or "workshop" in d),
        None,
    )
    if multi_kind is None:
        return
    f = economy.Facility("test_f", multi_kind, s.region_id, "player", cash=500.0)
    made = economy.work(s, f, random.Random(1), buyer=lambda iid, n: 0, can_buy=lambda r: False)
    assert sum(made.values()) == 0


def test_display_settings_fps_cap_presets_and_persistence(tmp_path):
    p = tmp_path / "settings.json"
    cfg = DisplaySettings()
    assert cfg.fps_limit == 60 and cfg.current_preset() == "high"
    cfg.apply_preset("low")
    assert cfg.fps_limit == 30 and cfg.water_reflection == "off" and not cfg.lighting and cfg.weather_fx == "off"
    assert cfg.save(p)
    loaded = DisplaySettings.load(p)
    assert loaded.fps_limit == 30 and loaded.current_preset() == "low"

    p.write_text('{"fps_limit": 9999, "water_reflection": "bad"}', encoding="utf-8")
    san = DisplaySettings.load(p)
    assert san.fps_limit == 60 and san.water_reflection == "wave"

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
    a.go("hub")
    for preset in ("low", "medium", "high"):
        a.settings.apply_preset(preset)
        a.pixel.update(0.016)
        a.frame()


def test_coin_pouch_physics_gain_and_spend(tmp_path):
    """Túi tiền vật lý Kingdom Two Crowns: nhận tiền -> xu rơi vào nằm cùng xu cũ; tiêu tiền -> đúng loại xu bay ra."""
    from collections import Counter
    from game.ui.coin_pouch import CX, CY, RX, RY

    s, a = _app(42, tmp_path)
    # Đặt số dư ban đầu 62 (1 Vàng + 1 Bạc + 2 Đồng = 4 xu nằm sẵn trong túi)
    s.scrap = 62
    a.pixel.reset_for_state(s)
    pouch = a.pixel.pouch
    assert Counter(c.denom for c in pouch.inside_coins) == Counter({"gold": 1, "silver": 1, "copper": 2})
    assert not pouch.falling_coins and not pouch.flying_out_coins

    # 1. Nhận thêm 260 (1 Kim cương + 1 Bạc): đúng 2 đồng rơi từ trên miệng túi xuống
    s.scrap += 260
    a.pixel.update(0.016)
    assert Counter(c.denom for c in pouch.falling_coins) == Counter({"diamond": 1, "silver": 1})

    # Mô phỏng ~1.2 giây vật lý để 2 đồng rơi hẳn vào khoang bụng túi và nằm yên cùng 4 đồng cũ
    for _ in range(60):
        a.pixel.update(0.02)
    assert not pouch.falling_coins
    assert Counter(c.denom for c in pouch.inside_coins) == Counter({"diamond": 1, "gold": 1, "silver": 2, "copper": 2})
    # Mọi đồng xu đều nằm gọn trong lòng túi da
    for c in pouch.inside_coins:
        assert abs(c.x - CX) <= RX + 2.0 and abs(c.y - CY) <= RY + 2.0

    # 2. Tiêu 300 (1 Kim cương + 1 Vàng): đúng 1 kim cương và 1 vàng bật bay ra khỏi túi!
    s.scrap -= 300
    a.pixel.update(0.016)
    assert Counter(c.denom for c in pouch.flying_out_coins) == Counter({"diamond": 1, "gold": 1})
    # Sau ~1 giây bay ra khỏi túi, chỉ còn lại 22 (2 Bạc + 2 Đồng) nằm bên trong
    for _ in range(55):
        a.pixel.update(0.02)
    assert not pouch.flying_out_coins
    assert Counter(c.denom for c in pouch.inside_coins) == Counter({"silver": 2, "copper": 2})
    a.frame()


def test_character_subtabs_save_coin_refund_and_vehicle_dismount(tmp_path):
    """Hồi quy 3 lỗi đã sửa: tab con Nhân vật, hoàn xu rơi đất khi lưu game, và nút xuống xe."""
    s, a = _app(42, tmp_path)

    # 1. Tab con Chỉ số / Kỹ năng / Talent trong Hành trang không bị đá về Túi đồ
    a.go("bag", tab="char")
    a.frame()
    assert a.view == "bag" and a.params.get("tab") == "char"
    assert a.click_label("Kỹ năng")
    assert a.view == "bag" and a.params.get("tab") == "char" and a.params.get("sub") == "skill"
    assert a.click_label("Chỉ số")
    assert a.view == "bag" and a.params.get("tab") == "char" and a.params.get("sub") == "attribute"

    # 2. Thả xu ra đường rồi lưu game -> xu tự thu hồi vào state.scrap, không bị mất tiền!
    a.go("hub")
    a.frame()
    a.pixel.nearest = None
    s.scrap = 100
    a.pixel.reset_for_state(s)
    a.pixel.select_denom("gold")
    assert a.pixel.toss_coin()
    assert s.scrap == 50 and len(a.pixel.ground_coins) == 1
    assert a.try_save()
    assert s.scrap == 100 and len(a.pixel.ground_coins) == 0

    # 3. Đang cưỡi xe có nút xuống xe trên HUD
    v = Vehicle.from_data(DATA, "xe_may", *s.player.pos, 30)
    s.vehicles.append(v)
    s.vehicle = v
    a.frame()
    assert "vehicle:dismount" in a.labels()
    assert a.click_label("vehicle:dismount")
    assert s.vehicle is None


def test_pouch_large_amount_10000_no_overflow_and_npc_highlight(tmp_path):
    """Kiểm thử túi tiền chứa 10.000 xu / 10.000 kim cương không bị tràn & highlight NPC đang chọn."""
    from game.ui.coin_pouch import CX, CY, MAX_VISIBLE, NECK_Y, RX, RY

    s, a = _app(42, tmp_path)
    pouch = a.pixel.pouch

    # 1. 10.000 đồng (40 kim cương) và 2.500.000 đồng (10.000 kim cương): xếp 3 lớp chiều sâu, tuyệt đối không tràn
    for huge in (10_000, 2_500_000):
        s.scrap = huge
        a.pixel.reset_for_state(s)
        for _ in range(40):
            a.pixel.update(0.02)
        inside = pouch.inside_coins
        assert 1 <= len(inside) <= MAX_VISIBLE
        assert len({c.layer for c in inside}) >= 2  # Phân bố nhiều lớp chiều sâu
        for c in inside:
            assert c.y >= NECK_Y + c.radius
            erx, ery = RX - c.radius + 1.0, RY - c.radius + 1.0
            assert ((c.x - CX) / erx) ** 2 + ((c.y - CY) / ery) ** 2 <= 1.08

    # 2. Highlight NPC đang chọn: đứng gần NPC -> tạo viền outline sắc nét không lỗi
    camp = next((ar for ar in areas.areas(s) if not ar.blocked and areas.people(s, ar)), None)
    assert camp is not None
    areas.enter(s, camp.index)
    a.modals.clear()
    a.pixel._sync_layout(s, snap=True)
    a.frame()
    npc = next(e for e in areas.people(s, camp) if e not in s.allies)
    a.pixel.player_x = a.pixel._actor_x[id(npc)] - 18.0
    a.frame()
    assert a.pixel.nearest is not None and a.pixel.nearest.ref is npc
    assert len(a.pixel._outline_cache) >= 1


def test_gear_only_loot_dismantle_lol_skills_and_window_maximize(tmp_path):
    """Kiểm thử loot chỉ ra trang bị/tiền, rã trang bị ra tiền ngẫu nhiên, kỹ năng LoL [J]/[Q]/[W], hấp hối & phóng lớn cửa sổ."""
    from game.gear import Weapon
    from game.loot import roll_loot

    s, a = _app(42, tmp_path)

    # 1. Loot từ mọi bảng đều chỉ ra trang bị hoặc tiền (không có vật liệu chế tạo!)
    rng = random.Random(7)
    for tid in ("human_common", "cache_rare", "cache_city", "cache_rural", "box_home"):
        for _ in range(10):
            pile = roll_loot(DATA, tid, rng)
            assert not pile.items

    # 2. Rã trang bị trong túi đồ đổi lấy số lượng tiền ngẫu nhiên
    w = Weapon.from_data(DATA, "dao_gam")
    s.inventory.append(w)
    before_scrap = s.scrap
    gain = s.dismantle_gear(len(s.inventory) - 1)
    assert gain >= 3 and s.scrap == before_scrap + gain
    assert w not in s.inventory

    # 3. Kỹ năng LoL: Đánh thường [J] (có delay), [Q] Xung Kích, [W] Hồi Máu AoE (cứu đồng đội hấp hối)
    p = next(q for q in sorted(s.zone_cells) if distance(q, s.player.pos) == 1 and s.active_actor_at(*q) is None)
    foe = s._make_enemy("scavver", *p)
    foe.last_seen_player = s.player.pos
    s.enemies.append(foe)
    guard = s._make_enemy("scavver", s.player.x, s.player.y)
    guard.companion = True
    s.allies.append(guard)
    s.make_companion(guard)
    guard.character.health = 1
    guard.dying = 4
    s.update_fov()
    a.frame()

    # [J] Đánh thường trúng địch và bật delay đánh
    hp0 = foe.character.health
    assert a.pixel.basic_attack(foe)
    assert foe.character.health < hp0 and a.pixel.cfx.atk_cd > 0.0
    assert not a.pixel.basic_attack(foe)  # Đang trong delay đánh -> không spam được!

    # [Q] Chém Xung Kích tạo sóng kiếm + cooldown
    assert a.pixel.cast_skill_q()
    assert a.pixel.cfx.q_cd > 0.0 and any(w.kind == "slash" for w in a.pixel.cfx.waves)

    # [W] Hào Quang Hồi Phục AoE: cứu đồng đội đang hấp hối & hồi máu diện rộng
    assert a.pixel.cast_skill_w()
    assert guard.dying == 0 and guard.character.health > 1
    assert a.pixel.cfx.w_cd > 0.0 and any(w.kind == "heal" for w in a.pixel.cfx.waves)

    # 4. Sự kiện phóng lớn cửa sổ không gây treo / không lỗi
    pg = a.pg
    a.handle(pg.event.Event(pg.VIDEORESIZE, w=1920, h=1080))
    a.frame()


def test_idle_run_and_environment_event_reaction_animations(tmp_path, monkeypatch):
    """Kiểm thử hoạt họa idle/walk/run 8 nhịp và phản ứng môi trường & sự kiện (mưa, chào, giật mình, reo mừng)."""
    monkeypatch.setitem(DATA.areas["areas"], "ambush_base", 0.0)
    monkeypatch.setitem(DATA.areas["areas"], "ambush_per_danger", 0.0)
    s, a = _app(42, tmp_path)
    atlas = a.pixel.atlas
    pstyle = atlas.actor_style(s, s.player)

    # 1. Toàn bộ pose mới của người (idle/walk/run/rain 8 frame, greet/cheer/startle/attack/dying 4 frame)
    for pose in ("idle", "walk", "run", "rain", "greet", "cheer", "startle", "attack", "dying"):
        for f in range(8):
            assert atlas.actor_sprite(pstyle, pose, f, 1).get_size() == (30, 44)
            assert atlas.actor_sprite(pstyle, pose, f, -1).get_size() == (30, 44)

    # 2. Tiếp cận NPC -> kích hoạt phản ứng vẫy tay chào (`greet`)
    npc_area = next(
        ar for ar in areas.areas(s)
        if not ar.blocked and any(e not in s.allies and not e.dying and not s.hostile(e) and "human" in e.tags for e in areas.people(s, ar))
    )
    areas.enter(s, npc_area.index)
    a.modals.clear()
    a.pixel._sync_layout(s, snap=True)
    a.frame()
    npc = next(e for e in areas.people(s, npc_area) if e not in s.allies and not e.dying and not s.hostile(e) and "human" in e.tags)
    nx = a.pixel._actor_x[id(npc)]
    a.pixel.player_x = nx - 30.0
    a.pixel.update(0.03)
    assert a.pixel.cfx.get(id(npc)).react_pose == "greet"

    # 3. Tung [Q] Xung Kích gần dân làng -> kích hoạt phản ứng giật mình (`startle`)
    assert a.pixel.cast_skill_q()
    assert a.pixel.cfx.get(id(npc)).react_pose == "startle"

    # 4. Thi triển [W] Hồi Máu AoE -> người chơi & đồng đội reo mừng (`cheer`)
    assert a.pixel.cast_skill_w()
    assert a.pixel.cfx.get(id(s.player)).react_pose == "cheer"

    # 5. Thời tiết mưa & ban đêm vẽ mượt với pose che mưa + hơi thở đêm
    if s.climate:
        s.climate.weather_id = "mua_rao"
        s.climate.minute = 22 * 60
    a.pixel.update(0.03)
    a.frame()


def test_instant_e_loot_no_popup_and_floating_text(tmp_path, monkeypatch):
    """Nhấn [E] loot đồ gom tất cả vào túi ngay, KHÔNG mở popup, hiện chữ bay lên chầm chậm theo thời gian thực."""
    from game.loot import Pile
    from game.gear import Weapon

    monkeypatch.setitem(DATA.areas["areas"], "ambush_base", 0.0)
    monkeypatch.setitem(DATA.areas["areas"], "ambush_per_danger", 0.0)
    s, a = _app(42, tmp_path)
    a.modals.clear()
    a.go("hub")

    # Đặt một đống đồ rơi ngay tại vị trí người chơi
    pos = s.player.pos
    wid = next(iter(DATA.weapons))
    s.piles[pos] = Pile(scrap=25, gear=[Weapon.from_data(DATA, wid)])
    scrap_before = s.scrap
    gear_before = len(s.inventory_entries())
    a.pixel.floats.clear()
    a.frame()

    # Tìm vật thể pile và bấm [E] (interact_nearest)
    pile_it = next(it for it in a.pixel.interactables if it.kind == "pile")
    a.pixel.nearest = pile_it
    assert a.pixel.interact_nearest()
    # Không mở bất kỳ popup nào!
    assert not a.modals
    # Toàn bộ tiền và trang bị đã vào túi
    assert s.scrap == scrap_before + 25
    assert len(s.inventory_entries()) >= gear_before + 1
    assert pos not in s.piles or s.piles[pos].empty
    # Có chữ nổi dạng loot bay lên chầm chậm theo thời gian thực
    loot_floats = [f for f in a.pixel.floats if f.kind == "loot"]
    assert len(loot_floats) >= 2
    y0 = loot_floats[0].wy
    for _ in range(15):
        a.pixel.update(0.05)
        a.frame()
    assert loot_floats[0].wy < y0


def test_total_war_npc_combat_guard_rush_no_pull_and_float_text(tmp_path, monkeypatch):
    """Kiểm thử hoạt họa đối kháng Total War, nhịp đánh chậm rãi, hộ vệ lao tới đánh, không hút người chơi, chữ nổi kỹ năng/sát thương."""
    monkeypatch.setitem(DATA.areas["areas"], "ambush_base", 0.0)
    monkeypatch.setitem(DATA.areas["areas"], "ambush_per_danger", 0.0)
    s, a = _app(42, tmp_path)
    atlas = a.pixel.atlas
    pstyle = atlas.actor_style(s, s.player)

    # 1. Pose đối kháng Total War mới: attack, duel, parry, hit đều vẽ đầy đủ 4 frame
    for pose in ("attack", "duel", "parry", "hit"):
        for f in range(4):
            assert atlas.actor_sprite(pstyle, pose, f, 1).get_size() == (30, 44)
            assert atlas.actor_sprite(pstyle, pose, f, -1).get_size() == (30, 44)

    # 2. Tạo hộ vệ & kẻ địch ngay trong khu hiện tại
    s.scrap = 500
    a.pixel.reset_for_state(s)
    guard = s._make_enemy("scavver", s.player.x, s.player.y)
    guard.companion = True
    s.allies.append(guard)
    s.make_companion(guard)
    foe_pos = next(
        p for p in areas.current(s).cells
        if p != s.player.pos and s.active_actor_at(*p) is None
    )
    foe = s._make_enemy("scavver", *foe_pos)
    foe.last_seen_player = s.player.pos
    s.enemies.append(foe)
    s.update_fov()
    assert areas.in_combat(s)

    a.modals.clear()
    a.go("hub")
    a.pixel.update(0.05)
    a.frame()

    # Người chơi đi lùi ra xa trận đánh -> không bị giật hút lại gần địch!
    foe_x0 = a.pixel._foe_x[id(foe)]
    far_x = max(24.0, foe_x0 - 150.0)
    a.pixel.player_x = far_x
    for _ in range(35):
        a.pixel.update(0.04)
    # Người chơi vẫn đứng yên ở xa, KHÔNG bị kéo về phía địch
    assert abs(a.pixel.player_x - far_x) < 1.0
    # Hộ vệ đã chủ động lao tới áp sát kẻ địch để giao chiến!
    gx = a.pixel._comp_x[id(guard)]
    fx = a.pixel._foe_x[id(foe)]
    assert abs(gx - fx) <= 75.0
    assert abs(gx - a.pixel.player_x) > 40.0

    # 3. Hiệu ứng va chạm Total War (đánh trúng -> stagger + hit_flash; đánh hụt -> parry + tia lửa thép)
    a.pixel.cfx.trigger_attack(id(guard), id(foe), gx, fx, True, 3, False, False, 176)
    assert a.pixel.cfx.get(id(guard)).attack_t >= 0.55
    assert a.pixel.cfx.get(id(foe)).stagger_t > 0.3
    a.pixel.cfx.trigger_attack(id(foe), id(guard), fx, gx, False, 0, False, False, 176)
    assert a.pixel.cfx.get(id(guard)).parry_t > 0.3
    assert any(w.kind == "parry" for w in a.pixel.cfx.waves)

    # 4. Chữ nổi tuyệt kỹ [Q] & [W] và hoạt họa phóng to -> thu vừa -> tan biến vẽ mượt không lỗi
    a.pixel.floats.clear()
    assert a.pixel.cast_skill_q()
    assert any(f.kind == "skill" and "XUNG KÍCH" in f.text for f in a.pixel.floats)
    assert a.pixel.cast_skill_w()
    assert any(f.kind == "skill" and "HỒI PHỤC" in f.text for f in a.pixel.floats)
    for _ in range(25):
        a.pixel.update(0.08)
        a.frame()
