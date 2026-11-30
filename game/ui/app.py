"""Cửa sổ game toàn màn hình phong cách Kingdom Two Crowns (pygame-ce, khóa 30/60 FPS).

- Xử lý phím di chuyển `A`/`D`/`←`/`→`/`Shift` trực tiếp qua KEYDOWN/KEYUP + scancode (hoạt động
  ổn định ngay cả khi bật bộ gõ tiếng Việt Unikey/EVKey; tự tắt SDL text input ngoài ô nhập tên).
- Toàn màn hình là thế giới pixel đi ngang (`pixel_world.py`); 5 ngăn kéo gọn (`bag`, `camp`,
  `world`, `map`, `system`) phủ giữa màn hình và tự đóng bằng `Esc` / `×` / bấm ra ngoài.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Callable

from game.ui.widgets import THEME, Btn, Canvas, Page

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
        self._display_info = pygame.display.Info()
        self.screen = self._open_display(size)
        pygame.display.set_caption("Việt Nam 1858–1975 · Kingdom Pixel RPG")
        self.cv = Canvas(pygame, self.screen)
        from game.ui.pixel_world import PixelWorld
        self.pixel = PixelWorld(self)
        self._veil_cache: tuple[int, int, object] | None = None
        self._bg_banner_cache: tuple[int, int, object] | None = None
        self._measure_surf = None
        self._drawer_rect = None
        self._focused = True
        self._last_input = time.monotonic()
        self._held_keys: set[str] = set()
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
        self.values: dict[str, str] = {}
        self.focus = ""
        self.scroll: dict[str, int] = {}
        self.task = None
        self.running = True
        self.result = None
        self.start = None
        self.toast = ""
        self.toast_until = 0.0
        self._sync_text_input()
        if state is None:
            from game.ui import start
            self.start = start.Flow(self, new=new)
        else:
            self.begin(state)

    # --- hiển thị, bàn phím & khóa FPS ------------------------------------------------------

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

    def _sync_text_input(self) -> None:
        """Chỉ bật SDL text input khi đang gõ tên để Unikey/IME không nuốt phím A/D khi chơi."""
        pg = self.pg
        if self.headless:
            return
        try:
            if self.focus:
                pg.key.start_text_input()
            else:
                pg.key.stop_text_input()
        except Exception:
            pass

    def set_focus(self, key: str) -> None:
        self.focus = key
        if key:
            self._held_keys.clear()
        self._sync_text_input()

    def apply_display(self, save: bool = True, resize: bool = False) -> None:
        self.settings.sanitize()
        if save and not self.headless:
            self.settings.save(self.settings_path)
        if resize and not self.headless:
            self.screen = self._open_display(None)
            self.cv.surface = self.screen
            self._veil_cache = None
            self._bg_banner_cache = None

    def target_fps(self) -> int:
        cap = int(self.settings.fps_limit)
        if not self._focused and self.settings.bg_throttle:
            return 15
        if (self.start is not None or self.view != "hub") and self.task is None:
            if time.monotonic() - self._last_input > 0.5:
                return min(30, cap)
        return cap

    def _move_tag(self, ev) -> str:
        """Nhận diện phím đi trái/phải/chạy bằng cả key lẫn scancode (chống lỗi Unikey/layout)."""
        pg = self.pg
        k = getattr(ev, "key", 0)
        sc = getattr(ev, "scancode", 0)
        if k in (pg.K_a, pg.K_LEFT) or sc in (getattr(pg, "KSCAN_A", -1), getattr(pg, "KSCAN_LEFT", -1)):
            return "left"
        if k in (pg.K_d, pg.K_RIGHT) or sc in (getattr(pg, "KSCAN_D", -1), getattr(pg, "KSCAN_RIGHT", -1)):
            return "right"
        if k in (pg.K_LSHIFT, pg.K_RSHIFT):
            return "shift"
        return ""

    # --- trạng thái ------------------------------------------------------------------------

    def begin(self, state) -> None:
        from game import crashlog
        self.state = state
        self.data = state.data
        self.start = None
        self.set_focus("")                # Xóa focus ô nhập tên ngay khi vào game để A/D hoạt động liền!
        self._held_keys.clear()
        crashlog.CURRENT_STATE = state
        if self.dev:
            state.set_dev_mode(True)
        state.save_path = ""
        self.view = "hub"
        self.params = {}
        self.pixel.reset_for_state(state)
        self.after()

    def go(self, view: str, **params) -> None:
        from game.ui import screens
        v, p = screens.resolve(view, params)
        self.view = v
        self.params = p
        self.set_focus("")
        if v != "hub":
            self._held_keys.clear()

    def toggle_drawer(self, view: str) -> None:
        self.go("hub" if self.view == view else view)

    def modal(self, builder: Callable) -> None:
        self._held_keys.clear()
        self.modals.append(builder)

    def close_modal(self) -> None:
        if self.modals:
            self.modals.pop()

    def say(self, text: str) -> None:
        self.toast, self.toast_until = text, time.monotonic() + 3.5

    def act(self, fn: Callable) -> Callable:
        def run():
            fn()
            if self.state is not None:
                self.after()
        return run

    def after(self) -> None:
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
            self._held_keys.clear()
        elif ev.type in (getattr(pg, "WINDOWFOCUSGAINED", -1), getattr(pg, "WINDOWRESTORED", -1)):
            self._focused = True
            self._last_input = time.monotonic()
            self._sync_text_input()
        elif ev.type == pg.VIDEORESIZE and not self.headless:
            w, h = max(MIN_W, ev.w), max(MIN_H, ev.h)
            vsync = 1 if self.settings.vsync else 0
            try:
                self.screen = pg.display.set_mode((w, h), pg.RESIZABLE, vsync=vsync)
            except (pg.error, TypeError):
                self.screen = pg.display.set_mode((w, h), pg.RESIZABLE)
            self.cv.surface = self.screen
            self._veil_cache = None
            self._bg_banner_cache = None
            self._last_input = time.monotonic()
        elif ev.type == pg.MOUSEBUTTONDOWN and ev.button in (1, 3):
            self._last_input = time.monotonic()
            if self.task is not None and hasattr(self.task, "cancel"):
                self.task.cancel()
                return
            self.click(ev.pos, ev.button)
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
            tag = self._move_tag(ev)
            if tag and not self.focus:
                self._held_keys.add(tag)
            self.key(ev)
        elif ev.type == pg.KEYUP:
            tag = self._move_tag(ev)
            if tag:
                self._held_keys.discard(tag)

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
                self.set_focus("")
            elif self.modals:
                page = self._modal_page()
                if page is None or page.closable:
                    self.close_modal()
            elif self.start is not None:
                self.start.back()
            elif self.view != "hub":
                self.go("hub")
            else:
                self.go("system")
            return
        if ev.key in (pg.K_PAGEUP, pg.K_PAGEDOWN):
            self.wheel(5 if ev.key == pg.K_PAGEUP else -5)
            return
        if self.state is not None and not self.modals and not self.focus:
            sc = getattr(ev, "scancode", 0)
            if ev.key == pg.K_i or sc == getattr(pg, "KSCAN_I", -1):
                self.toggle_drawer("bag")
            elif ev.key == pg.K_t or sc == getattr(pg, "KSCAN_T", -1):
                self.toggle_drawer("camp")
            elif ev.key == pg.K_n or sc == getattr(pg, "KSCAN_N", -1):
                self.toggle_drawer("world")
            elif ev.key == pg.K_m or sc == getattr(pg, "KSCAN_M", -1):
                self.toggle_drawer("map")
            elif self.view == "hub" and ev.key in (pg.K_1, pg.K_2, pg.K_3, pg.K_4):
                idx = (pg.K_1, pg.K_2, pg.K_3, pg.K_4).index(ev.key)
                self.pixel.select_denom(("copper", "silver", "gold", "diamond")[idx])
            elif self.view == "hub" and (
                ev.key in (pg.K_s, pg.K_DOWN)
                or sc in (getattr(pg, "KSCAN_S", -1), getattr(pg, "KSCAN_DOWN", -1))
            ):
                self.pixel.toss_coin()
            elif self.view == "hub" and (
                ev.key in (pg.K_e, pg.K_SPACE)
                or sc == getattr(pg, "KSCAN_E", -1)
            ):
                self.pixel.interact_nearest()

    def wheel(self, dy: int) -> None:
        key = self._scroll_key()
        self.scroll[key] = max(0, self.scroll.get(key, 0) - dy * 40)

    def _scroll_key(self) -> str:
        if self.modals:
            return f"modal:{len(self.modals)}:{getattr(self.modals[-1], '__name__', '')}"
        if self.start is not None:
            return f"start:{self.start.step}"
        return f"view:{self.view}:{sorted(self.params.items())}"

    def click(self, pos, button: int = 1) -> None:
        if button == 1:
            for r, act, _ in reversed(self.cv.hits):
                if r.collidepoint(pos):
                    act()
                    return
            if self.state is not None and self.view != "hub" and not self.modals:
                if self._drawer_rect is not None and not self._drawer_rect.collidepoint(pos):
                    self.go("hub")
                    return
        if self.state is not None and self.view == "hub" and not self.modals:
            if self.pixel.click_viewport(pos, button=button):
                return
        if self.focus:
            self.set_focus("")

    def click_label(self, label: str, nth: int = 0) -> bool:
        found = [act for r, act, text in self._labels if text == label]
        if len(found) <= nth:
            return False
        found[nth]()
        self.frame()
        return True

    def labels(self) -> list[str]:
        return [t for _, _, t in self._labels]

    def quit_window(self) -> None:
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

    def _get_veil(self, W: int, H: int, alpha: int = 175):
        pg = self.pg
        if self._veil_cache is None or self._veil_cache[0] != W or self._veil_cache[1] != H:
            veil = pg.Surface((W, H), pg.SRCALPHA)
            veil.fill((*THEME["overlay"], alpha))
            self._veil_cache = (W, H, veil)
        return self._veil_cache[2]

    def frame(self) -> None:
        pg = self.pg
        cv = self.cv
        cv.surface = self.screen
        cv.hits = []
        cv.inputs = []
        self._labels = []
        self._drawer_rect = None
        cv.mouse = pg.mouse.get_pos() if not self.headless else (-1, -1)
        W, H = self.screen.get_size()
        self.screen.fill(THEME["bg"])
        if self.start is not None:
            self._draw_start(W, H)
        else:
            full_rect = pg.Rect(0, 0, W, H)
            self.pixel.draw(full_rect, cv, show_hud=(self.view == "hub"))
            if self.view != "hub":
                self._draw_drawer(W, H)
            elif self.toast and time.monotonic() < self.toast_until:
                tw = cv.size_of(self.toast, 14, True)[0] + 24
                tr = pg.Rect((W - tw) // 2, 16, tw, 30)
                cv.rect(tr, (16, 20, 28), 7)
                cv.rect(tr, "warn", 7, 1)
                cv.text(self.toast, tr.x + 12, tr.y + 6, "warn", 14, True)
        if self.modals:
            self._draw_modal(W, H)
        self._collect_labels()

    def _draw_start(self, W: int, H: int) -> None:
        pg, cv = self.pg, self.cv
        banner = self.pixel.atlas.banner()
        if banner is not None:
            if self._bg_banner_cache is None or self._bg_banner_cache[0] != W or self._bg_banner_cache[1] != H:
                self._bg_banner_cache = (W, H, pg.transform.scale(banner, (W, H)))
            self.screen.blit(self._bg_banner_cache[2], (0, 0))
            self.screen.blit(self._get_veil(W, H), (0, 0))
        w = min(920, W - 72)
        h = H - 64
        r = pg.Rect((W - w) // 2, 32, w, h)
        cv.rect(r.inflate(2, 2), "accent", 10)
        cv.rect(r, "panel", 10)
        page = self.start.page()
        self._draw_page(page, r)

    def _draw_drawer(self, W: int, H: int) -> None:
        """Ngăn kéo Kingdom phủ gọn giữa màn hình kèm thanh chuyển nhanh 5 ngăn ở đầu."""
        from game.ui import screens
        pg, cv = self.pg, self.cv
        self.screen.blit(self._get_veil(W, H), (0, 0))
        cv.hits = []
        w = min(980, W - 72)
        h = min(H - 64, 740)
        r = pg.Rect((W - w) // 2, (H - h) // 2, w, h)
        self._drawer_rect = r
        cv.rect(r.inflate(2, 2), "accent", 10)
        cv.rect(r, "panel", 10)
        page = screens.build(self, self.view)
        cv.rect(pg.Rect(r.x, r.y, r.w, 50), "top2", 10)
        cv.rect(pg.Rect(r.x, r.y + 40, r.w, 10), "top2")
        cv.text(page.title, r.x + 22, r.y + 12, "title", 20, True)
        # Chuyển thẳng giữa 5 ngăn kéo ngay trên thanh tiêu đề để mọi nút đồng bộ hoàn toàn
        quick = (("bag", "Hành trang"), ("camp", "Trại"), ("world", "Thế sự"), ("map", "Bản đồ"), ("system", "Hệ thống"))
        qx = r.right - 54
        for key, lbl in reversed(quick):
            bw = cv.size_of(lbl, 12, True)[0] + 14
            qx -= bw
            Btn(lbl, (lambda k=key: self.go(k)), selected=self.view == key, kind="ghost").draw(cv, qx, r.y + 11, bw, 28)
            qx -= 6
        Btn("×", lambda: self.go("hub"), kind="ghost").draw(cv, r.right - 44, r.y + 10, 32, 30)
        body = pg.Rect(r.x + 20, r.y + 58, r.w - 40, r.h - 70)
        self._draw_body(page, body)

    def _collect_labels(self) -> None:
        self._labels = list(self.cv.hits)

    def _draw_page(self, page: Page, rect) -> None:
        pg, cv = self.pg, self.cv
        inner = pg.Rect(rect.x + 24, rect.y + 18, rect.w - 48, rect.h - 28)
        y = inner.y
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
        cv.hits = []
        self.screen.blit(self._get_veil(W, H), (0, 0))
        w = min(page.width or 720, W - 80)
        h = min(H - 80, max(260, self._measure(page, w - 48) + 110))
        r = pg.Rect((W - w) // 2, (H - h) // 2, w, h)
        cv.rect(r.inflate(2, 2), "accent", 10)
        cv.rect(r, "panel", 10)
        cv.rect(pg.Rect(r.x, r.y, r.w, 50), "top2", 10)
        cv.rect(pg.Rect(r.x, r.y + 40, r.w, 10), "top2")
        cv.text(page.title, r.x + 22, r.y + 12, "title", 20, True)
        if page.closable:
            Btn("×", self.close_modal, kind="ghost").draw(cv, r.right - 44, r.y + 10, 32, 30)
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
        area = pg.Rect(body.x - 4, y, body.w + 8, max(20, body.bottom - y))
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
        if total > area.h:
            frac = area.h / total
            bh = max(30, int(area.h * frac))
            by = area.y + int((area.h - bh) * (off / limit if limit else 0))
            cv.rect(pg.Rect(area.right - 4, by, 4, bh), "panel3", 2)


class _Closed(Exception):
    """builder của cửa sổ nổi ném ra khi không còn gì để hỏi: tự đóng."""


Closed = _Closed
