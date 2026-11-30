"""Tài nguyên & sprite pixel art chuẩn phong cách Kingdom Two Crowns cho Việt Nam 1858–1975.

- 7 nền panorama địa hình (480×198, ghép đối xứng 960×198 liền mạch ngang) + banner mở đầu (480×270)
  + 4 công trình kiến trúc Việt Nam tách nền trong suốt (`bld_camp`, `bld_tavern`, `bld_base`, `bld_settlement`)
  tạo bằng Gemini và chuẩn hóa bảng màu 16-bit.
- Sprite nhân vật (28×34, khăn/áo choàng bay, 6 frame bước đi), thú cưỡi & xe (54×42, ngựa phi 6 frame),
  thú dữ và biểu tượng HUD pixel (đồng tiền, trái tim, vương miện) lưu đệm Surface 1 lần, 0 cấp phát ở 60 FPS.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from game.paths import assets_dir

PAL = {
    "outline": (16, 14, 20),
    "skin": (224, 180, 140),
    "skin_s": (182, 134, 96),
    "hair": (24, 20, 22),
    "hat_straw": (214, 184, 114),
    "hat_straw_h": (240, 214, 146),
    "hat_straw_s": (154, 122, 66),
    "indigo": (42, 60, 96),
    "indigo_h": (72, 98, 146),
    "indigo_s": (24, 34, 58),
    "brown": (112, 76, 48),
    "brown_h": (152, 108, 68),
    "brown_s": (68, 44, 28),
    "horse": (128, 76, 44),
    "horse_h": (168, 108, 64),
    "horse_s": (78, 44, 24),
    "khaki": (158, 140, 96),
    "khaki_h": (192, 174, 128),
    "khaki_s": (108, 94, 62),
    "olive": (76, 98, 60),
    "olive_h": (112, 138, 86),
    "olive_s": (46, 62, 36),
    "crimson": (178, 46, 44),
    "crimson_h": (224, 82, 70),
    "crimson_s": (112, 26, 28),
    "gold": (236, 190, 74),
    "gold_h": (254, 232, 136),
    "gold_s": (164, 120, 36),
    "teal": (52, 138, 152),
    "teal_h": (88, 182, 194),
    "teal_s": (30, 86, 98),
    "wood": (116, 78, 44),
    "wood_h": (158, 112, 68),
    "wood_s": (70, 44, 24),
    "thatch": (182, 148, 86),
    "thatch_s": (124, 96, 50),
    "tile_red": (152, 64, 48),
    "stone": (118, 122, 128),
    "stone_h": (160, 164, 170),
    "stone_s": (70, 74, 82),
    "steel": (178, 188, 200),
    "steel_s": (106, 116, 128),
    "lantern": (255, 198, 86),
    "lantern_r": (238, 78, 46),
    "fire": (255, 164, 52),
    "fire_h": (255, 236, 132),
    "purple": (178, 108, 230),
    "green": (78, 148, 70),
    "green_s": (42, 92, 40),
    "white": (242, 240, 232),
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

LANDMARK_FILES = {
    "camp": "bld_camp.png",
    "tavern": "bld_tavern.png",
    "base": "bld_base.png",
    "settlement": "bld_settlement.png",
}


@dataclass(frozen=True)
class ActorStyle:
    body: str          # human | tiger | cobra | bear | hound
    tunic: tuple[int, int, int]
    tunic_h: tuple[int, int, int]
    tunic_s: tuple[int, int, int]
    cloak: tuple[int, int, int] | None
    hat: str           # non_la | kepi | pith | helmet | bandana | crown | none
    female: bool
    weapon: str        # none | blade | spear | rifle | pistol | bow
    shield: bool
    aura: str          # "" | gold | bad | good | quest


class PixelAtlas:
    """Kho lưu đệm toàn bộ ảnh nền, công trình Gemini và sprite pixel động."""

    def __init__(self, pg, headless: bool = False):
        self.pg = pg
        self.headless = headless
        self.pixel_dir: Path = assets_dir() / "pixel"
        self._bgs: dict[str, Any] = {}
        self._banner: Any = None
        self._banner_loaded = False
        self._bld_imgs: dict[str, Any] = {}
        self._sprites: dict[tuple, Any] = {}
        self._landmarks: dict[tuple, Any] = {}
        self._vehicles: dict[tuple, Any] = {}
        self._props: dict[tuple, Any] = {}
        self._glows: dict[tuple, Any] = {}
        self._icons: dict[str, Any] = {}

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
        """Nền panorama 960×198 liền mạch ngang (ghép [ảnh, lật ngang]) cho `biome`."""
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
        pg = self.pg
        sky_top, sky_bot, hill_col, road_col = BIOME_FALLBACK_COLORS.get(biome, BIOME_FALLBACK_COLORS["rice"])
        s = self._surf(480, 198, alpha=False)
        for y in range(166):
            t = y / 165.0
            c = tuple(int(sky_top[i] + (sky_bot[i] - sky_top[i]) * t) for i in range(3))
            pg.draw.line(s, c, (0, y), (480, y))
        import math
        far = tuple(max(0, int(hill_col[i] * 0.8 + sky_bot[i] * 0.2)) for i in range(3))
        for x in range(0, 480, 2):
            h = int(34 + 22 * math.sin(x * 0.025) + 12 * math.cos(x * 0.06))
            pg.draw.line(s, far, (x, 166 - h), (x, 166), 2)
        mid = tuple(max(0, int(c * 0.72)) for c in hill_col)
        pg.draw.rect(s, mid, (0, 140, 480, 28))
        pg.draw.rect(s, (46, 70, 40), (0, 164, 480, 5))
        pg.draw.rect(s, road_col, (0, 169, 480, 23))
        pg.draw.rect(s, (36, 54, 32), (0, 192, 480, 6))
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
            t = 1.0 - (i - 1) / steps
            falloff = (t * t) * strength
            col = (int(color[0] * falloff), int(color[1] * falloff), int(color[2] * falloff))
            r = max(1, int(radius * i / steps))
            self.pg.draw.circle(s, col, (radius, radius), r)
        self._glows[key] = s
        return s

    # --- biểu tượng pixel HUD kiểu Kingdom (14×14) ------------------------------------------

    def icon(self, kind: str):
        s = self._icons.get(kind)
        if s is not None:
            return s
        pg = self.pg
        s = self._surf(16, 16, alpha=True)
        O = PAL["outline"]
        if kind == "coin":
            pg.draw.circle(s, O, (8, 8), 7)
            pg.draw.circle(s, PAL["gold"], (8, 8), 6)
            pg.draw.circle(s, PAL["gold_h"], (7, 7), 4)
            pg.draw.rect(s, PAL["gold_s"], (6, 6, 4, 4))  # lỗ vuông đồng tiền cổ Việt Nam!
        elif kind == "heart":
            pg.draw.polygon(s, O, [(8, 14), (2, 7), (4, 3), (8, 5), (12, 3), (14, 7)])
            pg.draw.polygon(s, PAL["crimson_h"], [(8, 12), (3, 7), (5, 4), (8, 6), (11, 4), (13, 7)])
            pg.draw.rect(s, PAL["white"], (5, 5, 2, 2))
        elif kind == "crown":
            pg.draw.polygon(s, O, [(2, 13), (1, 5), (5, 8), (8, 3), (11, 8), (15, 5), (14, 13)])
            pg.draw.polygon(s, PAL["gold"], [(3, 12), (2, 6), (5, 9), (8, 4), (11, 9), (14, 6), (13, 12)])
            pg.draw.rect(s, PAL["crimson_h"], (7, 9, 2, 2))
        elif kind == "sword":
            pg.draw.line(s, O, (3, 13), (13, 3), 4)
            pg.draw.line(s, PAL["steel"], (4, 12), (12, 4), 2)
            pg.draw.line(s, PAL["gold"], (4, 9), (7, 12), 2)
        self._icons[kind] = s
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
            return ActorStyle(body, PAL["brown"], PAL["brown_h"], PAL["brown_s"], None, "none", False, "none", False,
                              "bad" if state.hostile(actor) else "")

        from game import camps, eras
        year = eras.current_year(state.data)
        female = getattr(c, "sex", "male") == "female"
        role = getattr(actor, "role", "")
        hostile = (not actor.is_player) and state.hostile(actor)
        famous = bool(getattr(actor, "famous", ""))
        companion = bool(getattr(actor, "companion", False)) or (actor in state.allies)

        cloak = None
        if actor.is_player:
            if year < 1886:
                tunic = (PAL["indigo"], PAL["indigo_h"], PAL["indigo_s"])
                cloak = PAL["crimson"]
                hat = "non_la"
            elif year < 1945:
                tunic = (PAL["brown"], PAL["brown_h"], PAL["brown_s"])
                cloak = PAL["gold_s"]
                hat = "non_la"
            else:
                tunic = (PAL["olive"], PAL["olive_h"], PAL["olive_s"])
                cloak = PAL["olive_s"]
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
            cloak = PAL["gold"]
            hat = "crown" if year < 1910 else "pith"
            aura = "gold"
        elif companion:
            tunic = (PAL["teal"], PAL["teal_h"], PAL["teal_s"])
            cloak = PAL["teal_s"]
            hat = "non_la" if year < 1945 else "pith"
            aura = "good"
        elif role == camps.MERCHANT:
            tunic = (PAL["gold_s"], PAL["gold"], PAL["brown_s"])
            cloak = PAL["brown"]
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
                cloak = PAL["crimson_s"]
                hat = "helmet"
            aura = "bad" if hostile else ""
        elif hostile:
            tunic = (PAL["brown_s"], PAL["crimson"], PAL["outline"])
            cloak = PAL["crimson_s"]
            hat = "bandana"
            aura = "bad"
        else:
            pal_pick = hash(actor.name) % 3
            if pal_pick == 0:
                tunic = (PAL["brown"], PAL["brown_h"], PAL["brown_s"])
            elif pal_pick == 1:
                tunic = (PAL["indigo"], PAL["indigo_h"], PAL["indigo_s"])
            else:
                tunic = (PAL["olive"], PAL["olive_h"], PAL["olive_s"])
            hat = "non_la"
            aura = ""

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
        return ActorStyle("human", tunic[0], tunic[1], tunic[2], cloak, hat, female, wkind, shield, aura)

    # --- sprite nhân vật (28×34, dáng thanh thoát kiểu Kingdom + khăn/áo choàng bay) --------

    def actor_sprite(self, style: ActorStyle, pose: str = "idle", frame: int = 0, facing: int = 1):
        key = (style, pose, frame % 6, 1 if facing >= 0 else -1)
        surf = self._sprites.get(key)
        if surf is not None:
            return surf
        if style.body == "human":
            base = self._draw_human(style, pose, frame % 6)
        else:
            base = self._draw_beast(style.body, pose, frame % 4)
        if facing < 0:
            base = self.pg.transform.flip(base, True, False)
        if len(self._sprites) > 1500:
            self._sprites.clear()
        self._sprites[key] = base
        return base

    def _draw_human(self, st: ActorStyle, pose: str, frame: int):
        pg = self.pg
        w, h = 28, 34
        s = self._surf(w, h, alpha=True)
        O = PAL["outline"]
        bob = 1 if (pose == "walk" and frame in (1, 4)) or (pose == "idle" and frame >= 3) else 0
        lunge = 3 if pose == "attack" else 0

        if pose in ("dying", "dead"):
            pg.draw.ellipse(s, (0, 0, 0, 85), (4, 28, 20, 5))
            pg.draw.rect(s, O, (5, 24, 15, 6))
            pg.draw.rect(s, st.tunic, (6, 25, 13, 4))
            pg.draw.rect(s, PAL["skin"], (18, 24, 4, 4))
            if pose == "dying":
                pg.draw.rect(s, PAL["crimson_h"], (12, 22, 2, 2))
            return s

        cx = 12 + lunge
        # Bóng đất mềm
        pg.draw.ellipse(s, (0, 0, 0, 95), (cx - 6, 30, 13, 4))

        # Khăn / áo choàng bay phía sau (đặc trưng nhân vật Kingdom Two Crowns!)
        if st.cloak is not None:
            flap = (1, 3, 4, 2, 4, 3)[frame] if pose == "walk" else (0, 0, 1, 1, 1, 0)[frame]
            pg.draw.polygon(s, O, [(cx - 3, 14 + bob), (cx - 7 - flap, 24 + bob), (cx - 2, 26 + bob)])
            pg.draw.polygon(s, st.cloak, [(cx - 3, 15 + bob), (cx - 6 - flap, 23 + bob), (cx - 2, 25 + bob)])

        # 6-frame bước đi uyển chuyển
        leg_a = (-3, -1, 1, 3, 1, -1)[frame] if pose == "walk" else 0
        leg_b = (3, 1, -1, -3, -1, 1)[frame] if pose == "walk" else 0
        pg.draw.rect(s, O, (cx - 3 + leg_a, 24, 3, 8))
        pg.draw.rect(s, st.tunic_s, (cx - 2 + leg_a, 24, 2, 7))
        pg.draw.rect(s, O, (cx + 1 + leg_b, 24, 3, 8))
        pg.draw.rect(s, st.tunic_s, (cx + 1 + leg_b, 24, 2, 7))

        # Thân áo dài / áo bà ba có đổ bóng 3 sắc độ
        body_y = 14 + bob
        skirt = 2 if st.female else 0
        pg.draw.rect(s, O, (cx - 4, body_y, 9, 11 + skirt))
        pg.draw.rect(s, st.tunic, (cx - 3, body_y + 1, 7, 9 + skirt))
        pg.draw.rect(s, st.tunic_h, (cx - 1, body_y + 1, 3, 7))
        pg.draw.rect(s, st.tunic_s, (cx - 3, body_y + 1, 2, 9 + skirt))
        # Đai lưng
        pg.draw.rect(s, PAL["gold"] if st.aura == "gold" else PAL["brown_s"], (cx - 3, body_y + 7, 7, 2))

        if st.shield:
            pg.draw.rect(s, O, (cx - 6, body_y + 2, 4, 9))
            pg.draw.rect(s, PAL["wood_h"], (cx - 5, body_y + 3, 2, 7))

        # Đầu + tóc
        head_y = 7 + bob
        pg.draw.rect(s, O, (cx - 3, head_y, 7, 7))
        pg.draw.rect(s, PAL["skin"], (cx - 2, head_y + 1, 5, 5))
        pg.draw.rect(s, PAL["skin_s"], (cx - 2, head_y + 4, 2, 2))
        pg.draw.rect(s, PAL["hair"], (cx - 2, head_y + 1, 2, 3))
        if st.female:
            pg.draw.rect(s, PAL["hair"], (cx - 4, head_y + 3, 2, 6))
        pg.draw.rect(s, O, (cx + 2, head_y + 3, 1, 1))

        # Mũ / nón lá có highlight sáng mép trên
        if st.hat == "non_la":
            pg.draw.polygon(s, O, [(cx, head_y - 5), (cx - 8, head_y + 2), (cx + 8, head_y + 2)])
            pg.draw.polygon(s, PAL["hat_straw"], [(cx, head_y - 4), (cx - 6, head_y + 1), (cx + 6, head_y + 1)])
            pg.draw.line(s, PAL["hat_straw_h"], (cx, head_y - 3), (cx + 5, head_y))
            pg.draw.line(s, PAL["hat_straw_s"], (cx - 6, head_y + 1), (cx + 6, head_y + 1))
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
            pg.draw.rect(s, PAL["white"], (cx + 1, head_y - 1, 2, 1))
        elif st.hat == "bandana":
            pg.draw.rect(s, PAL["crimson_h"], (cx - 3, head_y + 1, 6, 2))
            pg.draw.rect(s, PAL["crimson"], (cx - 6, head_y + 2, 3, 2))
        elif st.hat == "crown":
            pg.draw.rect(s, O, (cx - 4, head_y - 4, 9, 5))
            pg.draw.rect(s, PAL["gold"], (cx - 3, head_y - 3, 7, 4))
            pg.draw.rect(s, PAL["gold_h"], (cx - 2, head_y - 3, 5, 1))
            pg.draw.rect(s, PAL["crimson_h"], (cx - 1, head_y - 2, 3, 2))

        # Tay & vũ khí
        arm_y = body_y + 3
        arm_x = cx + 3
        pg.draw.rect(s, PAL["skin"], (arm_x, arm_y, 3, 2))
        if st.weapon == "rifle":
            ry = arm_y - (1 if pose == "attack" else 0)
            pg.draw.rect(s, PAL["wood"], (arm_x - 1, ry + 1, 5, 2))
            pg.draw.rect(s, PAL["steel_s"], (arm_x + 3, ry, 9, 2))
            pg.draw.rect(s, PAL["steel"], (arm_x + 4, ry, 7, 1))
        elif st.weapon == "pistol":
            pg.draw.rect(s, PAL["steel_s"], (arm_x + 2, arm_y - 1, 4, 2))
            pg.draw.rect(s, PAL["wood"], (arm_x + 2, arm_y + 1, 2, 2))
        elif st.weapon == "spear":
            ang_y = arm_y - 2 if pose == "attack" else arm_y - 9
            pg.draw.line(s, PAL["wood_h"], (arm_x - 2, arm_y + 5), (arm_x + 10, ang_y), 2)
            pg.draw.polygon(s, PAL["steel"], [(arm_x + 10, ang_y - 1), (arm_x + 13, ang_y), (arm_x + 10, ang_y + 2)])
        elif st.weapon == "blade":
            if pose == "attack":
                pg.draw.rect(s, PAL["steel"], (arm_x + 2, arm_y - 1, 9, 2))
            else:
                pg.draw.line(s, PAL["steel"], (arm_x + 2, arm_y), (arm_x + 7, arm_y - 7), 2)
        elif st.weapon == "bow":
            pg.draw.arc(s, PAL["wood_h"], (arm_x + 1, arm_y - 6, 5, 13), -1.4, 1.4, 2)
            pg.draw.line(s, PAL["white"], (arm_x + 3, arm_y - 5), (arm_x + 3, arm_y + 6), 1)
        return s

    def _draw_beast(self, body: str, pose: str, frame: int):
        pg = self.pg
        s = self._surf(36, 24, alpha=True)
        O = PAL["outline"]
        step = (-3, 0, 3, 0)[frame % 4] if pose == "walk" else 0
        if pose in ("dying", "dead"):
            pg.draw.ellipse(s, (0, 0, 0, 75), (5, 18, 24, 5))
            pg.draw.ellipse(s, PAL["brown_s"], (7, 14, 20, 7))
            return s
        pg.draw.ellipse(s, (0, 0, 0, 90), (5, 20, 24, 4))
        if body == "tiger":
            pg.draw.rect(s, O, (7, 9, 18, 8))
            pg.draw.rect(s, (228, 142, 46), (8, 10, 16, 6))
            for sx in (10, 14, 18, 22):
                pg.draw.line(s, O, (sx, 10), (sx, 15), 1)
            pg.draw.rect(s, (228, 142, 46), (24, 8, 7, 6))
            pg.draw.rect(s, PAL["gold_h"], (29, 10, 1, 1))
            pg.draw.line(s, (228, 142, 46), (7, 11), (2, 7 + (frame % 2) * 2), 2)
            for lx in (9 + step, 13 - step, 20 + step, 24 - step):
                pg.draw.rect(s, (194, 112, 34), (lx, 16, 2, 6))
        elif body == "cobra":
            sway = (-1, 0, 1, 0)[frame % 4]
            pg.draw.ellipse(s, PAL["olive_s"], (10, 16, 16, 6))
            pg.draw.rect(s, PAL["olive"], (19 + sway, 9, 4, 9))
            pg.draw.ellipse(s, PAL["olive_h"], (16 + sway, 7, 9, 5))
            pg.draw.rect(s, PAL["crimson_h"], (24 + sway, 9, 4, 1))
        elif body == "bear":
            pg.draw.ellipse(s, O, (6, 7, 21, 12))
            pg.draw.ellipse(s, (56, 46, 42), (7, 8, 19, 10))
            pg.draw.rect(s, PAL["white"], (21, 12, 3, 2))
            pg.draw.circle(s, (56, 46, 42), (26, 11), 4)
            for lx in (9 + step, 15 - step, 21 + step):
                pg.draw.rect(s, (42, 34, 32), (lx, 17, 3, 5))
        else:  # hound
            pg.draw.rect(s, O, (8, 12, 15, 5))
            pg.draw.rect(s, PAL["brown_h"], (9, 13, 13, 3))
            pg.draw.rect(s, PAL["brown"], (22, 10, 6, 4))
            pg.draw.line(s, PAL["brown"], (8, 13), (4, 9 + (frame % 2)), 1)
            for lx in (10 + step, 13 - step, 19 + step, 22 - step):
                pg.draw.rect(s, PAL["brown_s"], (lx, 17, 2, 5))
        return s

    # --- thú cưỡi & phương tiện (54×42, ngựa phi 6 frame kiểu Kingdom!) ---------------------

    def vehicle_sprite(self, kind: str, frame: int = 0, facing: int = 1, rider: ActorStyle | None = None):
        key = (kind, frame % 6, 1 if facing >= 0 else -1, rider)
        surf = self._vehicles.get(key)
        if surf is not None:
            return surf
        pg = self.pg
        s = self._surf(54, 42, alpha=True)
        O = PAL["outline"]
        f6 = frame % 6
        gallop_bob = (0, -1, -2, -1, 0, 1)[f6]
        pg.draw.ellipse(s, (0, 0, 0, 95), (8, 36, 38, 5))

        if kind == "xe_may":  # Ngựa chiến / ngựa thồ dáng Kingdom Two Crowns
            hy = 18 + gallop_bob
            # Đuôi bay
            tail_y = hy + 6 + (f6 % 3)
            pg.draw.line(s, O, (13, hy + 2), (5, tail_y), 4)
            pg.draw.line(s, PAL["hair"], (13, hy + 2), (6, tail_y), 2)
            # Thân ngựa cơ bắp
            pg.draw.rect(s, O, (13, hy, 23, 11))
            pg.draw.rect(s, PAL["horse"], (14, hy + 1, 21, 9))
            pg.draw.rect(s, PAL["horse_h"], (15, hy + 1, 16, 4))
            pg.draw.rect(s, PAL["horse_s"], (14, hy + 7, 21, 3))
            # Cổ vươn cao & đầu ngựa
            pg.draw.polygon(s, O, [(32, hy + 2), (38, hy - 8), (45, hy - 4), (42, hy + 1), (36, hy + 5)])
            pg.draw.polygon(s, PAL["horse_h"], [(33, hy + 1), (38, hy - 7), (44, hy - 4), (41, hy)])
            pg.draw.rect(s, PAL["hair"], (33, hy - 7, 4, 8))  # bờm đen
            pg.draw.rect(s, PAL["gold"], (42, hy - 3, 2, 2))  # dây cương
            # Yên gấm đỏ viền vàng
            pg.draw.rect(s, PAL["crimson"], (20, hy, 9, 5))
            pg.draw.rect(s, PAL["gold"], (20, hy + 4, 9, 1))
            # 4 chân phi 6 nhịp
            fl = (-4, -2, 2, 5, 2, -1)[f6]
            bl = (4, 2, -2, -5, -2, 1)[f6]
            for lx, off in ((15, bl), (19, -bl // 2), (30, fl), (33, -fl // 2)):
                pg.draw.line(s, O, (lx, hy + 10), (lx + off, 37), 4)
                pg.draw.line(s, PAL["horse_s"], (lx, hy + 10), (lx + off, 36), 2)
            if rider is not None:
                rs = self.actor_sprite(rider, "walk" if f6 else "idle", f6, 1)
                s.blit(rs, (12, gallop_bob - 5))
        elif kind == "xe_ban_tai":  # Xe trâu
            step = (-2, -1, 1, 2, 1, -1)[f6]
            pg.draw.rect(s, (56, 54, 62), (31, 21, 15, 9))
            pg.draw.rect(s, (40, 38, 46), (44, 19, 6, 6))
            pg.draw.arc(s, PAL["white"], (43, 15, 7, 5), 0, 3.14, 1)
            for lx in (33 + step, 42 - step):
                pg.draw.rect(s, (40, 38, 46), (lx, 29, 2, 8))
            pg.draw.rect(s, O, (5, 16, 22, 14))
            pg.draw.rect(s, PAL["wood"], (6, 17, 20, 12))
            pg.draw.rect(s, PAL["wood_h"], (6, 17, 20, 3))
            pg.draw.line(s, PAL["wood_h"], (26, 24), (36, 23), 2)
            pg.draw.circle(s, O, (16, 31), 8, 2)
            pg.draw.circle(s, PAL["wood_h"], (16, 31), 6, 1)
            if rider is not None:
                rs = self.actor_sprite(rider, "idle", f6, 1)
                s.blit(rs, (3, -6))
        elif kind in ("xe_dien", "xe_jeep"):
            col = PAL["olive"] if kind == "xe_jeep" else PAL["indigo"]
            col_h = PAL["olive_h"] if kind == "xe_jeep" else PAL["indigo_h"]
            pg.draw.rect(s, O, (6, 19, 40, 14))
            pg.draw.rect(s, col, (7, 20, 38, 12))
            pg.draw.rect(s, col_h, (8, 20, 36, 4))
            pg.draw.rect(s, PAL["steel"], (16, 12, 18, 8))
            pg.draw.rect(s, col_h, (15, 11, 20, 2))
            pg.draw.rect(s, PAL["gold_h"], (44, 22, 2, 4))
            for wx in (15, 38):
                pg.draw.circle(s, O, (wx, 33), 6)
                pg.draw.circle(s, PAL["steel"], (wx, 33), 2)
            if rider is not None:
                rs = self.actor_sprite(rider, "idle", f6, 1)
                s.blit(rs, (11, -3))
        else:  # Vespa
            pg.draw.rect(s, O, (12, 22, 26, 9))
            pg.draw.rect(s, PAL["teal_h"], (13, 23, 24, 7))
            pg.draw.rect(s, PAL["steel"], (33, 15, 4, 9))
            pg.draw.rect(s, PAL["gold_h"], (36, 16, 2, 3))
            for wx in (17, 35):
                pg.draw.circle(s, O, (wx, 33), 5)
                pg.draw.circle(s, PAL["steel"], (wx, 33), 2)
            if rider is not None:
                rs = self.actor_sprite(rider, "idle", f6, 1)
                s.blit(rs, (10, -4))

        if facing < 0:
            s = pg.transform.flip(s, True, False)
        if len(self._vehicles) > 320:
            self._vehicles.clear()
        self._vehicles[key] = s
        return s

    # --- công trình mốc Gemini PNG + sạp chợ / cột mốc --------------------------------------

    def landmark(self, kind: str, year: int = 1858, phase: str = "day", anim_frame: int = 0):
        # Ưu tiên ảnh công trình pixel art tách nền tạo bằng Gemini
        fname = LANDMARK_FILES.get(kind)
        if fname is not None:
            if kind not in self._bld_imgs:
                p = self.pixel_dir / fname
                im = None
                if p.exists():
                    try:
                        raw = self.pg.image.load(str(p))
                        im = raw.convert_alpha() if not self.headless else raw
                    except Exception:
                        im = None
                self._bld_imgs[kind] = im
            if self._bld_imgs[kind] is not None:
                return self._bld_imgs[kind]

        key = (kind, year // 40, phase in ("dusk", "night"))
        surf = self._landmarks.get(key)
        if surf is not None:
            return surf
        pg = self.pg
        O = PAL["outline"]
        if kind == "market":
            s = self._surf(68, 44, alpha=True)
            pg.draw.rect(s, PAL["wood_h"], (10, 16, 3, 28))
            pg.draw.rect(s, PAL["wood_h"], (55, 16, 3, 28))
            pg.draw.polygon(s, O, [(4, 18), (34, 6), (64, 18)])
            pg.draw.polygon(s, PAL["crimson"], [(7, 17), (34, 8), (61, 17)])
            pg.draw.rect(s, PAL["wood"], (10, 32, 48, 12))
            for bx in (15, 29, 43):
                pg.draw.ellipse(s, PAL["gold_s"], (bx, 26, 9, 7))
        else:  # signpost nhỏ gọn kiểu Kingdom
            s = self._surf(28, 30, alpha=True)
            pg.draw.rect(s, O, (12, 8, 4, 22))
            pg.draw.rect(s, PAL["wood_h"], (13, 9, 2, 20))
            pg.draw.polygon(s, O, [(4, 10), (22, 10), (26, 13), (22, 16), (4, 16)])
            pg.draw.polygon(s, PAL["wood"], [(5, 11), (21, 11), (24, 13), (21, 15), (5, 15)])
        self._landmarks[key] = s
        return s

    # --- đồ vật tương tác trên mặt đất (20×20) ----------------------------------------------

    def prop(self, kind: str, highlight: bool = False):
        key = (kind, highlight)
        surf = self._props.get(key)
        if surf is not None:
            return surf
        pg = self.pg
        s = self._surf(22, 22, alpha=True)
        O = PAL["gold_h"] if highlight else PAL["outline"]
        if kind == "container":
            pg.draw.rect(s, O, (3, 8, 16, 12))
            pg.draw.rect(s, PAL["wood"], (4, 9, 14, 10))
            pg.draw.rect(s, PAL["wood_h"], (4, 9, 14, 3))
            pg.draw.rect(s, PAL["gold"], (10, 12, 2, 3))
        elif kind == "corpse":
            pg.draw.ellipse(s, (0, 0, 0, 85), (2, 16, 18, 4))
            pg.draw.rect(s, O, (3, 13, 15, 5))
            pg.draw.rect(s, PAL["brown_s"], (4, 14, 13, 3))
            pg.draw.rect(s, PAL["crimson"], (9, 14, 3, 2))
        elif kind == "pile":
            pg.draw.ellipse(s, O, (4, 11, 14, 9))
            pg.draw.ellipse(s, PAL["gold_s"], (5, 12, 12, 7))
            pg.draw.rect(s, PAL["gold_h"], (9, 12, 4, 2))
        elif kind == "clue":
            pg.draw.circle(s, O, (11, 11), 6, 2)
            pg.draw.circle(s, PAL["gold_h"], (11, 11), 4)
        elif kind == "haunt":
            pg.draw.circle(s, (*PAL["purple"], 185), (11, 11), 6)
            pg.draw.circle(s, PAL["white"], (11, 10), 2)
        elif kind == "campfire_site":  # Đống củi chưa nhóm (dựng trại kiểu Kingdom!)
            pg.draw.ellipse(s, O, (3, 14, 16, 6))
            pg.draw.ellipse(s, PAL["stone"], (4, 15, 14, 4))
            pg.draw.line(s, PAL["wood_h"], (6, 17), (16, 12), 2)
            pg.draw.line(s, PAL["wood"], (16, 17), (6, 12), 2)
        else:
            pg.draw.rect(s, O, (3, 10, 16, 10))
            pg.draw.rect(s, PAL["stone"], (4, 11, 14, 8))
            pg.draw.rect(s, PAL["wood_h"], (6, 9, 10, 3))
        self._props[key] = s
        return s
