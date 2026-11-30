"""Chơi game.

Chạy:
  python -m game.play                 thế giới mở, seed ngẫu nhiên (có ván đang lưu thì hỏi chơi tiếp)
  python -m game.play world 42        thế giới mở với seed 42 (cùng seed thì cùng thế giới)
  python -m game.play ruins 5         bản đồ vẽ tay trong data/maps, seed xúc xắc 5
  thêm --dev ở bất kỳ đâu             bật chế độ dev ngay từ đầu (nhân vật không chết)
  thêm --new                          bỏ qua màn "chơi tiếp", bắt đầu ván mới (ván đang lưu vẫn giữ tới khi lưu đè)
  --selftest                          kiểm tra nhanh bản đóng gói rồi thoát

Game mở một cửa sổ (pygame): giao diện chữ kiểu game quản lý, mọi thao tác bằng chuột (xem game/ui/).
Lưu/tải (xem save.py): Hệ thống → Lưu và thoát, hoặc đóng cửa sổ; lần chạy sau được hỏi chơi tiếp.
Chết (Hardcore) thì file lưu bị xóa.
"""

from __future__ import annotations

import sys

WORLD = "world"


def main(argv: list[str] | None = None) -> int:
    try:
        return _main(sys.argv[1:] if argv is None else argv)
    except Exception as exc:                 # lỗi không lường trước: ghi crash log thay vì tắt im lặng
        from game.crashlog import write_crashlog
        path = write_crashlog(exc)
        print(f"\nGame gặp lỗi và phải dừng: {type(exc).__name__}: {exc}")
        print(f"Đã ghi nhật ký lỗi: {path}" if path else "Không ghi được nhật ký lỗi.")
        print("Ván của bạn vẫn còn ở lần lưu khi thoát game gần nhất.")
        return 1


def selftest() -> int:
    """Kiểm tra nhanh bản đóng gói: nạp dữ liệu, sinh thế giới, vẽ giao diện, đi sang khu khác,
    lưu cạnh exe, tải lại, xoá."""
    from game import __version__, areas, save
    from game.data import load_game_data
    from game.world import GameState
    data = load_game_data()
    state = GameState.new_world(data, 1, name="Test")
    path = save.SAVE_DIR / "selftest.sav"
    ok_ui = True
    try:
        from game.ui.app import App
        app = App(state, save_path=path, headless=True, size=(1280, 760))
        app.frame()
        target = next(a for a in areas.areas(state) if not a.blocked and a.index != areas.current(state).index)
        areas.enter(state, target.index)
        for view in ("char", "inv", "craft", "health", "family", "biz", "settle", "team", "quests", "news", "map", "system"):
            app.go(view)
            app.frame()
        app.pg.quit()
    except Exception as e:                    # thiếu pygame hay phông chữ trong bản exe
        print(f"giao diện lỗi: {type(e).__name__}: {e}")
        ok_ui = False
    save.save_game(state, path)
    back = save.load_game(path, data)
    save.delete_save(path)
    ok = back.player.pos == state.player.pos and back.turn == state.turn
    good = ok and ok_ui
    msg = (f"selftest {'OK' if good else 'LỖI'} (phiên bản {__version__}): lưu tại {path}, "
           f"{len(data.items)} vật phẩm, vùng {state.region['name']}, giao diện {'OK' if ok_ui else 'LỖI'}")
    print(msg)
    from game.paths import app_dir, frozen
    if frozen():                              # bản exe không có cửa sổ dòng lệnh: ghi ra file cạnh exe
        try:
            (app_dir() / "selftest.txt").write_text(msg + "\n", encoding="utf-8")
        except OSError:
            pass
    return 0 if good else 1


def _main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return selftest()
    dev = "--dev" in argv
    new = "--new" in argv
    args = [a for a in argv if not a.startswith("--")]
    map_id = args[0] if args else WORLD
    seed = int(args[1]) if len(args) > 1 else None
    from game import crashlog
    from game.data import load_game_data
    from game.ui.app import App
    data = load_game_data()
    state = None
    if map_id != WORLD:                      # bản đồ vẽ tay: vào thẳng, không tạo nhân vật
        import random
        from game.world import GameState
        state = GameState.load(data, map_id, random.Random(seed))
    app = App(state, dev=dev, data=data, new=new)
    if state is None and seed is not None and app.start is not None:
        app.start.seed = seed
    try:
        result = app.run()
    except KeyboardInterrupt:
        st = app.state
        if st is not None and not st.game_over:
            st.save_path = app.try_save()
        result = st
    finally:
        app.pg.quit()
    crashlog.CURRENT_STATE = None
    if result is None:
        print("Đã thoát.")
        return 0
    if not result.player.active:
        print(f"{result.player.character.name} đã chết: {result.death_cause or 'không rõ'}.")
    if getattr(result, "save_path", ""):
        print(f"Đã lưu ván: {result.save_path} (chạy lại game để chơi tiếp)")
    if getattr(result, "morgue_path", ""):
        print(f"Bia mộ: {result.morgue_path}")
    if result.world:
        print(f"Seed thế giới: {result.world.seed} (chơi lại: python -m game.play world {result.world.seed})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
