"""Cửa sổ game kiểu Football Manager: thanh trên (ngày giờ, nút cho thời gian trôi), menu bên
trái, nội dung ở giữa, thẻ nhân vật bên phải, nhật ký ở dưới. Mọi thao tác bằng chuột.

Vòng lặp:
- Mỗi khung hình, màn đang mở (`screens.SCREENS[tên]`) dựng một `Page` từ GameState, rồi
  vẽ ra; nút nào vẽ thì ghi lại vùng bấm.
- Bấm chuột trúng nút nào thì chạy hàm của nút đó (`App.act`), xong thì xem trạng thái game
  có gì cần hỏi người chơi (sự kiện, bị bắt, mua bán, người muốn đi theo...) để mở cửa sổ nổi.
- Esc đóng cửa sổ nổi hoặc về màn Khu vực. Lăn chuột để cuộn. Đóng cửa sổ (dấu X) là lưu
  rồi thoát như "Lưu và thoát".

`App(headless=True)` chạy không cần màn hình (SDL dummy) để test: `frame()` vẽ một khung,
`click_label(chữ)` bấm nút có chữ đó.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Callable

from game.ui.widgets import THEME, Canvas, Page

TOP_H, NAV_W, SIDE_W, LOG_H = 64, 200, 300, 148
MIN_W, MIN_H = 1100, 680


class App:
    def __init__(self, state=None, save_path=None, dev: bool = False, size: tuple[int, int] | None = None,
                 headless: bool = False, data=None, new: bool = False, settings_path=None):
        if headless:
            os.environ["SDL_VIDEODRIVER"] = "dummy"
        import pygame
        self.pg = pygame
        pygame.display.init()
        pygame.font.init()
        pygame.key.set_repeat(350, 40)
        self.headless = headless
        from game.paths import settings_path as default_settings_path
        from game.ui.settings import DisplaySettings
        self.settings_path = Path(settings_path) if settings_path is not None else default_settings_path()
        self.settings = DisplaySettings() if (headless and settings_path is None) else DisplaySettings.load(self.settings_path)
        self._explicit_size = size
        self._display_info = pygame.display.Info()
        self.screen = self._open_display(size)
        pygame.display.set_caption("Việt Nam 1858–1975 · Kingdom Pixel RPG")
        self.cv = Canvas(pygame, self.screen)
        from game.ui.pixel_world import PixelWorld
        self.pixel = PixelWorld(self)
        self._veil_cache: tuple[int, int, object] | None = None
        self._measure_surf = None
        self._focused = True
        self._last_input = time.monotonic()
        self.fps_now = float(self.settings.fps_limit)
        self.frame_ms = 0.0
        from game import save as saves
        self.save_path = Path(save_path or saves.default_path())
        self.state = state
        self.data = data or (state.data if state is not None else None)
        self.dev = dev
        self.view = "hub"
        self.params: dict = {}
        self.modals: list[Callable] = []
        self.values: dict[str, str] = {}      # ô gõ chữ
        self.focus = ""
        self.scroll: dict[str, int] = {}
        self.log_scroll = 0
        self.task = None                       # việc chạy nhiều khung hình (Sống qua ngày)
        self.running = True
        self.result = None
        self.start = None                      # màn tạo nhân vật (start.py) khi chưa có ván
        self.toast = ""
        self.toast_until = 0.0
        if state is None:
            from game.ui import start
            self.start = start.Flow(self, new=new)
        else:
            self.begin(state)

    # --- hiển thị & giới hạn FPS ------------------------------------------------------------

    def _open_display(self, size: tuple[int, int] | None = None):
        pg = self.pg
        if size is None:
            size = self.settings.resolve_size(self._display_info.current_w, self._display_info.current_h, MIN_W, MIN_H)
        if self.headless:
            return pg.display.set_mode(size, 0)
        flags = pg.FULLSCREEN if self.settings.window_mode == "fullscreen" else pg.RESIZABLE
        vsync = 1 if self.settings.vsync else 0
        try:
            return pg.display.set_mode(size, flags, vsync=vsync)
        except (pg.error, TypeError):
            return pg.display.set_mode(size, flags)

    def apply_display(self, save: bool = True, resize: bool = False) -> None:
        """Áp dụng cấu hình FPS / VSync / độ phân giải và lưu ra settings.json."""
        self.settings.sanitize()
        if save and (not self.headless or self.settings_path is not None):
            if not self.headless:
                self.settings.save(self.settings_path)
        if resize and not self.headless:
            self.screen = self._open_display(None)
            self.cv.surface = self.screen
            self._veil_cache = None

    def target_fps(self) -> int:
        """Trần FPS hiện tại: luôn khóa cứng (30/60), tự hạ 15 FPS khi ẩn cửa sổ hoặc đứng yên ở menu."""
        cap = int(self.settings.fps_limit)
        if not self._focused and self.settings.bg_throttle:
            return 15
        if (self.start is not None or self.view != "hub") and self.task is None:
            if time.monotonic() - self._last_input > 0.5:
                return min(30, cap)
        return cap

    # --- trạng thái ------------------------------------------------------------------------

    def begin(self, state) -> None:
        """Bắt đầu chơi một ván (mới hoặc vừa tải)."""
        from game import crashlog
        self.state = state
        self.data = state.data
        self.start = None
        crashlog.CURRENT_STATE = state
        if self.dev:
            state.set_dev_mode(True)
        state.save_path = ""
        self.view = "hub"
        self.pixel.reset_for_state(state)
        self.after()

    def go(self, view: str, **params) -> None:
        self.view = view
        self.params = params
        self.focus = ""

    def modal(self, builder: Callable) -> None:
        """Mở cửa sổ nổi. `builder(app)` trả về Page, được gọi lại mỗi khung hình."""
        self.modals.append(builder)

    def close_modal(self) -> None:
        if self.modals:
            self.modals.pop()

    def say(self, text: str) -> None:
        """Dòng nhắc ngắn hiện vài giây ở thanh trên."""
        self.toast, self.toast_until = text, time.monotonic() + 3.5

    def act(self, fn: Callable) -> Callable:
        """Bọc một hàm làm nút: chạy xong thì xem có gì cần hỏi người chơi."""
        def run():
            fn()
            if self.state is not None:
                self.after()
        return run

    def after(self) -> None:
        """Sau mỗi việc: mở cửa sổ hỏi khi game đang chờ người chơi trả lời."""
        from game.ui import modals
        modals.check(self)

    # --- vòng lặp --------------------------------------------------------------------------

    def run(self):
        pg = self.pg
        clock = pg.time.Clock()
        while self.running:
            dt = min(0.05, clock.tick(self.target_fps()) / 1000.0)
            t0 = time.perf_counter()
            for ev in pg.event.get():
                self.handle(ev)
            if not self.running:
                break
            if self.task is not None:
                self._tick_task()
            if self.state is not None:
                self.pixel.update(dt)
            self.frame()
            pg.display.flip()
            ms = (time.perf_counter() - t0) * 1000.0
            self.frame_ms = self.frame_ms * 0.85 + ms * 0.15
            fps = clock.get_fps()
            if fps > 0:
                self.fps_now = fps
        return self.result

    def _tick_task(self) -> None:
        try:
            next(self.task)
        except StopIteration:
            self.task = None
            if self.state is not None:
                self.after()

    def handle(self, ev) -> None:
        pg = self.pg
        if ev.type == pg.QUIT:
            self.quit_window()
        elif ev.type in (getattr(pg, "WINDOWFOCUSLOST", -1), getattr(pg, "WINDOWMINIMIZED", -1)):
            self._focused = False
        elif ev.type in (getattr(pg, "WINDOWFOCUSGAINED", -1), getattr(pg, "WINDOWRESTORED", -1)):
            self._focused = True
            self._last_input = time.monotonic()
        elif ev.type == pg.VIDEORESIZE and not self.headless:
            w, h = max(MIN_W, ev.w), max(MIN_H, ev.h)
            vsync = 1 if self.settings.vsync else 0
            try:
                self.screen = pg.display.set_mode((w, h), pg.RESIZABLE, vsync=vsync)
            except (pg.error, TypeError):
                self.screen = pg.display.set_mode((w, h), pg.RESIZABLE)
            self.cv.surface = self.screen
            self._veil_cache = None
            self._last_input = time.monotonic()
        elif ev.type == pg.MOUSEBUTTONDOWN and ev.button == 1:
            self._last_input = time.monotonic()
            if self.task is not None and hasattr(self.task, "cancel"):
                self.task.cancel()
                return
            self.click(ev.pos)
        elif ev.type == pg.MOUSEWHEEL:
            self._last_input = time.monotonic()
            self.wheel(ev.y)
        elif ev.type == pg.MOUSEMOTION:
            self._last_input = time.monotonic()
        elif ev.type == pg.TEXTINPUT and self.focus:
            self._last_input = time.monotonic()
            v = self.values.get(self.focus, "")
            if len(v) < 24:
                self.values[self.focus] = v + ev.text
        elif ev.type == pg.KEYDOWN:
            self._last_input = time.monotonic()
            self.key(ev)

    def key(self, ev) -> None:
        pg = self.pg
        if self.task is not None and hasattr(self.task, "cancel"):
            self.task.cancel()
            return
        if self.focus and ev.key == pg.K_BACKSPACE:
            self.values[self.focus] = self.values.get(self.focus, "")[:-1]
            return
        if ev.key in (pg.K_RETURN, pg.K_KP_ENTER):
            page = self._modal_page() if self.modals else None
            if page is not None and page.default is not None:
                page.default()
            elif self.start is not None:
                self.start.enter()
            return
        if ev.key == pg.K_ESCAPE:
            if self.focus:
                self.focus = ""
            elif self.modals:
                page = self._modal_page()
                if page is None or page.closable:
                    self.close_modal()
            elif self.start is not None:
                self.start.back()
            elif self.view != "hub":
                self.go("hub")
            return
        if ev.key in (pg.K_PAGEUP, pg.K_PAGEDOWN):
            self.wheel(5 if ev.key == pg.K_PAGEUP else -5)
            return
        if self.state is not None and self.view == "hub" and not self.modals and not self.focus:
            if ev.key in (pg.K_e, pg.K_SPACE):
                self.pixel.interact_nearest()
            elif ev.key == pg.K_TAB:
                self.pixel.toggle_cinematic()

    def wheel(self, dy: int) -> None:
        mx, my = self.pg.mouse.get_pos()
        if not self.modals and self.state is not None and self._log_rect().collidepoint(mx, my):
            self.log_scroll = max(0, self.log_scroll + dy * 2)
            return
        key = self._scroll_key()
        self.scroll[key] = max(0, self.scroll.get(key, 0) - dy * 40)

    def _scroll_key(self) -> str:
        if self.modals:
            return f"modal:{len(self.modals)}:{getattr(self.modals[-1], '__name__', '')}"
        if self.start is not None:
            return f"start:{self.start.step}"
        return f"view:{self.view}:{sorted(self.params.items())}"

    def click(self, pos) -> None:
        for r, act, _ in reversed(self.cv.hits):
            if r.collidepoint(pos):
                act()
                return
        if self.state is not None and self.view == "hub" and not self.modals:
            if self.pixel.click_viewport(pos):
                return
        if self.focus:
            self.focus = ""

    def click_label(self, label: str, nth: int = 0) -> bool:
        """Test: bấm nút có chữ `label` (khung hình phải đã vẽ). True nếu tìm thấy."""
        found = [act for r, act, text in self._labels if text == label]
        if len(found) <= nth:
            return False
        found[nth]()
        self.frame()
        return True

    def labels(self) -> list[str]:
        return [t for _, _, t in self._labels]

    def quit_window(self) -> None:
        """Bấm dấu X của cửa sổ: lưu rồi thoát (ván chưa kết thúc)."""
        st = self.state
        if st is not None and not st.game_over:
            st.save_path = self.try_save()
        self.result = st
        self.running = False

    def try_save(self) -> str:
        from game import save as saves
        try:
            return str(saves.save_game(self.state, self.save_path))
        except OSError as e:
            self.state.log(f"Không lưu được: {e}")
            return ""

    # --- vẽ --------------------------------------------------------------------------------

    def frame(self) -> None:
        pg = self.pg
        cv = self.cv
        cv.surface = self.screen
        cv.hits = []
        cv.inputs = []
        self._labels = []
        cv.mouse = pg.mouse.get_pos() if not self.headless else (-1, -1)
        W, H = self.screen.get_size()
        self.screen.fill(THEME["bg"])
        if self.start is not None:
            page = self.start.page()
            self._draw_page(page, pg.Rect(0, 0, W, H), full=True)
        else:
            from game.ui import screens
            self._draw_top(W)
            self._draw_nav(H)
            self._draw_side(W, H)
            content = self._content_rect()
            if self.view == "hub":
                vh = int(content.h * 0.76) if self.pixel.cinematic else min(244, max(196, int(content.h * 0.44)))
                vrect = pg.Rect(content.x, content.y, content.w, vh)
                drect = pg.Rect(content.x, content.y + vh, content.w, max(60, content.h - vh))
                self.pixel.draw(vrect, cv)
                page = screens.build(self, self.view)
                self._draw_page(page, drect, compact=True)
            else:
                page = screens.build(self, self.view)
                self._draw_page(page, content)
            self._draw_log(W, H)
        if self.modals:
            self._draw_modal(W, H)
        self._collect_labels()

    def _collect_labels(self) -> None:
        """Ghi lại chữ của mọi nút vừa vẽ (cho test và phím tắt)."""
        self._labels = list(self.cv.hits)

    def _content_rect(self):
        W, H = self.screen.get_size()
        return self.pg.Rect(NAV_W, TOP_H, W - NAV_W - SIDE_W, H - TOP_H - LOG_H)

    def _log_rect(self):
        W, H = self.screen.get_size()
        return self.pg.Rect(NAV_W, H - LOG_H, W - NAV_W - SIDE_W, LOG_H)

    def _draw_page(self, page: Page, rect, full: bool = False, compact: bool = False) -> None:
        pg, cv = self.pg, self.cv
        pad = 28 if full else (14 if compact else 22)
        top_pad = 30 if full else (6 if compact else 14)
        inner = pg.Rect(rect.x + pad, rect.y + top_pad, rect.w - 2 * pad, rect.h - top_pad - 6)
        if full:
            inner = pg.Rect(rect.centerx - min(900, rect.w - 80) // 2, rect.y + 30, min(900, rect.w - 80), rect.h - 50)
        y = inner.y
        if not compact:
            cv.text(page.title, inner.x, y, "title", 24, True)
            y += cv.line_h(24) + 2
            if page.subtitle:
                for line in cv.wrap(page.subtitle, inner.w, 14):
                    cv.text(line, inner.x, y, "muted", 14)
                    y += cv.line_h(14)
            y += 8
        body = pg.Rect(inner.x - 4, y, inner.w + 8, max(20, inner.bottom - y))
        key = self._scroll_key()
        off = self.scroll.get(key, 0)
        cv.clip = body
        self.screen.set_clip(body)
        cy = y - off
        for b in page.blocks:
            cy += b.draw(cv, inner.x, cy, inner.w)
        self.screen.set_clip(None)
        cv.clip = None
        total = cy + off - y
        limit = max(0, total - body.h + 10)
        if off > limit:
            self.scroll[key] = limit
        if total > body.h:
            frac = body.h / total
            bh = max(30, int(body.h * frac))
            by = body.y + int((body.h - bh) * (off / limit if limit else 0))
            cv.rect(pg.Rect(body.right - 4, by, 4, bh), "panel3", 2)

    def _draw_modal(self, W: int, H: int) -> None:
        pg, cv = self.pg, self.cv
        page = self._modal_page()
        if page is None:
            self.close_modal()
            return
        cv.hits = []                       # chỉ bấm được trong cửa sổ nổi
        if self._veil_cache is None or self._veil_cache[0] != W or self._veil_cache[1] != H:
            veil = pg.Surface((W, H), pg.SRCALPHA)
            veil.fill((*THEME["overlay"], 170))
            self._veil_cache = (W, H, veil)
        self.screen.blit(self._veil_cache[2], (0, 0))
        w = min(page.width or 720, W - 80)
        h = min(H - 80, max(260, self._measure(page, w - 48) + 110))
        r = pg.Rect((W - w) // 2, (H - h) // 2, w, h)
        cv.rect(r.inflate(2, 2), "accent", 10)
        cv.rect(r, "panel", 10)
        cv.rect(pg.Rect(r.x, r.y, r.w, 50), "top2", 10)
        cv.rect(pg.Rect(r.x, r.y + 40, r.w, 10), "top2")
        cv.text(page.title, r.x + 22, r.y + 12, "title", 20, True)
        if page.closable:
            from game.ui.widgets import Btn
            Btn("✕", self.close_modal, kind="ghost").draw(cv, r.right - 44, r.y + 10, 32, 30)
        body = pg.Rect(r.x + 20, r.y + 58, r.w - 40, r.h - 70)
        self._draw_body(page, body)

    def _modal_page(self) -> Page | None:
        if not self.modals:
            return None
        try:
            return self.modals[-1](self)
        except _Closed:
            self.close_modal()
            return self._modal_page()

    def _measure(self, page: Page, w: int) -> int:
        """Chiều cao nội dung trang (vẽ thử ra một mặt giấy tạm tái sử dụng)."""
        pg = self.pg
        cv = self.cv
        saved = (cv.surface, cv.hits, cv.inputs)
        mw = max(1, w)
        if self._measure_surf is None or self._measure_surf.get_width() < mw:
            self._measure_surf = pg.Surface((mw, 10))
        cv.surface = self._measure_surf
        cv.hits, cv.inputs = [], []
        h = (len(page.subtitle and cv.wrap(page.subtitle, w, 14)) * cv.line_h(14) + 6) if page.subtitle else 0
        for b in page.blocks:
            h += b.draw(cv, 0, h, w)
        cv.surface, cv.hits, cv.inputs = saved
        return h

    def _draw_body(self, page: Page, body) -> None:
        pg, cv = self.pg, self.cv
        y = body.y
        if page.subtitle:
            for line in cv.wrap(page.subtitle, body.w, 14):
                cv.text(line, body.x, y, "muted", 14)
                y += cv.line_h(14)
            y += 6
        area = pg.Rect(body.x - 4, y, body.w + 8, body.bottom - y)
        key = self._scroll_key()
        off = self.scroll.get(key, 0)
        cv.clip = area
        self.screen.set_clip(area)
        cy = y - off
        for b in page.blocks:
            cy += b.draw(cv, body.x, cy, body.w)
        self.screen.set_clip(None)
        cv.clip = None
        total = cy + off - y
        limit = max(0, total - area.h + 10)
        if off > limit:
            self.scroll[key] = limit

    # thanh trên, menu trái, thẻ bên phải, nhật ký: xem panels.py
    def _draw_top(self, W: int) -> None:
        from game.ui import panels
        panels.top(self, W)

    def _draw_nav(self, H: int) -> None:
        from game.ui import panels
        panels.nav(self, H)

    def _draw_side(self, W: int, H: int) -> None:
        from game.ui import panels
        panels.side(self, W, H)

    def _draw_log(self, W: int, H: int) -> None:
        from game.ui import panels
        panels.log(self, self._log_rect())


class _Closed(Exception):
    """builder của cửa sổ nổi ném ra khi không còn gì để hỏi: tự đóng."""


Closed = _Closed
