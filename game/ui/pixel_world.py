"""Cảnh game pixel đi ngang phong cách Kingdom Two Crowns bọc quanh core v2.0.0.

Kiến trúc Phương án 1 (không phá vỡ bất kỳ luật hay test nào của core):
- Trải các khu vực không bị chặn (`areas.areas(state)`) của vùng hiện tại thành một con đường
  ngang liên tục từ Tây sang Đông (mỗi khu rộng `SEG_W` pixel ảo).
- Người chơi điều khiển bằng phím `A`/`D` (hoặc `←`/`→`, `Shift` chạy nhanh) hay bấm chuột trực
  tiếp lên mặt đường/nhân vật/hòm đồ. Đi qua ranh giới khu tự gọi `areas.enter(...)` (giữ nguyên
  phục kích, thời gian trôi, sự kiện ngày).
- Khi giao tranh (`areas.in_combat`), nhân vật và kẻ địch dàn hàng đối mặt đúng khoảng cách
  `melee` / `near` / `far`, đồng bộ hiệu ứng bắn/chém/máu/rung màn từ `state.events`.
- Tối ưu 60 FPS: toàn bộ Surface đệm (`scene`, `tint`, `water`) cấp phát một lần duy nhất.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable

from game import areas, bases, camps, eras
from game.ui.pixel_sprites import PAL, PixelAtlas
from game.world_map import band_for_distance, distance

VW, VH = 480, 216
BG_H = 164
GROUND_Y = 152       # chân nhân vật chạm mặt đường
WATER_Y = 160        # đường mép nước phản chiếu (56px phía dưới)
WATER_H = VH - WATER_Y
SEG_W = 260          # bề rộng mỗi khu vực trên trục ngang (pixel ảo)


@dataclass
class Interactable:
    wx: float               # tọa độ X thế giới (pixel ảo)
    wy: float               # tọa độ Y chân (pixel ảo)
    kind: str               # npc | dying | container | corpse | pile | vehicle | clue | haunt | salvage | exit
    label: str              # nhãn hành động ngắn (vd: "Mua bán", "Lục", "Nói chuyện")
    name: str               # tên đối tượng
    accent: str             # màu nhấn ("good" | "bad" | "item" | "quest" | "accent")
    act: Callable[[], None]
    ref: Any = None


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
    kind: str               # bullet | slash | blast
    life: float
    max_life: float


class PixelWorld:
    """Bộ điều khiển & trình vẽ thế giới pixel đi ngang cho `App`."""

    def __init__(self, app):
        self.app = app
        self.pg = app.pg
        self.atlas = PixelAtlas(app.pg, headless=app.headless)
        self.cinematic = False           # Tab: mở rộng tối đa khung cảnh Kingdom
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
        self._actor_x: dict[int, float] = {}
        self._comp_x: dict[int, float] = {}
        self._area_order: list[Any] = []
        self._seg_of_idx: dict[int, int] = {}
        self._particles: list[list[float]] = []

        # Cấp phát sẵn các buffer vẽ (0 cấp phát lặp trong vòng lặp 60 FPS)
        pg = app.pg
        self._scene = pg.Surface((VW, VH))
        self._tint = pg.Surface((VW, BG_H), pg.SRCALPHA)
        self._water_tint = pg.Surface((VW, WATER_H), pg.SRCALPHA)
        self._reflect_strip = pg.Surface((VW, WATER_H))
        self._init_particles()

    def _init_particles(self) -> None:
        # 56 hạt mưa / sương / đom đóm tái sử dụng cố định
        self._particles = [
            [(i * 73) % VW, (i * 41) % BG_H, 0.7 + (i % 5) * 0.18, (i * 19) % 100]
            for i in range(56)
        ]

    # --- đồng bộ trạng thái game -> trục ngang ----------------------------------------------

    def reset_for_state(self, state) -> None:
        self.last_region = ""
        self.last_area_idx = -1
        self.walk_target_x = None
        self.pending_act = None
        self.floats.clear()
        self.tracers.clear()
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
        # Xếp Tây -> Đông, Bắc -> Nam để đi ngang tự nhiên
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
                # Giữ vị trí mượt ngay mép khu mới nếu vừa đi bộ băng qua, hoặc vào giữa nếu bấm thẻ
                lo, hi = seg * SEG_W + 22, (seg + 1) * SEG_W - 22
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
        self.banner_t = 2.8

    def _world_width(self) -> float:
        return max(float(VW), len(self._area_order) * SEG_W)

    def _clamp_cam(self, cx: float) -> float:
        return max(0.0, min(max(0.0, self._world_width() - VW), cx))

    def _sync_events(self, state) -> None:
        """Đọc `state.events` (AttackEvent) để sinh hiệu ứng đạn/chém/sát thương trên cảnh pixel."""
        events = getattr(state, "events", None) or ()
        fx_on = self.app.settings.combat_fx
        for ev in events:
            if ev.serial <= self.last_event_serial:
                continue
            self.last_event_serial = ev.serial
            sx = self.player_x if ev.by_player else self._actor_x.get(id(ev.source), self.player_x + 50)
            tx = self.player_x if ev.target is state.player else self._actor_x.get(id(ev.target), self.player_x + 56)
            if ev.by_player:
                self.facing = 1 if tx >= sx else -1
                self.attack_pose_t = 0.24
            if fx_on:
                tkind = "blast" if ev.kind == "explosive" else ("bullet" if ev.ranged else "slash")
                self.tracers.append(Tracer(sx, GROUND_Y - 14, tx, GROUND_Y - 14, tkind, 0.28, 0.28))
            if ev.hit:
                if fx_on:
                    self.shake_t = max(self.shake_t, 0.16 if ev.damage >= 2 or ev.killed else 0.08)
                txt = f"HẠ GỤC! -{ev.damage}" if ev.killed else f"-{ev.damage}"
                col = PAL["crimson_h"] if ev.target is state.player else PAL["gold_h"]
                self.floats.append(FloatText(tx, GROUND_Y - 30, txt, col, 1.05, 1.05))
            else:
                self.floats.append(FloatText(tx, GROUND_Y - 28, "HỤT", PAL["white"], 0.75, 0.75))

    # --- cập nhật 60 FPS & điều khiển đi ngang ----------------------------------------------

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

        self._sync_layout(st)
        self._sync_events(st)

        # Cập nhật hiệu ứng nổi
        if self.floats:
            self.floats = [FloatText(f.wx, f.wy - 18 * dt, f.text, f.color, f.life - dt, f.max_life)
                           for f in self.floats if f.life - dt > 0]
        if self.tracers:
            self.tracers = [Tracer(t.x0, t.y0, t.x1, t.y1, t.kind, t.life - dt, t.max_life)
                            for t in self.tracers if t.life - dt > 0]

        # Không nhận di chuyển khi đang mở modal, gõ chữ, ở màn khác hoặc chạy task sống qua ngày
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
            if abs(diff) <= 6.0:
                self.walk_target_x = None
                act = self.pending_act
                self.pending_act = None
                if act is not None:
                    act()
            else:
                dx = 1.0 if diff > 0 else -1.0

        # Tốc độ đi ngang phụ thuộc phương tiện & thương tích chân
        base_speed = 92.0
        if st.vehicle is not None:
            base_speed = 110.0 + st.vehicle.tiles * 22.0
        elif sprint:
            base_speed = 138.0
        if dx != 0.0 and not in_fight:
            self.facing = 1 if dx > 0 else -1
            new_x = max(14.0, min(self._world_width() - 14.0, self.player_x + dx * base_speed * dt))
            self.player_x = new_x
            self.is_moving = True
            self.walk_anim += dt * (10.0 if (sprint or st.vehicle) else 7.2)
            self._check_area_crossing(st)
        else:
            self.is_moving = False
            self.walk_anim += dt * 1.6

        # Đồng đội bám theo sau lưng người chơi mượt mà kiểu Kingdom
        for idx, comp in enumerate(st.companions()):
            cid = id(comp)
            target = self.player_x - self.facing * (24 + idx * 20)
            cur = self._comp_x.get(cid, target)
            self._comp_x[cid] = cur + (target - cur) * min(1.0, dt * 6.5)

        # Camera bám mượt có nhìn trước theo hướng mặt
        look_ahead = self.facing * (34.0 if not in_fight else 18.0)
        desired_cam = self._clamp_cam(self.player_x + look_ahead - VW * 0.5)
        self.cam_x += (desired_cam - self.cam_x) * min(1.0, dt * 6.5)

        # Cập nhật hạt thời tiết (bỏ qua hoàn toàn nếu người chơi tắt hiệu ứng thời tiết)
        wfx = self.app.settings.weather_fx
        if wfx != "off":
            n_part = len(self._particles) if wfx == "full" else 22
            wid = st.climate.weather_id if st.climate else "nang"
            if wid in ("mua_rao", "giong", "mua_phong_xa"):
                vy = 210.0 if wid == "giong" else 145.0
                vx = -65.0 if wid == "giong" else -26.0
                for p in self._particles[:n_part]:
                    p[0] = (p[0] + vx * p[2] * dt) % VW
                    p[1] = (p[1] + vy * p[2] * dt) % BG_H
            elif wid == "suong_khoi" or (st.climate and st.climate.phase in ("dusk", "night")):
                for p in self._particles[:min(n_part, 16)]:
                    p[0] = (p[0] + (10.0 if wid == "suong_khoi" else 6.0) * p[2] * dt) % VW
                    p[1] = (p[1] + math.sin(self.time * 2.0 + p[3]) * 5.0 * dt) % (BG_H - 18)

    def _check_area_crossing(self, st) -> None:
        """Khi đi bộ băng sang ranh giới khu kề bên, tự gọi `areas.enter`."""
        if not st.world or not self._area_order:
            return
        cur_seg = self._seg_of_idx.get(self.last_area_idx, 0)
        new_seg = int(self.player_x // SEG_W)
        new_seg = max(0, min(len(self._area_order) - 1, new_seg))
        if new_seg == cur_seg:
            return
        dest = self._area_order[new_seg]
        before = areas.current(st).index
        self.app.act(lambda: areas.enter(st, dest.index))()
        after = areas.current(st).index
        if after == before:
            # Không qua được (bị chặn/chạy trượt): đẩy nhẹ lại trong khu cũ
            lo, hi = cur_seg * SEG_W + 18, (cur_seg + 1) * SEG_W - 18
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

    # --- tương tác (E / click trực tiếp trên khung cảnh) ------------------------------------

    def interact_nearest(self) -> bool:
        if self.nearest is not None and not self.app.modals:
            self.nearest.act()
            return True
        return False

    def click_viewport(self, pos: tuple[int, int]) -> bool:
        if self.viewport_rect is None or not self.viewport_rect.collidepoint(pos):
            return False
        st = self.app.state
        if st is None or st.game_over:
            return False
        r = self.viewport_rect
        vx = (pos[0] - r.x) * VW / max(1, r.w)
        vy = (pos[1] - r.y) * VH / max(1, r.h)
        wx = self.cam_x + vx

        # Bấm trúng đối tượng tương tác trên đường (bán kính 18px ảo)
        best = None
        best_d = 19.0
        for it in self.interactables:
            d = abs(it.wx - wx)
            if d < best_d and abs(vy - (it.wy - 14)) < 28:
                best_d = d
                best = it
        if best is not None:
            in_fight = bool(st.world and areas.in_combat(st))
            if in_fight or abs(best.wx - self.player_x) <= 34:
                best.act()
            else:
                self.walk_target_x = best.wx - (18 if best.wx > self.player_x else -18)
                self.pending_act = best.act
            return True

        # Bấm vào mặt đường trống: đi bộ tới vị trí đó
        if not (st.world and areas.in_combat(st)):
            self.walk_target_x = max(14.0, min(self._world_width() - 14.0, wx))
            self.pending_act = None
        return True

    # --- dựng danh sách đối tượng & vẽ cảnh -------------------------------------------------

    def _build_entities(self, st):
        """Trả về `(landmarks, props, actors, interactables)` cho toàn bộ dải ngang."""
        from game.ui import hub, modals
        lm_list: list[tuple[float, str, bool]] = []
        prop_list: list[tuple[float, str, str, Interactable | None]] = []
        actor_list: list[tuple[float, Any, str]] = []
        inter: list[Interactable] = []

        if not st.world:
            # Bản đồ vẽ tay đơn
            foes = [e for e in st.enemies if e.active and e.pos in st.visible]
            for i, e in enumerate(foes):
                ex = self.player_x + 42 + i * 24
                self._actor_x[id(e)] = ex
                actor_list.append((ex, e, "idle"))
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
            return seg_idx * SEG_W + 24.0 + max(0.0, min(1.0, frac)) * (SEG_W - 48.0)

        for seg_idx, a in enumerate(self._area_order):
            x0 = seg_idx * SEG_W
            mid = x0 + SEG_W * 0.5
            is_here = a.index == here.index

            # Công trình mốc theo đặc trưng khu
            if a.kind == "camp":
                lm_list.append((mid - 46, "camp", True))
                lm_list.append((mid + 44, "market", False))
                if camp and camp.tavern and camp.tavern_pos and a.contains(camp.tavern_pos):
                    lm_list.append((mid - 10, "tavern", True))
            elif a.kind == "settlement" or (settle and a.contains(settle.pos)):
                lm_list.append((mid, "settlement", True))
            elif a.kind == "base" or (base and base.center and a.contains(base.center)):
                lm_list.append((mid, "base", True))
            elif any("quán" in f for f in a.features):
                lm_list.append((mid, "tavern", True))
            # Cột mốc ranh giới khu
            if seg_idx > 0:
                lm_list.append((x0 + 4, "signpost", False))

            # Đồ vật chỉ tương tác trực tiếp ở khu đang đứng (các khu khác vẫn vẽ bóng cảnh)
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
                    it = Interactable(qx, GROUND_Y, "clue", "Xem xét manh mối", "Manh mối", "quest",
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

            # Người & kẻ địch trong khu
            for e in areas.people(st, a):
                if e in st.allies or e in foe_set:
                    continue
                ex = map_x(a, seg_idx, e.pos)
                self._actor_x[id(e)] = ex
                pose = "dying" if e.dying else "idle"
                actor_list.append((ex, e, pose))
                if is_here and not in_fight:
                    if e.dying:
                        it = Interactable(ex, GROUND_Y, "dying", "Cứu / Xử lý", e.name, "bad",
                                          lambda e=e: self.app.modal(modals.person(e)), e)
                    elif hub.can_talk(st, e):
                        lbl = hub.talk_label(st, e)
                        it = Interactable(ex, GROUND_Y, "npc", lbl, e.name,
                                          "good" if getattr(e, "role", "") == camps.MERCHANT else "accent",
                                          self.app.act(lambda e=e: hub.do_talk(self.app, e)), e)
                    else:
                        it = Interactable(ex, GROUND_Y, "npc", "Chi tiết", e.name,
                                          "bad" if st.hostile(e) else "accent",
                                          lambda e=e: self.app.modal(modals.person(e)), e)
                    inter.append(it)

        # Kẻ địch đang giao tranh: dàn hàng đúng khoảng cách melee/near/far trước mặt người chơi
        if foes:
            band_dx = {"melee": 34.0, "near": 78.0, "far": 124.0}
            for i, e in enumerate(foes):
                band = band_for_distance(st.data, distance(st.player.pos, e.pos)) or "far"
                side = 1 if (self.player_x + 135 < self._world_width()) else -1
                ex = self.player_x + side * (band_dx[band] + i * 20.0)
                ex = max(16.0, min(self._world_width() - 16.0, ex))
                self._actor_x[id(e)] = ex
                actor_list.append((ex, e, "idle"))
                held = st.player.character.weapon
                ranged = held is not None and held.range != "melee" and st.ammo_left(st.player) > 0
                verb = "Bắn" if ranged else "Đánh"
                inter.append(Interactable(ex, GROUND_Y, "npc", verb, e.name, "bad",
                                          self.app.act(lambda e=e: areas.strike(st, e)), e))

        # Cột chỉ đường sang vùng kề bên ở 2 đầu con đường
        if not in_fight and areas.neighbors(st):
            nbs = areas.neighbors(st)
            west_nb = next(((d, nb) for d, nb in nbs if d[0] < 0), nbs[0])
            east_nb = next(((d, nb) for d, nb in nbs if d[0] > 0), nbs[-1])
            d_w, nb_w = west_nb
            d_e, nb_e = east_nb
            inter.append(Interactable(18.0, GROUND_Y, "exit", f"Sang {nb_w['name']}", "Ranh giới vùng", "accent",
                                      self.app.act(lambda d=d_w: areas.leave(st, *d))))
            inter.append(Interactable(self._world_width() - 18.0, GROUND_Y, "exit", f"Sang {nb_e['name']}",
                                      "Ranh giới vùng", "accent",
                                      self.app.act(lambda d=d_e: areas.leave(st, *d))))

        return lm_list, prop_list, actor_list, inter

    def draw(self, rect, cv) -> None:
        """Vẽ toàn bộ cảnh pixel Kingdom Two Crowns vào `rect` và đăng ký tương tác."""
        pg = self.pg
        st = self.app.state
        self.viewport_rect = rect
        if st is None:
            return
        self._sync_layout(st)
        self._sync_events(st)

        lm_list, prop_list, actor_list, inter = self._build_entities(st)
        self.interactables = inter

        # Tìm đối tượng gần người chơi nhất để bật gợi ý [E]
        self.nearest = None
        best_d = 42.0 if not (st.world and areas.in_combat(st)) else 145.0
        for it in inter:
            d = abs(it.wx - self.player_x)
            if d < best_d:
                best_d = d
                self.nearest = it

        # Rung nhẹ khi dính đòn
        shake_x = int(math.sin(self.time * 65.0) * 3.0) if self.shake_t > 0 else 0
        cam = self.cam_x + shake_x

        sc = self._scene
        biome = st.region.get("biome", "rice") if st.world else "urban"
        year = eras.current_year(st.data)
        phase = st.climate.phase if st.climate else "day"
        light = st.climate.light if st.climate else 100
        wid = st.climate.weather_id if st.climate else "nang"

        # 1. Nền panorama cuộn parallax 0.55x liền mạch
        bg = self.atlas.biome_bg(biome)
        bg_w = bg.get_width()
        off = int(cam * 0.55) % bg_w
        sc.blit(bg, (-off, 0))
        if bg_w - off < VW:
            sc.blit(bg, (bg_w - off, 0))

        # Sao nhấp nháy ban đêm
        if phase == "night" and wid in ("nang", "nhieu_may"):
            for i in range(18):
                sx = (i * 59 + 17) % VW
                sy = 6 + (i * 23) % 42
                if (int(self.time * 2 + i) % 3) != 0:
                    sc.set_at((sx, sy), PAL["white"])

        # 2. Công trình mốc
        anim_f = int(self.time * 3.5)
        lit_spots: list[tuple[int, int]] = []
        for lx, lkind, has_light in lm_list:
            sx = int(lx - cam) - 48
            if -100 <= sx <= VW + 20:
                surf = self.atlas.landmark(lkind, year, phase, anim_f)
                sc.blit(surf, (sx, GROUND_Y - 66))
                if has_light and phase in ("dusk", "night"):
                    lit_spots.append((sx + 48, GROUND_Y - 22))

        # 3. Đồ vật & xe đang đỗ trên đường
        for px, pkind, _, it in prop_list:
            sx = int(px - cam)
            if -40 <= sx <= VW + 40:
                hi = it is not None and it is self.nearest
                if pkind.startswith("vehicle:"):
                    vk = pkind.split(":", 1)[1]
                    vs = self.atlas.vehicle_sprite(vk, 0, 1, None)
                    sc.blit(vs, (sx - 23, GROUND_Y - 33))
                else:
                    ps = self.atlas.prop(pkind, highlight=hi)
                    sc.blit(ps, (sx - 10, GROUND_Y - 18))

        # 4. NPC & Kẻ địch
        idle_f = int(self.time * 2.2) % 4
        for ex, e, pose in actor_list:
            sx = int(ex - cam)
            if -32 <= sx <= VW + 32:
                eface = -1 if ex > self.player_x else 1
                style = self.atlas.actor_style(st, e)
                sp = self.atlas.actor_sprite(style, pose, idle_f, eface)
                sw, sh = sp.get_size()
                sc.blit(sp, (sx - sw // 2, GROUND_Y - sh + 2))
                # Thanh máu nhỏ cho kẻ địch đang đánh hoặc bị thương
                c = e.character
                if (st.hostile(e) or c.health < c.health_max) and not e.dying:
                    bw = 16
                    hx = sx - bw // 2
                    hy = GROUND_Y - sh - 2
                    pg.draw.rect(sc, PAL["outline"], (hx - 1, hy - 1, bw + 2, 4))
                    frac = max(0.0, min(1.0, c.health / max(1, c.health_max)))
                    col = PAL["crimson_h"] if st.hostile(e) else PAL["green"]
                    pg.draw.rect(sc, col, (hx, hy, max(1, int(bw * frac)), 2))

        # 5. Đồng đội đi theo sau người chơi
        for comp in st.companions():
            cx = self._comp_x.get(id(comp), self.player_x - 24 * self.facing)
            sx = int(cx - cam)
            if -32 <= sx <= VW + 32:
                cstyle = self.atlas.actor_style(st, comp)
                cpose = "walk" if self.is_moving else "idle"
                sp = self.atlas.actor_sprite(cstyle, cpose, int(self.walk_anim) % 4, self.facing)
                sw, sh = sp.get_size()
                sc.blit(sp, (sx - sw // 2, GROUND_Y - sh + 2))

        # 6. Nhân vật chính (đi bộ hoặc cưỡi ngựa / xe!)
        psx = int(self.player_x - cam)
        pstyle = self.atlas.actor_style(st, st.player)
        pf = int(self.walk_anim) % 4
        if st.vehicle is not None:
            vs = self.atlas.vehicle_sprite(st.vehicle.kind, pf if self.is_moving else 0, self.facing, pstyle)
            sw, sh = vs.get_size()
            sc.blit(vs, (psx - sw // 2, GROUND_Y - sh + 3))
        else:
            ppose = "attack" if self.attack_pose_t > 0 else ("walk" if self.is_moving else "idle")
            sp = self.atlas.actor_sprite(pstyle, ppose, pf, self.facing)
            sw, sh = sp.get_size()
            sc.blit(sp, (psx - sw // 2, GROUND_Y - sh + 2))

        # 7. Hiệu ứng giao tranh (đường đạn, nhát chém, vụ nổ)
        for tr in self.tracers:
            x0, x1 = int(tr.x0 - cam), int(tr.x1 - cam)
            y0, y1 = int(tr.y0), int(tr.y1)
            frac = tr.life / max(0.01, tr.max_life)
            if tr.kind == "bullet":
                pg.draw.line(sc, PAL["gold_h"], (x0, y0), (x1, y1), 2 if frac > 0.5 else 1)
                if frac > 0.65:
                    pg.draw.circle(sc, PAL["fire_h"], (x0 + (6 if x1 >= x0 else -6), y0), 4)
            elif tr.kind == "blast":
                rad = int((1.0 - frac) * 20) + 4
                pg.draw.circle(sc, PAL["fire"], (x1, y1), rad, 2)
                pg.draw.circle(sc, PAL["gold_h"], (x1, y1), max(2, rad // 2))
            else:
                pg.draw.arc(sc, PAL["white"], (x1 - 12, y1 - 12, 24, 24), -1.0, 1.2, 2)

        # 8. Ánh sáng ngày/đêm + quầng đèn lồng ấm kiểu Kingdom
        self._apply_lighting(sc, phase, light, wid, lit_spots, psx)

        # 9. Hạt mưa / giông / sương / đom đóm
        self._draw_weather(sc, wid, phase)

        # 10. Mặt nước phản chiếu gợn sóng (chữ ký Kingdom Two Crowns ở dải dưới!)
        self._draw_water_reflection(sc, phase, light)

        # 11. Phóng đại pixel sắc nét (nearest-neighbor) lên màn hình chính
        scaled = pg.transform.scale(sc, (rect.w, rect.h))
        cv.surface.blit(scaled, rect.topleft)

        # 12. Lớp chữ HD gọn gàng phủ lên khung cảnh (thanh khu vực, gợi ý [E], số sát thương, banner)
        self._draw_overlay(rect, cv, st, cam)

    def _apply_lighting(self, sc, phase: str, light: int, wid: str, lit_spots: list, psx: int) -> None:
        pg = self.pg
        cfg = self.app.settings
        if not cfg.lighting:
            # Chế độ nhẹ: chỉ phủ nhẹ màn tối ban đêm, không tính quầng sáng / chớp
            if phase == "night" or light < 55:
                self._tint.fill((12, 18, 42, 72))
                sc.blit(self._tint, (0, 0))
            return
        if phase == "night" or light < 55:
            alpha = int(min(135, max(55, (100 - light) * 1.9)))
            self._tint.fill((12, 18, 42, alpha))
            sc.blit(self._tint, (0, 0))
        elif phase == "dusk":
            self._tint.fill((112, 54, 24, 52))
            sc.blit(self._tint, (0, 0))
        elif phase == "dawn":
            self._tint.fill((138, 86, 64, 34))
            sc.blit(self._tint, (0, 0))
        elif wid == "mua_phong_xa":
            self._tint.fill((48, 76, 38, 42))
            sc.blit(self._tint, (0, 0))

        # Chớp nhẹ khi trời giông (chỉ khi bật thời tiết đầy đủ)
        if cfg.weather_fx == "full" and wid == "giong" and (int(self.time * 7) % 41 == 0):
            self._tint.fill((220, 232, 255, 65))
            sc.blit(self._tint, (0, 0))

        # Quầng sáng ấm mềm mại quanh quán trọ / xóm / lửa trại / người chơi lúc chiều tối
        if phase in ("dusk", "night") or light < 65:
            glow_big = self.atlas.glow(36, (255, 164, 62), 92 if phase == "night" else 68)
            for gx, gy in lit_spots:
                sc.blit(glow_big, (gx - 36, gy - 36), special_flags=pg.BLEND_RGB_ADD)
            glow_p = self.atlas.glow(22, (255, 188, 102), 62 if phase == "night" else 42)
            sc.blit(glow_p, (psx - 22, GROUND_Y - 34), special_flags=pg.BLEND_RGB_ADD)

    def _draw_weather(self, sc, wid: str, phase: str) -> None:
        wfx = self.app.settings.weather_fx
        if wfx == "off":
            return
        pg = self.pg
        n_part = len(self._particles) if wfx == "full" else 22
        if wid in ("mua_rao", "giong", "mua_phong_xa"):
            col = (132, 198, 118) if wid == "mua_phong_xa" else (178, 206, 234)
            dx = -4 if wid == "giong" else -2
            dy = 8 if wid == "giong" else 6
            for p in self._particles[:n_part]:
                x, y = int(p[0]), int(p[1])
                pg.draw.line(sc, col, (x, y), (x + dx, y + dy), 1)
        elif wid == "suong_khoi":
            for p in self._particles[:min(14, n_part)]:
                pg.draw.rect(sc, (176, 188, 196), (int(p[0]), int(p[1]), 18, 1))
        elif phase in ("dusk", "night"):
            # Đom đóm làng quê Việt Nam bay lấp lánh
            for i, p in enumerate(self._particles[:min(16, n_part)]):
                if (int(self.time * 4 + i) % 3) != 0:
                    sc.set_at((int(p[0]), int(p[1]) % (GROUND_Y - 6)), PAL["gold_h"])

    def _draw_water_reflection(self, sc, phase: str, light: int) -> None:
        pg = self.pg
        mode = self.app.settings.water_reflection
        # Đường mép bờ đất / đá sát mặt nước
        pg.draw.rect(sc, (26, 28, 32), (0, WATER_Y - 2, VW, 3))
        if mode == "off":
            # Tắt phản chiếu: nền mặt sông tối giản (tiết kiệm tối đa CPU/GPU)
            base = (14, 22, 34) if phase == "night" else (24, 38, 48)
            pg.draw.rect(sc, base, (0, WATER_Y, VW, WATER_H))
            shimmer = (96, 118, 138) if phase != "dusk" else (164, 112, 76)
            for i in range(6):
                sx = (i * 83 + 12) % (VW - 12)
                sy = WATER_Y + 8 + (i * 7) % (WATER_H - 12)
                pg.draw.line(sc, shimmer, (sx, sy), (sx + 10, sy), 1)
            return
        # Cắt phần ảnh phía trên mặt nước để phản chiếu xuống
        self._reflect_strip.blit(sc, (0, 0), (0, WATER_Y - WATER_H, VW, WATER_H))
        flipped = pg.transform.flip(self._reflect_strip, False, True)
        if mode == "static":
            sc.blit(flipped, (0, WATER_Y))
        else:
            # Gợn sóng ngang 14 dải mảnh
            band_h = 4
            t = self.time * 2.5
            for i in range(0, WATER_H, band_h):
                wave = int(math.sin(t + i * 0.24) * (1.2 + i * 0.04))
                sc.blit(flipped, (wave, WATER_Y + i), (0, i, VW, band_h))
        # Phủ màu mặt sông trầm + tia sáng gợn sóng
        wcol = (10, 18, 32, 138) if phase == "night" else (18, 34, 46, 118)
        self._water_tint.fill(wcol)
        sc.blit(self._water_tint, (0, WATER_Y))
        shimmer = (140, 168, 196) if phase != "dusk" else (218, 146, 94)
        for i in range(10):
            sx = int((i * 57 + self.time * (9 + i % 3)) % VW)
            sy = WATER_Y + 6 + (i * 5) % (WATER_H - 10)
            pg.draw.line(sc, shimmer, (sx, sy), (sx + 8 + (i % 6), sy), 1)

    def _draw_overlay(self, rect, cv, st, cam: float) -> None:
        pg = self.pg
        sx_scale = rect.w / VW
        sy_scale = rect.h / VH

        # Thanh dải các khu vực nhỏ ở góc trên trái (nhìn rõ vị trí & bấm nhảy khu nhanh)
        if st.world and self._area_order:
            here_idx = areas.current(st).index
            px = rect.x + 12
            py = rect.y + 8
            for a in self._area_order:
                is_here = a.index == here_idx
                has_foe = any(e.active and st.hostile(e) and (e.pos in st.visible or e.last_seen_player)
                              for e in areas.people(st, a))
                w_pill = 26 if is_here else 18
                pr = pg.Rect(px, py, w_pill, 12)
                col = "accent" if is_here else ("bad" if has_foe else "panel3")
                cv.rect(pr, col, 4)
                if is_here:
                    cv.rect(pr, "title", 4, 1)
                if not is_here:
                    cv.hit(pr, self.app.act(lambda i=a.index: areas.enter(st, i)), f"strip:{a.name}")
                px += w_pill + 4

        # Nút chuyển Toàn cảnh ở góc trên phải + bộ đếm FPS nếu bật
        tog_lbl = "Thu gọn [Tab]" if self.cinematic else "Toàn cảnh [Tab]"
        tw = cv.size_of(tog_lbl, 12)[0] + 16
        tr = pg.Rect(rect.right - tw - 10, rect.y + 6, tw, 22)
        cv.rect(tr, "panel2" if not cv.hover(tr) else "btn_hover", 5)
        cv.rect(tr, "line", 5, 1)
        cv.text(tog_lbl, tr.x + 8, tr.y + 3, "text", 12)
        cv.hit(tr, self.toggle_cinematic, "pixel:toggle_cinematic")
        if self.app.settings.show_fps:
            fps_txt = f"{int(round(self.app.fps_now))}/{self.app.settings.fps_limit} FPS · {self.app.frame_ms:.1f}ms"
            fw = cv.size_of(fps_txt, 12)[0] + 14
            fr = pg.Rect(tr.x - fw - 6, rect.y + 6, fw, 22)
            cv.rect(fr, (14, 18, 24), 5)
            cv.rect(fr, "good" if self.app.frame_ms < 12 else "warn", 5, 1)
            cv.text(fps_txt, fr.x + 7, fr.y + 3, "good" if self.app.frame_ms < 12 else "warn", 12)

        # Số sát thương nổi
        for f in self.floats:
            fx = rect.x + int((f.wx - cam) * sx_scale)
            fy = rect.y + int(f.wy * sy_scale)
            if rect.x <= fx <= rect.right - 20:
                cv.text(f.text, fx - 12, fy, f.color, 14, True)

        # Gợi ý tương tác [E] nổi ngay trên đầu đối tượng gần nhất
        if self.nearest is not None and not self.app.modals:
            it = self.nearest
            ix = rect.x + int((it.wx - cam) * sx_scale)
            iy = rect.y + int((it.wy - 42) * sy_scale)
            tag = f"[E] {it.label}: {it.name}"
            bw = cv.size_of(tag, 13, True)[0] + 16
            bx = max(rect.x + 8, min(rect.right - bw - 8, ix - bw // 2))
            by = max(rect.y + 28, iy)
            br = pg.Rect(bx, by, bw, 24)
            cv.rect(br, (16, 20, 28), 6)
            cv.rect(br, it.accent, 6, 1)
            cv.text(tag, br.x + 8, br.y + 3, "title", 13, True)
            cv.hit(br, it.act, f"prompt:{it.label}")

        # Banner tên khu vực mờ dần kiểu Kingdom Two Crowns
        if self.banner_t > 0 and self.banner_text:
            bw = max(cv.size_of(self.banner_text, 20, True)[0], cv.size_of(self.banner_sub, 13)[0]) + 40
            bh = 52 if self.banner_sub else 34
            br = pg.Rect(rect.centerx - bw // 2, rect.y + 26, bw, bh)
            cv.rect(br, (14, 18, 24), 8)
            cv.rect(br, "item", 8, 1)
            tw1 = cv.size_of(self.banner_text, 20, True)[0]
            cv.text(self.banner_text, br.centerx - tw1 // 2, br.y + 5, "title", 20, True)
            if self.banner_sub:
                tw2 = cv.size_of(self.banner_sub, 13)[0]
                cv.text(self.banner_sub, br.centerx - tw2 // 2, br.y + 30, "item", 13)

        # Dòng phím tắt gọn dưới đáy mặt nước
        hint = ("GIAO TRANH: bấm địch hoặc chọn lệnh bên dưới" if (st.world and areas.in_combat(st))
                else "A/D đi ngang · Shift chạy · E tương tác · Click vào người/đồ · Tab toàn cảnh")
        cv.text(hint, rect.x + 12, rect.bottom - 20, (196, 208, 222), 12)

        # Viền khung cảnh sắc nét
        cv.rect(rect, "line", 0, 1)

    def toggle_cinematic(self) -> None:
        self.cinematic = not self.cinematic
