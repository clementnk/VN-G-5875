"""Giao diện Pygame-CE phong cách Reigns cho VN-G-5875 (Việt Nam 1858–1975).

- Kéo thả thẻ bài trái/phải mượt mà bằng chuột, bấm nút lựa chọn hoặc dùng phím [A/←] và [D/→].
- Chấm dự báo kinh điển của Reigns phía trên 4 biểu tượng trụ cột (chấm nhỏ / chấm lớn).
- Bảng màu sơn mài & giấy dó thân thiện, dễ đọc, kết hợp nền phong cảnh lịch sử Việt Nam theo từng thời kỳ.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from pathlib import Path

from game import __version__, crashlog
from game.paths import assets_dir, save_file_path, settings_path
from game.reigns_data import ReignsData, load_reigns_data
from game.reigns_engine import PILLAR_IDS, ReignsState
from game.ui.portraits import PortraitBank
from game.ui.settings import DisplaySettings, FPS_OPTIONS, WINDOW_LABELS, WINDOW_OPTIONS
from game.ui.theme import COLORS, FontBook, draw_pillar_icon


@dataclass
class DeltaFlash:
    pillar_id: str
    delta: int
    timer: float = 1.35
    max_timer: float = 1.35


class ReignsApp:
    """Ứng dụng giao diện Reigns hoàn chỉnh (hỗ trợ cả chế độ cửa sổ thực và headless test)."""

    def __init__(
        self,
        state: ReignsState | None = None,
        data: ReignsData | None = None,
        save_path: Path | None = None,
        headless: bool = False,
        size: tuple[int, int] = (1120, 760),
        start_screen: str = "title",
    ):
        if headless:
            os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
            os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        import pygame

        self.pg = pygame
        self.headless = headless
        self.pg.init()
        self.pg.font.init()

        self.data = data or load_reigns_data()
        self.save_path = Path(save_path) if save_path is not None else save_file_path()
        self.settings_file = (self.save_path.parent / "settings.json") if save_path is not None else settings_path()
        self.settings = DisplaySettings.load(self.settings_file)

        if state is not None:
            self.state = state
            self.has_save = False
        else:
            loaded = ReignsState.load(self.save_path, self.data)
            if loaded is not None:
                self.state = loaded
                self.has_save = True
            else:
                self.state = ReignsState(self.data)
                self.has_save = False

        crashlog.CURRENT_STATE = self.state

        if headless:
            self.w, self.h = size
            self.screen = self.pg.Surface((self.w, self.h))
        else:
            info = self.pg.display.Info()
            self.w, self.h = self.settings.resolve_size(info.current_w, info.current_h)
            flags = self.pg.RESIZABLE
            if self.settings.window_mode == "fullscreen":
                flags = self.pg.FULLSCREEN
            try:
                self.screen = self.pg.display.set_mode((self.w, self.h), flags, vsync=1 if self.settings.vsync else 0)
            except Exception:
                self.screen = self.pg.display.set_mode((self.w, self.h), flags)
            self.pg.display.set_caption(f"VN-G-5875 · Reigns: Việt Nam 1858–1975 (v{__version__})")

        self.fonts = FontBook(self.pg)
        self.portraits = PortraitBank(self.pg)
        self._bg_cache: dict[tuple[str, int, int], object] = {}
        self._title_banner = self._load_image("title_banner.png")

        self.view: str = start_screen  # "title" | "play" | "chronicle" | "settings"
        self.prev_view: str = "play"
        self.running: bool = True
        self._focused: bool = True
        self.clock = self.pg.time.Clock()
        self.fps_now: float = 60.0

        # Trạng thái hoạt họa mượt mà cho thẻ bài & 4 trụ cột
        self.display_pillars: dict[str, float] = {k: float(v) for k, v in self.state.pillars.items()}
        self.flashes: list[DeltaFlash] = []
        self.dragging: bool = False
        self.drag_start_x: float = 0.0
        self.card_x: float = 0.0
        self.card_tilt: float = 0.0
        self.hover_side: str = ""          # "left" | "right" | ""
        self.swipe_anim_side: str = ""     # đang bay thẻ ra khỏi màn hình
        self.swipe_anim_t: float = 0.0
        self.deal_t: float = 1.0           # 0..1 hiệu ứng lật/chia thẻ mới vào bàn
        self.era_banner_text: str = ""
        self.era_banner_t: float = 0.0
        self.mouse: tuple[int, int] = (-1, -1)
        self._hits: list[tuple[object, object, str]] = []
        self._card_rect = self.pg.Rect(0, 0, 320, 360)

    def _load_image(self, filename: str):
        p = assets_dir() / "pixel" / filename
        if not p.exists():
            return None
        try:
            img = self.pg.image.load(str(p))
            return img.convert_alpha() if not self.headless else img
        except Exception:
            return None

    def _get_backdrop(self, filename: str):
        key = (filename, self.w, self.h)
        cached = self._bg_cache.get(key)
        if cached is not None:
            return cached
        raw = self._load_image(filename)
        if raw is None:
            return None
        scaled = self.pg.transform.smoothscale(raw, (self.w, self.h))
        # Phủ lớp nâu ấm bán trong suốt để nền lịch sử dịu mắt và làm nổi bật thẻ bài giấy dó
        tint = self.pg.Surface((self.w, self.h), self.pg.SRCALPHA)
        tint.fill((26, 20, 18, 178))
        scaled.blit(tint, (0, 0))
        if len(self._bg_cache) > 8:
            self._bg_cache.clear()
        self._bg_cache[key] = scaled
        return scaled

    def _sync_display_pillars(self) -> None:
        self.display_pillars = {k: float(v) for k, v in self.state.pillars.items()}

    def start_new_game(self, seed: int | None = None) -> None:
        old_chronicle = list(self.state.chronicle)
        old_unlocked = set(self.state.unlocked_endings)
        old_best_y = self.state.best_years
        old_best_t = self.state.best_turns
        self.state = ReignsState(self.data, seed=seed)
        self.state.chronicle = old_chronicle
        self.state.unlocked_endings = old_unlocked
        self.state.best_years = old_best_y
        self.state.best_turns = old_best_t
        crashlog.CURRENT_STATE = self.state
        self._sync_display_pillars()
        self.flashes.clear()
        self.card_x = 0.0
        self.deal_t = 0.0
        self.view = "play"
        self.state.save(self.save_path)
        self.has_save = True

    def continue_game(self) -> None:
        self._sync_display_pillars()
        self.deal_t = 0.0
        self.view = "play"

    def open_overlay(self, name: str) -> None:
        if self.view in ("title", "play"):
            self.prev_view = self.view
        self.view = name

    def close_overlay(self) -> None:
        self.view = self.prev_view

    def trigger_swipe(self, side: str) -> bool:
        """Kích hoạt hoạt họa vút thẻ sang trái/phải rồi áp dụng kết quả."""
        if self.view != "play" or self.state.game_over or self.swipe_anim_side:
            return False
        if side not in ("left", "right"):
            return False
        self.dragging = False
        self.swipe_anim_side = side
        self.swipe_anim_t = 0.0
        return True

    def _commit_swipe(self, side: str) -> None:
        res = self.state.swipe(side)
        for pid, d in res.deltas.items():
            self.flashes.append(DeltaFlash(pillar_id=pid, delta=d))
        if res.era_changed is not None:
            self.era_banner_text = f"Kỷ nguyên mới: {res.era_changed.name} ({res.era_changed.start_year}–{res.era_changed.end_year})"
            self.era_banner_t = 3.2
        self.state.save(self.save_path)
        self.has_save = True
        self.card_x = 0.0
        self.card_tilt = 0.0
        self.swipe_anim_side = ""
        self.swipe_anim_t = 0.0
        self.deal_t = 0.0

    def next_successor(self) -> None:
        self.state.next_successor()
        self._sync_display_pillars()
        self.flashes.clear()
        self.card_x = 0.0
        self.deal_t = 0.0
        self.state.save(self.save_path)

    def update(self, dt: float) -> None:
        dt = min(0.05, max(0.001, dt))

        # Nội suy mượt thanh 4 trụ cột
        for pid in PILLAR_IDS:
            target = float(self.state.pillars[pid])
            cur = self.display_pillars.get(pid, target)
            self.display_pillars[pid] = cur + (target - cur) * min(1.0, dt * 10.0)

        # Hết hạn hiệu ứng số +/- ở trụ cột
        if self.flashes:
            self.flashes = [
                DeltaFlash(f.pillar_id, f.delta, f.timer - dt, f.max_timer)
                for f in self.flashes
                if f.timer - dt > 0.0
            ]

        if self.era_banner_t > 0.0:
            self.era_banner_t = max(0.0, self.era_banner_t - dt)

        if self.deal_t < 1.0:
            self.deal_t = min(1.0, self.deal_t + dt * 4.5)

        if self.swipe_anim_side:
            self.swipe_anim_t += dt * 4.8
            direction = -1.0 if self.swipe_anim_side == "left" else 1.0
            self.card_x += direction * 1150.0 * dt
            self.card_tilt = max(-22.0, min(22.0, self.card_x * 0.06))
            if self.swipe_anim_t >= 1.0 or abs(self.card_x) > 360.0:
                self._commit_swipe(self.swipe_anim_side)
        elif not self.dragging:
            # Nghiêng nhẹ khi rê chuột vào nút chọn Trái / Phải, hoặc đàn hồi về giữa
            target_x = -46.0 if self.hover_side == "left" else (46.0 if self.hover_side == "right" else 0.0)
            self.card_x += (target_x - self.card_x) * min(1.0, dt * 12.0)
            self.card_tilt = max(-14.0, min(14.0, self.card_x * 0.065))

    def _active_preview_side(self) -> str:
        if self.swipe_anim_side:
            return self.swipe_anim_side
        if self.card_x <= -22.0:
            return "left"
        if self.card_x >= 22.0:
            return "right"
        return self.hover_side

    def handle_event(self, ev) -> None:
        pg = self.pg
        if ev.type == pg.QUIT:
            self.state.save(self.save_path)
            self.running = False
            return
        if ev.type == pg.VIDEORESIZE and not self.headless:
            self.w = max(860, ev.w)
            self.h = max(620, ev.h)
            self.screen = pg.display.set_mode((self.w, self.h), pg.RESIZABLE)
            self._bg_cache.clear()
            return
        if ev.type == pg.WINDOWFOCUSLOST:
            self._focused = False
            return
        if ev.type == pg.WINDOWFOCUSGAINED:
            self._focused = True
            return

        if ev.type == pg.MOUSEMOTION:
            self.mouse = ev.pos
            if self.dragging and self.view == "play" and not self.state.game_over:
                self.card_x = max(-260.0, min(260.0, ev.pos[0] - self.drag_start_x))
                self.card_tilt = max(-18.0, min(18.0, self.card_x * 0.07))
            return

        if ev.type == pg.MOUSEBUTTONDOWN and ev.button == 1:
            self.mouse = ev.pos
            if self.view == "play" and not self.state.game_over and not self.swipe_anim_side:
                if self._card_rect.collidepoint(ev.pos):
                    self.dragging = True
                    self.drag_start_x = float(ev.pos[0]) - self.card_x
                    return
            for rect, cb, _ in reversed(self._hits):
                if rect.collidepoint(ev.pos):
                    cb()
                    return
            return

        if ev.type == pg.MOUSEBUTTONUP and ev.button == 1:
            if self.dragging:
                self.dragging = False
                if self.card_x <= -90.0:
                    self.trigger_swipe("left")
                elif self.card_x >= 90.0:
                    self.trigger_swipe("right")
            return

        if ev.type == pg.KEYDOWN:
            if ev.key == pg.K_ESCAPE:
                if self.view in ("chronicle", "settings"):
                    self.close_overlay()
                elif self.view == "play":
                    self.view = "title"
                return
            if self.view == "title":
                if ev.key in (pg.K_RETURN, pg.K_SPACE):
                    if self.has_save:
                        self.continue_game()
                    else:
                        self.start_new_game()
                return
            if self.view == "play":
                if self.state.game_over:
                    if ev.key in (pg.K_RETURN, pg.K_SPACE):
                        self.next_successor()
                else:
                    if ev.key in (pg.K_LEFT, pg.K_a):
                        self.trigger_swipe("left")
                    elif ev.key in (pg.K_RIGHT, pg.K_d):
                        self.trigger_swipe("right")

    def click_label(self, label: str) -> bool:
        """Tiện ích kiểm thử: bấm vào nút có nhãn tương ứng."""
        for _, cb, lbl in reversed(self._hits):
            if lbl == label:
                cb()
                return True
        return False

    # --- Vẽ giao diện thân thiện & tối ưu -----------------------------------------------------

    def _draw_panel(self, rect, fill=COLORS["panel"], border=COLORS["gold_soft"], radius: int = 12, alpha: int = 235):
        pg = self.pg
        surf = pg.Surface((rect.w, rect.h), pg.SRCALPHA)
        pg.draw.rect(surf, (*fill, alpha), (0, 0, rect.w, rect.h), border_radius=radius)
        if border is not None:
            pg.draw.rect(surf, (*border, 210), (0, 0, rect.w, rect.h), width=2, border_radius=radius)
        self.screen.blit(surf, rect.topleft)

    def _draw_button(
        self,
        rect,
        text: str,
        cb,
        tag: str = "",
        primary: bool = False,
        accent: tuple[int, int, int] | None = None,
        font_size: int = 16,
    ) -> bool:
        pg = self.pg
        hovered = rect.collidepoint(self.mouse)
        if primary:
            bg = (224, 178, 86) if hovered else (204, 158, 72)
            fg = COLORS["ink"]
            border = (248, 224, 162)
        elif accent is not None:
            bg = tuple(min(255, c + 18) for c in accent) if hovered else accent
            fg = COLORS["text"]
            border = COLORS["gold"] if hovered else COLORS["gold_soft"]
        else:
            bg = COLORS["btn_hover"] if hovered else COLORS["btn_bg"]
            fg = COLORS["text"]
            border = COLORS["gold"] if hovered else COLORS["gold_soft"]

        pg.draw.rect(self.screen, COLORS["shadow"], rect.move(0, 3), border_radius=10)
        pg.draw.rect(self.screen, bg, rect, border_radius=10)
        pg.draw.rect(self.screen, border, rect, width=2, border_radius=10)

        lines = self.fonts.wrap(text, rect.w - 22, font_size, bold=True)[:2]
        line_h = font_size + 4
        total_h = len(lines) * line_h
        sy = rect.centery - total_h // 2
        for line in lines:
            ts = self.fonts.render(line, font_size, fg, bold=True)
            self.screen.blit(ts, (rect.centerx - ts.get_width() // 2, sy))
            sy += line_h
        self._hits.append((rect, cb, tag or text))
        return hovered

    def _draw_background(self, backdrop_file: str) -> None:
        self.screen.fill(COLORS["bg"])
        if self.settings.show_backdrop:
            bg = self._get_backdrop(backdrop_file)
            if bg is not None:
                self.screen.blit(bg, (0, 0))

    def _draw_title(self) -> None:
        self._draw_background(self.state.era.backdrop)
        pg = self.pg
        cx = self.w // 2

        card_w = min(640, self.w - 60)
        card_h = min(500 if self.has_save else 448, self.h - 60)
        panel = pg.Rect(cx - card_w // 2, (self.h - card_h) // 2, card_w, card_h)
        self._draw_panel(panel, COLORS["panel"], COLORS["gold"], radius=18, alpha=238)

        y = panel.y + 24
        if self._title_banner is not None:
            bw = min(card_w - 56, 520)
            bh = int(bw * self._title_banner.get_height() / max(1, self._title_banner.get_width()))
            bh = min(bh, 175)
            banner = pg.transform.smoothscale(self._title_banner, (bw, bh))
            br = pg.Rect(cx - bw // 2, y, bw, bh)
            self.screen.blit(banner, br.topleft)
            pg.draw.rect(self.screen, COLORS["gold"], br, width=2, border_radius=8)
            y = br.bottom + 18
        else:
            t_surf = self.fonts.render("VN-G-5875", 38, COLORS["gold"], bold=True)
            self.screen.blit(t_surf, (cx - t_surf.get_width() // 2, y + 18))
            y += 78

        sub = self.fonts.render("REIGNS: VIỆT NAM 1858 – 1975", 22, COLORS["text"], bold=True)
        self.screen.blit(sub, (cx - sub.get_width() // 2, y))
        y += 32

        desc = "Cân bằng 4 trụ cột Dân Tâm · Quân Lực · Ngân Khố · Chính Danh qua từng lá bài lịch sử."
        for line in self.fonts.wrap(desc, card_w - 72, 15):
            ls = self.fonts.render(line, 15, COLORS["text_muted"])
            self.screen.blit(ls, (cx - ls.get_width() // 2, y))
            y += 22
        y += 14

        bw, bh, gap = 290, 44, 12
        if self.has_save:
            self._draw_button(
                pg.Rect(cx - bw // 2, y, bw, bh),
                f"Tiếp tục (Triều đại #{self.state.reign_number} · Năm {self.state.year})",
                self.continue_game,
                tag="Tiếp tục",
                primary=True,
                font_size=15,
            )
            y += bh + gap

        self._draw_button(
            pg.Rect(cx - bw // 2, y, bw, bh),
            "Bắt đầu ván mới (1858)",
            self.start_new_game,
            tag="Bắt đầu mới",
            primary=not self.has_save,
            font_size=16,
        )
        y += bh + gap

        row_w = (bw - 10) // 2
        self._draw_button(
            pg.Rect(cx - bw // 2, y, row_w, 40),
            f"Biên Niên Sử ({len(self.state.unlocked_endings)}/{len(self.data.endings)})",
            lambda: self.open_overlay("chronicle"),
            tag="Biên Niên Sử",
            font_size=13,
        )
        self._draw_button(
            pg.Rect(cx - bw // 2 + row_w + 10, y, row_w, 40),
            "Cài đặt",
            lambda: self.open_overlay("settings"),
            tag="Cài đặt",
            font_size=14,
        )
        y += 52

        ver = self.fonts.render(f"Phiên bản {__version__} · Kéo thẻ Trái/Phải hoặc dùng phím ← / →", 12, COLORS["text_muted"])
        self.screen.blit(ver, (cx - ver.get_width() // 2, panel.bottom - 26))

    def _draw_top_pillars(self) -> int:
        pg = self.pg
        bar_w = min(680, self.w - 36)
        bar_h = 104
        bar = pg.Rect(self.w // 2 - bar_w // 2, 12, bar_w, bar_h)
        self._draw_panel(bar, COLORS["panel"], COLORS["gold_soft"], radius=14, alpha=232)

        preview_side = self._active_preview_side()
        dots = self.state.preview_dots(preview_side) if preview_side else {pid: 0 for pid in PILLAR_IDS}
        col_w = bar.w // 4

        for idx, pdef in enumerate(self.data.pillars):
            cx = bar.x + col_w * idx + col_w // 2
            val = self.display_pillars.get(pdef.id, 50.0)
            frac = max(0.0, min(1.0, val / 100.0))

            # Chấm dự báo kinh điển của Reigns phía trên biểu tượng (nhỏ = tác động vừa, lớn = tác động mạnh)
            dot_lvl = dots.get(pdef.id, 0)
            if dot_lvl > 0:
                dr = 6 if dot_lvl >= 2 else 4
                pg.draw.circle(self.screen, COLORS["accent"], (cx, bar.y + 13), dr)
                pg.draw.circle(self.screen, COLORS["card"], (cx, bar.y + 13), max(2, dr - 2))

            # Vòng tròn nền & biểu tượng 4 trụ cột
            ic_y = bar.y + 42
            danger = val <= 15.0 or val >= 85.0
            ring_col = COLORS["bad"] if danger else pdef.color
            pg.draw.circle(self.screen, (30, 24, 21), (cx, ic_y), 21)
            pg.draw.circle(self.screen, ring_col, (cx, ic_y), 21, 2)
            draw_pillar_icon(pg, self.screen, pdef.id, cx, ic_y, 16, pdef.color)

            # Thanh mức cân bằng (có vạch giữa 50% để người chơi dễ căn giữ cân bằng)
            gw, gh = min(116, col_w - 28), 8
            gx, gy = cx - gw // 2, bar.y + 68
            pg.draw.rect(self.screen, (26, 20, 18), (gx, gy, gw, gh), border_radius=4)
            fill_w = max(0, int(gw * frac))
            if fill_w > 0:
                pg.draw.rect(self.screen, ring_col, (gx, gy, fill_w, gh), border_radius=4)
            pg.draw.line(self.screen, COLORS["card"], (cx, gy - 1), (cx, gy + gh), 1)

            # Tên trụ cột & trị số
            lbl = self.fonts.render(f"{pdef.name} ({int(round(val))})", 12, COLORS["text_muted"], bold=True)
            self.screen.blit(lbl, (cx - lbl.get_width() // 2, gy + 11))

            # Hiệu ứng số +/- bay nhẹ khi vừa chọn
            for fl in self.flashes:
                if fl.pillar_id == pdef.id:
                    u = 1.0 - (fl.timer / max(0.01, fl.max_timer))
                    txt = f"+{fl.delta}" if fl.delta > 0 else str(fl.delta)
                    fcol = COLORS["good"] if fl.delta > 0 else COLORS["bad"]
                    fs = self.fonts.render(txt, 15, fcol, bold=True)
                    fs_copy = fs.copy()
                    fs_copy.set_alpha(int(255 * (1.0 - u)))
                    self.screen.blit(fs_copy, (cx + 22, ic_y - 12 - int(u * 18)))

        return bar.bottom

    def _draw_timeline_strip(self, top_y: int) -> int:
        pg = self.pg
        era = self.state.era
        w = min(680, self.w - 36)
        r = pg.Rect(self.w // 2 - w // 2, top_y + 8, w, 34)
        self._draw_panel(r, COLORS["panel"], None, radius=10, alpha=205)

        txt = f"Năm {self.state.year}  ·  {era.name}"
        ts = self.fonts.render(txt, 14, COLORS["gold"], bold=True)
        self.screen.blit(ts, (r.x + 14, r.y + 7))

        # Thanh tiến trình lịch sử 1858 → 1975 gọn bên phải
        bar_w = min(210, r.w - ts.get_width() - 48)
        if bar_w >= 80:
            bx = r.right - bar_w - 14
            by = r.centery - 3
            frac = max(0.0, min(1.0, (self.state.year - 1858) / (1975 - 1858)))
            pg.draw.rect(self.screen, (34, 26, 22), (bx, by, bar_w, 6), border_radius=3)
            pg.draw.rect(self.screen, era.accent, (bx, by, max(4, int(bar_w * frac)), 6), border_radius=3)
            pg.draw.circle(self.screen, COLORS["card"], (bx + int(bar_w * frac), by + 3), 5)

        return r.bottom

    def _draw_play(self) -> None:
        pg = self.pg
        self._draw_background(self.state.era.backdrop)
        y = self._draw_top_pillars()
        y = self._draw_timeline_strip(y)

        if self.state.game_over:
            self._draw_ending_panel(y + 18)
            self._draw_footer()
            return

        card = self.state.current_card
        if card is None:
            return

        # 1. Nội dung tình huống phía trên thẻ bài (rõ ràng, thoáng chữ, dễ đọc)
        dilemma_w = min(680, self.w - 48)
        lines = self.fonts.wrap(card.text, dilemma_w - 28, 17)
        text_h = max(54, len(lines) * 24 + 18)
        dbox = pg.Rect(self.w // 2 - dilemma_w // 2, y + 12, dilemma_w, text_h)
        self._draw_panel(dbox, COLORS["panel"], COLORS["gold_soft"], radius=12, alpha=224)
        ty = dbox.y + (dbox.h - len(lines) * 24) // 2
        for line in lines:
            ls = self.fonts.render(line, 17, COLORS["text"])
            self.screen.blit(ls, (dbox.centerx - ls.get_width() // 2, ty))
            ty += 24

        # 2. Khu vực thẻ bài Reigns ở trung tâm (có hiệu ứng lật chia bài & kéo nghiêng mượt!)
        footer_top = self.h - 54
        choice_h = 54
        avail_h = max(250, footer_top - dbox.bottom - choice_h - 32)
        card_h = min(340, avail_h)
        card_w = min(296, int(card_h * 0.86))
        card_cx = self.w // 2
        card_cy = dbox.bottom + 14 + card_h // 2

        # Chồng bài nền phía dưới tạo chiều sâu vật lý
        deck_rect = pg.Rect(card_cx - card_w // 2, card_cy - card_h // 2, card_w, card_h)
        pg.draw.rect(self.screen, (46, 34, 28), deck_rect.move(6, 7), border_radius=16)
        pg.draw.rect(self.screen, COLORS["gold_soft"], deck_rect.move(6, 7), width=1, border_radius=16)

        # Vẽ thẻ bài hiện tại theo khung tranh sơn dầu kiểu Disco Elysium
        card_surf = pg.Surface((card_w, card_h), pg.SRCALPHA)
        pg.draw.rect(card_surf, COLORS["card"], (0, 0, card_w, card_h), border_radius=10)
        pg.draw.rect(card_surf, (43, 33, 28), (0, 0, card_w, card_h), width=3, border_radius=10)
        pg.draw.rect(card_surf, COLORS["gold"], (6, 6, card_w - 12, card_h - 12), width=2, border_radius=6)

        # Khung chân dung sơn dầu trừu tượng
        p_size = min(card_w - 34, card_h - 92)
        p_surf = self.portraits.get(card.portrait, p_size)
        px = (card_w - p_size) // 2
        py = 16
        pg.draw.rect(card_surf, (38, 28, 24), (px - 3, py - 3, p_size + 6, p_size + 6), border_radius=4)
        card_surf.blit(p_surf, (px, py))

        # Đường kẻ phân tách & bảng tên phong cách gallery
        pg.draw.line(card_surf, (186, 166, 134), (18, py + p_size + 8), (card_w - 18, py + p_size + 8), 1)
        sp_s = self.fonts.render(card.speaker, 19, COLORS["ink"], bold=True)
        card_surf.blit(sp_s, (card_w // 2 - sp_s.get_width() // 2, py + p_size + 13))
        rl_s = self.fonts.render(card.role.upper(), 11, COLORS["ink_muted"], bold=True)
        card_surf.blit(rl_s, (card_w // 2 - rl_s.get_width() // 2, py + p_size + 39))

        # Dải ruy-băng xem trước lựa chọn ngay trên đầu thẻ bài khi nghiêng trái / phải!
        preview_side = self._active_preview_side()
        if preview_side in ("left", "right"):
            strength = min(1.0, max(0.35, abs(self.card_x) / 90.0))
            banner_col = COLORS["choice_l"] if preview_side == "left" else COLORS["choice_r"]
            banner_txt = card.left.label if preview_side == "left" else card.right.label
            bsurf = pg.Surface((card_w - 16, 46), pg.SRCALPHA)
            pg.draw.rect(bsurf, (*banner_col, int(235 * strength)), (0, 0, card_w - 16, 46), border_radius=10)
            blines = self.fonts.wrap(banner_txt, card_w - 34, 14, bold=True)[:2]
            by = (46 - len(blines) * 18) // 2
            for bl in blines:
                bt = self.fonts.render(bl, 14, COLORS["text"], bold=True)
                bsurf.blit(bt, ((card_w - 16) // 2 - bt.get_width() // 2, by))
                by += 18
            card_surf.blit(bsurf, (8, 12))

        # Hoạt họa chia thẻ (ease-out scale) + xoay theo góc nghiêng
        deal_scale = 0.86 + 0.14 * (1.0 - (1.0 - self.deal_t) ** 2)
        if deal_scale < 0.995:
            sw = max(20, int(card_w * deal_scale))
            sh = max(20, int(card_h * deal_scale))
            draw_card = pg.transform.smoothscale(card_surf, (sw, sh))
        else:
            draw_card = card_surf
        if abs(self.card_tilt) > 0.4:
            draw_card = pg.transform.rotozoom(draw_card, -self.card_tilt, 1.0)

        draw_rect = draw_card.get_rect(center=(int(card_cx + self.card_x), card_cy + int(abs(self.card_x) * 0.05)))
        self._card_rect = draw_rect
        self.screen.blit(draw_card, draw_rect.topleft)

        # 3. Hai nút lựa chọn Trái / Phải thân thiện bên dưới thẻ bài
        btn_w = min(295, (self.w - 64) // 2)
        btn_y = footer_top - choice_h - 10
        left_rect = pg.Rect(self.w // 2 - btn_w - 12, btn_y, btn_w, choice_h)
        right_rect = pg.Rect(self.w // 2 + 12, btn_y, btn_w, choice_h)

        hov_l = self._draw_button(
            left_rect,
            f"←  {card.left.label}",
            lambda: self.trigger_swipe("left"),
            tag="choice:left",
            accent=COLORS["choice_l"],
            font_size=14,
        )
        hov_r = self._draw_button(
            right_rect,
            f"{card.right.label}  →",
            lambda: self.trigger_swipe("right"),
            tag="choice:right",
            accent=COLORS["choice_r"],
            font_size=14,
        )
        self.hover_side = "left" if hov_l else ("right" if hov_r else "")

        # Thông báo chuyển kỷ nguyên mới (tự mờ)
        if self.era_banner_t > 0.0 and self.era_banner_text:
            bw = min(560, self.w - 60)
            br = pg.Rect(self.w // 2 - bw // 2, dbox.y - 4, bw, 36)
            self._draw_panel(br, (52, 38, 28), COLORS["gold"], radius=10, alpha=240)
            et = self.fonts.render(self.era_banner_text, 14, COLORS["gold"], bold=True)
            self.screen.blit(et, (br.centerx - et.get_width() // 2, br.y + 8))

        self._draw_footer()

    def _draw_ending_panel(self, top_y: int) -> None:
        pg = self.pg
        end = self.state.ending
        if end is None:
            return
        is_win = end.id == "victory_1975"
        pw = min(640, self.w - 48)
        ph = min(460, self.h - top_y - 72)
        panel = pg.Rect(self.w // 2 - pw // 2, top_y, pw, ph)
        border_c = COLORS["gold"] if is_win else COLORS["bad"]
        self._draw_panel(panel, COLORS["panel"], border_c, radius=16, alpha=242)

        y = panel.y + 22
        tag = "CHIẾN THẮNG LỊCH SỬ" if is_win else "TRIỀU ĐẠI KHÉP LẠI"
        ts = self.fonts.render(tag, 13, COLORS["gold"] if is_win else COLORS["bad"], bold=True)
        self.screen.blit(ts, (panel.centerx - ts.get_width() // 2, y))
        y += 24

        title_s = self.fonts.render(end.title, 26, COLORS["text"], bold=True)
        self.screen.blit(title_s, (panel.centerx - title_s.get_width() // 2, y))
        y += 42

        ps = self.portraits.get(end.portrait, 132)
        pr = pg.Rect(panel.centerx - 66, y, 132, 132)
        pg.draw.rect(self.screen, border_c, pr.inflate(6, 6), border_radius=12)
        self.screen.blit(ps, pr.topleft)
        y = pr.bottom + 18

        for line in self.fonts.wrap(end.text, pw - 64, 16):
            ls = self.fonts.render(line, 16, COLORS["text"])
            self.screen.blit(ls, (panel.centerx - ls.get_width() // 2, y))
            y += 23

        y += 10
        years_ruled = max(1, self.state.year - self.state.start_year)
        stat_txt = (
            f"{self.state.ruler_title} {self.state.ruler_name}  ·  "
            f"{self.state.start_year}–{self.state.year} ({years_ruled} năm, {self.state.turn} quyết định)  ·  "
            f"Đã mở {len(self.state.unlocked_endings)}/{len(self.data.endings)} kết cục"
        )
        ss = self.fonts.render(stat_txt, 13, COLORS["gold"], bold=True)
        self.screen.blit(ss, (panel.centerx - ss.get_width() // 2, y))

        btn_r = pg.Rect(panel.centerx - 135, panel.bottom - 62, 270, 44)
        self._draw_button(
            btn_r,
            "Chơi lại hành trình mới" if is_win else "Đón Người Kế Nhiệm",
            self.next_successor,
            tag="Kế nhiệm",
            primary=True,
            font_size=16,
        )

    def _draw_footer(self) -> None:
        pg = self.pg
        bar = pg.Rect(0, self.h - 46, self.w, 46)
        surf = pg.Surface((bar.w, bar.h), pg.SRCALPHA)
        surf.fill((22, 17, 15, 224))
        self.screen.blit(surf, bar.topleft)
        pg.draw.line(self.screen, COLORS["gold_soft"], (0, bar.y), (self.w, bar.y), 1)

        info = (
            f"Triều đại #{self.state.reign_number} · {self.state.ruler_title} {self.state.ruler_name} · "
            f"Quyết định: {self.state.turn}"
        )
        ts = self.fonts.render(info, 13, COLORS["text_muted"], bold=True)
        self.screen.blit(ts, (16, bar.y + 14))

        if self.settings.show_fps:
            fps_s = self.fonts.render(f"{int(round(self.fps_now))} FPS", 12, COLORS["good"])
            self.screen.blit(fps_s, (16 + ts.get_width() + 14, bar.y + 15))

        bx = self.w - 14
        for lbl, cb in (
            ("Menu", lambda: setattr(self, "view", "title")),
            ("Cài đặt", lambda: self.open_overlay("settings")),
            ("Biên Niên Sử", lambda: self.open_overlay("chronicle")),
        ):
            bw = max(84, self.fonts.get(13, True).size(lbl)[0] + 24)
            bx -= bw
            self._draw_button(pg.Rect(bx, bar.y + 7, bw, 32), lbl, cb, tag=lbl, font_size=13)
            bx -= 8

    def _draw_chronicle(self) -> None:
        pg = self.pg
        self._draw_background(self.state.era.backdrop)
        pw = min(760, self.w - 48)
        ph = min(600, self.h - 48)
        panel = pg.Rect(self.w // 2 - pw // 2, (self.h - ph) // 2, pw, ph)
        self._draw_panel(panel, COLORS["panel"], COLORS["gold"], radius=16, alpha=244)

        title = self.fonts.render("BIÊN NIÊN SỬ & BỘ SƯU TẬP KẾT CỤC", 20, COLORS["gold"], bold=True)
        self.screen.blit(title, (panel.x + 24, panel.y + 20))
        self._draw_button(pg.Rect(panel.right - 104, panel.y + 16, 84, 34), "Đóng", self.close_overlay, tag="Đóng", font_size=14)

        summary = (
            f"Kỷ lục trị vì: {self.state.best_years} năm ({self.state.best_turns} quyết định)  ·  "
            f"Kết cục đã khám phá: {len(self.state.unlocked_endings)} / {len(self.data.endings)}"
        )
        ss = self.fonts.render(summary, 14, COLORS["text_muted"])
        self.screen.blit(ss, (panel.x + 24, panel.y + 54))

        # Lưới 9 kết cục
        y = panel.y + 88
        cols = 3
        cw = (pw - 48 - (cols - 1) * 10) // cols
        ch = 54
        for idx, (eid, edef) in enumerate(self.data.endings.items()):
            col = idx % cols
            row = idx // cols
            er = pg.Rect(panel.x + 24 + col * (cw + 10), y + row * (ch + 8), cw, ch)
            unlocked = eid in self.state.unlocked_endings
            self._draw_panel(
                er,
                (56, 46, 38) if unlocked else (34, 27, 24),
                COLORS["gold"] if unlocked else (72, 58, 50),
                radius=8,
                alpha=235,
            )
            lbl = edef.title if unlocked else "??? (Chưa mở khóa)"
            lcol = COLORS["gold"] if (unlocked and eid == "victory_1975") else (COLORS["text"] if unlocked else COLORS["text_muted"])
            ls = self.fonts.render(lbl, 13, lcol, bold=unlocked)
            self.screen.blit(ls, (er.x + 10, er.y + 18))

        # Lịch sử các triều đại gần nhất
        y += ((len(self.data.endings) + cols - 1) // cols) * (ch + 8) + 18
        hdr = self.fonts.render("Các triều đại gần nhất", 15, COLORS["gold"], bold=True)
        self.screen.blit(hdr, (panel.x + 24, y))
        y += 28
        if not self.state.chronicle:
            empty = self.fonts.render("Chưa có triều đại nào khép lại. Hãy bắt đầu viết trang sử đầu tiên!", 14, COLORS["text_muted"])
            self.screen.blit(empty, (panel.x + 24, y))
        else:
            for rec in self.state.chronicle[:7]:
                if y + 26 > panel.bottom - 18:
                    break
                line = (
                    f"#{rec.reign_number} · {rec.ruler_title} {rec.ruler_name} "
                    f"({rec.start_year}–{rec.end_year}, {rec.turns} lượt) — {rec.ending_title}"
                )
                lcol = COLORS["good"] if rec.victory else COLORS["text"]
                ls = self.fonts.render(line, 13, lcol)
                self.screen.blit(ls, (panel.x + 24, y))
                y += 26

    def _draw_settings(self) -> None:
        pg = self.pg
        self._draw_background(self.state.era.backdrop)
        pw = min(560, self.w - 48)
        ph = 380
        panel = pg.Rect(self.w // 2 - pw // 2, (self.h - ph) // 2, pw, ph)
        self._draw_panel(panel, COLORS["panel"], COLORS["gold"], radius=16, alpha=244)

        title = self.fonts.render("CÀI ĐẶT HIỂN THỊ", 20, COLORS["gold"], bold=True)
        self.screen.blit(title, (panel.x + 24, panel.y + 20))
        self._draw_button(pg.Rect(panel.right - 104, panel.y + 16, 84, 34), "Đóng", self.close_overlay, tag="Đóng", font_size=14)

        def _toggle_fps():
            idx = FPS_OPTIONS.index(self.settings.fps_limit)
            self.settings.fps_limit = FPS_OPTIONS[(idx + 1) % len(FPS_OPTIONS)]
            self.settings.save(self.settings_file)

        def _toggle_backdrop():
            self.settings.show_backdrop = not self.settings.show_backdrop
            self.settings.save(self.settings_file)

        def _toggle_show_fps():
            self.settings.show_fps = not self.settings.show_fps
            self.settings.save(self.settings_file)

        def _cycle_win():
            idx = WINDOW_OPTIONS.index(self.settings.window_mode)
            self.settings.window_mode = WINDOW_OPTIONS[(idx + 1) % len(WINDOW_OPTIONS)]
            self.settings.save(self.settings_file)

        rows = [
            ("Giới hạn FPS", f"{self.settings.fps_limit} FPS", _toggle_fps),
            ("Nền tranh lịch sử", "BẬT" if self.settings.show_backdrop else "TẮT", _toggle_backdrop),
            ("Hiển thị FPS", "BẬT" if self.settings.show_fps else "TẮT", _toggle_show_fps),
            ("Kích thước cửa sổ (áp dụng lần mở sau)", WINDOW_LABELS[self.settings.window_mode], _cycle_win),
        ]
        y = panel.y + 82
        for lbl, val, cb in rows:
            ls = self.fonts.render(lbl, 15, COLORS["text"])
            self.screen.blit(ls, (panel.x + 28, y + 10))
            self._draw_button(pg.Rect(panel.right - 176, y, 148, 38), val, cb, tag=f"opt:{lbl}", font_size=14)
            y += 56

    def frame(self) -> None:
        self._hits.clear()
        if self.view == "title":
            self._draw_title()
        elif self.view == "chronicle":
            self._draw_chronicle()
        elif self.view == "settings":
            self._draw_settings()
        else:
            self._draw_play()
        if not self.headless:
            self.pg.display.flip()

    def target_fps(self) -> int:
        if not self._focused and self.settings.bg_throttle:
            return 15
        return self.settings.fps_limit

    def run(self) -> ReignsState:
        while self.running:
            for ev in self.pg.event.get():
                self.handle_event(ev)
            dt = self.clock.tick(self.target_fps()) / 1000.0
            self.fps_now = self.clock.get_fps() or float(self.target_fps())
            self.update(dt)
            self.frame()
        return self.state
