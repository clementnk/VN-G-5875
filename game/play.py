"""Điểm vào chính của VN-G-5875 (Reigns: Việt Nam 1858–1975).

Chạy:
  python -m game.play              mở cửa sổ game Reigns
  python -m game.play 42           bắt đầu với seed 42
  python -m game.play --new        bỏ qua ván lưu cũ, chơi ván mới
  python -m game.play --selftest   kiểm tra nhanh bản đóng gói rồi thoát
"""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    try:
        return _main(sys.argv[1:] if argv is None else argv)
    except Exception as exc:
        from game.crashlog import write_crashlog
        path = write_crashlog(exc)
        print(f"\nGame gặp lỗi và phải dừng: {type(exc).__name__}: {exc}")
        print(f"Đã ghi nhật ký lỗi: {path}" if path else "Không ghi được nhật ký lỗi.")
        return 1


def selftest() -> int:
    """Kiểm tra nhanh bản đóng gói: nạp bộ thẻ bài, vẽ mọi màn hình, lật thẻ, lưu & tải lại."""
    from game import __version__
    from game.paths import app_dir, frozen, save_dir
    from game.reigns_data import load_reigns_data
    from game.reigns_engine import ReignsState
    from game.ui.reigns_app import ReignsApp

    data = load_reigns_data()
    state = ReignsState(data, seed=42)
    tmp_save = save_dir() / "selftest_reigns.json"
    ok_ui = True
    try:
        app = ReignsApp(state=state, data=data, save_path=tmp_save, headless=True, size=(1120, 760), start_screen="title")
        app.frame()
        app.view = "play"
        app.frame()
        app.trigger_swipe("left")
        for _ in range(15):
            app.update(0.04)
            app.frame()
        app.open_overlay("chronicle")
        app.frame()
        app.open_overlay("settings")
        app.frame()
        app.pg.quit()
    except Exception as exc:
        print(f"giao diện lỗi: {type(exc).__name__}: {exc}")
        ok_ui = False

    state.save(tmp_save)
    loaded = ReignsState.load(tmp_save, data)
    try:
        tmp_save.unlink(missing_ok=True)
    except OSError:
        pass
    ok_save = loaded is not None and loaded.turn == state.turn and loaded.year == state.year
    good = ok_ui and ok_save and len(data.cards) >= 50
    msg = (
        f"selftest {'OK' if good else 'LỖI'} (phiên bản {__version__}): "
        f"{len(data.cards)} thẻ bài, {len(data.eras)} kỷ nguyên, "
        f"{len(data.endings)} kết cục, giao diện {'OK' if ok_ui else 'LỖI'}"
    )
    print(msg)
    if frozen():
        try:
            (app_dir() / "selftest.txt").write_text(msg + "\n", encoding="utf-8")
        except OSError:
            pass
    return 0 if good else 1


def _main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return selftest()
    new_game = "--new" in argv
    args = [a for a in argv if not a.startswith("--")]
    seed = int(args[0]) if args and args[0].isdigit() else None

    from game import crashlog
    from game.reigns_data import load_reigns_data
    from game.reigns_engine import ReignsState
    from game.ui.reigns_app import ReignsApp

    data = load_reigns_data()
    init_state = ReignsState(data, seed=seed) if (new_game or seed is not None) else None
    app = ReignsApp(
        state=init_state,
        data=data,
        start_screen="play" if init_state is not None else "title",
    )
    try:
        app.run()
    except KeyboardInterrupt:
        app.state.save(app.save_path)
    finally:
        app.pg.quit()
        crashlog.CURRENT_STATE = None
    return 0


if __name__ == "__main__":
    sys.exit(main())
