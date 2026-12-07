"""Trình vẽ chân dung nhân vật phong cách Reigns gọn đẹp, đậm bản sắc lịch sử Việt Nam 1858–1975."""

from __future__ import annotations

import math

# Bảng phối màu dịu mắt cho từng vai trò nhân vật trên nền thẻ bài
PORTRAIT_THEMES: dict[str, tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]] = {
    # kind -> (nền thẻ, màu áo chính, màu nhấn)
    "king": ((236, 206, 148), (196, 138, 42), (168, 42, 42)),
    "mandarin": ((196, 214, 228), (52, 78, 114), (212, 168, 76)),
    "general": ((228, 198, 186), (92, 108, 74), (196, 62, 54)),
    "rebel": ((226, 204, 182), (98, 68, 48), (188, 56, 48)),
    "scholar": ((212, 222, 208), (56, 66, 62), (186, 148, 86)),
    "peasant": ((224, 218, 188), (124, 88, 58), (214, 184, 108)),
    "merchant": ((238, 214, 174), (154, 62, 52), (228, 182, 72)),
    "healer": ((206, 224, 214), (156, 112, 58), (104, 168, 128)),
    "woman": ((236, 210, 206), (168, 68, 82), (232, 192, 108)),
    "colonial": ((204, 212, 224), (62, 74, 96), (186, 66, 66)),
    "warlord": ((208, 196, 196), (48, 44, 48), (196, 66, 56)),
    "artisan": ((226, 212, 192), (112, 76, 52), (192, 144, 72)),
    "spy": ((194, 200, 212), (48, 54, 68), (166, 136, 84)),
    "hero": ((242, 218, 166), (134, 122, 92), (214, 58, 50)),
}


class PortraitBank:
    """Bộ đệm vẽ chân dung nhân vật Reigns kích thước 220×220 (vẽ 1 lần, tái sử dụng 0 tốn CPU)."""

    def __init__(self, pg):
        self.pg = pg
        self._cache: dict[tuple[str, int], object] = {}

    def get(self, kind: str, size: int = 220):
        k = kind if kind in PORTRAIT_THEMES else "scholar"
        key = (k, size)
        surf = self._cache.get(key)
        if surf is None:
            base = self._render_220(k)
            surf = base if size == 220 else self.pg.transform.smoothscale(base, (size, size))
            self._cache[key] = surf
        return surf

    def _render_220(self, kind: str):
        pg = self.pg
        s = pg.Surface((220, 220), pg.SRCALPHA)
        bg, robe, accent = PORTRAIT_THEMES[kind]
        skin = (238, 204, 174)
        skin_s = (212, 172, 142)
        hair = (44, 34, 30)
        outline = (46, 36, 30)

        # Nền màu ấm với vòng hào quang họa tiết mềm ở giữa (đặc trưng Reigns)
        s.fill(bg)
        halo_col = tuple(min(255, c + 16) for c in bg)
        pg.draw.circle(s, halo_col, (110, 108), 86)
        pg.draw.circle(s, tuple(max(0, c - 14) for c in bg), (110, 108), 86, 2)

        # Họa tiết tia sáng nhẹ phía sau cho Vua / Anh hùng
        if kind in ("king", "hero"):
            for i in range(12):
                ang = i * math.pi / 6
                x2 = 110 + int(math.cos(ang) * 92)
                y2 = 104 + int(math.sin(ang) * 92)
                pg.draw.line(s, tuple(min(255, c + 24) for c in bg), (110, 104), (x2, y2), 3)

        # Thân & vai áo
        pg.draw.ellipse(s, robe, (38, 146, 144, 118))
        pg.draw.ellipse(s, outline, (38, 146, 144, 118), 3)
        # Cổ áo & vạt chéo truyền thống Việt Nam
        pg.draw.polygon(s, accent, [(84, 152), (110, 188), (136, 152), (124, 148), (110, 168), (96, 148)])
        if kind in ("general", "colonial"):
            # Cầu vai quân phục
            pg.draw.rect(s, accent, (48, 158, 28, 10), border_radius=4)
            pg.draw.rect(s, accent, (144, 158, 28, 10), border_radius=4)
        elif kind == "rebel":
            # Khăn rằn quàng cổ đặc trưng Nam Bộ
            pg.draw.rect(s, (236, 232, 224), (82, 144, 56, 16), border_radius=6)
            for gx in range(88, 134, 8):
                pg.draw.line(s, outline, (gx, 144), (gx, 160), 2)
        elif kind == "healer":
            # Chuỗi hạt gỗ
            for bi in range(7):
                bx = 82 + bi * 9
                by = 158 + int(math.sin(bi / 6 * math.pi) * 14)
                pg.draw.circle(s, (118, 76, 42), (bx, by), 4)

        # Cổ
        pg.draw.rect(s, skin_s, (96, 128, 28, 24), border_radius=8)

        # Tóc dài phía sau cho nhân vật nữ
        if kind == "woman":
            pg.draw.ellipse(s, hair, (64, 56, 92, 116))

        # Khuôn mặt mềm mại, thân thiện
        pg.draw.ellipse(s, skin, (74, 62, 72, 82))
        pg.draw.ellipse(s, outline, (74, 62, 72, 82), 3)
        # Tai
        pg.draw.circle(s, skin, (74, 104), 8)
        pg.draw.circle(s, skin, (146, 104), 8)
        # Má hồng nhẹ
        pg.draw.ellipse(s, (232, 174, 158), (82, 108, 14, 8))
        pg.draw.ellipse(s, (232, 174, 158), (124, 108, 14, 8))

        # Mắt & chân mày biểu cảm
        eye_y = 98
        if kind == "spy":
            # Ánh mắt sắc dưới vành mũ
            pg.draw.rect(s, outline, (88, eye_y - 2, 14, 4), border_radius=2)
            pg.draw.rect(s, outline, (118, eye_y - 2, 14, 4), border_radius=2)
        else:
            pg.draw.circle(s, outline, (96, eye_y), 4)
            pg.draw.circle(s, outline, (124, eye_y), 4)
            pg.draw.circle(s, (255, 255, 255), (95, eye_y - 1), 1)
            pg.draw.circle(s, (255, 255, 255), (123, eye_y - 1), 1)
            brow_col = (210, 206, 198) if kind in ("scholar", "hero") else hair
            pg.draw.line(s, brow_col, (88, eye_y - 10), (104, eye_y - 11), 3)
            pg.draw.line(s, brow_col, (116, eye_y - 11), (132, eye_y - 10), 3)

        # Mũi & miệng
        pg.draw.line(s, skin_s, (110, 100), (108, 112), 2)
        if kind in ("woman", "peasant", "merchant", "healer", "hero"):
            pg.draw.arc(s, outline, (98, 114, 24, 14), math.pi + 0.35, 2 * math.pi - 0.35, 2)
        else:
            pg.draw.line(s, outline, (101, 122), (119, 122), 2)

        # Râu đặc trưng
        if kind in ("scholar", "hero"):
            beard_c = (218, 214, 206)
            pg.draw.polygon(s, beard_c, [(98, 128), (122, 128), (110, 152)])
            pg.draw.arc(s, beard_c, (92, 114, 36, 14), 0.2, math.pi - 0.2, 3)
        elif kind == "colonial":
            pg.draw.arc(s, (124, 86, 54), (90, 114, 22, 10), 0.1, math.pi - 0.2, 4)
            pg.draw.arc(s, (124, 86, 54), (108, 114, 22, 10), 0.2, math.pi - 0.1, 4)
        elif kind in ("king", "mandarin", "warlord"):
            pg.draw.polygon(s, hair, [(102, 132), (118, 132), (110, 146)])

        # Mũ / nón lịch sử Việt Nam đặc trưng
        if kind == "peasant":
            # Nón lá chóp thanh thoát
            pg.draw.polygon(s, (226, 202, 136), [(110, 18), (30, 82), (190, 82)])
            pg.draw.polygon(s, outline, [(110, 18), (30, 82), (190, 82)], 3)
            pg.draw.line(s, (186, 158, 96), (110, 18), (82, 80), 2)
            pg.draw.line(s, (186, 158, 96), (110, 18), (138, 80), 2)
        elif kind == "king":
            # Mũ bình thiên / vương miện vàng nhà Nguyễn
            pg.draw.rect(s, (224, 178, 66), (72, 44, 76, 26), border_radius=6)
            pg.draw.rect(s, outline, (72, 44, 76, 26), 3, border_radius=6)
            pg.draw.rect(s, (186, 46, 46), (62, 36, 96, 12), border_radius=4)
            pg.draw.circle(s, (246, 212, 98), (110, 56), 6)
        elif kind == "mandarin":
            # Mũ cánh chuồn quan đại thần
            pg.draw.ellipse(s, (38, 42, 52), (72, 42, 76, 32))
            pg.draw.ellipse(s, (46, 52, 64), (36, 54, 42, 14))
            pg.draw.ellipse(s, (46, 52, 64), (142, 54, 42, 14))
            pg.draw.rect(s, (216, 174, 76), (104, 50, 12, 12), border_radius=2)
        elif kind == "general":
            # Mũ cối / mũ chiến binh có sao vàng
            pg.draw.ellipse(s, (78, 96, 62), (62, 42, 96, 40))
            pg.draw.ellipse(s, outline, (62, 42, 96, 40), 3)
            pg.draw.rect(s, (62, 78, 48), (54, 68, 112, 10), border_radius=5)
            pg.draw.circle(s, (196, 52, 46), (110, 58), 9)
            pg.draw.circle(s, (242, 206, 78), (110, 58), 4)
        elif kind == "scholar":
            # Khăn đóng truyền thống
            pg.draw.ellipse(s, (42, 38, 40), (68, 46, 84, 30))
            pg.draw.line(s, (78, 72, 76), (76, 60), (144, 60), 2)
        elif kind == "rebel" or kind == "artisan":
            # Băng đô / khăn chít đầu
            pg.draw.arc(s, hair, (70, 52, 80, 44), 0, math.pi, 10)
            pg.draw.rect(s, accent, (72, 64, 76, 12), border_radius=4)
            pg.draw.polygon(s, accent, [(144, 68), (168, 78), (160, 88), (142, 76)])
        elif kind == "colonial":
            # Mũ kepi thuộc địa
            pg.draw.rect(s, (52, 64, 86), (74, 42, 72, 26), border_radius=6)
            pg.draw.rect(s, (186, 62, 58), (74, 58, 72, 8))
            pg.draw.rect(s, outline, (66, 66, 88, 8), border_radius=3)
        elif kind == "spy":
            # Mũ phớt rộng vành
            pg.draw.ellipse(s, (42, 46, 58), (44, 62, 132, 18))
            pg.draw.rect(s, (48, 54, 68), (72, 40, 76, 28), border_radius=8)
            pg.draw.rect(s, accent, (72, 58, 76, 6))
        elif kind == "merchant":
            # Mũ tròn gấm đỏ đính ngọc
            pg.draw.ellipse(s, (148, 48, 44), (72, 44, 76, 32))
            pg.draw.circle(s, (238, 194, 78), (110, 56), 6)
        elif kind == "warlord":
            # Khăn đen ngang trán
            pg.draw.rect(s, (36, 34, 38), (70, 54, 80, 18), border_radius=5)
            pg.draw.circle(s, accent, (110, 63), 5)
        elif kind == "woman":
            # Tóc mái mềm + khăn mỏ quạ / cài tóc vàng
            pg.draw.arc(s, hair, (72, 54, 76, 40), 0.1, math.pi - 0.1, 12)
            pg.draw.circle(s, accent, (138, 76), 6)
        else:
            # Tóc bạc nhẹ cho hero / healer
            tcol = (212, 208, 200) if kind == "hero" else (112, 96, 84)
            pg.draw.arc(s, tcol, (72, 54, 76, 38), 0.1, math.pi - 0.1, 10)

        return s
