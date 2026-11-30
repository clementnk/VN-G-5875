"""Tài nguyên và sprite pixel art phong cách Kingdom Two Crowns cho Việt Nam 1858–1975.

- Nền panorama 7 địa hình + banner mở đầu: ảnh pixel art nạp từ `assets/pixel/` (tạo bằng Gemini,
  chuẩn hóa bảng màu và ghép đối xứng ngang liền mạch 960×164 để cuộn vô tận không mối nối).
- Sprite nhân vật, thú, phương tiện, công trình, đồ vật: vẽ theo lưới pixel 1:1 chuẩn xác, lưu đệm
  Surface một lần duy nhất (`convert_alpha`), 0 cấp phát bộ nhớ trong vòng lặp 60 FPS.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from game.paths import assets_dir

# Bảng màu chuẩn Kingdom Vietnam (ấm – trầm – tương phản rõ)
PAL = {
    "outline": (18, 16, 22),
    "skin": (222, 178, 138),
    "skin_s": (184, 136, 98),
    "hair": (26, 22, 24),
    "hat_straw": (208, 180, 112),
    "hat_straw_s": (158, 128, 72),
    "indigo": (40, 56, 86),
    "indigo_h": (66, 90, 132),
    "indigo_s": (24, 34, 54),
    "brown": (108, 74, 48),
    "brown_h": (146, 102, 66),
    "brown_s": (70, 46, 30),
    "khaki": (152, 136, 94),
    "khaki_h": (186, 170, 124),
    "khaki_s": (106, 92, 62),
    "olive": (76, 94, 58),
    "olive_h": (108, 130, 82),
    "olive_s": (48, 62, 38),
    "crimson": (176, 46, 44),
    "crimson_h": (218, 78, 68),
    "crimson_s": (116, 28, 30),
    "gold": (232, 188, 74),
    "gold_h": (252, 226, 128),
    "gold_s": (168, 124, 38),
    "teal": (54, 134, 148),
    "teal_h": (88, 176, 188),
    "teal_s": (32, 86, 98),
    "wood": (114, 76, 44),
    "wood_h": (154, 108, 66),
    "wood_s": (72, 46, 26),
    "thatch": (178, 146, 86),
    "thatch_s": (128, 98, 52),
    "tile_red": (148, 64, 48),
    "tile_red_s": (98, 40, 30),
    "stone": (116, 120, 126),
    "stone_h": (156, 160, 166),
    "stone_s": (72, 76, 84),
    "steel": (172, 182, 194),
    "steel_s": (108, 118, 130),
    "lantern": (255, 196, 84),
    "lantern_r": (236, 76, 46),
    "fire": (255, 164, 52),
    "fire_h": (255, 232, 124),
    "purple": (174, 104, 224),
    "green": (78, 144, 68),
    "green_s": (44, 92, 42),
    "white": (238, 236, 228),
}

BIOME_FALLBACK_COLORS = {
    "rice": ((74, 98, 126), (176, 164, 122), (76, 98, 74), (118, 92, 62)),
    "urban": ((56, 74, 104), (146, 122, 98), (74, 66, 62), (96, 92, 86)),
    "urban_open": ((62, 82, 110), (154, 132, 106), (78, 74, 66), (104, 96, 84)),
    "forest": ((46, 76, 84), (96, 124, 112), (38, 72, 46), (74, 66, 48)),
    "citadel": ((68, 78, 94), (174, 144, 108), (102, 72, 62), (108, 104, 98)),
    "mountain": ((64, 88, 112), (148, 162, 174), (66, 88, 74), (94, 84, 70)),
    "mangrove": ((52, 84, 92), (148, 144, 114), (48, 78, 56), (86, 72, 54)),
    "rubber": ((76, 92, 102), (152, 152, 136), (62, 78, 54), (132, 74, 52)),
}


@dataclass(frozen=True)
class ActorStyle:
    body: str          # human | tiger | cobra | bear | hound
    tunic: tuple[int, int, int]
    tunic_h: tuple[int, int, int]
    tunic_s: tuple[int, int, int]
    hat: str           # non_la | kepi | pith | helmet | bandana | crown | none
    female: bool
    weapon: str        # none | blade | spear | rifle | pistol | bow
    shield: bool
    aura: str          # "" | gold | bad | good | quest


class PixelAtlas:
    """Kho lưu đệm toàn bộ ảnh nền và sprite pixel (tạo lười, tái dùng suốt phiên)."""

    def __init__(self, pg, headless: bool = False):
        self.pg = pg
        self.headless = headless
        self.pixel_dir: Path = assets_dir() / "pixel"
        self._bgs: dict[str, Any] = {}
        self._banner: Any = None
        self._banner_loaded = False
        self._sprites: dict[tuple, Any] = {}
        self._landmarks: dict[tuple, Any] = {}
        self._vehicles: dict[tuple, Any] = {}
        self._props: dict[tuple, Any] = {}
        self._glows: dict[tuple, Any] = {}

    def _surf(self, w: int, h: int, alpha: bool = True):
        s = self.pg.Surface((w, h), self.pg.SRCALPHA if alpha else 0)
        if not self.headless and self.pg.display.get_surface() is not None:
            return s.convert_alpha() if alpha else s.convert()
        return s

    # --- nền panorama & banner ---------------------------------------------------------------

    def banner(self):
        if not self._banner_loaded:
            self._banner_loaded = True
            p = self.pixel_dir / "title_banner.png"
            if p.exists():
                try:
                    im = self.pg.image.load(str(p))
                    self._banner = im.convert() if not self.headless else im
                except Exception:
                    self._banner = None
        return self._banner

    def biome_bg(self, biome: str):
        """Trả về nền panorama 960×164 liền mạch ngang (ghép [ảnh, lật ngang]) cho `biome`."""
        key = "urban" if biome == "urban_open" else biome
        if key in self._bgs:
            return self._bgs[key]
        p = self.pixel_dir / f"bg_{key}.png"
        base = None
        if p.exists():
            try:
                im = self.pg.image.load(str(p))
                base = im.convert() if not self.headless else im
            except Exception:
                base = None
        if base is None:
            base = self._procedural_bg(key)
        bw, bh = base.get_size()
        tiled = self._surf(bw * 2, bh, alpha=False)
        tiled.blit(base, (0, 0))
        tiled.blit(self.pg.transform.flip(base, True, False), (bw, 0))
        self._bgs[key] = tiled
        return tiled

    def _procedural_bg(self, biome: str):
        """Nền pixel dự phòng khi thiếu file PNG (vẫn đẹp, cùng kích thước 480×164)."""
        pg = self.pg
        sky_top, sky_bot, hill_col, road_col = BIOME_FALLBACK_COLORS.get(biome, BIOME_FALLBACK_COLORS["rice"])
        s = self._surf(480, 164, alpha=False)
        for y in range(136):
            t = y / 135.0
            c = tuple(int(sky_top[i] + (sky_bot[i] - sky_top[i]) * t) for i in range(3))
            pg.draw.line(s, c, (0, y), (480, y))
        # Dãy núi xa
        far = tuple(max(0, int(hill_col[i] * 0.8 + sky_bot[i] * 0.2)) for i in range(3))
        for x in range(0, 480, 2):
            import math
            h = int(28 + 18 * math.sin(x * 0.025) + 10 * math.cos(x * 0.06))
            pg.draw.line(s, far, (x, 136 - h), (x, 136), 2)
        # Bụi cây / công trình tầm trung
        mid = tuple(max(0, int(c * 0.72)) for c in hill_col)
        pg.draw.rect(s, mid, (0, 114, 480, 24))
        # Đường đi phẳng
        pg.draw.rect(s, (48, 72, 42), (0, 134, 480, 4))
        pg.draw.rect(s, road_col, (0, 138, 480, 22))
        pg.draw.rect(s, (38, 58, 34), (0, 158, 480, 6))
        return s

    # --- ánh sáng đèn lồng / lửa trại -------------------------------------------------------

    def glow(self, radius: int, color: tuple[int, int, int], alpha: int = 95):
        """Quầng sáng mềm cho BLEND_RGB_ADD: tô RGB suy giảm mượt trên nền đen (0,0,0)."""
        key = (radius, color, alpha)
        s = self._glows.get(key)
        if s is not None:
            return s
        s = self._surf(radius * 2, radius * 2, alpha=False)
        s.fill((0, 0, 0))
        strength = max(0.05, min(1.0, alpha / 255.0))
        steps = 10
        for i in range(steps, 0, -1):
            t = 1.0 - (i - 1) / steps          # 0 ở mép ngoài -> 1 ở tâm
            falloff = (t * t) * strength
            col = (int(color[0] * falloff), int(color[1] * falloff), int(color[2] * falloff))
            r = max(1, int(radius * i / steps))
            self.pg.draw.circle(s, col, (radius, radius), r)
        self._glows[key] = s
        return s

    # --- phân loại ngoại hình từ Actor thật -------------------------------------------------

    def actor_style(self, state, actor) -> ActorStyle:
        c = actor.character
        tags = getattr(actor, "tags", ()) or ()
        kind = getattr(actor, "kind", "") or ""
        if "human" not in tags and not actor.is_player:
            if "ho" in kind or "tiger" in kind:
                body = "tiger"
            elif "ran" in kind or "snake" in kind:
                body = "cobra"
            elif "gau" in kind or "bear" in kind:
                body = "bear"
            else:
                body = "hound"
            return ActorStyle(body, PAL["brown"], PAL["brown_h"], PAL["brown_s"], "none", False, "none", False,
                              "bad" if state.hostile(actor) else "")

        from game import camps, eras
        year = eras.current_year(state.data)
        female = getattr(c, "sex", "male") == "female"
        role = getattr(actor, "role", "")
        hostile = (not actor.is_player) and state.hostile(actor)
        famous = bool(getattr(actor, "famous", ""))
        worker = bool(getattr(actor, "worker", ""))
        companion = bool(getattr(actor, "companion", False)) or (actor in state.allies)

        # Màu áo & mũ theo vai trò / thời kỳ
        if actor.is_player:
            if year < 1886:
                tunic = (PAL["indigo"], PAL["indigo_h"], PAL["indigo_s"])
                hat = "non_la"
            elif year < 1945:
                tunic = (PAL["brown"], PAL["brown_h"], PAL["brown_s"])
                hat = "non_la"
            else:
                tunic = (PAL["olive"], PAL["olive_h"], PAL["olive_s"])
                hat = "pith"
            if c.armor is not None:
                aid = c.armor.id
                if "mu_sat" in aid or "giap" in aid:
                    hat = "helmet"
                elif "ao_toi" in aid:
                    tunic = (PAL["thatch"], PAL["gold"], PAL["thatch_s"])
            aura = "gold"
        elif famous:
            tunic = (PAL["crimson"], PAL["crimson_h"], PAL["crimson_s"])
            hat = "crown" if year < 1910 else "pith"
            aura = "gold"
        elif companion:
            tunic = (PAL["teal"], PAL["teal_h"], PAL["teal_s"])
            hat = "non_la" if year < 1945 else "pith"
            aura = "good"
        elif worker:
            tunic = (PAL["green"], PAL["olive_h"], PAL["green_s"])
            hat = "non_la"
            aura = "good"
        elif role == camps.MERCHANT:
            tunic = (PAL["gold_s"], PAL["gold"], PAL["brown_s"])
            hat = "non_la"
            aura = ""
        elif role == camps.GUARD or "linh" in kind or "quan" in kind or "bo_doi" in kind:
            if "phap" in kind or "tay" in kind or "le_duong" in kind or "khoxanh" in kind:
                tunic = (PAL["khaki"], PAL["khaki_h"], PAL["khaki_s"])
                hat = "kepi"
            elif "nhat" in kind:
                tunic = (PAL["khaki_s"], PAL["khaki"], PAL["brown_s"])
                hat = "kepi"
            elif year >= 1945:
                tunic = (PAL["olive"], PAL["olive_h"], PAL["olive_s"])
                hat = "pith"
            else:
                tunic = (PAL["crimson_s"], PAL["crimson"], PAL["outline"])
                hat = "helmet"
            aura = "bad" if hostile else ""
        elif hostile:
            tunic = (PAL["brown_s"], PAL["crimson"], PAL["outline"])
            hat = "bandana"
            aura = "bad"
        else:
            tunic = (PAL["brown"], PAL["brown_h"], PAL["brown_s"]) if (hash(actor.name) & 1) else (
                PAL["indigo"], PAL["indigo_h"], PAL["indigo_s"])
            hat = "non_la"
            aura = ""

        # Vũ khí trên tay
        wpn = c.weapon
        wkind = "none"
        if wpn is not None and wpn.id != "fists" and wpn.usable:
            if wpn.category == "ballistic":
                wkind = "pistol" if ("luc" in wpn.id or wpn.range == "near") else "rifle"
            elif "no" in wpn.id or "cung" in wpn.id:
                wkind = "bow"
            elif "giao" in wpn.id or "mac" in wpn.id or "gay" in wpn.id:
                wkind = "spear"
            else:
                wkind = "blade"

        shield = c.shield is not None and c.shield.usable
        return ActorStyle("human", tunic[0], tunic[1], tunic[2], hat, female, wkind, shield, aura)

    # --- vẽ sprite nhân vật & thú (24×30, mặt quay phải; lật khi quay trái) ----------------

    def actor_sprite(self, style: ActorStyle, pose: str = "idle", frame: int = 0, facing: int = 1):
        key = (style, pose, frame % 4, 1 if facing >= 0 else -1)
        surf = self._sprites.get(key)
        if surf is not None:
            return surf
        if style.body == "human":
            base = self._draw_human(style, pose, frame % 4)
        else:
            base = self._draw_beast(style.body, pose, frame % 4)
        if facing < 0:
            base = self.pg.transform.flip(base, True, False)
        if len(self._sprites) > 1200:
            self._sprites.clear()
        self._sprites[key] = base
        return base

    def _draw_human(self, st: ActorStyle, pose: str, frame: int):
        pg = self.pg
        w, h = 26, 30
        s = self._surf(w, h, alpha=True)
        O = PAL["outline"]
        bob = 1 if (pose == "walk" and frame in (1, 3)) or (pose == "idle" and frame >= 2) else 0
        lunge = 3 if pose == "attack" else 0

        # Gục / hấp hối
        if pose in ("dying", "dead"):
            pg.draw.ellipse(s, (0, 0, 0, 80), (4, 24, 18, 5))
            pg.draw.rect(s, st.tunic_s, (5, 21, 13, 5))
            pg.draw.rect(s, st.tunic, (6, 20, 10, 4))
            pg.draw.rect(s, PAL["skin"], (16, 20, 4, 4))
            if pose == "dying":
                pg.draw.rect(s, PAL["crimson_h"], (11, 18, 2, 2))
            return s

        cx = 11 + lunge
        # Bóng đất
        pg.draw.ellipse(s, (0, 0, 0, 90), (cx - 5, 26, 12, 4))

        # Chân động theo 4 frame bước đi
        leg_a = (-2, 0, 2, 0)[frame] if pose == "walk" else 0
        leg_b = (2, 0, -2, 0)[frame] if pose == "walk" else 0
        pg.draw.rect(s, O, (cx - 3 + leg_a, 21, 3, 7))
        pg.draw.rect(s, st.tunic_s, (cx - 2 + leg_a, 21, 2, 6))
        pg.draw.rect(s, O, (cx + 1 + leg_b, 21, 3, 7))
        pg.draw.rect(s, st.tunic_s, (cx + 1 + leg_b, 21, 2, 6))

        # Thân áo (nữ có tà dài hơn nhẹ)
        body_y = 12 + bob
        pg.draw.rect(s, O, (cx - 4, body_y, 9, 10 + (1 if st.female else 0)))
        pg.draw.rect(s, st.tunic, (cx - 3, body_y + 1, 7, 8 + (1 if st.female else 0)))
        pg.draw.rect(s, st.tunic_h, (cx - 2, body_y + 1, 3, 6))
        # Thắt lưng
        pg.draw.rect(s, PAL["gold_s"] if st.aura == "gold" else PAL["brown_s"], (cx - 3, body_y + 6, 7, 2))

        # Khiên
        if st.shield:
            pg.draw.rect(s, O, (cx - 6, body_y + 2, 4, 8))
            pg.draw.rect(s, PAL["wood_h"], (cx - 5, body_y + 3, 2, 6))

        # Đầu + tóc
        head_y = 6 + bob
        pg.draw.rect(s, O, (cx - 3, head_y, 7, 7))
        pg.draw.rect(s, PAL["skin"], (cx - 2, head_y + 1, 5, 5))
        pg.draw.rect(s, PAL["skin_s"], (cx - 2, head_y + 4, 2, 2))
        pg.draw.rect(s, PAL["hair"], (cx - 2, head_y + 1, 2, 3))
        if st.female:
            pg.draw.rect(s, PAL["hair"], (cx - 4, head_y + 3, 2, 5))
        # Mắt (1 pixel)
        pg.draw.rect(s, O, (cx + 1, head_y + 3, 1, 1))

        # Mũ / nón lá
        if st.hat == "non_la":
            pg.draw.polygon(s, O, [(cx, head_y - 4), (cx - 7, head_y + 2), (cx + 7, head_y + 2)])
            pg.draw.polygon(s, PAL["hat_straw"], [(cx, head_y - 3), (cx - 5, head_y + 1), (cx + 5, head_y + 1)])
            pg.draw.line(s, PAL["hat_straw_s"], (cx - 5, head_y + 1), (cx + 5, head_y + 1))
        elif st.hat == "kepi":
            pg.draw.rect(s, O, (cx - 3, head_y - 3, 7, 4))
            pg.draw.rect(s, st.tunic_h, (cx - 2, head_y - 2, 5, 3))
            pg.draw.rect(s, O, (cx + 2, head_y, 4, 1))
        elif st.hat == "pith":
            pg.draw.ellipse(s, O, (cx - 5, head_y - 3, 11, 5))
            pg.draw.ellipse(s, PAL["olive_h"], (cx - 4, head_y - 2, 9, 3))
        elif st.hat == "helmet":
            pg.draw.ellipse(s, O, (cx - 4, head_y - 3, 9, 6))
            pg.draw.ellipse(s, PAL["steel"], (cx - 3, head_y - 2, 7, 4))
        elif st.hat == "bandana":
            pg.draw.rect(s, PAL["crimson_h"], (cx - 3, head_y + 1, 6, 2))
            pg.draw.rect(s, PAL["crimson"], (cx - 5, head_y + 2, 2, 2))
        elif st.hat == "crown":
            pg.draw.rect(s, O, (cx - 4, head_y - 3, 9, 4))
            pg.draw.rect(s, PAL["gold"], (cx - 3, head_y - 2, 7, 3))
            pg.draw.rect(s, PAL["crimson_h"], (cx - 1, head_y - 2, 3, 2))

        # Tay & vũ khí
        arm_y = body_y + 3
        arm_x = cx + 3
        pg.draw.rect(s, PAL["skin"], (arm_x, arm_y, 3, 2))
        if st.weapon == "rifle":
            ry = arm_y - (1 if pose == "attack" else 0)
            pg.draw.rect(s, PAL["wood"], (arm_x - 1, ry + 1, 5, 2))
            pg.draw.rect(s, PAL["steel_s"], (arm_x + 3, ry, 8, 2))
            pg.draw.rect(s, PAL["steel"], (arm_x + 4, ry, 6, 1))
        elif st.weapon == "pistol":
            pg.draw.rect(s, PAL["steel_s"], (arm_x + 2, arm_y - 1, 4, 2))
            pg.draw.rect(s, PAL["wood"], (arm_x + 2, arm_y + 1, 2, 2))
        elif st.weapon == "spear":
            ang_y = arm_y - 2 if pose == "attack" else arm_y - 7
            pg.draw.line(s, PAL["wood_h"], (arm_x - 2, arm_y + 4), (arm_x + 9, ang_y), 2)
            pg.draw.polygon(s, PAL["steel"], [(arm_x + 9, ang_y - 1), (arm_x + 12, ang_y), (arm_x + 9, ang_y + 2)])
        elif st.weapon == "blade":
            if pose == "attack":
                pg.draw.rect(s, PAL["steel"], (arm_x + 2, arm_y - 1, 8, 2))
            else:
                pg.draw.line(s, PAL["steel"], (arm_x + 2, arm_y), (arm_x + 6, arm_y - 6), 2)
        elif st.weapon == "bow":
            pg.draw.arc(s, PAL["wood_h"], (arm_x + 1, arm_y - 5, 5, 11), -1.4, 1.4, 2)
            pg.draw.line(s, PAL["white"], (arm_x + 3, arm_y - 4), (arm_x + 3, arm_y + 5), 1)

        return s

    def _draw_beast(self, body: str, pose: str, frame: int):
        pg = self.pg
        s = self._surf(30, 22, alpha=True)
        O = PAL["outline"]
        step = (-2, 0, 2, 0)[frame] if pose == "walk" else 0
        if pose in ("dying", "dead"):
            pg.draw.ellipse(s, (0, 0, 0, 75), (4, 16, 20, 4))
            pg.draw.ellipse(s, PAL["brown_s"], (6, 13, 16, 6))
            return s
        pg.draw.ellipse(s, (0, 0, 0, 85), (4, 18, 20, 4))
        if body == "tiger":
            pg.draw.rect(s, O, (6, 9, 15, 7))
            pg.draw.rect(s, (224, 138, 46), (7, 10, 13, 5))
            for sx in (9, 13, 17):
                pg.draw.line(s, O, (sx, 10), (sx, 14), 1)
            pg.draw.rect(s, (224, 138, 46), (20, 8, 6, 5))
            pg.draw.rect(s, PAL["gold_h"], (24, 9, 1, 1))
            pg.draw.line(s, (224, 138, 46), (6, 11), (2, 8 + (frame % 2)), 2)
            for lx in (8 + step, 12 - step, 17 + step, 20 - step):
                pg.draw.rect(s, (194, 112, 34), (lx, 15, 2, 5))
        elif body == "cobra":
            sway = (-1, 0, 1, 0)[frame]
            pg.draw.ellipse(s, PAL["olive_s"], (8, 15, 14, 5))
            pg.draw.rect(s, PAL["olive"], (16 + sway, 9, 4, 8))
            pg.draw.ellipse(s, PAL["olive_h"], (14 + sway, 7, 8, 5))
            pg.draw.rect(s, PAL["crimson_h"], (21 + sway, 9, 3, 1))
        elif body == "bear":
            pg.draw.ellipse(s, O, (5, 7, 18, 10))
            pg.draw.ellipse(s, (56, 46, 42), (6, 8, 16, 8))
            pg.draw.rect(s, PAL["white"], (18, 11, 3, 2))
            pg.draw.circle(s, (56, 46, 42), (22, 10), 4)
            for lx in (8 + step, 13 - step, 18 + step):
                pg.draw.rect(s, (42, 34, 32), (lx, 15, 3, 5))
        else:  # hound
            pg.draw.rect(s, O, (7, 11, 13, 5))
            pg.draw.rect(s, PAL["brown_h"], (8, 12, 11, 3))
            pg.draw.rect(s, PAL["brown"], (19, 9, 5, 4))
            pg.draw.line(s, PAL["brown"], (7, 12), (4, 9 + (frame % 2)), 1)
            for lx in (9 + step, 12 - step, 17 + step, 19 - step):
                pg.draw.rect(s, PAL["brown_s"], (lx, 15, 2, 5))
        return s

    # --- phương tiện & thú cưỡi (42×30) -----------------------------------------------------

    def vehicle_sprite(self, kind: str, frame: int = 0, facing: int = 1, rider: ActorStyle | None = None):
        key = (kind, frame % 4, 1 if facing >= 0 else -1, rider)
        surf = self._vehicles.get(key)
        if surf is not None:
            return surf
        pg = self.pg
        s = self._surf(46, 36, alpha=True)
        O = PAL["outline"]
        step = (-2, 0, 2, 0)[frame % 4]
        pg.draw.ellipse(s, (0, 0, 0, 95), (6, 31, 34, 5))
        if kind == "xe_may":  # Ngựa thồ (Kingdom iconic mount!)
            # Thân ngựa
            pg.draw.rect(s, O, (12, 15, 19, 9))
            pg.draw.rect(s, PAL["brown"], (13, 16, 17, 7))
            pg.draw.rect(s, PAL["brown_h"], (14, 16, 12, 3))
            # Cổ & đầu ngựa
            pg.draw.polygon(s, O, [(28, 16), (33, 9), (38, 12), (35, 17), (30, 19)])
            pg.draw.polygon(s, PAL["brown_h"], [(29, 16), (33, 10), (37, 12), (34, 16)])
            pg.draw.rect(s, PAL["hair"], (29, 10, 3, 6))  # bờm
            pg.draw.line(s, PAL["hair"], (12, 17), (7, 23 + (frame % 2)), 2)  # đuôi
            # Yên ngựa
            pg.draw.rect(s, PAL["crimson"], (18, 15, 7, 3))
            # 4 chân phi
            for lx in (14 + step, 17 - step, 26 + step, 29 - step):
                pg.draw.rect(s, O, (lx, 23, 3, 10))
                pg.draw.rect(s, PAL["brown_s"], (lx + 1, 23, 1, 9))
            if rider is not None:
                rs = self.actor_sprite(rider, "idle", frame, 1)
                s.blit(rs, (9, -4))
        elif kind == "xe_ban_tai":  # Xe trâu
            # Trâu phía trước
            pg.draw.rect(s, (58, 56, 62), (27, 18, 13, 8))
            pg.draw.rect(s, (42, 40, 46), (38, 16, 5, 5))
            pg.draw.arc(s, PAL["white"], (37, 13, 6, 4), 0, 3.14, 1)
            for lx in (29 + step, 36 - step):
                pg.draw.rect(s, (42, 40, 46), (lx, 25, 2, 7))
            # Thùng xe gỗ + bánh nan hoa
            pg.draw.rect(s, O, (4, 14, 20, 12))
            pg.draw.rect(s, PAL["wood"], (5, 15, 18, 10))
            pg.draw.line(s, PAL["wood_h"], (23, 21), (32, 20), 2)
            pg.draw.circle(s, O, (14, 27), 7, 2)
            pg.draw.circle(s, PAL["wood_h"], (14, 27), 5, 1)
            if rider is not None:
                rs = self.actor_sprite(rider, "idle", frame, 1)
                s.blit(rs, (1, -4))
        elif kind in ("xe_dien", "xe_jeep"):  # Xe hơi Citroën / Jeep
            col = PAL["olive"] if kind == "xe_jeep" else PAL["indigo"]
            col_h = PAL["olive_h"] if kind == "xe_jeep" else PAL["indigo_h"]
            pg.draw.rect(s, O, (4, 16, 36, 12))
            pg.draw.rect(s, col, (5, 17, 34, 10))
            pg.draw.rect(s, col_h, (6, 17, 32, 4))
            pg.draw.rect(s, PAL["steel"], (13, 10, 16, 7))
            pg.draw.rect(s, col_h, (12, 9, 18, 2))
            pg.draw.rect(s, PAL["gold_h"], (38, 19, 2, 3))  # đèn pha
            for wx in (12, 32):
                pg.draw.circle(s, O, (wx, 28), 5)
                pg.draw.circle(s, PAL["steel"], (wx, 28), 2)
            if rider is not None:
                rs = self.actor_sprite(rider, "idle", frame, 1)
                s.blit(rs, (8, -2))
        else:  # Vespa
            pg.draw.rect(s, O, (10, 19, 22, 8))
            pg.draw.rect(s, PAL["teal_h"], (11, 20, 20, 6))
            pg.draw.rect(s, PAL["steel"], (28, 13, 4, 8))
            pg.draw.rect(s, PAL["gold_h"], (31, 14, 2, 2))
            for wx in (14, 30):
                pg.draw.circle(s, O, (wx, 28), 4)
                pg.draw.circle(s, PAL["steel"], (wx, 28), 2)
            if rider is not None:
                rs = self.actor_sprite(rider, "idle", frame, 1)
                s.blit(rs, (7, -3))
        if facing < 0:
            s = pg.transform.flip(s, True, False)
        if len(self._vehicles) > 256:
            self._vehicles.clear()
        self._vehicles[key] = s
        return s

    # --- công trình mốc theo khu vực (tĩnh, có chiều sâu) -----------------------------------

    def landmark(self, kind: str, year: int = 1858, phase: str = "day", anim_frame: int = 0):
        lit = phase in ("dusk", "night")
        f = anim_frame % 3 if kind in ("settlement", "base", "tavern") else 0
        key = (kind, year // 40, lit, f)
        surf = self._landmarks.get(key)
        if surf is not None:
            return surf
        pg = self.pg
        s = self._surf(96, 68, alpha=True)
        O = PAL["outline"]
        if kind == "camp":
            # Cổng làng tre + mái ngói + nhà tranh
            pg.draw.rect(s, O, (12, 34, 4, 34))
            pg.draw.rect(s, PAL["wood_h"], (13, 35, 2, 32))
            pg.draw.rect(s, O, (36, 34, 4, 34))
            pg.draw.rect(s, PAL["wood_h"], (37, 35, 2, 32))
            pg.draw.polygon(s, O, [(6, 36), (26, 22), (46, 36)])
            pg.draw.polygon(s, PAL["tile_red"], [(9, 35), (26, 24), (43, 35)])
            pg.draw.rect(s, PAL["wood_s"], (15, 34, 22, 4))
            # Nhà tranh bên cạnh
            pg.draw.rect(s, O, (50, 44, 38, 24))
            pg.draw.rect(s, PAL["wood"], (51, 45, 36, 22))
            pg.draw.polygon(s, O, [(45, 46), (69, 30), (93, 46)])
            pg.draw.polygon(s, PAL["thatch"], [(48, 45), (69, 32), (90, 45)])
            pg.draw.rect(s, PAL["lantern"] if lit else PAL["wood_s"], (64, 52, 8, 10))
            if lit:
                pg.draw.rect(s, PAL["lantern_r"], (16, 39, 3, 5))
                pg.draw.rect(s, PAL["lantern_r"], (33, 39, 3, 5))
        elif kind == "tavern":
            # Quán trọ gỗ + dãy đèn lồng đỏ ấm
            pg.draw.rect(s, O, (14, 34, 68, 34))
            pg.draw.rect(s, PAL["wood"], (15, 35, 66, 32))
            pg.draw.rect(s, PAL["wood_s"], (15, 48, 66, 3))
            pg.draw.polygon(s, O, [(8, 36), (48, 18), (88, 36)])
            pg.draw.polygon(s, PAL["tile_red"], [(11, 35), (48, 20), (85, 35)])
            pg.draw.rect(s, PAL["lantern"] if lit else (56, 42, 34), (40, 48, 16, 20))
            pg.draw.rect(s, PAL["lantern"] if lit else (56, 42, 34), (22, 42, 10, 10))
            pg.draw.rect(s, PAL["lantern"] if lit else (56, 42, 34), (64, 42, 10, 10))
            for lx in (20, 34, 60, 74):
                col = PAL["lantern_r"] if (lx // 14 + f) % 2 == 0 else PAL["lantern"]
                pg.draw.rect(s, col, (lx, 36, 4, 6))
        elif kind == "base":
            # Chốt canh / tháp gác + cờ tung bay
            wall_c = PAL["stone"] if year >= 1900 else PAL["wood"]
            pg.draw.rect(s, O, (22, 26, 36, 42))
            pg.draw.rect(s, wall_c, (23, 27, 34, 40))
            pg.draw.rect(s, PAL["stone_s"], (23, 44, 34, 3))
            for cx in range(22, 58, 8):
                pg.draw.rect(s, O, (cx, 20, 6, 7))
                pg.draw.rect(s, PAL["stone_h"], (cx + 1, 21, 4, 5))
            # Cột cờ + cờ phất
            pg.draw.rect(s, PAL["wood_h"], (66, 8, 2, 60))
            wave = (-1, 0, 1)[f]
            pg.draw.polygon(s, PAL["crimson"], [(68, 10), (88, 13 + wave), (68, 19)])
            pg.draw.polygon(s, PAL["gold"], [(70, 12), (80, 14 + wave), (70, 17)])
        elif kind == "settlement":
            # Tường rào gỗ + lán + lửa trại bập bùng
            for px in range(8, 88, 7):
                pg.draw.polygon(s, O, [(px, 40), (px + 3, 34), (px + 6, 40), (px + 6, 68), (px, 68)])
                pg.draw.rect(s, PAL["wood_h"], (px + 1, 40, 4, 27))
            # Lán trại
            pg.draw.polygon(s, PAL["thatch"], [(18, 42), (38, 26), (58, 42)])
            # Đống lửa trại
            fh = 8 + f * 2
            pg.draw.polygon(s, PAL["fire"], [(68, 66), (74, 66 - fh), (80, 66)])
            pg.draw.polygon(s, PAL["fire_h"], [(71, 66), (74, 68 - fh), (77, 66)])
        elif kind == "market":
            # Sạp buôn bán + mái cói + chum vại
            pg.draw.rect(s, PAL["wood_h"], (18, 38, 3, 30))
            pg.draw.rect(s, PAL["wood_h"], (72, 38, 3, 30))
            pg.draw.polygon(s, O, [(12, 40), (46, 28), (80, 40)])
            pg.draw.polygon(s, PAL["crimson"], [(15, 39), (46, 30), (77, 39)])
            pg.draw.rect(s, PAL["wood"], (18, 56, 56, 12))
            for bx in (24, 38, 52):
                pg.draw.ellipse(s, PAL["gold_s"], (bx, 50, 10, 8))
        else:
            # Cột chỉ đường gỗ nhỏ gọn ven đường
            pg.draw.rect(s, O, (46, 46, 3, 22))
            pg.draw.rect(s, PAL["wood_h"], (47, 47, 1, 20))
            pg.draw.polygon(s, O, [(39, 48), (55, 48), (58, 51), (55, 54), (39, 54)])
            pg.draw.polygon(s, PAL["wood"], [(40, 49), (54, 49), (56, 51), (54, 53), (40, 53)])
        self._landmarks[key] = s
        return s

    # --- đồ vật tương tác trên mặt đất (18×18) ----------------------------------------------

    def prop(self, kind: str, highlight: bool = False):
        key = (kind, highlight)
        surf = self._props.get(key)
        if surf is not None:
            return surf
        pg = self.pg
        s = self._surf(20, 20, alpha=True)
        O = PAL["gold_h"] if highlight else PAL["outline"]
        if kind == "container":
            pg.draw.rect(s, O, (3, 7, 14, 11))
            pg.draw.rect(s, PAL["wood"], (4, 8, 12, 9))
            pg.draw.rect(s, PAL["wood_h"], (4, 8, 12, 3))
            pg.draw.rect(s, PAL["gold"], (9, 11, 2, 3))
        elif kind == "corpse":
            pg.draw.ellipse(s, (0, 0, 0, 85), (2, 14, 16, 4))
            pg.draw.rect(s, O, (3, 12, 13, 5))
            pg.draw.rect(s, PAL["brown_s"], (4, 13, 11, 3))
            pg.draw.rect(s, PAL["crimson"], (8, 13, 3, 2))
        elif kind == "pile":
            pg.draw.ellipse(s, O, (4, 10, 12, 8))
            pg.draw.ellipse(s, PAL["gold_s"], (5, 11, 10, 6))
            pg.draw.rect(s, PAL["gold_h"], (8, 11, 4, 2))
        elif kind == "clue":
            pg.draw.circle(s, O, (10, 10), 6, 2)
            pg.draw.circle(s, PAL["gold_h"], (10, 10), 4)
            pg.draw.line(s, PAL["gold"], (10, 2), (10, 18), 1)
            pg.draw.line(s, PAL["gold"], (2, 10), (18, 10), 1)
        elif kind == "haunt":
            pg.draw.circle(s, (*PAL["purple"], 180), (10, 10), 6)
            pg.draw.circle(s, PAL["white"], (10, 9), 2)
        else:  # salvage
            pg.draw.rect(s, O, (3, 9, 14, 9))
            pg.draw.rect(s, PAL["stone"], (4, 10, 12, 7))
            pg.draw.rect(s, PAL["wood_h"], (6, 8, 8, 3))
        self._props[key] = s
        return s
