"""Trình vẽ chân dung tranh sơn dầu trừu tượng phong cách Disco Elysium, bối cảnh lịch sử Việt Nam 1858–1975."""

from __future__ import annotations

import math

# kind -> (bg_dark, bg_mid, aura, robe, accent, skin_lit, skin_shadow)
PORTRAIT_THEMES: dict[str, tuple[tuple[int, int, int], ...]] = {
    "king": ((36, 22, 20), (92, 52, 32), (226, 173, 66), (158, 104, 32), (201, 56, 46), (233, 196, 150), (122, 77, 52)),
    "mandarin": ((20, 32, 44), (45, 76, 99), (212, 166, 82), (38, 60, 84), (223, 178, 86), (228, 194, 154), (95, 73, 64)),
    "general": ((29, 33, 24), (74, 78, 54), (212, 84, 62), (73, 84, 57), (214, 72, 56), (226, 186, 144), (105, 72, 54)),
    "rebel": ((36, 23, 21), (97, 50, 36), (227, 108, 62), (82, 55, 40), (204, 59, 48), (224, 179, 136), (107, 64, 48)),
    "scholar": ((23, 35, 34), (53, 82, 78), (201, 166, 98), (43, 54, 52), (212, 168, 92), (228, 196, 156), (100, 80, 66)),
    "peasant": ((33, 28, 20), (90, 73, 46), (224, 190, 110), (99, 68, 44), (217, 180, 88), (223, 169, 126), (102, 64, 44)),
    "merchant": ((40, 20, 22), (102, 40, 42), (235, 181, 74), (124, 44, 40), (234, 185, 78), (232, 192, 148), (120, 72, 56)),
    "healer": ((21, 36, 32), (47, 87, 75), (130, 196, 156), (124, 86, 44), (120, 191, 148), (230, 196, 154), (94, 76, 64)),
    "woman": ((38, 22, 32), (99, 49, 68), (235, 184, 110), (143, 52, 72), (234, 184, 106), (238, 208, 178), (125, 79, 74)),
    "colonial": ((24, 31, 42), (58, 75, 99), (201, 88, 78), (52, 65, 86), (196, 68, 60), (235, 208, 182), (101, 88, 94)),
    "warlord": ((24, 21, 24), (61, 44, 48), (212, 70, 56), (36, 32, 38), (212, 70, 56), (221, 176, 136), (97, 63, 54)),
    "artisan": ((36, 24, 18), (94, 56, 32), (230, 148, 66), (89, 59, 40), (227, 152, 68), (223, 169, 128), (108, 66, 46)),
    "spy": ((18, 22, 32), (41, 51, 71), (196, 156, 86), (35, 41, 56), (200, 160, 88), (214, 184, 152), (76, 70, 74)),
    "hero": ((38, 25, 20), (110, 61, 36), (240, 191, 82), (110, 100, 72), (217, 61, 50), (236, 208, 166), (122, 82, 56)),
}


class PortraitBank:
    """Bộ đệm vẽ chân dung sơn dầu trừu tượng kiểu Disco Elysium (220×220, vẽ 1 lần, 0 tốn CPU)."""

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

    def _poly(self, s, col, pts, alpha: int = 255):
        pg = self.pg
        if alpha >= 255:
            pg.draw.polygon(s, col, pts)
        else:
            ov = pg.Surface(s.get_size(), pg.SRCALPHA)
            pg.draw.polygon(ov, (*col, alpha), pts)
            s.blit(ov, (0, 0))

    def _render_220(self, kind: str):
        pg = self.pg
        s = pg.Surface((220, 220), pg.SRCALPHA)
        bg_dark, bg_mid, aura, robe, accent, skin_lit, skin_shadow = PORTRAIT_THEMES[kind]
        ink = (25, 19, 17)

        # 1. Nền sơn dầu đa lớp & các mảng dao bay trừu tượng
        s.fill(bg_dark)
        self._poly(s, bg_mid, [(0, 0), (140, 0), (84, 220), (0, 220)], 165)
        self._poly(s, aura, [(146, 0), (220, 0), (220, 155), (112, 86)], 44)
        self._poly(s, ink, [(0, 152), (220, 96), (220, 220), (0, 220)], 92)
        self._poly(s, aura, [(54, 34), (168, 24), (186, 118), (44, 126)], 38)
        self._poly(s, aura, [(16, 42), (198, 52), (198, 62), (16, 52)], 48)
        self._poly(s, accent, [(12, 166), (208, 134), (208, 152), (12, 182)], 42)

        if kind in ("king", "hero"):
            self._poly(s, aura, [(110, 92), (18, 10), (68, 0)], 84)
            self._poly(s, aura, [(110, 92), (156, 0), (212, 18)], 72)
            self._poly(s, accent, [(110, 92), (220, 76), (220, 124)], 64)
        elif kind in ("healer", "scholar"):
            pg.draw.circle(s, aura, (112, 96), 76, 3)

        # 2. Vai & trang phục khối góc cạnh chiaroscuro
        self._poly(s, robe, [(22, 220), (44, 156), (88, 144), (134, 146), (182, 162), (204, 220)])
        self._poly(s, ink, [(110, 145), (182, 162), (204, 220), (118, 220)], 110)
        self._poly(s, aura, [(44, 156), (88, 144), (96, 220), (26, 220)], 42)
        self._poly(s, accent, [(82, 148), (112, 194), (140, 148), (124, 144), (110, 174), (96, 144)])
        if kind == "rebel":
            self._poly(s, (230, 223, 208), [(78, 142), (142, 146), (136, 168), (82, 164)])
            for gx in (88, 100, 112, 124, 134):
                pg.draw.line(s, ink, (gx, 143), (gx - 2, 166), 3)
        elif kind in ("general", "colonial"):
            self._poly(s, accent, [(40, 156), (76, 148), (72, 162), (36, 168)])
            self._poly(s, accent, [(146, 150), (182, 160), (176, 172), (144, 162)])
        elif kind == "merchant":
            self._poly(s, aura, [(88, 166), (132, 166), (124, 186), (96, 186)], 210)

        # 3. Tóc dài cho nhân vật nữ
        if kind == "woman":
            self._poly(s, ink, [(62, 62), (158, 56), (168, 164), (134, 174), (68, 164), (54, 110)], 235)
            pg.draw.line(s, accent, (62, 84), (54, 152), 3)
            pg.draw.line(s, accent, (156, 80), (166, 148), 3)

        # 4. Cổ & khuôn mặt chia mảng sáng / tối kiểu tranh biểu hiện
        self._poly(s, skin_shadow, [(94, 126), (126, 126), (122, 154), (98, 154)])
        self._poly(s, skin_lit, [(74, 70), (112, 56), (146, 72), (142, 118), (112, 144), (78, 120)])
        self._poly(s, skin_shadow, [(111, 56), (146, 72), (142, 118), (112, 144), (106, 112), (114, 88)], 225)
        self._poly(s, aura, [(76, 86), (106, 82), (98, 118), (80, 114)], 56)
        self._poly(s, ink, [(110, 82), (116, 110), (105, 112)], 72)
        pg.draw.lines(s, ink, False, [(74, 70), (78, 120), (112, 144), (142, 118)], 3)

        # 5. Hốc mắt sâu & ánh nhìn ấn tượng
        if kind in ("spy", "peasant"):
            self._poly(s, ink, [(74, 78), (146, 78), (144, 104), (76, 100)], 195)
            pg.draw.rect(s, aura, (91, 94, 7, 3))
            pg.draw.rect(s, aura, (122, 94, 7, 3))
        else:
            self._poly(s, ink, [(82, 91), (105, 89), (102, 102), (84, 100)], 185)
            self._poly(s, ink, [(116, 89), (138, 91), (136, 101), (118, 102)], 210)
            pg.draw.rect(s, (247, 239, 224), (91, 94, 6, 4))
            pg.draw.rect(s, (232, 224, 210), (123, 94, 6, 4))
            pg.draw.rect(s, ink, (93, 95, 3, 3))
            pg.draw.rect(s, ink, (125, 95, 3, 3))
            pg.draw.line(s, ink, (80, 86), (106, 84), 3)
            pg.draw.line(s, ink, (115, 84), (140, 87), 3)

        # 6. Miệng & râu nét cọ phóng khoáng
        if kind == "woman":
            self._poly(s, accent, [(100, 121), (112, 119), (122, 121), (112, 126)])
        else:
            pg.draw.lines(s, ink, False, [(98, 122), (112, 124), (123, 121)], 3)
        if kind in ("scholar", "hero"):
            self._poly(s, (230, 223, 208), [(94, 124), (128, 124), (114, 158), (102, 148)], 235)
        elif kind == "colonial":
            self._poly(s, (107, 68, 40), [(88, 118), (110, 114), (134, 119), (124, 125), (110, 121), (96, 125)])
        elif kind in ("king", "mandarin", "warlord"):
            self._poly(s, ink, [(100, 128), (122, 128), (111, 148)], 225)

        # 7. Mũ / nón lịch sử Việt Nam theo mảng khối sơn dầu
        if kind == "peasant":
            self._poly(s, (216, 181, 102), [(110, 14), (18, 82), (202, 82)])
            self._poly(s, (130, 94, 44), [(110, 14), (202, 82), (116, 82)], 165)
            pg.draw.polygon(s, ink, [(110, 14), (18, 82), (202, 82)], 3)
        elif kind == "king":
            self._poly(s, (216, 162, 56), [(68, 46), (152, 44), (148, 74), (72, 74)])
            pg.draw.polygon(s, ink, [(68, 46), (152, 44), (148, 74), (72, 74)], 3)
            self._poly(s, accent, [(56, 34), (164, 34), (158, 48), (62, 48)])
            self._poly(s, (247, 226, 160), [(102, 52), (118, 52), (110, 66)])
        elif kind == "mandarin":
            self._poly(s, (30, 36, 48), [(72, 40), (148, 40), (152, 72), (68, 72)])
            self._poly(s, (44, 54, 72), [(28, 56), (72, 50), (70, 66), (32, 68)])
            self._poly(s, (24, 30, 40), [(148, 50), (192, 56), (188, 68), (150, 66)])
            pg.draw.rect(s, aura, (103, 49, 14, 14))
        elif kind == "general":
            self._poly(s, (79, 94, 62), [(58, 66), (78, 38), (142, 38), (164, 68), (110, 76)])
            self._poly(s, ink, [(110, 38), (142, 38), (164, 68), (110, 76)], 105)
            pg.draw.polygon(s, ink, [(58, 66), (78, 38), (142, 38), (164, 68), (110, 76)], 3)
            pts = []
            for i in range(10):
                ang = -math.pi / 2 + i * math.pi / 5
                r = 11 if i % 2 == 0 else 5
                pts.append((110 + int(math.cos(ang) * r), 56 + int(math.sin(ang) * r)))
            pg.draw.polygon(s, aura, pts)
        elif kind == "scholar":
            self._poly(s, (36, 34, 36), [(66, 54), (88, 40), (134, 40), (154, 56), (146, 74), (74, 74)])
            pg.draw.line(s, aura, (72, 58), (148, 54), 2)
        elif kind in ("rebel", "artisan"):
            self._poly(s, ink, [(68, 52), (152, 52), (148, 72), (72, 72)])
            self._poly(s, accent, [(70, 60), (150, 58), (148, 72), (72, 74)])
            self._poly(s, accent, [(146, 62), (178, 74), (166, 86), (144, 72)])
        elif kind == "colonial":
            self._poly(s, (45, 59, 82), [(72, 38), (146, 38), (150, 68), (70, 68)])
            self._poly(s, accent, [(70, 56), (150, 56), (150, 66), (70, 66)])
            self._poly(s, ink, [(62, 66), (158, 66), (152, 75), (66, 75)])
        elif kind == "spy":
            self._poly(s, (29, 34, 46), [(34, 68), (186, 62), (176, 78), (44, 80)])
            self._poly(s, (40, 48, 66), [(68, 36), (146, 34), (152, 66), (66, 68)])
            self._poly(s, aura, [(66, 56), (152, 54), (152, 62), (66, 64)])
        elif kind == "merchant":
            self._poly(s, (130, 40, 36), [(72, 44), (148, 44), (154, 70), (66, 70)])
            self._poly(s, aura, [(103, 50), (117, 50), (110, 64)])
        elif kind == "warlord":
            self._poly(s, (28, 26, 30), [(68, 48), (152, 48), (150, 72), (70, 72)])
            self._poly(s, accent, [(70, 56), (150, 56), (150, 65), (70, 65)])
        elif kind == "woman":
            self._poly(s, ink, [(68, 54), (110, 40), (152, 54), (146, 74), (110, 62), (74, 74)])
            self._poly(s, aura, [(134, 64), (148, 60), (144, 74)])
        else:
            hc = (221, 214, 200) if kind == "hero" else (102, 88, 74)
            self._poly(s, hc, [(70, 56), (110, 40), (150, 56), (146, 74), (110, 60), (74, 74)])

        # 8. Viền góc nhấn phong cách phòng tranh sơn dầu
        pg.draw.lines(s, aura, False, [(14, 42), (14, 14), (48, 14)], 2)
        pg.draw.lines(s, aura, False, [(206, 178), (206, 206), (172, 206)], 2)
        pg.draw.rect(s, ink, (0, 0, 220, 220), 4)
        return s
