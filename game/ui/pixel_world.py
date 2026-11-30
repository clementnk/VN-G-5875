"""Thế giới pixel đi ngang toàn màn hình chuẩn phong cách Kingdom Two Crowns (480×270).

- Toàn bộ cửa sổ là khung cảnh pixel sống động: 7 nền địa hình Việt Nam cuộn parallax,
  công trình kiến trúc Gemini tách nền (Cổng làng, Quán trọ, Chốt gác, Khu định cư), mây trôi,
  chim bay, trăng sao, mưa giông, đèn lồng ấm, bụi chân ngựa phi và mặt nước phản chiếu 74px.
- Tương tác trực tiếp trên đường đi kiểu Kingdom: `A`/`D` (hoặc `←`/`→`, `Shift` phi nhanh),
  `E` / `S` / `↓` / `Space` hoặc click chuột để nói chuyện, mua bán, dựng trại, lục hòm, lên ngựa,
  vào quán trọ, vượt ranh giới vùng; chuột phải vào NPC để xem chi tiết / tấn công.
- HUD tối giản nổi nhẹ trên khung cảnh, xóa bỏ hoàn toàn giao diện bảng biểu Football Manager cũ,
  giữ nguyên 100% A-Life, chính trị, lịch sử, tin đồn, danh nhân, đồng đội, định cư và dòng tộc.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable

from game import areas, bases, camps, dates, eras
from game.ui.pixel_sprites import PAL, PixelAtlas
from game.world_map import band_for_distance, distance

VW, VH = 480, 270
BG_H = 198
GROUND_Y = 186
WATER_Y = 196
WATER_H = VH - WATER_Y
SEG_W = 340


@dataclass
class Interactable:
    wx: float
    wy: float
    kind: str
    label: str
    name: str
    accent: str
    act: Callable[[], None]
    ref: Any = None
    cost: int = 0
    alt_act: Callable[[], None] | None = None   # chuột phải: xem chi tiết / tùy chọn phụ


@dataclass
class FloatText:
    wx: float
    wy: float
    text: str
    color: tuple[int, int, int]
    life: float
    max_life: float


@dataclass
class Tracer:
    x0: float
    y0: float
    x1: float
    y1: float
    kind: str
    life: float
    max_life: float


@dataclass
class DustPuff:
    wx: float
    wy: float
    vx: float
    vy: float
    life: float
    max_life: float
    color: tuple[int, int, int]


class PixelWorld:
    """Bộ điều khiển & trình vẽ toàn màn hình phong cách Kingdom Two Crowns."""

    def __init__(self, app):
        self.app = app
        self.pg = app.pg
        self.atlas = PixelAtlas(app.pg, headless=app.headless)
        self.time = 0.0
        self.cam_x = 0.0
        self.player_x = SEG_W * 0.5
        self.facing = 1
        self.walk_anim = 0.0
        self.is_moving = False
        self.walk_target_x: float | None = None
        self.pending_act: Callable[[], None] | None = None
        self.last_region = ""
        self.last_area_idx = -1
        self.last_event_serial = 0
        self.shake_t = 0.0
        self.attack_pose_t = 0.0
        self.banner_text = ""
        self.banner_sub = ""
        self.banner_t = 0.0
        self.viewport_rect = None
        self.interactables: list[Interactable] = []
        self.nearest: Interactable | None = None
        self.floats: list[FloatText] = []
        self.tracers: list[Tracer] = []
        self.puffs: list[DustPuff] = []
        self._dust_cd = 0.0
        self._actor_x: dict[int, float] = {}
        self._comp_x: dict[int, float] = {}
        self._area_order: list[Any] = []
        self._seg_of_idx: dict[int, int] = {}
        self._particles: list[list[float]] = []

        pg = app.pg
        self._scene = pg.Surface((VW, VH))
        self._tint = pg.Surface((VW, BG_H), pg.SRCALPHA)
        self._water_tint = pg.Surface((VW, WATER_H), pg.SRCALPHA)
        self._reflect_strip = pg.Surface((VW, WATER_H))
        self._hud_bar = pg.Surface((16, 16), pg.SRCALPHA)
        self._particles = [
            [(i * 73) % VW, (i * 41) % BG_H, 0.7 + (i % 5) * 0.18, (i * 19) % 100]
            for i in range(56)
        ]

    # --- đồng bộ trạng thái game -> dải ngang ------------------------------------------------

    def reset_for_state(self, state) -> None:
        self.last_region = ""
        self.last_area_idx = -1
        self.walk_target_x = None
        self.pending_act = None
        self.floats.clear()
        self.tracers.clear()
        self.puffs.clear()
        self._actor_x.clear()
        self._comp_x.clear()
        self.last_event_serial = max((e.serial for e in getattr(state, "events", ())), default=0)
        self._sync_layout(state, snap=True)

    def _sync_layout(self, state, snap: bool = False) -> None:
        if state is None:
            return
        if not state.world:
            self._area_order = []
            self._seg_of_idx = {}
            if snap:
                self.player_x = VW * 0.5
                self.cam_x = 0.0
            return

        all_areas = [a for a in areas.areas(state) if not a.blocked]
        all_areas.sort(key=lambda a: (a.col, a.row))
        self._area_order = all_areas
        self._seg_of_idx = {a.index: i for i, a in enumerate(all_areas)}
        here = areas.current(state)
        seg = self._seg_of_idx.get(here.index, 0)

        region_changed = state.region_id != self.last_region
        area_changed = here.index != self.last_area_idx
        if region_changed:
            self.last_region = state.region_id
            self.last_area_idx = here.index
            self.player_x = seg * SEG_W + SEG_W * 0.5
            self.cam_x = self._clamp_cam(self.player_x - VW * 0.5)
            self.walk_target_x = None
            self.pending_act = None
            self._comp_x.clear()
            reg = state.region
            self._show_banner(reg["name"], f"{reg['province']} · {here.name}")
        elif area_changed or snap:
            old_seg = self._seg_of_idx.get(self.last_area_idx, seg)
            self.last_area_idx = here.index
            if snap:
                self.player_x = seg * SEG_W + SEG_W * 0.5
                self.cam_x = self._clamp_cam(self.player_x - VW * 0.5)
            else:
                lo, hi = seg * SEG_W + 24, (seg + 1) * SEG_W - 24
                if not (lo <= self.player_x <= hi):
                    if seg > old_seg and abs(seg - old_seg) == 1:
                        self.player_x = lo + 8
                    elif seg < old_seg and abs(seg - old_seg) == 1:
                        self.player_x = hi - 8
                    else:
                        self.player_x = seg * SEG_W + SEG_W * 0.5
            self._show_banner(here.name, ", ".join(here.features[:2]) if here.features else "")

    def _show_banner(self, title: str, sub: str = "") -> None:
        self.banner_text = title
        self.banner_sub = sub
        self.banner_t = 3.0

    def _world_width(self) -> float:
        return max(float(VW), len(self._area_order) * SEG_W)

    def _clamp_cam(self, cx: float) -> float:
        return max(0.0, min(max(0.0, self._world_width() - VW), cx))

    def _sync_events(self, state) -> None:
        events = getattr(state, "events", None) or ()
        fx_on = self.app.settings.combat_fx
        for ev in events:
            if ev.serial <= self.last_event_serial:
                continue
            self.last_event_serial = ev.serial
            sx = self.player_x if ev.by_player else self._actor_x.get(id(ev.source), self.player_x + 56)
            tx = self.player_x if ev.target is state.player else self._actor_x.get(id(ev.target), self.player_x + 62)
            if ev.by_player:
                self.facing = 1 if tx >= sx else -1
                self.attack_pose_t = 0.24
            if fx_on:
                tkind = "blast" if ev.kind == "explosive" else ("bullet" if ev.ranged else "slash")
                self.tracers.append(Tracer(sx, GROUND_Y - 16, tx, GROUND_Y - 16, tkind, 0.28, 0.28))
            if ev.hit:
                if fx_on:
                    self.shake_t = max(self.shake_t, 0.16 if ev.damage >= 2 or ev.killed else 0.08)
                txt = f"HẠ GỤC! -{ev.damage}" if ev.killed else f"-{ev.damage}"
                col = PAL["crimson_h"] if ev.target is state.player else PAL["gold_h"]
                self.floats.append(FloatText(tx, GROUND_Y - 34, txt, col, 1.1, 1.1))
            else:
                self.floats.append(FloatText(tx, GROUND_Y - 32, "HỤT", PAL["white"], 0.75, 0.75))

    # --- cập nhật 60 FPS & di chuyển đi ngang -----------------------------------------------

    def update(self, dt: float) -> None:
        st = self.app.state
        if st is None:
            return
        self.time += dt
        if self.banner_t > 0:
            self.banner_t = max(0.0, self.banner_t - dt)
        if self.shake_t > 0:
            self.shake_t = max(0.0, self.shake_t - dt)
        if self.attack_pose_t > 0:
            self.attack_pose_t = max(0.0, self.attack_pose_t - dt)
        if self._dust_cd > 0:
            self._dust_cd = max(0.0, self._dust_cd - dt)

        self._sync_layout(st)
        self._sync_events(st)

        if self.floats:
            self.floats = [FloatText(f.wx, f.wy - 18 * dt, f.text, f.color, f.life - dt, f.max_life)
                           for f in self.floats if f.life - dt > 0]
        if self.tracers:
            self.tracers = [Tracer(t.x0, t.y0, t.x1, t.y1, t.kind, t.life - dt, t.max_life)
                            for t in self.tracers if t.life - dt > 0]
        if self.puffs:
            self.puffs = [DustPuff(p.wx + p.vx * dt, p.wy + p.vy * dt, p.vx, p.vy, p.life - dt, p.max_life, p.color)
                          for p in self.puffs if p.life - dt > 0]

        can_move = (self.app.view == "hub" and not self.app.modals and not self.app.focus
                    and self.app.task is None and not st.game_over)
        in_fight = bool(st.world and areas.in_combat(st))

        dx = 0.0
        sprint = False
        if can_move and not self.app.headless:
            keys = self.pg.key.get_pressed()
            if keys[self.pg.K_a] or keys[self.pg.K_LEFT]:
                dx -= 1.0
                self.walk_target_x = None
                self.pending_act = None
            if keys[self.pg.K_d] or keys[self.pg.K_RIGHT]:
                dx += 1.0
                self.walk_target_x = None
                self.pending_act = None
            sprint = bool(keys[self.pg.K_LSHIFT] or keys[self.pg.K_RSHIFT])

        if dx == 0.0 and can_move and self.walk_target_x is not None:
            diff = self.walk_target_x - self.player_x
            if abs(diff) <= 7.0:
                self.walk_target_x = None
                act = self.pending_act
                self.pending_act = None
                if act is not None:
                    act()
            else:
                dx = 1.0 if diff > 0 else -1.0

        base_speed = 92.0
        if st.vehicle is not None:
            base_speed = 118.0 + st.vehicle.tiles * 22.0
        elif sprint:
            base_speed = 144.0

        if dx != 0.0 and not in_fight:
            self.facing = 1 if dx > 0 else -1
            self.player_x = max(14.0, min(self._world_width() - 14.0, self.player_x + dx * base_speed * dt))
            self.is_moving = True
            self.walk_anim += dt * (11.5 if (sprint or st.vehicle) else 8.2)
            # Sinh hạt bụi nhỏ dưới chân / vó ngựa khi phi nhanh
            if self._dust_cd <= 0 and (sprint or st.vehicle is not None):
                self._dust_cd = 0.12 if st.vehicle else 0.18
                self.puffs.append(DustPuff(self.player_x - self.facing * 8, GROUND_Y - 1,
                                           -self.facing * 14.0, -7.0, 0.45, 0.45, (176, 158, 128)))
            self._check_area_crossing(st)
        else:
            self.is_moving = False
            self.walk_anim += dt * 1.6

        # Đồng đội bám theo sau lưng người chơi mượt mà kiểu Kingdom
        for idx, comp in enumerate(st.companions()):
            cid = id(comp)
            target = self.player_x - self.facing * (28 + idx * 22)
            cur = self._comp_x.get(cid, target)
            self._comp_x[cid] = cur + (target - cur) * min(1.0, dt * 6.5)

        # Camera mượt kiểu Kingdom có khoảng nhìn trước hướng chạy
        look_ahead = self.facing * (44.0 if not in_fight else 22.0)
        desired_cam = self._clamp_cam(self.player_x + look_ahead - VW * 0.5)
        self.cam_x += (desired_cam - self.cam_x) * min(1.0, dt * 6.0)

        # Cập nhật hạt thời tiết
        wfx = self.app.settings.weather_fx
        if wfx != "off":
            n_part = len(self._particles) if wfx == "full" else 22
            wid = st.climate.weather_id if st.climate else "nang"
            if wid in ("mua_rao", "giong", "mua_phong_xa"):
                vy = 225.0 if wid == "giong" else 155.0
                vx = -68.0 if wid == "giong" else -28.0
                for p in self._particles[:n_part]:
                    p[0] = (p[0] + vx * p[2] * dt) % VW
                    p[1] = (p[1] + vy * p[2] * dt) % BG_H
            elif wid == "suong_khoi" or (st.climate and st.climate.phase in ("dusk", "night")):
                for p in self._particles[:min(n_part, 16)]:
                    p[0] = (p[0] + (10.0 if wid == "suong_khoi" else 6.0) * p[2] * dt) % VW
                    p[1] = (p[1] + math.sin(self.time * 2.0 + p[3]) * 5.0 * dt) % (BG_H - 18)

    def _check_area_crossing(self, st) -> None:
        if not st.world or not self._area_order:
            return
        cur_seg = self._seg_of_idx.get(self.last_area_idx, 0)
        new_seg = max(0, min(len(self._area_order) - 1, int(self.player_x // SEG_W)))
        if new_seg == cur_seg:
            return
        dest = self._area_order[new_seg]
        before = areas.current(st).index
        self.app.act(lambda: areas.enter(st, dest.index))()
        after = areas.current(st).index
        if after == before:
            lo, hi = cur_seg * SEG_W + 20, (cur_seg + 1) * SEG_W - 20
            self.player_x = max(lo, min(hi, self.player_x))
            self.walk_target_x = None
            self.pending_act = None
        else:
            self.last_area_idx = after
            if areas.in_combat(st):
                self.walk_target_x = None
                self.pending_act = None
                self._show_banner("BỊ PHỤC KÍCH!", areas.current(st).name)
            else:
                self._show_banner(dest.name, ", ".join(dest.features[:2]) if dest.features else "")

    # --- tương tác trực tiếp (E / S / ↓ / click chuột trái & phải) -------------------------

    def interact_nearest(self) -> bool:
        if self.nearest is not None and not self.app.modals:
            self.nearest.act()
            return True
        return False

    def click_viewport(self, pos: tuple[int, int], button: int = 1) -> bool:
        if self.viewport_rect is None or not self.viewport_rect.collidepoint(pos):
            return False
        st = self.app.state
        if st is None or st.game_over:
            return False
        r = self.viewport_rect
        vx = (pos[0] - r.x) * VW / max(1, r.w)
        vy = (pos[1] - r.y) * VH / max(1, r.h)
        wx = self.cam_x + vx

        best = None
        best_d = 22.0
        for it in self.interactables:
            d = abs(it.wx - wx)
            if d < best_d and abs(vy - (it.wy - 18)) < 36:
                best_d = d
                best = it
        if best is not None:
            action = best.alt_act if (button == 3 and best.alt_act is not None) else best.act
            in_fight = bool(st.world and areas.in_combat(st))
            if button == 3 or in_fight or abs(best.wx - self.player_x) <= 38:
                action()
            else:
                self.walk_target_x = best.wx - (20 if best.wx > self.player_x else -20)
                self.pending_act = action
            return True

        if button == 1 and not (st.world and areas.in_combat(st)):
            self.walk_target_x = max(14.0, min(self._world_width() - 14.0, wx))
            self.pending_act = None
        return True

    # --- dựng thực thể thế giới sống --------------------------------------------------------

    def _build_entities(self, st):
        from game.ui import hub, modals
        lm_list: list[tuple[float, str, bool]] = []
        prop_list: list[tuple[float, str, str, Interactable | None]] = []
        actor_list: list[tuple[float, Any, str, int]] = []   # (wx, actor, pose, facing)
        inter: list[Interactable] = []

        if not st.world:
            foes = [e for e in st.enemies if e.active and e.pos in st.visible]
            for i, e in enumerate(foes):
                ex = self.player_x + 48 + i * 26
                self._actor_x[id(e)] = ex
                actor_list.append((ex, e, "idle", -1))
            return lm_list, prop_list, actor_list, inter

        here = areas.current(st)
        in_fight = areas.in_combat(st)
        foes = areas.foes(st) if in_fight else []
        foe_set = set(foes)
        camp = camps.here(st)
        base = bases.get_map(st).get(st.region_id)
        settle = st.settlement_here()

        def map_x(area_obj, seg_idx: int, pos) -> float:
            x0, _, x1, _ = area_obj.rect
            frac = (pos[0] - x0) / max(1, (x1 - x0 - 1))
            return seg_idx * SEG_W + 26.0 + max(0.0, min(1.0, frac)) * (SEG_W - 52.0)

        for seg_idx, a in enumerate(self._area_order):
            x0 = seg_idx * SEG_W
            mid = x0 + SEG_W * 0.5
            is_here = a.index == here.index

            # Công trình kiến trúc Gemini đặt tách thoáng để mỗi công trình nổi bật trọn vẹn
            if a.kind == "camp":
                lm_list.append((mid - 74, "camp", True))
                if camp and camp.tavern and camp.tavern_pos and a.contains(camp.tavern_pos):
                    lm_list.append((mid + 64, "tavern", True))
                else:
                    lm_list.append((mid + 68, "market", False))
            elif a.kind == "settlement" or (settle and a.contains(settle.pos)):
                lm_list.append((mid, "settlement", True))
                if is_here and not in_fight:
                    inter.append(Interactable(mid, GROUND_Y, "settlement", "Quản lý khu định cư", settle.name, "good",
                                              lambda: self.app.go("camp", tab="settle")))
            elif a.kind == "base" or (base and base.center and a.contains(base.center)):
                lm_list.append((mid, "base", True))
            elif any("quán" in f for f in a.features):
                lm_list.append((mid, "tavern", True))
            elif is_here and settle is None and not in_fight and a.kind in ("open", "field", "forest", "terrace"):
                # Chỗ nhóm lửa dựng trại ngay trên đường kiểu Kingdom Two Crowns!
                cost = st.data.settlements["found_cost"]
                if len(st.settlements) < st.data.settlements["max_settlements"]:
                    it = Interactable(mid, GROUND_Y, "campfire_site", f"Dựng trại định cư ({cost} quan)",
                                      "Bãi đất trống", "good",
                                      self.app.act(lambda: st.command("found")), cost=cost)
                    inter.append(it)
                    prop_list.append((mid, "campfire_site", "Dựng trại", it))

            if seg_idx > 0:
                lm_list.append((x0 + 4, "signpost", False))

            for box in areas.boxes(st, a):
                bx = map_x(a, seg_idx, box.pos)
                done = st.search_done(box.pos) and st.search_box(box.pos).pile.empty
                it = None
                if is_here and not done and not in_fight:
                    it = Interactable(bx, GROUND_Y, "container", "Lục", st.search_name(box.pos), "item",
                                      lambda p=box.pos: self.app.modal(modals.search(p)), box)
                    inter.append(it)
                prop_list.append((bx, "container", st.search_name(box.pos), it))

            for e in areas.corpses(st, a):
                box = st.search_box(e.pos)
                if box is None:
                    continue
                cx = map_x(a, seg_idx, e.pos)
                done = st.search_done(e.pos) and box.pile.empty
                it = None
                if is_here and not done and not in_fight:
                    it = Interactable(cx, GROUND_Y, "corpse", "Lục xác", f"Xác {e.name}", "item",
                                      lambda p=e.pos: self.app.modal(modals.search(p)), e)
                    inter.append(it)
                prop_list.append((cx, "corpse", f"Xác {e.name}", it))

            for p in areas.piles(st, a):
                px = map_x(a, seg_idx, p)
                it = None
                if is_here and not in_fight:
                    it = Interactable(px, GROUND_Y, "pile", "Nhặt", "Đồ rơi trên đất", "item",
                                      lambda p=p: self.app.modal(modals.pickup(p)), p)
                    inter.append(it)
                prop_list.append((px, "pile", "Đồ rơi", it))

            for v in st.vehicles:
                if a.contains(v.pos) and v is not st.vehicle:
                    vx = map_x(a, seg_idx, v.pos)
                    it = None
                    if is_here and not in_fight:
                        it = Interactable(vx, GROUND_Y, "vehicle", f"Lên {v.name}", v.name, "good",
                                          self.app.act(lambda v=v: hub._board(st, v)), v)
                        inter.append(it)
                    prop_list.append((vx, f"vehicle:{v.kind}", v.name, it))

            if is_here and not in_fight:
                clue = hub._clue_here(st, a)
                if clue is not None:
                    qx = map_x(a, seg_idx, clue)
                    it = Interactable(qx, GROUND_Y, "clue", "Xem manh mối", "Manh mối", "quest",
                                      self.app.act(lambda p=clue: areas.approach(st, p, 1) and st.command("clue")))
                    inter.append(it)
                    prop_list.append((qx, "clue", "Manh mối", it))
                haunt = hub._haunt_here(st, a)
                if haunt is not None:
                    hx = map_x(a, seg_idx, haunt.anchor)
                    it = Interactable(hx, GROUND_Y, "haunt", "Làm lễ trừ tà", haunt.case.place, "quest",
                                      lambda anc=haunt.anchor: hub._ritual(self.app, anc))
                    inter.append(it)
                    prop_list.append((hx, "haunt", "Nơi bị ám", it))

            # NPC sống động: dân làng/lính canh tản bộ nhẹ qua lại trong khu
            for e in areas.people(st, a):
                if e in st.allies or e in foe_set:
                    continue
                base_x = map_x(a, seg_idx, e.pos)
                if e.dying:
                    ex, pose, eface = base_x, "dying", 1
                elif getattr(e, "role", "") == camps.MERCHANT:
                    ex, pose, eface = base_x, "idle", (-1 if base_x > self.player_x else 1)
                else:
                    seed_p = (hash(e.name) & 255) * 0.1
                    sway = math.sin(self.time * 0.45 + seed_p)
                    vel = math.cos(self.time * 0.45 + seed_p)
                    amp = 14.0 if "human" in e.tags else 22.0
                    ex = max(x0 + 18.0, min(x0 + SEG_W - 18.0, base_x + sway * amp))
                    pose = "walk" if abs(vel) > 0.25 else "idle"
                    eface = 1 if vel >= 0 else -1
                self._actor_x[id(e)] = ex
                actor_list.append((ex, e, pose, eface))
                if is_here and not in_fight:
                    alt = lambda e=e: self.app.modal(modals.person(e))
                    if e.dying:
                        it = Interactable(ex, GROUND_Y, "dying", "Cứu / Xử lý", e.name, "bad", alt, e, alt_act=alt)
                    elif hub.can_talk(st, e):
                        lbl = hub.talk_label(st, e)
                        it = Interactable(ex, GROUND_Y, "npc", lbl, e.name,
                                          "good" if getattr(e, "role", "") == camps.MERCHANT else "accent",
                                          self.app.act(lambda e=e: hub.do_talk(self.app, e)), e, alt_act=alt)
                    else:
                        it = Interactable(ex, GROUND_Y, "npc", "Quan sát", e.name,
                                          "bad" if st.hostile(e) else "accent", alt, e, alt_act=alt)
                    inter.append(it)

        # Giao tranh: dàn đội hình đúng tầm melee / near / far ngay trên đường đi ngang
        if foes:
            band_dx = {"melee": 38.0, "near": 84.0, "far": 134.0}
            for i, e in enumerate(foes):
                band = band_for_distance(st.data, distance(st.player.pos, e.pos)) or "far"
                side = 1 if (self.player_x + 145 < self._world_width()) else -1
                ex = max(18.0, min(self._world_width() - 18.0, self.player_x + side * (band_dx[band] + i * 22.0)))
                self._actor_x[id(e)] = ex
                actor_list.append((ex, e, "idle", -side))
                held = st.player.character.weapon
                ranged = held is not None and held.range != "melee" and st.ammo_left(st.player) > 0
                verb = "Bắn" if ranged else "Đánh"
                inter.append(Interactable(ex, GROUND_Y, "npc", verb, e.name, "bad",
                                          self.app.act(lambda e=e: areas.strike(st, e)), e,
                                          alt_act=lambda e=e: self.app.modal(modals.aim(e))))

        # Hai đầu con đường: cột ranh giới đi sang vùng kề bên
        if not in_fight and areas.neighbors(st):
            nbs = areas.neighbors(st)
            west_nb = next(((d, nb) for d, nb in nbs if d[0] < 0), nbs[0])
            east_nb = next(((d, nb) for d, nb in nbs if d[0] > 0), nbs[-1])
            d_w, nb_w = west_nb
            d_e, nb_e = east_nb
            inter.append(Interactable(18.0, GROUND_Y, "exit", f"Sang {nb_w['name']}", "Ranh giới Tây", "accent",
                                      self.app.act(lambda d=d_w: areas.leave(st, *d))))
            inter.append(Interactable(self._world_width() - 18.0, GROUND_Y, "exit", f"Sang {nb_e['name']}",
                                      "Ranh giới Đông", "accent",
                                      self.app.act(lambda d=d_e: areas.leave(st, *d))))

        return lm_list, prop_list, actor_list, inter

    # --- vẽ toàn màn hình Kingdom Two Crowns ------------------------------------------------

    def draw(self, rect, cv, show_hud: bool = True) -> None:
        pg = self.pg
        st = self.app.state
        self.viewport_rect = rect
        if st is None:
            return
        self._sync_layout(st)
        self._sync_events(st)

        lm_list, prop_list, actor_list, inter = self._build_entities(st)
        self.interactables = inter

        self.nearest = None
        best_d = 46.0 if not (st.world and areas.in_combat(st)) else 155.0
        for it in inter:
            d = abs(it.wx - self.player_x)
            if d < best_d:
                best_d = d
                self.nearest = it

        shake_x = int(math.sin(self.time * 65.0) * 3.0) if (self.shake_t > 0 and self.app.settings.combat_fx) else 0
        cam = self.cam_x + shake_x

        sc = self._scene
        biome = st.region.get("biome", "rice") if st.world else "urban"
        year = eras.current_year(st.data)
        phase = st.climate.phase if st.climate else "day"
        light = st.climate.light if st.climate else 100
        wid = st.climate.weather_id if st.climate else "nang"

        # 1. Nền panorama parallax 0.52x liền mạch
        bg = self.atlas.biome_bg(biome)
        bg_w = bg.get_width()
        off = int(cam * 0.52) % bg_w
        sc.blit(bg, (-off, 0))
        if bg_w - off < VW:
            sc.blit(bg, (bg_w - off, 0))

        # 2. Mây trôi nhẹ, chim bay ban ngày, trăng & sao ban đêm
        self._draw_sky_life(sc, phase, wid, cam)

        # 3. Công trình mốc (ảnh pixel art Gemini tách nền!)
        anim_f = int(self.time * 3.5)
        lit_spots: list[tuple[int, int]] = []
        for lx, lkind, has_light in lm_list:
            surf = self.atlas.landmark(lkind, year, phase, anim_f)
            sw, sh = surf.get_size()
            sx = int(lx - cam) - sw // 2
            if -sw <= sx <= VW + 20:
                sc.blit(surf, (sx, GROUND_Y - sh + 4))
                if has_light and phase in ("dusk", "night"):
                    lit_spots.append((int(lx - cam), GROUND_Y - sh // 3))
                # Tia lửa trại bập bùng ở khu định cư
                if lkind == "settlement" and (anim_f % 2 == 0):
                    fy = GROUND_Y - 12 - (anim_f % 4) * 2
                    sc.set_at((max(0, min(VW - 1, int(lx - cam))), fy), PAL["fire_h"])

        # 4. Đồ vật & phương tiện đang đỗ
        for px, pkind, _, it in prop_list:
            sx = int(px - cam)
            if -50 <= sx <= VW + 50:
                hi = it is not None and it is self.nearest
                if pkind.startswith("vehicle:"):
                    vk = pkind.split(":", 1)[1]
                    vs = self.atlas.vehicle_sprite(vk, 0, 1, None)
                    sw, sh = vs.get_size()
                    sc.blit(vs, (sx - sw // 2, GROUND_Y - sh + 4))
                else:
                    ps = self.atlas.prop(pkind, highlight=hi)
                    sw, sh = ps.get_size()
                    sc.blit(ps, (sx - sw // 2, GROUND_Y - sh + 2))

        # 5. NPC & Kẻ địch
        npc_f = int(self.time * 4.5) % 6
        for ex, e, pose, eface in actor_list:
            sx = int(ex - cam)
            if -40 <= sx <= VW + 40:
                style = self.atlas.actor_style(st, e)
                sp = self.atlas.actor_sprite(style, pose, npc_f, eface)
                sw, sh = sp.get_size()
                sc.blit(sp, (sx - sw // 2, GROUND_Y - sh + 2))
                c = e.character
                if (st.hostile(e) or c.health < c.health_max) and not e.dying:
                    bw = 18
                    hx, hy = sx - bw // 2, GROUND_Y - sh - 3
                    pg.draw.rect(sc, PAL["outline"], (hx - 1, hy - 1, bw + 2, 4))
                    frac = max(0.0, min(1.0, c.health / max(1, c.health_max)))
                    pg.draw.rect(sc, PAL["crimson_h"] if st.hostile(e) else PAL["green"], (hx, hy, max(1, int(bw * frac)), 2))

        # 6. Đồng đội bước theo sau lưng người chơi
        for comp in st.companions():
            cx = self._comp_x.get(id(comp), self.player_x - 28 * self.facing)
            sx = int(cx - cam)
            if -36 <= sx <= VW + 36:
                cstyle = self.atlas.actor_style(st, comp)
                sp = self.atlas.actor_sprite(cstyle, "walk" if self.is_moving else "idle", int(self.walk_anim) % 6, self.facing)
                sw, sh = sp.get_size()
                sc.blit(sp, (sx - sw // 2, GROUND_Y - sh + 2))

        # 7. Nhân vật chính (đi bộ áo choàng bay hoặc cưỡi ngựa phi 6 nhịp!)
        psx = int(self.player_x - cam)
        pstyle = self.atlas.actor_style(st, st.player)
        pf = int(self.walk_anim) % 6
        if st.vehicle is not None:
            vs = self.atlas.vehicle_sprite(st.vehicle.kind, pf if self.is_moving else 0, self.facing, pstyle)
            sw, sh = vs.get_size()
            sc.blit(vs, (psx - sw // 2, GROUND_Y - sh + 4))
        else:
            ppose = "attack" if self.attack_pose_t > 0 else ("walk" if self.is_moving else "idle")
            sp = self.atlas.actor_sprite(pstyle, ppose, pf, self.facing)
            sw, sh = sp.get_size()
            sc.blit(sp, (psx - sw // 2, GROUND_Y - sh + 2))

        # 8. Hạt bụi chân ngựa / bước chạy
        for pf_d in self.puffs:
            dx_s = int(pf_d.wx - cam)
            if 0 <= dx_s < VW:
                r_p = 2 if pf_d.life > pf_d.max_life * 0.4 else 1
                pg.draw.circle(sc, pf_d.color, (dx_s, int(pf_d.wy)), r_p)

        # 9. Hiệu ứng giao tranh
        for tr in self.tracers:
            x0, x1 = int(tr.x0 - cam), int(tr.x1 - cam)
            y0, y1 = int(tr.y0), int(tr.y1)
            frac = tr.life / max(0.01, tr.max_life)
            if tr.kind == "bullet":
                pg.draw.line(sc, PAL["gold_h"], (x0, y0), (x1, y1), 2 if frac > 0.5 else 1)
                if frac > 0.65:
                    pg.draw.circle(sc, PAL["fire_h"], (x0 + (6 if x1 >= x0 else -6), y0), 4)
            elif tr.kind == "blast":
                rad = int((1.0 - frac) * 22) + 4
                pg.draw.circle(sc, PAL["fire"], (x1, y1), rad, 2)
                pg.draw.circle(sc, PAL["gold_h"], (x1, y1), max(2, rad // 2))
            else:
                pg.draw.arc(sc, PAL["white"], (x1 - 12, y1 - 12, 24, 24), -1.0, 1.2, 2)

        # 10. Bóng cỏ/lau sậy tiền cảnh parallax 1.12x dọc bờ sông
        fg_off = int(cam * 1.12)
        for gx in range(-(fg_off % 36), VW + 36, 36):
            gh = 4 + ((gx + fg_off) // 36 * 7) % 5
            pg.draw.line(sc, (22, 30, 24), (gx, WATER_Y - 1), (gx - 2, WATER_Y - gh), 1)
            pg.draw.line(sc, (26, 36, 28), (gx + 3, WATER_Y - 1), (gx + 5, WATER_Y - gh + 1), 1)

        # 11. Ánh sáng ngày/đêm + quầng đèn lồng ấm kiểu Kingdom
        self._apply_lighting(sc, phase, light, wid, lit_spots, psx)

        # 12. Thời tiết (mưa / giông / sương / đom đóm)
        self._draw_weather(sc, wid, phase)

        # 13. Mặt nước phản chiếu 74px ở đáy màn hình (chữ ký Kingdom Two Crowns!)
        self._draw_water_reflection(sc, phase, light)

        # 14. Phóng đại pixel sắc nét toàn màn hình
        scaled = pg.transform.scale(sc, (rect.w, rect.h))
        cv.surface.blit(scaled, rect.topleft)

        # 15. Lớp HUD tối giản Kingdom Two Crowns
        if show_hud:
            self._draw_kingdom_hud(rect, cv, st, cam)

    def _draw_sky_life(self, sc, phase: str, wid: str, cam: float) -> None:
        pg = self.pg
        # Trăng & sao lúc chạng vạng / đêm
        if phase in ("dusk", "night") and wid in ("nang", "nhieu_may"):
            mx = int((390 - cam * 0.04) % VW)
            pg.draw.circle(sc, (242, 236, 206), (mx, 30), 9)
            pg.draw.circle(sc, (56, 70, 102), (mx + 3, 28), 7)  # trăng lưỡi liềm nhẹ
            for i in range(22):
                sx = (i * 53 + 19) % VW
                sy = 5 + (i * 23) % 56
                if (int(self.time * 2 + i) % 3) != 0:
                    sc.set_at((sx, sy), PAL["white"])
        # Đàn chim nhỏ bay ngang trời ban ngày
        elif phase in ("dawn", "day") and wid in ("nang", "nhieu_may"):
            for i in range(4):
                bx = int((i * 125 + self.time * (14 + i * 2) - cam * 0.2) % (VW + 40)) - 20
                by = 22 + (i * 13) % 32 + int(math.sin(self.time * 4 + i) * 2)
                wing = -1 if int(self.time * 6 + i) % 2 == 0 else 1
                pg.draw.line(sc, (38, 44, 56), (bx - 2, by + wing), (bx, by), 1)
                pg.draw.line(sc, (38, 44, 56), (bx, by), (bx + 2, by + wing), 1)

    def _apply_lighting(self, sc, phase: str, light: int, wid: str, lit_spots: list, psx: int) -> None:
        pg = self.pg
        cfg = self.app.settings
        if not cfg.lighting:
            if phase == "night" or light < 55:
                self._tint.fill((12, 18, 42, 72))
                sc.blit(self._tint, (0, 0))
            return
        if phase == "night" or light < 55:
            alpha = int(min(138, max(58, (100 - light) * 1.9)))
            self._tint.fill((10, 16, 40, alpha))
            sc.blit(self._tint, (0, 0))
        elif phase == "dusk":
            self._tint.fill((118, 56, 24, 50))
            sc.blit(self._tint, (0, 0))
        elif phase == "dawn":
            self._tint.fill((138, 88, 62, 30))
            sc.blit(self._tint, (0, 0))
        elif wid == "mua_phong_xa":
            self._tint.fill((48, 76, 38, 42))
            sc.blit(self._tint, (0, 0))

        if cfg.weather_fx == "full" and wid == "giong" and (int(self.time * 7) % 41 == 0):
            self._tint.fill((220, 232, 255, 65))
            sc.blit(self._tint, (0, 0))

        if phase in ("dusk", "night") or light < 65:
            glow_big = self.atlas.glow(42, (255, 162, 58), 96 if phase == "night" else 68)
            for gx, gy in lit_spots:
                sc.blit(glow_big, (gx - 42, gy - 42), special_flags=pg.BLEND_RGB_ADD)
            glow_p = self.atlas.glow(24, (255, 190, 102), 62 if phase == "night" else 40)
            sc.blit(glow_p, (psx - 24, GROUND_Y - 38), special_flags=pg.BLEND_RGB_ADD)

    def _draw_weather(self, sc, wid: str, phase: str) -> None:
        wfx = self.app.settings.weather_fx
        if wfx == "off":
            return
        pg = self.pg
        n_part = len(self._particles) if wfx == "full" else 22
        if wid in ("mua_rao", "giong", "mua_phong_xa"):
            col = (132, 198, 118) if wid == "mua_phong_xa" else (178, 206, 234)
            dx = -4 if wid == "giong" else -2
            dy = 9 if wid == "giong" else 6
            for p in self._particles[:n_part]:
                x, y = int(p[0]), int(p[1])
                pg.draw.line(sc, col, (x, y), (x + dx, y + dy), 1)
        elif wid == "suong_khoi":
            for p in self._particles[:min(14, n_part)]:
                pg.draw.rect(sc, (176, 188, 196), (int(p[0]), int(p[1]), 22, 1))
        elif phase in ("dusk", "night"):
            for i, p in enumerate(self._particles[:min(18, n_part)]):
                if (int(self.time * 4 + i) % 3) != 0:
                    sc.set_at((int(p[0]), int(p[1]) % (GROUND_Y - 8)), PAL["gold_h"])

    def _draw_water_reflection(self, sc, phase: str, light: int) -> None:
        pg = self.pg
        mode = self.app.settings.water_reflection
        pg.draw.rect(sc, (24, 26, 30), (0, WATER_Y - 2, VW, 3))
        if mode == "off":
            base = (12, 20, 32) if phase == "night" else (22, 36, 46)
            pg.draw.rect(sc, base, (0, WATER_Y, VW, WATER_H))
            shimmer = (96, 118, 138) if phase != "dusk" else (164, 112, 76)
            for i in range(8):
                sx = (i * 67 + 12) % (VW - 12)
                sy = WATER_Y + 8 + (i * 9) % (WATER_H - 12)
                pg.draw.line(sc, shimmer, (sx, sy), (sx + 10, sy), 1)
            return
        self._reflect_strip.blit(sc, (0, 0), (0, WATER_Y - WATER_H, VW, WATER_H))
        flipped = pg.transform.flip(self._reflect_strip, False, True)
        if mode == "static":
            sc.blit(flipped, (0, WATER_Y))
        else:
            band_h = 4
            t = self.time * 2.4
            for i in range(0, WATER_H, band_h):
                wave = int(math.sin(t + i * 0.20) * (1.1 + i * 0.035))
                sc.blit(flipped, (wave, WATER_Y + i), (0, i, VW, band_h))
        wcol = (8, 16, 30, 136) if phase == "night" else (16, 32, 44, 112)
        self._water_tint.fill(wcol)
        sc.blit(self._water_tint, (0, WATER_Y))
        shimmer = (146, 174, 204) if phase != "dusk" else (222, 152, 98)
        for i in range(12):
            sx = int((i * 49 + self.time * (9 + i % 3)) % VW)
            sy = WATER_Y + 6 + (i * 6) % (WATER_H - 10)
            pg.draw.line(sc, shimmer, (sx, sy), (sx + 9 + (i % 6), sy), 1)

    # --- HUD tối giản Kingdom Two Crowns phủ trực tiếp lên cảnh toàn màn hình --------------

    def _pill(self, cv, r, bg=(14, 18, 25, 205), border="line", radius=7):
        pg = self.pg
        surf = pg.Surface((r.w, r.h), pg.SRCALPHA)
        pg.draw.rect(surf, bg, (0, 0, r.w, r.h), border_radius=radius)
        cv.surface.blit(surf, r.topleft)
        if border:
            cv.rect(r, border, radius, 1)

    def _draw_kingdom_hud(self, rect, cv, st, cam: float) -> None:
        pg = self.pg
        sx_scale = rect.w / VW
        sy_scale = rect.h / VH
        c = st.player.character
        in_fight = bool(st.world and areas.in_combat(st))

        # --- Góc trên trái: Ngày tháng, Thời tiết, Vùng & dải khu vực ---
        d_txt = (f"{dates.short(dates.today(st))} · {st.climate.clock} · {st.climate.weather['name']}"
                 if st.climate else f"Lượt {st.turn}")
        loc_txt = (f"{st.region['name']} ({st.region['province']}) · {areas.current(st).name}"
                   if st.world else (st.map.name or "Bản đồ"))
        lw = max(cv.size_of(d_txt, 13, True)[0], cv.size_of(loc_txt, 14, True)[0]) + 28
        lr = pg.Rect(rect.x + 14, rect.y + 12, max(250, lw), 66 if (st.world and self._area_order) else 48)
        self._pill(cv, lr, (14, 18, 26, 200), "accent" if in_fight else "line", 8)
        cv.text(d_txt, lr.x + 12, lr.y + 7, "item", 13, True)
        cv.text(loc_txt, lr.x + 12, lr.y + 25, "title", 14, True)
        if st.world and self._area_order:
            here_idx = areas.current(st).index
            px = lr.x + 12
            py = lr.y + 48
            for a in self._area_order:
                is_here = a.index == here_idx
                has_foe = any(e.active and st.hostile(e) and (e.pos in st.visible or e.last_seen_player)
                              for e in areas.people(st, a))
                wp = 22 if is_here else 14
                pr = pg.Rect(px, py, wp, 9)
                cv.rect(pr, "accent" if is_here else ("bad" if has_foe else "panel3"), 3)
                if not is_here:
                    cv.hit(pr, self.app.act(lambda i=a.index: areas.enter(st, i)), a.name)
                px += wp + 4

        # --- Góc trên phải: Túi tiền quan, Máu/Resolve, Thời gian & 5 nút menu gọn ---
        rx = rect.right - 14
        # Hàng 1: 5 nút Drawer Kingdom gọn (thay thế hoàn toàn 13 menu sidebar cũ!)
        pts = c.attribute_points + c.skill_points + c.talent_points
        wounds_n = len(st.wounds_treatable())
        bag_badge = f" ({wounds_n}!)" if wounds_n else (f" (+{pts})" if pts else "")
        team_n = len(st.companions())
        camp_badge = f" ({team_n})" if team_n else ""
        q_badge = " (!)" if (st.world and st.story_options()) else (
            f" ({len(st.active_quests())})" if st.world and st.active_quests() else "")
        nav_btns = [
            ("bag", f"Hành trang{bag_badge}"),
            ("camp", f"Đoàn & Trại{camp_badge}"),
            ("world", f"Thế sự{q_badge}"),
            ("map", "Bản đồ"),
            ("system", "Hệ thống"),
        ]
        bx = rx
        for key, label in reversed(nav_btns):
            bw = cv.size_of(label, 13, True)[0] + 18
            bx -= bw
            br = pg.Rect(bx, rect.y + 12, bw, 28)
            hov = cv.hover(br)
            sel = self.app.view == key
            self._pill(cv, br, (38, 48, 66, 225) if (hov or sel) else (16, 21, 30, 205),
                       "accent" if sel else "line", 6)
            cv.text(label, br.x + 9, br.y + 5, "title" if (sel or hov) else "text", 13, True)
            cv.hit(br, lambda k=key: self.app.go(k), f"nav:{key}")
            bx -= 6

        # Hàng 2 góc phải: Tiền quan, Máu, Resolve, Vũ khí + nút đẩy thời gian
        from game.ui.panels import wait_turns
        from game.ui import modals
        time_btns = [
            ("Qua ngày", self.app.act(lambda: self.app.modal(modals.live_options)),
             bool(st.climate) and not in_fight and not st.game_over),
            ("Nghỉ", self.app.act(lambda: st.command("rest")),
             bool(st.climate) and not in_fight and not st.game_over),
            ("+1h", self.app.act(lambda: wait_turns(self.app, 12, "Bạn chờ")),
             not in_fight and not st.game_over),
        ]
        tx = rx
        for lbl, fn, en in time_btns:
            bw = cv.size_of(lbl, 12, True)[0] + 14
            tx -= bw
            tr = pg.Rect(tx, rect.y + 46, bw, 24)
            self._pill(cv, tr, (36, 46, 62, 210) if (en and cv.hover(tr)) else (16, 20, 28, 195),
                       "accent" if lbl == "Qua ngày" and en else "line", 5)
            cv.text(lbl, tr.x + 7, tr.y + 4, "title" if en else "muted", 12, True)
            if en:
                cv.hit(tr, fn, lbl)
            tx -= 5

        # Thẻ sinh lực + túi tiền quan gọn bên cạnh nút thời gian
        wpn = c.active_weapon()
        ammo = f" ({st.ammo_left(st.player)})" if (c.weapon and c.weapon.ammo and c.weapon.ammo != "self") else ""
        stat_txt = f"{c.health}/{c.health_max}  ·  {st.scrap} quan  ·  {wpn.name}{ammo}"
        sw = cv.size_of(stat_txt, 13, True)[0] + 44
        sr = pg.Rect(tx - sw - 4, rect.y + 46, sw, 24)
        self._pill(cv, sr, (14, 18, 26, 205), "line", 6)
        cv.surface.blit(self.atlas.icon("heart"), (sr.x + 6, sr.y + 4))
        cv.text(f"{c.health}/{c.health_max}", sr.x + 24, sr.y + 4, "hp", 13, True)
        cx_coin = sr.x + 24 + cv.size_of(f"{c.health}/{c.health_max}", 13, True)[0] + 8
        cv.surface.blit(self.atlas.icon("coin"), (cx_coin, sr.y + 4))
        cv.text(f"{st.scrap}", cx_coin + 18, sr.y + 4, "item", 13, True)
        cx_wpn = cx_coin + 18 + cv.size_of(f"{st.scrap}", 13, True)[0] + 10
        cv.text(f"{wpn.name}{ammo}", cx_wpn, sr.y + 4, "text", 12)

        # Bộ đếm FPS (nếu bật trong Hệ thống)
        if self.app.settings.show_fps:
            fps_txt = f"{int(round(self.app.fps_now))}/{self.app.settings.fps_limit} FPS · {self.app.frame_ms:.1f}ms"
            fw = cv.size_of(fps_txt, 12)[0] + 14
            fr = pg.Rect(rx - fw, rect.y + 76, fw, 22)
            self._pill(cv, fr, (14, 18, 24, 195), "good" if self.app.frame_ms < 12 else "warn", 5)
            cv.text(fps_txt, fr.x + 7, fr.y + 3, "good" if self.app.frame_ms < 12 else "warn", 12)

        # Số sát thương nổi
        for f in self.floats:
            fx = rect.x + int((f.wx - cam) * sx_scale)
            fy = rect.y + int(f.wy * sy_scale)
            if rect.x <= fx <= rect.right - 20:
                cv.text(f.text, fx - 12, fy, f.color, 16, True)

        # Gợi ý tương tác nổi ngay trên đầu đối tượng (giống biểu tượng đồng xu Kingdom!)
        if self.nearest is not None and not self.app.modals and not in_fight:
            it = self.nearest
            ix = rect.x + int((it.wx - cam) * sx_scale)
            iy = rect.y + int((it.wy - 48) * sy_scale)
            tag = f"[E] {it.label} — {it.name}"
            extra_w = 22 if it.cost > 0 else 0
            bw = cv.size_of(tag, 14, True)[0] + 20 + extra_w
            bx = max(rect.x + 12, min(rect.right - bw - 12, ix - bw // 2))
            by = max(rect.y + 84, min(rect.bottom - 120, iy))
            br = pg.Rect(bx, by, bw, 28)
            self._pill(cv, br, (14, 18, 26, 225), it.accent, 7)
            tx_off = br.x + 10
            if it.cost > 0:
                cv.surface.blit(self.atlas.icon("coin"), (br.x + 8, br.y + 6))
                tx_off += 20
            cv.text(tag, tx_off, br.y + 5, "title", 14, True)
            cv.hit(br, it.act, it.label)

        # Banner tên khu vực trang trọng kiểu Kingdom Two Crowns
        if self.banner_t > 0 and self.banner_text:
            bw = max(cv.size_of(self.banner_text, 22, True)[0], cv.size_of(self.banner_sub, 14)[0]) + 48
            bh = 56 if self.banner_sub else 38
            br = pg.Rect(rect.centerx - bw // 2, rect.y + 86, bw, bh)
            self._pill(cv, br, (12, 16, 24, 210), "item", 9)
            tw1 = cv.size_of(self.banner_text, 22, True)[0]
            cv.text(self.banner_text, br.centerx - tw1 // 2, br.y + 6, "title", 22, True)
            if self.banner_sub:
                tw2 = cv.size_of(self.banner_sub, 14)[0]
                cv.text(self.banner_sub, br.centerx - tw2 // 2, br.y + 33, "item", 14)

        # --- Đáy màn hình: Thanh giao tranh nổi (khi có địch) HOẶC dòng tin mờ kiểu Kingdom ---
        if in_fight:
            self._draw_combat_bar(rect, cv, st)
        else:
            self._draw_ticker(rect, cv, st)

    def _draw_ticker(self, rect, cv, st) -> None:
        """3 dòng nhật ký gần nhất nổi mờ tinh tế ở góc dưới trái (không chiếm màn hình)."""
        from game.ui.panels import log_color
        msgs = st.messages[-3:]
        y = rect.bottom - 26 - len(msgs) * 19
        for i, m in enumerate(msgs):
            text = m if len(m) <= 95 else m[:94] + "…"
            col = log_color(m) if i == len(msgs) - 1 else "muted"
            cv.text(text, rect.x + 17, y + 1, (8, 10, 14), 13)
            cv.text(text, rect.x + 16, y, col, 13)
            y += 19
        hint = "A/D đi ngang · Shift phi nhanh · E / S tương tác · Chuột phải xem NPC · I Hành trang · T Trại · N Thế sự · M Bản đồ"
        cv.text(hint, rect.x + 17, rect.bottom - 21, (8, 10, 14), 12)
        cv.text(hint, rect.x + 16, rect.bottom - 22, (196, 208, 222), 12)

    def _draw_combat_bar(self, rect, cv, st) -> None:
        """Thanh giao tranh gọn nổi đáy màn hình khi đối mặt kẻ địch."""
        from game.ui import hub, modals
        from game.ui.widgets import Btn
        pg = self.pg
        foes = areas.foes(st)
        if not foes:
            return
        w = min(rect.w - 32, 920)
        h = 98
        r = pg.Rect(rect.centerx - w // 2, rect.bottom - h - 14, w, h)
        self._pill(cv, r, (24, 14, 16, 230), "bad", 10)
        e0 = foes[0]
        title = f"GIAO TRANH · {len(foes)} kẻ địch · Mục tiêu: {e0.name} ({e0.character.health}/{e0.character.health_max} HP · {areas.band_text(st, e0)})"
        cv.text(title, r.x + 16, r.y + 10, "bad", 15, True)

        held = st.player.character.weapon
        ranged = held is not None and held.range != "melee" and st.ammo_left(st.player) > 0
        verb = "Bắn" if ranged else "Đánh"
        btns = [
            Btn(verb, self.app.act(lambda e=e0: areas.strike(st, e)), kind="danger"),
            Btn("Nhắm…", lambda e=e0: self.app.modal(modals.aim(e))),
        ]
        if held is not None and held.id != "fists":
            btns.append(Btn("Ném", self.app.act(lambda e=e0: areas.strike(st, e, throw=True))))
        if hub.can_talk(st, e0):
            btns.append(Btn("Thuyết phục", self.app.act(lambda e=e0: hub.do_talk(self.app, e))))
        btns += [
            Btn("Thủ thế, chờ một lượt", self.app.act(lambda: st.command("wait"))),
            Btn("Hành trang", lambda: self.app.go("bag")),
            Btn("Bỏ chạy sang khu khác", self.app.act(lambda: hub._flee(st))),
        ]
        bx = r.x + 16
        by = r.y + 42
        for b in btns:
            bw = b.width(cv)
            if bx + bw > r.right - 12:
                break
            b.draw(cv, bx, by, bw, 32)
            bx += bw + 8
