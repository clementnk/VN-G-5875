"""Bảng màu thân thiện phong cách sơn mài & giấy dó Việt Nam, quản lý phông chữ tiếng Việt và biểu tượng 4 trụ cột."""

from __future__ import annotations

import math
import os

# Bảng màu ấm áp, tương phản cao, dịu mắt và thân thiện (Sơn mài nâu trầm + Giấy dó kem + Vàng đồng)
COLORS = {
    "bg": (28, 22, 20),
    "panel": (42, 33, 29),
    "panel_soft": (56, 44, 38),
    "card": (248, 241, 226),
    "card_edge": (214, 198, 168),
    "card_back": (64, 46, 36),
    "gold": (216, 172, 84),
    "gold_soft": (168, 132, 68),
    "ink": (44, 33, 26),
    "ink_muted": (108, 92, 78),
    "text": (246, 238, 224),
    "text_muted": (196, 182, 164),
    "good": (108, 198, 134),
    "bad": (224, 102, 92),
    "accent": (232, 184, 88),
    "choice_l": (56, 98, 86),
    "choice_r": (146, 68, 58),
    "btn_bg": (58, 46, 40),
    "btn_hover": (78, 62, 52),
    "shadow": (14, 10, 8),
}

FONT_CANDIDATES = (
    (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf"),
    (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
    (r"C:\Windows\Fonts\tahoma.ttf", r"C:\Windows\Fonts\tahomabd.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"),
    ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
)


class FontBook:
    """Bộ đệm phông chữ hỗ trợ đầy đủ dấu tiếng Việt và ngắt dòng chuẩn."""

    def __init__(self, pg):
        self.pg = pg
        self.regular_path, self.bold_path = self._find_fonts()
        self._fonts: dict[tuple[int, bool], object] = {}
        self._render_cache: dict[tuple[str, int, tuple[int, int, int], bool], object] = {}

    @staticmethod
    def _find_fonts() -> tuple[str | None, str | None]:
        for reg, bold in FONT_CANDIDATES:
            if os.path.exists(reg):
                return reg, (bold if os.path.exists(bold) else reg)
        return None, None

    def get(self, size: int, bold: bool = False):
        key = (size, bold)
        f = self._fonts.get(key)
        if f is None:
            path = self.bold_path if bold else self.regular_path
            f = self.pg.font.Font(path, size)
            if path is None and bold:
                f.set_bold(True)
            self._fonts[key] = f
        return f

    def render(self, text: str, size: int, color: tuple[int, int, int], bold: bool = False):
        key = (text, size, color, bold)
        surf = self._render_cache.get(key)
        if surf is None:
            if len(self._render_cache) > 1200:
                self._render_cache.clear()
            surf = self.get(size, bold).render(text, True, color)
            self._render_cache[key] = surf
        return surf

    def wrap(self, text: str, max_width: int, size: int, bold: bool = False) -> list[str]:
        f = self.get(size, bold)
        lines: list[str] = []
        for para in text.split("\n"):
            words = para.split(" ")
            cur = ""
            for w in words:
                trial = w if not cur else f"{cur} {w}"
                if f.size(trial)[0] <= max_width or not cur:
                    cur = trial
                else:
                    lines.append(cur)
                    cur = w
            lines.append(cur)
        return lines


def draw_pillar_icon(pg, surface, pillar_id: str, cx: int, cy: int, radius: int, color: tuple[int, int, int]) -> None:
    """Vẽ biểu tượng vector sắc nét cho 4 trụ cột: Dân Tâm, Quân Lực, Ngân Khố, Chính Danh."""
    r = max(8, radius)
    if pillar_id == "people":
        # Bông sen / trái tim biểu trưng cho Dân Tâm
        pg.draw.circle(surface, color, (cx - r // 3, cy - r // 6), r // 3)
        pg.draw.circle(surface, color, (cx + r // 3, cy - r // 6), r // 3)
        pg.draw.polygon(surface, color, [
            (cx - int(r * 0.62), cy - r // 10),
            (cx + int(r * 0.62), cy - r // 10),
            (cx, cy + int(r * 0.65)),
        ])
    elif pillar_id == "military":
        # Khiên chiến binh biểu trưng cho Quân Lực
        pts = [
            (cx, cy - int(r * 0.72)),
            (cx + int(r * 0.62), cy - int(r * 0.42)),
            (cx + int(r * 0.50), cy + int(r * 0.25)),
            (cx, cy + int(r * 0.72)),
            (cx - int(r * 0.50), cy + int(r * 0.25)),
            (cx - int(r * 0.62), cy - int(r * 0.42)),
        ]
        pg.draw.polygon(surface, color, pts)
        pg.draw.line(surface, (42, 33, 29), (cx, cy - int(r * 0.42)), (cx, cy + int(r * 0.42)), 2)
        pg.draw.line(surface, (42, 33, 29), (cx - int(r * 0.32), cy - int(r * 0.08)), (cx + int(r * 0.32), cy - int(r * 0.08)), 2)
    elif pillar_id == "treasury":
        # Đồng tiền cổ lỗ vuông biểu trưng cho Ngân Khố
        pg.draw.circle(surface, color, (cx, cy), int(r * 0.68))
        pg.draw.circle(surface, (42, 33, 29), (cx, cy), int(r * 0.50), 2)
        sq = max(4, int(r * 0.34))
        pg.draw.rect(surface, (42, 33, 29), (cx - sq // 2, cy - sq // 2, sq, sq))
    else:
        # Ngôi sao 5 cánh / Ấn triện biểu trưng cho Chính Danh
        pts = []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            rad = r * (0.76 if i % 2 == 0 else 0.34)
            pts.append((cx + int(math.cos(ang) * rad), cy + int(math.sin(ang) * rad)))
        pg.draw.polygon(surface, color, pts)
