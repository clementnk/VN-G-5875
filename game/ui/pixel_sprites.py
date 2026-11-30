"""Hệ thống tài nguyên & sprite pixel art kết hợp:
- Tạo hình nhân vật phong cách **Not Tonight** (dáng cao thanh mảnh, đổ bóng khối màu không viền đen cứng,
  tay chân rời vung vẩy mượt mà theo 8 nhịp đi/chạy, 4 nhịp thở, 4 nhịp đánh/bắn, khăn/áo choàng bay).
- Thú cưỡi & công trình phong cách **Kingdom Two Crowns** (ngựa dáng thanh 64×48 phi 8 nhịp,
  túi tiền vàng góc phải, 7 nền địa hình Việt Nam khâu liền mạch không mối nối, 4 công trình tách nền Gemini).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from game.paths import assets_dir

PAL = {
    "outline": (18, 16, 22),
    "skin_h": (240, 198, 160),
    "skin": (222, 174, 134),
    "skin_s": (176, 126, 88),
    "hair": (26, 22, 26),
    "hair_h": (56, 48, 54),
    "hat_straw": (214, 184, 114),
    "hat_straw_h": (244, 220, 154),
    "hat_straw_s": (150, 120, 66),
    "indigo": (44, 66, 104),
    "indigo_h": (78, 108, 158),
    "indigo_s": (26, 38, 66),
    "brown": (118, 78, 48),
    "brown_h": (160, 114, 72),
    "brown_s": (72, 46, 28),
    "khaki": (162, 144, 98),
    "khaki_h": (198, 180, 132),
    "khaki_s": (110, 96, 62),
    "olive": (76, 102, 62),
    "olive_h": (114, 146, 88),
    "olive_s": (46, 64, 38),
    "crimson": (178, 44, 46),
    "crimson_h": (226, 84, 72),
    "crimson_s": (112, 24, 30),
    "gold": (236, 192, 74),
    "gold_h": (254, 236, 142),
    "gold_s": (164, 120, 34),
    "teal": (52, 142, 156),
    "teal_h": (90, 188, 200),
    "teal_s": (28, 86, 98),
    "wood": (116, 78, 44),
    "wood_h": (160, 114, 70),
    "wood_s": (70, 44, 24),
    "thatch": (182, 148, 86),
    "stone": (118, 122, 128),
    "stone_h": (164, 168, 176),
    "stone_s": (68, 72, 82),
    "steel": (184, 194, 206),
    "steel_s": (106, 118, 132),
    "fire": (255, 164, 52),
    "fire_h": (255, 238, 138),
    "purple": (178, 108, 230),
    "green": (78, 152, 72),
    "white": (242, 240, 232),
    "pants_dark": (36, 38, 48),
    "pants_mid": (58, 56, 64),
    "pants_brown": (64, 48, 38),
    "boot": (30, 24, 24),
    # Ngựa sáng xám-bạc & ngựa hồng đặc trưng Kingdom Two Crowns
    "horse_w_h": (236, 234, 230),
    "horse_w": (196, 196, 202),
    "horse_w_s": (136, 140, 152),
    "horse_b_h": (176, 116, 70),
    "horse_b": (132, 78, 44),
    "horse_b_s": (82, 46, 26),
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
    pants: tuple[int, int, int]
    cloak: tuple[int, int, int] | None
    hair_col: tuple[int, int, int]
    hat: str           # non_la | kepi | pith | helmet | bandana | crown | bun | none
    female: bool
    weapon: str        # none | blade | spear | rifle | pistol | bow
    shield: bool
    aura: str          # "" | gold | bad | good | quest


class PixelAtlas:
    """Kho lưu đệm toàn bộ ảnh nền, công trình và sprite hoạt họa 8 frame (0 cấp phát ở 60 FPS)."""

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
        self._pouches: dict[int, Any] = {}

    def _surf(self, w: int, h: int, alpha: bool = True):
        s = self.pg.Surface((w, h), self.pg.SRCALPHA if alpha else 0)
        if not self.headless and self.pg.display.get_surface() is not None:
            return s.convert_alpha() if alpha else s.convert()
        return s

    # --- nền panorama khâu mềm liền mạch & banner -------------------------------------------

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
        """Nền panorama liền mạch ngang (khâu chuyển mượt 48px để không bị vết đối xứng gương)."""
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
        # Tạo vòng lặp ngang 480px mượt bằng hòa trộn 48px mép trái-phải (không bị gương Rorschach!)
        bw, bh = base.get_size()
        blend = min(48, bw // 6)
        loop_w = bw - blend
        seamless = self._surf(loop_w, bh, alpha=False)
        seamless.blit(base, (0, 0), (0, 0, loop_w, bh))
        col_surf = self.pg.Surface((1, bh), self.pg.SRCALPHA)
        for i in range(blend):
            t = (1.0 - math.cos(math.pi * (i + 1) / (blend + 1))) * 0.5
            alpha = int(round(t * 255))
            col_surf.fill((0, 0, 0, 0))
            col_surf.blit(base, (0, 0), (loop_w + i, 0, 1, bh))
            col_surf.set_alpha(255 - alpha)
            seamless.blit(col_surf, (i, 0))
        # Nhân đôi thành bề rộng 2*loop_w để blit nhanh trong 1-2 lần
        tiled = self._surf(loop_w * 2, bh, alpha=False)
        tiled.blit(seamless, (0, 0))
        tiled.blit(seamless, (loop_w, 0))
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

    # --- ánh sáng mềm & biểu tượng HUD Kingdom ----------------------------------------------

    def glow(self, radius: int, color: tuple[int, int, int], alpha: int = 95):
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

    def coin_pouch(self, coins: int):
        """Túi tiền kiểu Kingdom Two Crowns hiển thị thực tế 4 mệnh giá bên trong:
        Đồng (nâu đỏ), Bạc (trắng sáng), Vàng (vàng rực) và Kim cương (xanh ngọc lấp lánh)."""
        from game import currency
        parts = currency.breakdown(coins)
        key = (
            min(3, parts["diamond"]),
            min(4, parts["gold"]),
            min(4, parts["silver"]),
            min(4, parts["copper"]),
        )
        s = self._pouches.get(key)
        if s is not None:
            return s
        pg = self.pg
        s = self._surf(38, 44, alpha=True)
        # Miệng túi thắt dây + thân túi vải bố bán trong suốt kiểu Kingdom Two Crowns
        pg.draw.polygon(s, (104, 84, 58, 225), [(11, 3), (27, 3), (23, 12), (15, 12)])
        pg.draw.polygon(s, (148, 122, 88, 235), [(12, 4), (26, 4), (22, 11), (16, 11)], 1)
        pg.draw.ellipse(s, (78, 62, 44, 215), (4, 11, 30, 31))
        pg.draw.ellipse(s, (154, 128, 94, 238), (5, 12, 28, 29), 2)
        pg.draw.line(s, PAL["gold_s"], (12, 11), (26, 11), 2)
        pg.draw.line(s, PAL["gold_h"], (14, 11), (24, 11), 1)

        # Xếp các đồng tiền & kim cương theo từng tầng từ đáy lên miệng túi
        draw_list: list[str] = []
        for denom, cnt in (("copper", key[3]), ("silver", key[2]), ("gold", key[1]), ("diamond", key[0])):
            draw_list.extend([denom] * cnt)
        slots = [
            (13, 34), (21, 35), (26, 32), (10, 31),
            (18, 30), (24, 27), (12, 26), (19, 25),
            (25, 22), (14, 21), (20, 19), (17, 16),
        ]
        for denom, (cx, cy) in zip(draw_list[:len(slots)], slots):
            if denom == "diamond":
                pg.draw.polygon(s, (42, 168, 216), [(cx, cy - 4), (cx + 4, cy), (cx, cy + 4), (cx - 4, cy)])
                pg.draw.polygon(s, (158, 240, 255), [(cx, cy - 3), (cx + 2, cy - 1), (cx, cy + 1), (cx - 2, cy - 1)])
                s.set_at((cx, cy - 2), PAL["white"])
            elif denom == "gold":
                pg.draw.circle(s, PAL["gold_s"], (cx, cy), 4)
                pg.draw.circle(s, PAL["gold"], (cx, cy), 3)
                pg.draw.rect(s, PAL["gold_h"], (cx - 1, cy - 2, 2, 1))
            elif denom == "silver":
                pg.draw.circle(s, (116, 126, 140), (cx, cy), 4)
                pg.draw.circle(s, (206, 216, 228), (cx, cy), 3)
                pg.draw.rect(s, PAL["white"], (cx - 1, cy - 2, 2, 1))
            else:  # copper (tiền đồng lỗ vuông)
                pg.draw.circle(s, (112, 58, 30), (cx, cy), 4)
                pg.draw.circle(s, (194, 114, 62), (cx, cy), 3)
                pg.draw.rect(s, (68, 34, 18), (cx - 1, cy - 1, 2, 2))
        if len(self._pouches) > 256:
            self._pouches.clear()
        self._pouches[key] = s
        return s

    def coin_sprite(self, denom: str, frame: int = 0):
        """Sprite 10×10 quay 4 nhịp cho 4 loại tiền: đồng, bạc, vàng, kim cương."""
        f4 = frame % 4
        key = ("coin_sp", denom, f4)
        s = self._icons.get(key)
        if s is not None:
            return s
        pg = self.pg
        s = self._surf(10, 10, alpha=True)
        # Bề rộng thu hẹp dần theo góc xoay 4 nhịp
        rx = (4, 3, 1, 3)[f4]
        cx, cy = 5, 5
        if denom == "diamond":
            w = max(2, rx)
            pg.draw.polygon(s, (34, 148, 204), [(cx, cy - 4), (cx + w, cy), (cx, cy + 4), (cx - w, cy)])
            pg.draw.polygon(s, (148, 236, 255), [(cx, cy - 3), (cx + max(1, w - 1), cy), (cx, cy + 2), (cx - max(1, w - 1), cy)])
            if f4 in (0, 2):
                s.set_at((cx, cy - 2), PAL["white"])
        elif denom == "gold":
            pg.draw.ellipse(s, PAL["gold_s"], (cx - rx, cy - 4, rx * 2 + 1, 9))
            if rx >= 2:
                pg.draw.ellipse(s, PAL["gold"], (cx - rx + 1, cy - 3, max(1, rx * 2 - 1), 7))
                s.set_at((cx, cy - 2), PAL["gold_h"])
        elif denom == "silver":
            pg.draw.ellipse(s, (108, 118, 134), (cx - rx, cy - 4, rx * 2 + 1, 9))
            if rx >= 2:
                pg.draw.ellipse(s, (206, 218, 230), (cx - rx + 1, cy - 3, max(1, rx * 2 - 1), 7))
                s.set_at((cx, cy - 2), PAL["white"])
        else:  # copper
            pg.draw.ellipse(s, (104, 52, 26), (cx - rx, cy - 4, rx * 2 + 1, 9))
            if rx >= 2:
                pg.draw.ellipse(s, (194, 112, 60), (cx - rx + 1, cy - 3, max(1, rx * 2 - 1), 7))
                if rx >= 3:
                    pg.draw.rect(s, (66, 32, 16), (cx - 1, cy - 1, 2, 2))
        self._icons[key] = s
        return s

    def icon(self, kind: str):
        s = self._icons.get(kind)
        if s is not None:
            return s
        pg = self.pg
        s = self._surf(16, 16, alpha=True)
        O = PAL["outline"]
        if kind == "coin":
            pg.draw.circle(s, PAL["gold_s"], (8, 8), 6)
            pg.draw.circle(s, PAL["gold"], (8, 8), 5)
            pg.draw.circle(s, PAL["gold_h"], (7, 7), 3)
            pg.draw.rect(s, PAL["gold_s"], (6, 6, 4, 4))
        elif kind == "heart":
            pg.draw.polygon(s, PAL["crimson_s"], [(8, 14), (2, 7), (4, 3), (8, 5), (12, 3), (14, 7)])
            pg.draw.polygon(s, PAL["crimson_h"], [(8, 12), (3, 7), (5, 4), (8, 6), (11, 4), (13, 7)])
            pg.draw.rect(s, PAL["white"], (5, 5, 2, 2))
        elif kind == "crown":
            pg.draw.polygon(s, PAL["gold_s"], [(2, 13), (1, 5), (5, 8), (8, 3), (11, 8), (15, 5), (14, 13)])
            pg.draw.polygon(s, PAL["gold"], [(3, 12), (2, 6), (5, 9), (8, 4), (11, 9), (14, 6), (13, 12)])
        elif kind == "sword":
            pg.draw.line(s, O, (3, 13), (13, 3), 4)
            pg.draw.line(s, PAL["steel"], (4, 12), (12, 4), 2)
            pg.draw.line(s, PAL["gold"], (4, 9), (7, 12), 2)
        self._icons[kind] = s
        return s

    # --- phân loại ngoại hình NPC đa dạng theo thời kỳ & vai trò ----------------------------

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
            return ActorStyle(body, PAL["brown"], PAL["brown_h"], PAL["brown_s"], PAL["pants_dark"],
                              None, PAL["hair"], "none", False, "none", False, "bad" if state.hostile(actor) else "")

        from game import camps, eras
        year = eras.current_year(state.data)
        female = getattr(c, "sex", "male") == "female"
        role = getattr(actor, "role", "")
        hostile = (not actor.is_player) and state.hostile(actor)
        famous = bool(getattr(actor, "famous", ""))
        companion = bool(getattr(actor, "companion", False)) or (actor in state.allies)

        cloak = None
        pants = PAL["pants_dark"]
        hair_col = PAL["hair"]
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
                    tunic = (PAL["thatch"], PAL["gold"], PAL["brown_s"])
            aura = "gold"
        elif famous:
            tunic = (PAL["crimson"], PAL["crimson_h"], PAL["crimson_s"])
            cloak = PAL["gold"]
            hat = "crown" if year < 1910 else "pith"
            aura = "gold"
        elif companion:
            from game import companions as comp_mod
            tier = comp_mod.tier_of(actor)
            if tier >= 4:
                # Bậc IV: Hộ vệ Tinh nhuệ — giáp đỏ-vàng hoàng gia, áo choàng vàng, mũ sắt/miện, hào quang vàng
                tunic = (PAL["crimson"], PAL["crimson_h"], PAL["crimson_s"])
                cloak = PAL["gold"]
                hat = "helmet" if year < 1945 else "pith"
                aura = "gold"
            elif tier == 3:
                # Bậc III: Đội trưởng — áo chàm sáng, áo choàng đỏ, mũ sắt/cối chỉ huy
                tunic = (PAL["indigo"], PAL["indigo_h"], PAL["indigo_s"])
                cloak = PAL["crimson"]
                hat = "helmet" if year < 1945 else "pith"
                aura = "good"
            elif tier == 2:
                # Bậc II: Vệ sĩ — áo xanh ngọc có áo choàng đậm
                tunic = (PAL["teal"], PAL["teal_h"], PAL["teal_s"])
                cloak = PAL["indigo_s"]
                hat = "non_la" if year < 1945 else "pith"
                aura = "good"
            else:
                # Bậc I: Dân binh mới thuê
                tunic = (PAL["teal_s"], PAL["teal"], PAL["indigo_s"])
                cloak = None
                hat = "non_la" if year < 1945 else "pith"
                aura = "good"
        elif role == camps.MERCHANT:
            tunic = (PAL["gold_s"], PAL["gold"], PAL["brown_s"])
            cloak = PAL["brown"]
            pants = PAL["pants_brown"]
            hat = "non_la"
            aura = ""
        elif role == camps.GUARD or "linh" in kind or "quan" in kind or "bo_doi" in kind:
            if "phap" in kind or "tay" in kind or "le_duong" in kind or "khoxanh" in kind:
                tunic = (PAL["khaki"], PAL["khaki_h"], PAL["khaki_s"])
                pants = PAL["khaki_s"]
                hat = "kepi"
            elif "nhat" in kind:
                tunic = (PAL["khaki_s"], PAL["khaki"], PAL["brown_s"])
                pants = PAL["brown_s"]
                hat = "kepi"
            elif year >= 1945:
                tunic = (PAL["olive"], PAL["olive_h"], PAL["olive_s"])
                pants = PAL["olive_s"]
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
            hval = abs(hash(actor.name))
            pal_pick = hval % 4
            if pal_pick == 0:
                tunic = (PAL["brown"], PAL["brown_h"], PAL["brown_s"])
                pants = PAL["pants_brown"]
            elif pal_pick == 1:
                tunic = (PAL["indigo"], PAL["indigo_h"], PAL["indigo_s"])
            elif pal_pick == 2:
                tunic = (PAL["olive"], PAL["olive_h"], PAL["olive_s"])
                pants = PAL["pants_mid"]
            else:
                tunic = (PAL["teal_s"], PAL["teal"], PAL["indigo_s"])
            # Đa dạng kiểu đầu kiểu Not Tonight: nón lá, búi tóc, hoặc đầu trần lộ tóc
            hat = ("non_la", "non_la", "bun" if female else "none", "none")[hval % 4]
            aura = ""

        wpn = c.weapon
        wkind = "none"
        # Cơ chế Kingdom Two Crowns: nhân vật chính là người chỉ huy (không cầm vũ khí tự đánh),
        # còn hộ vệ / NPC cầm vũ khí thực tế theo cấp nâng cấp của họ!
        if not actor.is_player and wpn is not None and wpn.id != "fists" and wpn.usable:
            if wpn.category == "ballistic":
                wkind = "pistol" if ("luc" in wpn.id or wpn.range == "near") else "rifle"
            elif "no" in wpn.id or "cung" in wpn.id:
                wkind = "bow"
            elif "giao" in wpn.id or "mac" in wpn.id or "gay" in wpn.id:
                wkind = "spear"
            else:
                wkind = "blade"

        shield = (not actor.is_player) and c.shield is not None and c.shield.usable
        return ActorStyle("human", tunic[0], tunic[1], tunic[2], pants, cloak, hair_col, hat, female, wkind, shield, aura)

    # --- TẠO HÌNH NHÂN VẬT PHONG CÁCH NOT TONIGHT (28×44, cao thanh mảnh, 8 nhịp mượt) -----

    def actor_sprite(self, style: ActorStyle, pose: str = "idle", frame: int = 0, facing: int = 1):
        nf = 8 if pose in ("idle", "walk", "run", "rain") else 4
        key = (style, pose, frame % nf, 1 if facing >= 0 else -1)
        surf = self._sprites.get(key)
        if surf is not None:
            return surf
        if style.body == "human":
            base = self._draw_human_not_tonight(style, pose, frame % nf)
        else:
            base = self._draw_beast(style.body, pose, frame % 8)
        if facing < 0:
            base = self.pg.transform.flip(base, True, False)
        if len(self._sprites) > 3200:
            self._sprites.clear()
        self._sprites[key] = base
        return base

    def _draw_human_not_tonight(self, st: ActorStyle, pose: str, frame: int):
        """Dáng cao thanh mảnh kiểu Not Tonight với hệ thống hoạt họa sống động:
        - `idle` 8 frame: thở tự nhiên, chuyển trọng tâm nhẹ, liếc nhìn, chớp mắt, tóc & áo choàng lay gió.
        - `walk` / `run` 8 frame: nghiêng thân tự nhiên, khớp gối/khuỷu tay 2 đoạn, sải chân nhấc gót chân thật.
        - Phản ứng môi trường & sự kiện: `rain` (che mưa), `greet` (vẫy tay chào), `cheer` (reo mừng), `startle` (giật mình)."""
        pg = self.pg
        w, h = 30, 44
        s = self._surf(w, h, alpha=True)

        if pose in ("dying", "dead"):
            pg.draw.ellipse(s, (0, 0, 0, 80), (4, 38, 22, 4))
            pg.draw.rect(s, st.pants, (5, 35, 10, 4))
            pg.draw.rect(s, st.tunic, (13, 34, 10, 5))
            pg.draw.rect(s, st.tunic_h, (15, 34, 7, 2))
            pg.draw.rect(s, PAL["skin"], (22, 34, 4, 4))
            if pose == "dying":
                pg.draw.rect(s, PAL["crimson_h"], (17, 32, 2, 2))
            return s

        lean = 0
        head_dx = 0
        head_dy = 0
        f_arm_y = 9
        b_arm_y = 10
        blink = False
        hair_wind = 0

        if pose == "run":
            bob = (0, -2, -3, -1, 0, -2, -3, -1)[frame]
            lean = 2
            f_leg = ((6, 0), (4, -1), (1, 0), (-3, -1), (-6, -2), (-4, -4), (1, -3), (5, -1))[frame]
            b_leg = ((-6, -2), (-4, -4), (1, -3), (5, -1), (6, 0), (4, -1), (1, 0), (-3, -1))[frame]
            f_arm = (-5, -3, 1, 4, 6, 4, 0, -3)[frame]
            b_arm = (5, 3, -1, -4, -6, -4, 0, 3)[frame]
            f_arm_y = (7, 8, 9, 8, 6, 8, 9, 8)[frame]
            b_arm_y = (8, 9, 9, 7, 8, 9, 9, 7)[frame]
            cloak_s = (5, 7, 8, 6, 5, 7, 9, 7)[frame]
            hair_wind = 2 + (frame % 2)
        elif pose == "walk":
            bob = (0, -1, -2, -1, 0, -1, -2, -1)[frame]
            lean = 1
            f_leg = ((5, 0), (3, 0), (1, 0), (-2, 0), (-5, -1), (-3, -3), (0, -2), (3, -1))[frame]
            b_leg = ((-5, -1), (-3, -3), (0, -2), (3, -1), (5, 0), (3, 0), (1, 0), (-2, 0))[frame]
            f_arm = (-4, -2, 0, 2, 4, 2, 0, -2)[frame]
            b_arm = (4, 2, 0, -2, -4, -2, 0, 2)[frame]
            f_arm_y = (8, 9, 9, 9, 8, 9, 9, 9)[frame]
            cloak_s = (3, 4, 5, 4, 3, 5, 6, 4)[frame]
            hair_wind = 1 + (frame % 2)
        elif pose == "attack":
            # 4 nhịp chém/đâm chuẩn Total War: 0 lấy đà -> 1 lao chém mạnh -> 2 vung theo đà -> 3 thu thế
            bob = (0, -2, -1, 0)[frame]
            lean = (-2, 3, 2, 1)[frame]
            head_dx = (-1, 1, 1, 0)[frame]
            f_leg = ((2, 0), (6, 0), (5, 0), (3, 0))[frame]
            b_leg = ((-3, 0), (-5, 0), (-4, 0), (-2, 0))[frame]
            f_arm = (-4, 7, 6, 3)[frame]
            b_arm = (2, -4, -3, -1)[frame]
            f_arm_y = (3, 5, 9, 7)[frame]
            b_arm_y = (7, 9, 10, 9)[frame]
            cloak_s = (1, 8, 6, 3)[frame]
            hair_wind = (0, 3, 2, 1)[frame]
        elif pose == "duel":
            # Thế thủ sẵn sàng giao tranh: chân tấn vững, vũ khí giơ trước ngực, nhún nhịp quan sát đối thủ
            bob = (1, 0, 1, 2)[frame]
            lean = 1
            f_leg = (4, 0)
            b_leg = (-4, 0)
            f_arm = (3, 4, 3, 2)[frame]
            b_arm = (-2, -1, -2, -3)[frame]
            f_arm_y = (6, 5, 6, 7)[frame]
            b_arm_y = (8, 7, 8, 8)[frame]
            cloak_s = (2, 3, 2, 3)[frame]
        elif pose == "parry":
            # Thế đỡ đòn / gạt kiếm: giơ vũ khí & khiên chắn chéo trước mặt, dồn trụ chân sau
            bob = (0, 1, 1, 0)[frame]
            lean = (-1, -2, -1, 0)[frame]
            head_dx = (-1, -1, 0, 0)[frame]
            f_leg = (3, 0)
            b_leg = (-4, 0)
            f_arm = (4, 5, 4, 3)[frame]
            b_arm = (1, 2, 1, 0)[frame]
            f_arm_y = (4, 3, 4, 5)[frame]
            b_arm_y = (6, 5, 6, 7)[frame]
            cloak_s = (4, 6, 5, 3)[frame]
        elif pose == "hit":
            # Trúng đòn giật lùi: đầu & thân ngả ngược, tay bung ra mất thăng bằng
            bob = (-1, 0, 1, 0)[frame]
            lean = (-2, -3, -2, -1)[frame]
            head_dx = (-2, -2, -1, 0)[frame]
            head_dy = (-1, 0, 1, 0)[frame]
            f_leg = ((1, -1), (0, 0), (1, 0), (2, 0))[frame]
            b_leg = ((-4, 0), (-5, 0), (-4, 0), (-3, 0))[frame]
            f_arm = (-2, -3, -1, 0)[frame]
            b_arm = (-4, -5, -3, -1)[frame]
            f_arm_y = (5, 4, 6, 8)[frame]
            b_arm_y = (6, 5, 7, 9)[frame]
            cloak_s = (5, 7, 5, 3)[frame]
        elif pose == "rain":
            # Che mưa: khom nhẹ vai, giơ tay trước che đỉnh đầu/nón, áo choàng bay mạnh theo gió
            bob = (1, 1, 2, 1, 1, 1, 2, 1)[frame]
            lean = 1
            head_dy = 1
            f_leg = (1, 0)
            b_leg = (-2, 0)
            f_arm = (2, 3, 2, 3, 2, 3, 2, 3)[frame]
            b_arm = (-1, -1, 0, -1, -1, -1, 0, -1)[frame]
            f_arm_y = 2
            cloak_s = (3, 5, 6, 4, 3, 6, 5, 4)[frame]
            hair_wind = 2
        elif pose == "greet":
            # Vẫy tay chào thân thiện & gật đầu nhẹ
            bob = (0, -1, 0, 0)[frame]
            head_dy = (0, 1, 0, 0)[frame]
            f_leg = (2, 0)
            b_leg = (-2, 0)
            f_arm = (4, 5, 3, 5)[frame]
            b_arm = -1
            f_arm_y = (2, 1, 2, 1)[frame]
            cloak_s = (1, 2, 2, 1)[frame]
        elif pose == "cheer":
            # Reo mừng: nhảy nhẹ + giơ cao tay / vũ khí
            bob = (0, -3, -2, 0)[frame]
            f_leg = ((2, 0), (3, -1), (2, -1), (1, 0))[frame]
            b_leg = ((-2, 0), (-3, -1), (-2, -1), (-1, 0))[frame]
            f_arm = (3, 4, 4, 2)[frame]
            b_arm = (-2, -3, -3, -1)[frame]
            f_arm_y = (2, -1, 0, 3)[frame]
            b_arm_y = (5, 3, 4, 7)[frame]
            cloak_s = (2, 5, 4, 2)[frame]
        elif pose == "startle":
            # Giật mình / hoảng hốt trước sấm sét, tiếng súng hoặc giao tranh
            bob = (-1, 1, 0, 1)[frame]
            lean = -1
            head_dx = (-1, -1, 0, -1)[frame]
            f_leg = (2, 0)
            b_leg = (-3, 0)
            f_arm = (3, 4, 3, 4)[frame]
            b_arm = (-2, -3, -2, -3)[frame]
            f_arm_y = 4
            b_arm_y = 5
            cloak_s = (2, 4, 3, 2)[frame]
        else:  # idle 8-frame tự nhiên: thở nhẹ, chuyển trọng tâm, chớp mắt & áo choàng lay gió
            bob = (0, 0, 1, 1, 0, 0, 1, 0)[frame]
            f_leg = (1, 0) if frame < 5 else (2, 0)
            b_leg = (-2, 0)
            f_arm = (0, 0, 1, 1, 0, -1, 0, 0)[frame]
            b_arm = (0, -1, 0, 0, 1, 0, 0, 0)[frame]
            head_dx = 1 if frame in (4, 5) else 0
            blink = frame == 6
            cloak_s = (0, 1, 2, 2, 1, 1, 2, 1)[frame]
            hair_wind = 1 if frame in (2, 3, 6) else 0

        cx = 14 + lean + (1 if (pose == "attack" and frame in (1, 2)) else 0)
        hip_cx = 14 + (lean // 2)
        foot_y = 41
        hip_y = 28 + bob
        sh_y = 16 + bob
        head_y = 9 + bob + head_dy

        # Bóng đất mềm (thu nhỏ nhẹ khi nhảy/chạy)
        sh_w = 11 if bob <= -2 else 13
        pg.draw.ellipse(s, (0, 0, 0, 88), (hip_cx - sh_w // 2, 40, sh_w, 4))

        # 1. Áo choàng / khăn bay phía sau (màu mềm, không viền đen)
        if st.cloak is not None:
            pg.draw.polygon(s, st.cloak, [
                (cx - 2, sh_y + 1),
                (cx - 5 - cloak_s, hip_y + 7),
                (cx - 1 - cloak_s // 2, hip_y + 8),
                (cx, sh_y + 6),
            ])

        # 2. Tay sau 2 đoạn (vai -> khuỷu -> bàn tay)
        bx_end = cx - 2 + b_arm
        by_end = sh_y + b_arm_y
        elb_bx = (cx - 2 + bx_end) // 2 - (1 if pose in ("walk", "run") else 0)
        elb_by = (sh_y + 2 + by_end) // 2 + 1
        pg.draw.line(s, st.tunic_s, (cx - 2, sh_y + 2), (elb_bx, elb_by), 2)
        pg.draw.line(s, st.tunic_s, (elb_bx, elb_by), (bx_end, by_end), 2)
        pg.draw.rect(s, PAL["skin_s"], (bx_end - 1, by_end, 2, 3))

        # 3. Chân sau (dài thanh mảnh 2 đoạn + giày)
        blx, bly = hip_cx + b_leg[0], foot_y + b_leg[1]
        knee_bx = (hip_cx - 1 + blx) // 2 + (2 if pose == "run" else (1 if pose == "walk" else 0))
        knee_by = (hip_y + bly) // 2 - (1 if b_leg[1] < 0 else 0)
        pants_s = tuple(max(0, v - 14) for v in st.pants)
        pg.draw.line(s, pants_s, (hip_cx - 1, hip_y), (knee_bx, knee_by), 2)
        pg.draw.line(s, pants_s, (knee_bx, knee_by), (blx, bly - 2), 2)
        pg.draw.rect(s, PAL["boot"], (blx - 1, bly - 2, 4, 2))

        # 4. Chân trước (sáng hơn tạo chiều sâu 2 chân)
        flx, fly = hip_cx + f_leg[0], foot_y + f_leg[1]
        knee_fx = (hip_cx + 1 + flx) // 2 + (2 if pose == "run" else (1 if pose == "walk" else 0))
        knee_fy = (hip_y + fly) // 2 - (1 if f_leg[1] < 0 else 0)
        pg.draw.line(s, st.pants, (hip_cx + 1, hip_y), (knee_fx, knee_fy), 2)
        pg.draw.line(s, st.pants, (knee_fx, knee_fy), (flx, fly - 2), 2)
        pg.draw.rect(s, PAL["boot"], (flx - 1, fly - 2, 4, 2))

        # 5. Thân trên thanh mảnh (vai -> eo -> vạt áo) theo dáng Not Tonight
        torso_w = 6 if st.female else 7
        tx = cx - torso_w // 2
        skirt = 4 if st.female else 1
        pg.draw.rect(s, st.tunic_s, (tx, sh_y, 2, 13 + skirt))
        pg.draw.rect(s, st.tunic, (tx + 2, sh_y, torso_w - 3, 13 + skirt))
        pg.draw.rect(s, st.tunic_h, (tx + torso_w - 2, sh_y, 2, 11 + skirt))
        pg.draw.rect(s, PAL["white"], (cx, sh_y, 2, 2))
        pg.draw.rect(s, PAL["gold"] if st.aura == "gold" else st.tunic_s, (tx, sh_y + 9, torso_w, 2))

        # Khiên (nếu có — giơ cao che chắn phía trước khi parry / duel!)
        if st.shield:
            if pose in ("parry", "duel"):
                shx = cx + (3 if pose == "parry" else 2)
                shy = sh_y + (1 if pose == "parry" else 3)
                pg.draw.rect(s, PAL["wood_s"], (shx, shy, 4, 10))
                pg.draw.rect(s, PAL["wood_h"], (shx + 1, shy + 1, 2, 8))
                pg.draw.rect(s, PAL["steel"], (shx + 2, shy + 3, 2, 4))
            else:
                pg.draw.rect(s, PAL["wood_s"], (cx - 5, sh_y + 3, 4, 9))
                pg.draw.rect(s, PAL["wood_h"], (cx - 4, sh_y + 4, 2, 7))

        # 6. Cổ & Đầu thanh thoát kiểu Not Tonight + chớp mắt tinh tế
        hx = cx + head_dx
        pg.draw.rect(s, PAL["skin_s"], (cx - 1, sh_y - 2, 2, 2))
        pg.draw.rect(s, PAL["skin_s"], (hx - 2, head_y, 2, 6))
        pg.draw.rect(s, PAL["skin"], (hx, head_y, 2, 6))
        pg.draw.rect(s, PAL["skin_h"], (hx + 2, head_y + 1, 1, 4))
        if not blink:
            s.set_at((min(w - 1, hx + 1), max(0, head_y + 2)), PAL["outline"])
        # Tóc (lay nhẹ theo gió / nhịp chạy)
        pg.draw.rect(s, st.hair_col, (hx - 3, head_y - 1, 5, 2))
        pg.draw.rect(s, st.hair_col, (hx - 3, head_y + 1, 2, 4))
        if st.female:
            pg.draw.rect(s, st.hair_col, (hx - 4 - hair_wind, head_y + 2, 2, 9))
            pg.draw.rect(s, PAL["hair_h"], (hx - 2, head_y, 1, 3))
        elif st.hat == "bun":
            pg.draw.rect(s, st.hair_col, (hx - 4, head_y, 2, 3))

        # Mũ / nón lịch sử tinh tế
        if st.hat == "non_la":
            pg.draw.polygon(s, PAL["hat_straw_s"], [(hx, head_y - 4), (hx - 7, head_y + 1), (hx + 7, head_y + 1)])
            pg.draw.polygon(s, PAL["hat_straw"], [(hx, head_y - 4), (hx - 4, head_y + 1), (hx + 7, head_y + 1)])
            pg.draw.line(s, PAL["hat_straw_h"], (hx, head_y - 3), (hx + 6, head_y))
        elif st.hat == "kepi":
            pg.draw.rect(s, st.tunic_s, (hx - 3, head_y - 3, 6, 3))
            pg.draw.rect(s, st.tunic_h, (hx - 1, head_y - 3, 4, 2))
            pg.draw.rect(s, PAL["outline"], (hx + 2, head_y - 1, 3, 1))
        elif st.hat == "pith":
            pg.draw.ellipse(s, PAL["olive_s"], (hx - 5, head_y - 3, 10, 4))
            pg.draw.ellipse(s, PAL["olive_h"], (hx - 3, head_y - 3, 8, 3))
        elif st.hat == "helmet":
            pg.draw.ellipse(s, PAL["steel_s"], (hx - 4, head_y - 3, 8, 5))
            pg.draw.ellipse(s, PAL["steel"], (hx - 2, head_y - 3, 6, 4))
            pg.draw.rect(s, PAL["white"], (hx + 1, head_y - 2, 2, 1))
        elif st.hat == "bandana":
            pg.draw.rect(s, PAL["crimson_h"], (hx - 3, head_y, 6, 2))
            pg.draw.rect(s, PAL["crimson"], (hx - 6 - hair_wind, head_y + 1, 3, 2))
        elif st.hat == "crown":
            pg.draw.rect(s, PAL["gold_s"], (hx - 3, head_y - 3, 7, 3))
            pg.draw.rect(s, PAL["gold_h"], (hx - 2, head_y - 3, 5, 1))
            pg.draw.rect(s, PAL["crimson_h"], (hx, head_y - 2, 2, 2))

        # 7. Tay trước 2 đoạn (vai -> khuỷu -> bàn tay) & vũ khí
        hand_x = cx + 2 + f_arm
        hand_y = sh_y + f_arm_y
        elb_fx = (cx + 1 + hand_x) // 2 + (1 if pose in ("run", "greet", "cheer") else 0)
        elb_fy = (sh_y + 2 + hand_y) // 2 + (1 if pose in ("walk", "run") else 0)
        pg.draw.line(s, st.tunic_h, (cx + 1, sh_y + 2), (elb_fx, elb_fy), 2)
        pg.draw.line(s, st.tunic_h, (elb_fx, elb_fy), (hand_x, hand_y), 2)
        pg.draw.rect(s, PAL["skin_h"], (hand_x - 1, hand_y, 2, 2))

        if st.weapon == "rifle":
            ry = hand_y - (3 if pose in ("attack", "duel") else 1)
            pg.draw.rect(s, PAL["wood"], (hand_x - 3, ry + 1, 6, 2))
            pg.draw.rect(s, PAL["steel_s"], (hand_x + 2, ry, 9, 2))
            pg.draw.rect(s, PAL["steel"], (hand_x + 3, ry, 7, 1))
            if pose == "attack" and frame == 1:
                pg.draw.circle(s, PAL["gold_h"], (min(w - 2, hand_x + 11), max(1, ry)), 2)
        elif st.weapon == "pistol":
            pg.draw.rect(s, PAL["steel"], (hand_x + 1, hand_y - 1, 5, 2))
            pg.draw.rect(s, PAL["wood"], (hand_x + 1, hand_y + 1, 2, 2))
            if pose == "attack" and frame == 1:
                pg.draw.circle(s, PAL["gold_h"], (min(w - 2, hand_x + 7), max(1, hand_y - 1)), 2)
        elif st.weapon == "spear":
            if pose == "attack":
                # 0 rút giáo về sau, 1-2 đâm thẳng tắp về trước, 3 thu nhẹ
                dx_sp = (4, 12, 10, 7)[frame]
                dy_sp = (-6, -1, 1, -4)[frame]
                tip_x, tip_y = hand_x + dx_sp, hand_y + dy_sp
                pg.draw.line(s, PAL["wood_h"], (hand_x - 5, hand_y + 4), (tip_x, tip_y), 2)
                pg.draw.polygon(s, PAL["steel"], [(tip_x, tip_y - 1), (tip_x + 3, tip_y), (tip_x, tip_y + 2)])
                if frame == 1:
                    pg.draw.line(s, PAL["white"], (tip_x - 3, tip_y), (min(w - 1, tip_x + 4), tip_y), 1)
            elif pose == "parry":
                pg.draw.line(s, PAL["wood_h"], (hand_x - 2, hand_y + 8), (hand_x + 3, hand_y - 10), 2)
                pg.draw.polygon(s, PAL["steel"], [(hand_x + 3, hand_y - 11), (hand_x + 5, hand_y - 9), (hand_x + 2, hand_y - 8)])
            elif pose == "duel":
                tip_x, tip_y = hand_x + 9, hand_y - 4
                pg.draw.line(s, PAL["wood_h"], (hand_x - 4, hand_y + 5), (tip_x, tip_y), 2)
                pg.draw.polygon(s, PAL["steel"], [(tip_x, tip_y - 1), (tip_x + 3, tip_y), (tip_x, tip_y + 2)])
            else:
                tip_y = hand_y - 13
                tip_x = hand_x + 7
                pg.draw.line(s, PAL["wood_h"], (hand_x - 3, hand_y + 6), (tip_x, tip_y), 2)
                pg.draw.polygon(s, PAL["steel"], [(tip_x, tip_y - 1), (tip_x + 3, tip_y), (tip_x, tip_y + 2)])
        elif st.weapon == "blade":
            if pose == "attack":
                if frame == 0:
                    # Giơ kiếm lên cao lấy đà chém bổ
                    pg.draw.line(s, PAL["steel"], (hand_x, hand_y), (hand_x - 4, hand_y - 10), 2)
                    pg.draw.line(s, PAL["white"], (hand_x - 1, hand_y - 2), (hand_x - 4, hand_y - 10), 1)
                elif frame == 1:
                    # Vung kiếm chém mạnh về phía trước kèm vệt sáng lưỡi thép
                    pg.draw.rect(s, PAL["steel"], (hand_x + 1, hand_y - 2, 11, 2))
                    pg.draw.rect(s, PAL["white"], (hand_x + 3, hand_y - 2, 9, 1))
                    pg.draw.arc(s, (255, 250, 220, 210), (hand_x - 2, hand_y - 10, 14, 16), -0.9, 0.9, 2)
                elif frame == 2:
                    # Chém quét xuống theo đà
                    pg.draw.line(s, PAL["steel"], (hand_x + 1, hand_y), (hand_x + 9, hand_y + 6), 2)
                    pg.draw.line(s, PAL["white"], (hand_x + 2, hand_y), (hand_x + 9, hand_y + 5), 1)
                else:
                    pg.draw.line(s, PAL["steel"], (hand_x + 1, hand_y), (hand_x + 7, hand_y - 5), 2)
            elif pose == "parry":
                # Dựng kiếm chắn dọc trước mặt gạt đòn địch
                pg.draw.line(s, PAL["steel"], (hand_x + 2, hand_y + 3), (hand_x + 4, hand_y - 9), 2)
                pg.draw.line(s, PAL["white"], (hand_x + 3, hand_y + 2), (hand_x + 4, hand_y - 9), 1)
            elif pose == "duel":
                # Giơ kiếm chĩa chéo sẵn sàng giao đấu
                pg.draw.line(s, PAL["steel"], (hand_x + 1, hand_y), (hand_x + 8, hand_y - 6), 2)
                pg.draw.line(s, PAL["white"], (hand_x + 3, hand_y - 2), (hand_x + 8, hand_y - 6), 1)
            else:
                pg.draw.line(s, PAL["steel"], (hand_x + 1, hand_y), (hand_x + 6, hand_y - 8), 2)
        elif st.weapon == "bow":
            pg.draw.arc(s, PAL["wood_h"], (hand_x, hand_y - 7, 6, 14), -1.4, 1.4, 2)
            pg.draw.line(s, PAL["white"], (hand_x + 2, hand_y - 6), (hand_x + 2, hand_y + 6), 1)
        elif pose == "attack" and frame == 1:
            # Đấm / cận chiến tay không cũng có vệt gió vung tay rõ rệt
            pg.draw.arc(s, (255, 245, 220, 185), (hand_x - 2, hand_y - 6, 10, 12), -0.9, 0.9, 2)
        return s

    def _draw_beast(self, body: str, pose: str, frame: int):
        pg = self.pg
        s = self._surf(38, 26, alpha=True)
        f8 = frame % 8
        step = (-4, -2, 0, 2, 4, 2, 0, -2)[f8] if pose in ("walk", "run") else 0
        breath = (0, 0, 1, 1, 0, 0, 1, 0)[f8]
        tail_y = (0, 1, 2, 1, 0, -1, 0, 1)[f8]
        if pose in ("dying", "dead"):
            pg.draw.ellipse(s, (0, 0, 0, 75), (6, 20, 24, 5))
            pg.draw.ellipse(s, PAL["brown_s"], (8, 16, 20, 7))
            return s
        pg.draw.ellipse(s, (0, 0, 0, 88), (6, 22, 24, 4))
        if body == "tiger":
            pg.draw.rect(s, (194, 110, 32), (8, 11 + breath, 18, 7))
            pg.draw.rect(s, (236, 152, 52), (9, 10 + breath, 16, 5))
            for sx in (11, 15, 19, 23):
                pg.draw.line(s, PAL["outline"], (sx, 10 + breath), (sx, 16 + breath), 1)
            pg.draw.rect(s, (236, 152, 52), (25, 9 + breath, 7, 6))
            pg.draw.rect(s, PAL["gold_h"], (30, 11 + breath, 1, 1))
            pg.draw.line(s, (220, 134, 42), (8, 12 + breath), (2, 8 + tail_y), 2)
            for lx in (10 + step, 14 - step, 21 + step, 25 - step):
                pg.draw.line(s, (186, 104, 30), (lx, 17), (lx + (step // 2), 23), 2)
        elif body == "cobra":
            sway = (-2, -1, 0, 1, 2, 1, 0, -1)[f8]
            pg.draw.ellipse(s, PAL["olive_s"], (10, 18, 16, 6))
            pg.draw.rect(s, PAL["olive"], (19 + sway, 10 + breath, 4, 10))
            pg.draw.ellipse(s, PAL["olive_h"], (16 + sway, 8 + breath, 9, 5))
            if f8 in (1, 2, 5, 6):
                pg.draw.rect(s, PAL["crimson_h"], (24 + sway, 10 + breath, 4, 1))
        elif body == "bear":
            pg.draw.ellipse(s, (46, 38, 36), (6, 8 + breath, 22, 12))
            pg.draw.ellipse(s, (68, 56, 52), (8, 8 + breath, 18, 8))
            pg.draw.rect(s, PAL["white"], (22, 13 + breath, 3, 2))
            pg.draw.circle(s, (58, 48, 44), (27, 12 + breath), 4)
            for lx in (10 + step, 16 - step, 22 + step):
                pg.draw.rect(s, (42, 34, 32), (lx, 18, 3, 6))
        else:
            pg.draw.rect(s, PAL["brown_s"], (9, 13 + breath, 15, 5))
            pg.draw.rect(s, PAL["brown_h"], (10, 12 + breath, 13, 3))
            pg.draw.rect(s, PAL["brown"], (23, 10 + breath, 6, 4))
            pg.draw.line(s, PAL["brown"], (9, 14 + breath), (4, 10 + tail_y), 1)
            for lx in (11 + step, 14 - step, 20 + step, 23 - step):
                pg.draw.line(s, PAL["brown_s"], (lx, 17), (lx, 23), 2)
        return s

    # --- NGỰA & PHƯƠNG TIỆN KIỂU KINGDOM TWO CROWNS (64×56, phi 8 nhịp mượt!) --------------

    def vehicle_sprite(self, kind: str, frame: int = 0, facing: int = 1, rider: ActorStyle | None = None):
        f8 = frame % 8
        key = (kind, f8, 1 if facing >= 0 else -1, rider)
        surf = self._vehicles.get(key)
        if surf is not None:
            return surf
        pg = self.pg
        s = self._surf(64, 56, alpha=True)
        oy = 6
        pg.draw.ellipse(s, (0, 0, 0, 92), (10, 44 + oy, 42, 5))

        if kind == "xe_may":  # Ngựa chiến dáng Kingdom Two Crowns (khối mượt, phi 8 nhịp!)
            bob = (0, -1, -2, -2, -1, 0, 1, 0)[f8]
            hy = 23 + oy + bob
            # Đuôi dài bay theo nhịp phi
            ty = hy + 6 + (f8 % 3)
            pg.draw.polygon(s, PAL["horse_w_s"], [(14, hy + 2), (5, ty + 3), (8, ty + 6), (15, hy + 6)])
            pg.draw.line(s, PAL["horse_w"], (14, hy + 2), (7, ty + 3), 2)
            # 4 chân thon gọn (2 chân sau, 2 chân trước) gập khớp phi 8 nhịp
            fl = ((-6, 0), (-3, -3), (2, -4), (6, -3), (8, -1), (5, 0), (1, 0), (-3, 0))[f8]
            bl = ((6, -1), (3, 0), (-2, 0), (-6, 0), (-7, -2), (-4, -4), (1, -3), (5, -2))[f8]
            # Chân khuất phía xa (màu tối hơn)
            pg.draw.line(s, PAL["horse_w_s"], (19, hy + 9), (19 - bl[0] // 2, 45 + oy + bl[1]), 2)
            pg.draw.line(s, PAL["horse_w_s"], (36, hy + 9), (36 - fl[0] // 2, 45 + oy + fl[1]), 2)
            # Thân ngựa thon đẹp kiểu Kingdom (xám-trắng ánh sáng trên lưng)
            pg.draw.ellipse(s, PAL["horse_w_s"], (14, hy, 27, 12))
            pg.draw.ellipse(s, PAL["horse_w"], (15, hy, 25, 9))
            pg.draw.ellipse(s, PAL["horse_w_h"], (17, hy, 20, 5))
            # Cổ vươn cao & đầu ngựa sắc nét
            pg.draw.polygon(s, PAL["horse_w_s"], [(36, hy + 5), (43, hy - 8), (52, hy - 3), (49, hy + 1), (41, hy + 7)])
            pg.draw.polygon(s, PAL["horse_w_h"], [(37, hy + 2), (43, hy - 8), (51, hy - 3), (48, hy - 1)])
            pg.draw.polygon(s, PAL["horse_w"], [(43, hy - 11), (45, hy - 7), (42, hy - 7)])  # tai ngựa
            pg.draw.line(s, PAL["horse_w_s"], (37, hy + 1), (42, hy - 8), 2)  # bờm
            # Chân phía gần (sáng hơn + móng đen)
            pg.draw.line(s, PAL["horse_w"], (17, hy + 9), (17 + bl[0], 45 + oy + bl[1]), 2)
            pg.draw.rect(s, PAL["boot"], (16 + bl[0], 44 + oy + bl[1], 3, 2))
            pg.draw.line(s, PAL["horse_w_h"], (38, hy + 9), (38 + fl[0], 45 + oy + fl[1]), 2)
            pg.draw.rect(s, PAL["boot"], (37 + fl[0], 44 + oy + fl[1], 3, 2))
            # Yên gấm đỏ viền vàng
            pg.draw.rect(s, PAL["crimson"], (23, hy, 10, 6))
            pg.draw.rect(s, PAL["gold"], (23, hy + 5, 10, 1))
            if rider is not None:
                rs = self.actor_sprite(rider, "walk" if f8 else "idle", f8, 1)
                s.blit(rs, (13, bob + 2), (0, 0, 30, 34))
        elif kind == "xe_ban_tai":  # Xe trâu
            step = (-3, -1, 1, 3, 1, -1, -2, 0)[f8]
            pg.draw.rect(s, (56, 54, 62), (36, 27 + oy, 16, 9))
            pg.draw.rect(s, (42, 40, 48), (50, 25 + oy, 6, 6))
            pg.draw.arc(s, PAL["white"], (49, 21 + oy, 7, 5), 0, 3.14, 1)
            for lx in (38 + step, 48 - step):
                pg.draw.line(s, (42, 40, 48), (lx, 35 + oy), (lx, 44 + oy), 2)
            pg.draw.rect(s, PAL["wood_s"], (6, 22 + oy, 24, 14))
            pg.draw.rect(s, PAL["wood"], (7, 23 + oy, 22, 11))
            pg.draw.rect(s, PAL["wood_h"], (7, 22 + oy, 22, 3))
            pg.draw.line(s, PAL["wood_h"], (29, 30 + oy), (40, 29 + oy), 2)
            pg.draw.circle(s, PAL["wood_s"], (18, 37 + oy), 8, 2)
            pg.draw.circle(s, PAL["wood_h"], (18, 37 + oy), 5, 1)
            if rider is not None:
                rs = self.actor_sprite(rider, "idle", f8, 1)
                s.blit(rs, (4, 1), (0, 0, 30, 32))
        elif kind in ("xe_dien", "xe_jeep"):
            col = PAL["olive"] if kind == "xe_jeep" else PAL["indigo"]
            col_h = PAL["olive_h"] if kind == "xe_jeep" else PAL["indigo_h"]
            col_s = PAL["olive_s"] if kind == "xe_jeep" else PAL["indigo_s"]
            pg.draw.rect(s, col_s, (8, 26 + oy, 44, 13))
            pg.draw.rect(s, col, (9, 26 + oy, 42, 10))
            pg.draw.rect(s, col_h, (10, 26 + oy, 40, 4))
            pg.draw.rect(s, PAL["steel"], (19, 18 + oy, 20, 8))
            pg.draw.rect(s, col_h, (18, 17 + oy, 22, 2))
            pg.draw.rect(s, PAL["gold_h"], (50, 29 + oy, 2, 4))
            for wx in (18, 43):
                pg.draw.circle(s, PAL["boot"], (wx, 40 + oy), 6)
                pg.draw.circle(s, PAL["steel"], (wx, 40 + oy), 2)
            if rider is not None:
                rs = self.actor_sprite(rider, "idle", f8, 1)
                s.blit(rs, (14, 2), (0, 0, 30, 28))
        else:  # Vespa
            pg.draw.rect(s, PAL["teal_s"], (15, 29 + oy, 28, 9))
            pg.draw.rect(s, PAL["teal_h"], (16, 29 + oy, 26, 6))
            pg.draw.rect(s, PAL["steel"], (38, 21 + oy, 4, 9))
            pg.draw.rect(s, PAL["gold_h"], (41, 22 + oy, 2, 3))
            for wx in (20, 40):
                pg.draw.circle(s, PAL["boot"], (wx, 40 + oy), 5)
                pg.draw.circle(s, PAL["steel"], (wx, 40 + oy), 2)
            if rider is not None:
                rs = self.actor_sprite(rider, "idle", f8, 1)
                s.blit(rs, (13, 2), (0, 0, 30, 34))

        if facing < 0:
            s = pg.transform.flip(s, True, False)
        if len(self._vehicles) > 360:
            self._vehicles.clear()
        self._vehicles[key] = s
        return s

    # --- công trình mốc Gemini & đồ vật -----------------------------------------------------

    def landmark(self, kind: str, year: int = 1858, phase: str = "day", anim_frame: int = 0):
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
        if kind == "market":
            s = self._surf(68, 44, alpha=True)
            pg.draw.rect(s, PAL["wood_h"], (10, 16, 3, 28))
            pg.draw.rect(s, PAL["wood_h"], (55, 16, 3, 28))
            pg.draw.polygon(s, PAL["crimson_s"], [(4, 18), (34, 6), (64, 18)])
            pg.draw.polygon(s, PAL["crimson"], [(8, 17), (34, 8), (60, 17)])
            pg.draw.rect(s, PAL["wood"], (10, 32, 48, 12))
            for bx in (15, 29, 43):
                pg.draw.ellipse(s, PAL["gold_s"], (bx, 26, 9, 7))
        else:
            s = self._surf(24, 28, alpha=True)
            pg.draw.rect(s, PAL["wood_s"], (10, 8, 4, 20))
            pg.draw.rect(s, PAL["wood_h"], (11, 8, 2, 19))
            pg.draw.polygon(s, PAL["wood_s"], [(3, 9), (19, 9), (23, 12), (19, 15), (3, 15)])
            pg.draw.polygon(s, PAL["wood_h"], [(4, 10), (18, 10), (21, 12), (18, 14), (4, 14)])
        self._landmarks[key] = s
        return s

    def prop(self, kind: str, highlight: bool = False):
        key = (kind, highlight)
        surf = self._props.get(key)
        if surf is not None:
            return surf
        pg = self.pg
        s = self._surf(22, 22, alpha=True)
        hi = PAL["gold_h"] if highlight else None
        if kind == "container":
            pg.draw.rect(s, hi or PAL["wood_s"], (3, 9, 16, 11))
            pg.draw.rect(s, PAL["wood"], (4, 10, 14, 9))
            pg.draw.rect(s, PAL["wood_h"], (4, 10, 14, 3))
            pg.draw.rect(s, PAL["gold"], (10, 13, 2, 3))
        elif kind == "corpse":
            pg.draw.ellipse(s, (0, 0, 0, 80), (2, 16, 18, 4))
            pg.draw.rect(s, hi or PAL["brown_s"], (4, 14, 14, 4))
            pg.draw.rect(s, PAL["crimson"], (9, 14, 3, 2))
        elif kind == "pile":
            pg.draw.ellipse(s, hi or PAL["gold_s"], (4, 12, 14, 8))
            pg.draw.ellipse(s, PAL["gold"], (5, 13, 12, 6))
            pg.draw.rect(s, PAL["gold_h"], (9, 13, 4, 2))
        elif kind == "clue":
            pg.draw.circle(s, hi or PAL["gold"], (11, 11), 6, 2)
            pg.draw.circle(s, PAL["gold_h"], (11, 11), 3)
        elif kind == "haunt":
            pg.draw.circle(s, (*PAL["purple"], 185), (11, 11), 6)
            pg.draw.circle(s, PAL["white"], (11, 10), 2)
        elif kind == "campfire_site":
            pg.draw.ellipse(s, hi or PAL["stone_s"], (3, 14, 16, 6))
            pg.draw.ellipse(s, PAL["stone"], (4, 15, 14, 4))
            pg.draw.line(s, PAL["wood_h"], (6, 17), (16, 12), 2)
            pg.draw.line(s, PAL["wood"], (16, 17), (6, 12), 2)
        else:
            pg.draw.rect(s, hi or PAL["stone_s"], (4, 11, 14, 9))
            pg.draw.rect(s, PAL["wood_h"], (6, 9, 10, 3))
        self._props[key] = s
        return s
