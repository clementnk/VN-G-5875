"""Các khối giao diện (chữ, nút, thẻ, hàng danh sách...) và cách vẽ chúng bằng pygame.

Màn hình nào cũng là một `Page`: tiêu đề và danh sách khối xếp dọc. Mỗi khối tự vẽ ở
(x, y) với bề rộng w và trả về chiều cao đã dùng, nên trang dài bao nhiêu cũng cuộn được.
Nút bấm (`Btn`) mang một hàm `act`: bấm chuột vào là hàm chạy (giao diện lo phần sau đó:
vẽ lại, mở cửa sổ hỏi nếu có chuyện). Khối không biết gì về GameState, chỉ chữ và hàm.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

# --- màu ---------------------------------------------------------------------------------------

THEME = {
    "bg": (15, 18, 24), "panel": (24, 30, 39), "panel2": (32, 40, 52), "panel3": (44, 54, 68),
    "line": (58, 68, 82), "top": (24, 34, 52), "top2": (18, 26, 40), "nav": (19, 24, 32),
    "text": (228, 232, 236), "muted": (144, 156, 170), "title": (248, 246, 238), "accent": (218, 174, 82),
    "good": (110, 200, 118), "bad": (232, 92, 82), "warn": (236, 186, 78), "item": (224, 196, 118),
    "hp": (212, 72, 68), "res": (86, 152, 232), "xp": (156, 126, 228), "quest": (204, 152, 242),
    "btn": (42, 54, 70), "btn_hover": (58, 74, 96), "btn_off": (32, 38, 46), "primary": (164, 116, 42),
    "primary_hover": (194, 140, 56), "danger": (150, 48, 44), "danger_hover": (182, 62, 56),
    "selected": (48, 68, 96), "card": (29, 36, 47), "card_hover": (40, 50, 64), "card_off": (23, 28, 35),
    "combat": (80, 28, 28), "overlay": (6, 8, 12),
}
COLOR_ALIASES = {"buff": "good", "debuff": "bad", "label": "muted", "num": "accent", "key": "accent",
                 "item_supply": "item", "item_gear": "item", "inv_ritual": "quest"}


def color(name) -> tuple[int, int, int]:
    if isinstance(name, tuple):
        return name
    return THEME.get(COLOR_ALIASES.get(name, name), THEME["text"])


SIZES = {"small": 13, "body": 15, "h3": 16, "h2": 19, "h1": 24}


# --- bản vẽ --------------------------------------------------------------------------------------

class Canvas:
    """Bọc pygame: phông chữ (có lưu đệm), ngắt dòng, nút bấm ghi lại vùng bấm."""

    FONT_FILES = (
        (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf"),
        (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
        (r"C:\Windows\Fonts\tahoma.ttf", r"C:\Windows\Fonts\tahomabd.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"),
        ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    )

    def __init__(self, pg, surface):
        import os
        self.pg = pg
        self.surface = surface
        self.hits: list[tuple[object, Callable, str]] = []
        self.inputs: list[tuple[object, str]] = []
        self.mouse = (-1, -1)
        self.clip = None
        self._fonts: dict = {}
        self._line_h_cache: dict[int, int] = {}
        self._size_cache: dict = {}
        self._text_cache: dict = {}
        self._wrap_cache: dict = {}
        self.files = next(((r, b) for r, b in self.FONT_FILES if os.path.exists(r)), (None, None))
        if self.files[1] and not os.path.exists(self.files[1]):
            self.files = (self.files[0], self.files[0])

    @staticmethod
    def _trim_cache(d: dict, limit: int = 3000) -> None:
        """Xóa nửa cũ nhất thay vì xóa sạch để tránh giật khung hình."""
        if len(d) > limit:
            for k in list(d)[: limit // 2]:
                d.pop(k, None)

    def font(self, size: int, bold: bool = False):
        key = (size, bold)
        f = self._fonts.get(key)
        if f is None:
            path = self.files[1] if bold else self.files[0]
            f = self.pg.font.Font(path, size)
            if path is None and bold:
                f.set_bold(True)
            self._fonts[key] = f
        return f

    def size_of(self, s: str, size: int = 15, bold: bool = False) -> tuple[int, int]:
        key = (s, size, bold)
        res = self._size_cache.get(key)
        if res is None:
            self._trim_cache(self._size_cache, 4000)
            res = self.font(size, bold).size(s)
            self._size_cache[key] = res
        return res

    def line_h(self, size: int = 15) -> int:
        res = self._line_h_cache.get(size)
        if res is None:
            res = self.font(size).get_linesize()
            self._line_h_cache[size] = res
        return res

    def render(self, s: str, size: int, col, bold: bool = False):
        key = (s, size, col, bold)
        surf = self._text_cache.get(key)
        if surf is None:
            self._trim_cache(self._text_cache, 3000)
            surf = self.font(size, bold).render(s, True, col)
            self._text_cache[key] = surf
        return surf

    def text(self, s: str, x: int, y: int, col="text", size: int = 15, bold: bool = False) -> int:
        if not s:
            return 0
        surf = self.render(s, size, color(col), bold)
        if self.clip is None or (y + surf.get_height() >= self.clip.y and y <= self.clip.bottom):
            self.surface.blit(surf, (x, y))
        return surf.get_width()

    def wrap(self, s: str, width: int, size: int = 15, bold: bool = False) -> list[str]:
        key = (s, width, size, bold)
        out = self._wrap_cache.get(key)
        if out is not None:
            return out
        f = self.font(size, bold)
        out = []
        for para in s.split("\n"):
            words = para.split(" ")
            line = ""
            for word in words:
                trial = word if not line else line + " " + word
                if f.size(trial)[0] <= width or not line:
                    line = trial
                    while f.size(line)[0] > width and len(line) > 1:     # một từ dài hơn cả dòng
                        cut = len(line)
                        while cut > 1 and f.size(line[:cut])[0] > width:
                            cut -= 1
                        out.append(line[:cut])
                        line = line[cut:]
                else:
                    out.append(line)
                    line = word
            out.append(line)
        self._trim_cache(self._wrap_cache, 3000)
        self._wrap_cache[key] = out
        return out

    def rect(self, r, col, radius: int = 0, width: int = 0) -> None:
        self.pg.draw.rect(self.surface, color(col), r, width, border_radius=radius)

    def visible(self, r) -> bool:
        return self.clip is None or self.clip.colliderect(r)

    def hit(self, r, act: Callable | None, label: str = "") -> None:
        if act is not None and self.visible(r):
            area = r.clip(self.clip) if self.clip is not None else r
            self.hits.append((area, act, label))

    def hover(self, r) -> bool:
        return r.collidepoint(self.mouse) and (self.clip is None or self.clip.collidepoint(self.mouse))


# --- khối -----------------------------------------------------------------------------------------

@dataclass
class Btn:
    label: str
    act: Callable | None = None
    enabled: bool = True
    note: str = ""            # lý do không bấm được, hoặc ghi chú nhỏ
    kind: str = ""            # "" | "primary" | "danger" | "ghost"
    selected: bool = False

    def width(self, cv: Canvas) -> int:
        return cv.size_of(self.label, 14, self.kind == "primary")[0] + 22

    def draw(self, cv: Canvas, x: int, y: int, w: int | None = None, h: int = 30) -> int:
        pg = cv.pg
        w = w or self.width(cv)
        r = pg.Rect(x, y, w, h)
        hov = self.enabled and cv.hover(r)
        if not self.enabled:
            bg = "btn_off"
        elif self.kind == "primary":
            bg = "primary_hover" if hov else "primary"
        elif self.kind == "danger":
            bg = "danger_hover" if hov else "danger"
        elif self.selected:
            bg = "selected"
        else:
            bg = "btn_hover" if hov else "btn"
        cv.rect(r, bg, 5)
        if self.selected:
            cv.rect(r, "accent", 5, 1)
        label = self.label
        while cv.size_of(label, 14)[0] > w - 14 and len(label) > 4:
            label = label[:-2] + "…" if not label.endswith("…") else label[:-3] + "…"
        tw = cv.size_of(label, 14, self.kind == "primary")[0]
        cv.text(label, x + (w - tw) // 2, y + (h - cv.line_h(14)) // 2, "text" if self.enabled else "muted", 14,
                self.kind == "primary")
        if self.enabled:
            cv.hit(r, self.act, self.label)
        return h


class Block:
    def draw(self, cv: Canvas, x: int, y: int, w: int) -> int:     # pragma: no cover - giao diện
        raise NotImplementedError


@dataclass
class H(Block):
    """Tiêu đề mục."""
    text: str
    col: str = "title"
    size: str = "h3"
    note: str = ""

    def draw(self, cv, x, y, w):
        sz = SIZES[self.size]
        y += 6
        tw = cv.text(self.text, x, y, self.col, sz, True)
        if self.note:
            cv.text(self.note, x + tw + 10, y + (cv.line_h(sz) - cv.line_h(13)) // 2 + 1, "muted", 13)
        lh = cv.line_h(sz)
        cv.rect(cv.pg.Rect(x, y + lh + 2, w, 1), "line")
        return lh + 12


@dataclass
class P(Block):
    """Đoạn chữ tự ngắt dòng."""
    text: str
    col: str = "text"
    size: str = "body"
    bold: bool = False
    indent: int = 0

    def draw(self, cv, x, y, w):
        sz = SIZES[self.size]
        lh = cv.line_h(sz)
        lines = cv.wrap(self.text, w - self.indent, sz, self.bold) if self.text else [""]
        for i, line in enumerate(lines):
            cv.text(line, x + self.indent, y + i * lh, self.col, sz, self.bold)
        return lh * len(lines) + 2


@dataclass
class Spans(Block):
    """Một dòng nhiều màu: [(chữ, màu)], không ngắt dòng (cắt bớt nếu quá dài)."""
    parts: list
    size: str = "body"

    def draw(self, cv, x, y, w):
        sz = SIZES[self.size]
        cx = x
        for text, col in self.parts:
            if cx >= x + w:
                break
            cx += cv.text(text, cx, y, col, sz)
        return cv.line_h(sz) + 2


@dataclass
class KV(Block):
    """Bảng hai cột: nhãn bên trái, giá trị bên phải."""
    rows: list            # [(nhãn, giá trị, màu giá trị)]
    label_w: int = 150

    def draw(self, cv, x, y, w):
        lh = cv.line_h(15)
        h = 0
        for row in self.rows:
            label, value = row[0], row[1]
            col = row[2] if len(row) > 2 else "text"
            cv.text(label, x, y + h, "muted", 14)
            lines = cv.wrap(str(value), w - self.label_w, 15)
            for i, line in enumerate(lines):
                cv.text(line, x + self.label_w, y + h + i * lh, col, 15)
            h += lh * len(lines) + 2
        return h


@dataclass
class Buttons(Block):
    """Hàng nút, tự xuống dòng khi hết chỗ. `cols` > 0: chia đều thành lưới."""
    btns: list
    cols: int = 0

    def draw(self, cv, x, y, w):
        btns = [b for b in self.btns if b is not None]
        if not btns:
            return 0
        gap, h = 8, 30
        if self.cols:
            bw = (w - gap * (self.cols - 1)) // self.cols
            for i, b in enumerate(btns):
                r, c = divmod(i, self.cols)
                b.draw(cv, x + c * (bw + gap), y + r * (h + gap), bw, h)
            rows = (len(btns) + self.cols - 1) // self.cols
            return rows * (h + gap)
        cx, cy = x, y
        for b in btns:
            bw = min(w, b.width(cv))
            if cx > x and cx + bw > x + w:
                cx, cy = x, cy + h + gap
            b.draw(cv, cx, cy, bw, h)
            cx += bw + gap
        return cy - y + h + gap


@dataclass
class Row(Block):
    """Một dòng trong danh sách: chữ bên trái (dòng đầu đậm), nút bên phải."""
    title: str
    lines: list = field(default_factory=list)      # [(chữ, màu)] hoặc chữ
    btns: list = field(default_factory=list)
    col: str = "title"
    tag: str = ""                                  # nhãn nhỏ cạnh tiêu đề
    tag_col: str = "muted"
    act: Callable | None = None                    # bấm vào cả dòng
    selected: bool = False
    accent: str = ""                               # vạch màu bên trái

    def draw(self, cv, x, y, w):
        pg = cv.pg
        btns = [b for b in self.btns if b is not None]
        bw = sum(b.width(cv) for b in btns) + 8 * max(0, len(btns) - 1)
        if bw > w * 0.55:                          # nhiều nút: xuống dòng dưới chữ
            text_w, below = w - 20, True
        else:
            text_w, below = w - bw - 30, False
        lh, lh2 = cv.line_h(15), cv.line_h(13)
        lines = []
        for item in self.lines:
            text, col = (item, "muted") if isinstance(item, str) else item
            for part in cv.wrap(text, text_w, 13):
                lines.append((part, col))
        title_lines = cv.wrap(self.title, max(40, text_w - (cv.size_of(self.tag, 12)[0] + 12 if self.tag else 0)), 15, True)
        text_h = lh * len(title_lines) + lh2 * len(lines)
        h = max(text_h, 30 if not below else 0) + 14
        if below and btns:
            probe = Buttons(btns)
            h += self._btn_height(cv, probe, w - 20) + 2
        r = pg.Rect(x, y, w, h)
        if not cv.visible(r):
            return h + 6
        hov = self.act is not None and cv.hover(r)
        cv.rect(r, "selected" if self.selected else "card_hover" if hov else "card", 6)
        if self.accent:
            cv.rect(pg.Rect(x, y, 4, h), self.accent, 2)
        if self.act is not None:
            cv.hit(r, self.act, self.title)
        ty = y + 7
        for i, t in enumerate(title_lines):
            tw = cv.text(t, x + 12, ty + i * lh, self.col, 15, True)
            if i == 0 and self.tag:
                cv.text(self.tag, x + 12 + tw + 8, ty + 2, self.tag_col, 12)
        ty += lh * len(title_lines)
        for t, col in lines:
            cv.text(t, x + 12, ty, col, 13)
            ty += lh2
        if btns:
            if below:
                Buttons(btns).draw(cv, x + 10, ty + 4, w - 20)
            else:
                bx = x + w - bw - 10
                by = y + (h - 30) // 2
                for b in btns:
                    b.draw(cv, bx, by)
                    bx += b.width(cv) + 8
        return h + 6

    @staticmethod
    def _btn_height(cv, probe: "Buttons", w: int) -> int:
        cx, rows = 0, 1
        for b in probe.btns:
            bw = min(w, b.width(cv))
            if cx and cx + bw > w:
                rows, cx = rows + 1, 0
            cx += bw + 8
        return rows * 38


@dataclass
class Card:
    title: str
    lines: list = field(default_factory=list)      # [(chữ, màu)] hoặc chữ
    act: Callable | None = None
    enabled: bool = True
    selected: bool = False
    badge: str = ""
    badge_col: str = "muted"
    accent: str = ""


@dataclass
class Cards(Block):
    """Lưới thẻ bằng nhau (các khu trong vùng, các lựa chọn lớn)."""
    cards: list
    cols: int = 3
    min_h: int = 86

    def draw(self, cv, x, y, w):
        pg = cv.pg
        gap = 10
        cw = (w - gap * (self.cols - 1)) // self.cols
        heights = []
        for card in self.cards:
            n = sum(len(cv.wrap(t if isinstance(t, str) else t[0], cw - 20, 13)) for t in card.lines)
            heights.append(max(self.min_h, 40 + n * cv.line_h(13)))
        total = 0
        for row_start in range(0, len(self.cards), self.cols):
            row = self.cards[row_start:row_start + self.cols]
            rh = max(heights[row_start:row_start + self.cols])
            for i, card in enumerate(row):
                r = pg.Rect(x + i * (cw + gap), y + total, cw, rh)
                if not cv.visible(r):
                    continue
                hov = card.enabled and card.act is not None and cv.hover(r)
                bg = "selected" if card.selected else "card_off" if not card.enabled else "card_hover" if hov else "card"
                cv.rect(r, bg, 8)
                cv.rect(r, "accent" if card.selected else card.accent or "line", 8, 2 if card.selected or card.accent else 1)
                cv.text(card.title, r.x + 10, r.y + 8, "title" if card.enabled else "muted", 15, True)
                if card.badge:
                    bw = cv.size_of(card.badge, 12)[0]
                    cv.text(card.badge, r.right - bw - 10, r.y + 10, card.badge_col, 12)
                ty = r.y + 32
                for t in card.lines:
                    text, col = (t, "muted") if isinstance(t, str) else t
                    for part in cv.wrap(text, cw - 20, 13):
                        cv.text(part, r.x + 10, ty, col, 13)
                        ty += cv.line_h(13)
                if card.enabled and card.act is not None:
                    cv.hit(r, card.act, card.title)
            total += rh + gap
        return total


@dataclass
class Bar(Block):
    label: str
    cur: float
    top: float
    col: str = "hp"
    text: str = ""

    def draw(self, cv, x, y, w):
        pg = cv.pg
        cv.text(self.label, x, y, "muted", 13)
        bx, bw = x + 90, max(40, w - 90 - 70)
        r = pg.Rect(bx, y + 4, bw, 10)
        cv.rect(r, "panel3", 4)
        frac = 0 if self.top <= 0 else max(0.0, min(1.0, self.cur / self.top))
        if frac:
            cv.rect(pg.Rect(bx, y + 4, max(4, int(bw * frac)), 10), self.col, 4)
        cv.text(self.text or f"{self.cur:g}/{self.top:g}", bx + bw + 8, y, "text", 13)
        return cv.line_h(13) + 4


@dataclass
class Gap(Block):
    h: int = 8

    def draw(self, cv, x, y, w):
        return self.h


@dataclass
class Input(Block):
    """Ô gõ chữ. Giá trị nằm ở `values[key]` (do giao diện giữ)."""
    key: str
    values: dict
    placeholder: str = ""
    focus: Callable | None = None
    focused: bool = False

    def draw(self, cv, x, y, w):
        pg = cv.pg
        r = pg.Rect(x, y, min(w, 420), 34)
        cv.rect(r, "panel3", 5)
        cv.rect(r, "accent" if self.focused else "line", 5, 2 if self.focused else 1)
        value = self.values.get(self.key, "")
        if value:
            tw = cv.text(value, r.x + 10, r.y + 7, "text", 16)
        else:
            tw = 0
            cv.text(self.placeholder, r.x + 10, r.y + 7, "muted", 16)
        if self.focused:
            cv.rect(pg.Rect(r.x + 11 + tw, r.y + 8, 2, 18), "accent")
        cv.hit(r, self.focus, f"input:{self.key}")
        cv.inputs.append((r, self.key))
        return 42


@dataclass
class Banner(Block):
    """Ảnh pixel art (ví dụ banner mở đầu Kingdom) phóng đại sắc nét không làm mờ."""
    surface: object
    max_h: int = 210
    _scaled: dict = field(default_factory=dict, repr=False)

    def draw(self, cv, x, y, w):
        if self.surface is None:
            return 0
        pg = cv.pg
        sw, sh = self.surface.get_size()
        bh = min(self.max_h, max(110, int(w * sh / max(1, sw))))
        bw = min(w, int(bh * sw / max(1, sh)))
        r = pg.Rect(x + (w - bw) // 2, y, bw, bh)
        if cv.visible(r):
            key = (id(self.surface), bw, bh)
            img = self._scaled.get(key)
            if img is None:
                img = pg.transform.scale(self.surface, (bw, bh))
                self._scaled[key] = img
            cv.surface.blit(img, r.topleft)
            cv.rect(r, "accent", 0, 1)
        return bh + 12


@dataclass
class Page:
    title: str
    blocks: list = field(default_factory=list)
    subtitle: str = ""
    width: int = 0                # cửa sổ nổi: bề rộng mong muốn
    closable: bool = True         # cửa sổ nổi: bấm Esc / nút X để đóng
    default: Callable | None = None   # Enter

    def add(self, *blocks) -> "Page":
        self.blocks.extend(b for b in blocks if b is not None)
        return self
