"""Bộ kiểm thử toàn diện cho VN-G-5875 Reigns Edition (dữ liệu, logic lõi, giao diện, lưu/tải & selftest)."""

from __future__ import annotations

from game.play import selftest
from game.reigns_data import load_reigns_data
from game.reigns_engine import PILLAR_IDS, ReignsState
from game.ui.portraits import PORTRAIT_THEMES
from game.ui.reigns_app import ReignsApp
from game.ui.settings import DisplaySettings


def test_data_loads_handcrafted_famous_and_history_cards():
    data = load_reigns_data()
    assert len(data.eras) == 4
    assert [p.id for p in data.pillars] == list(PILLAR_IDS)
    assert len(data.endings) == 9
    assert len(data.cards) >= 60

    # Có cả thẻ viết tay, thẻ danh nhân tổng hợp từ famous.json và thẻ mốc sử kiện từ history.json
    assert any(c.id.startswith("famous_") for c in data.cards)
    assert any(c.id.startswith("hist_") for c in data.cards)
    assert "da_nang_1858" in data.cards_by_id

    for c in data.cards:
        assert c.portrait in PORTRAIT_THEMES
        assert c.left.label and c.right.label
        assert c.text and c.speaker


def test_engine_swipe_preview_endings_successor_and_save(tmp_path):
    data = load_reigns_data()
    st = ReignsState(data, seed=42)
    assert st.year == 1858
    assert st.era.id == "nguyen"
    assert all(st.pillars[p] == 50 for p in PILLAR_IDS)

    dots = st.preview_dots("left")
    assert set(dots.keys()) == set(PILLAR_IDS)
    assert all(v in (0, 1, 2) for v in dots.values())

    res = st.swipe("left")
    assert st.turn == 1
    assert st.year >= 1860
    assert res.side == "left"

    # Kiểm tra kết cục khi trụ cột chạm 0 hoặc 100
    for pid in PILLAR_IDS:
        s_low = ReignsState(data, seed=7)
        s_low.pillars[pid] = 0
        assert s_low._check_ending().id == f"{pid}_low"

        s_high = ReignsState(data, seed=7)
        s_high.pillars[pid] = 100
        assert s_high._check_ending().id == f"{pid}_high"

    # Kiểm tra kết cục chiến thắng năm 1975
    s_win = ReignsState(data, seed=7)
    s_win.year = 1975
    assert s_win._check_ending().id == "victory_1975"

    # Chạy tới khi kết thúc 1 triều đại -> ghi Biên Niên Sử & đón Người Kế Nhiệm
    for _ in range(80):
        if st.game_over:
            break
        st.swipe("left" if st.turn % 2 == 0 else "right")
    assert st.game_over and st.ending is not None
    assert len(st.chronicle) == 1
    assert st.ending.id in st.unlocked_endings

    save_p = tmp_path / "reigns_save.json"
    assert st.save(save_p)
    loaded = ReignsState.load(save_p, data)
    assert loaded is not None
    assert loaded.reign_number == st.reign_number
    assert loaded.ending is not None and loaded.ending.id == st.ending.id
    assert loaded.unlocked_endings == st.unlocked_endings

    loaded.next_successor()
    assert not loaded.game_over
    assert loaded.reign_number == st.reign_number + 1
    assert loaded.current_card is not None
    assert all(loaded.pillars[p] == 50 for p in PILLAR_IDS)


def test_ui_screens_portraits_drag_keyboard_and_settings(tmp_path):
    data = load_reigns_data()
    st = ReignsState(data, seed=99)
    app = ReignsApp(
        state=st,
        data=data,
        save_path=tmp_path / "save.json",
        headless=True,
        size=(1120, 760),
        start_screen="title",
    )
    try:
        # 1. Toàn bộ 14 chân dung nhân vật vẽ sắc nét không lỗi
        for kind in PORTRAIT_THEMES:
            assert app.portraits.get(kind, 180).get_size() == (180, 180)

        # 2. Màn hình chính -> bấm Bắt đầu mới -> màn chơi
        app.frame()
        assert app.click_label("Bắt đầu mới")
        assert app.view == "play"
        app.frame()

        # 3. Kéo thẻ bằng chuột sang trái & thả để lật thẻ
        card_center = app._card_rect.center
        pg = app.pg
        app.handle_event(pg.event.Event(pg.MOUSEBUTTONDOWN, pos=card_center, button=1))
        app.handle_event(pg.event.Event(pg.MOUSEMOTION, pos=(card_center[0] - 130, card_center[1])))
        app.handle_event(pg.event.Event(pg.MOUSEBUTTONUP, pos=(card_center[0] - 130, card_center[1]), button=1))
        for _ in range(20):
            app.update(0.04)
            app.frame()
        assert app.state.turn == 1

        # 4. Dùng phím mũi tên phải để chọn
        app.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_RIGHT))
        for _ in range(20):
            app.update(0.04)
            app.frame()
        assert app.state.turn == 2

        # 5. Mở Biên Niên Sử & Cài đặt
        assert app.click_label("Biên Niên Sử")
        assert app.view == "chronicle"
        app.frame()
        assert app.click_label("Đóng")
        assert app.view == "play"

        app.open_overlay("settings")
        app.frame()
        assert app.click_label("opt:Giới hạn FPS")
        assert app.settings.fps_limit == 30
        assert app.click_label("Đóng")
        assert app.view == "play"

        # 6. Màn hình kết thúc & đón Người Kế Nhiệm
        app.state.ending = data.endings["victory_1975"]
        app.state.current_card = None
        app.frame()
        assert app.click_label("Kế nhiệm")
        assert not app.state.game_over
        assert app.state.reign_number == 2
        app.frame()
    finally:
        app.pg.quit()


def test_display_settings_roundtrip(tmp_path):
    p = tmp_path / "settings.json"
    cfg = DisplaySettings(fps_limit=30, show_backdrop=False, show_fps=True)
    assert cfg.save(p)
    loaded = DisplaySettings.load(p)
    assert loaded.fps_limit == 30 and not loaded.show_backdrop and loaded.show_fps


def test_cli_selftest():
    assert selftest() == 0
