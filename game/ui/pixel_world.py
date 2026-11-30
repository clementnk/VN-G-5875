"""Thế giới pixel đi ngang toàn màn hình chuẩn phong cách Kingdom Two Crowns (480×270).

- Bố cục camera chuẩn Kingdom Two Crowns: nền trời & cảnh quan Việt Nam parallax liền mạch không mối nối,
  bờ kè đá-đất nổi 18px cuộn 1:1 dưới bước chân (khóa chặt cảm giác di chuyển), mặt nước phản chiếu 76px
  trong trẻo không bị che chữ, túi tiền vàng góc phải & dải bản đồ khu vực trực quan góc trái.
- Tạo hình & chuyển động nhân vật mượt mà phong cách Not Tonight (8 nhịp đi/phi, quán tính mượt,
  bụi chân/vó ngựa, NPC tự dừng và quay mặt về phía người chơi khi lại gần để tương tác ổn định).
- Giữ nguyên 100% hệ thống lõi A-Life, chính trị, lịch sử 1858–1975, tin đồn, danh nhân, đồng đội,
  định cư, giao tranh YZE & dòng tộc.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable

from game import areas, bases, camps, currency, dates, eras
from game.ui.coin_pouch import CoinPouchPhysics, PH as POUCH_H, PW as POUCH_W
from game.ui.combat_fx import CombatFX
from game.ui.pixel_sprites import PAL, PixelAtlas
from game.world_map import band_for_distance, distance

VW, VH = 480, 270
GROUND_Y = 176
WATER_Y = 194
BG_H = WATER_Y
WATER_H = VH - WATER_Y
SEG_W = 340

# Thứ tự hình rắn qua lưới 3×3 để hai khu liền kề trên đường ngang luôn cách nhau đúng 1 ô liền mạch
SNAKE_ORDER = (
    (0, 0), (0, 1), (0, 2),
    (1, 2), (1, 1), (1, 0),
    (2, 0), (2, 1), (2, 2),
)

# Bảng màu bờ kè đá-đất nổi kiểu Kingdom Two Crowns theo từng vùng địa hình Việt Nam
EMBANK_THEMES = {
    "rice": ((62, 92, 46), (118, 76, 46), (154, 106, 66), (76, 48, 30), (42, 28, 20)),
    "urban": ((66, 74, 62), (98, 94, 90), (132, 128, 122), (66, 64, 62), (38, 38, 40)),
    "urban_open": ((68, 78, 62), (104, 96, 86), (138, 128, 114), (70, 64, 56), (40, 38, 36)),
    "forest": ((46, 82, 44), (92, 72, 52), (124, 98, 70), (58, 44, 32), (34, 26, 20)),
    "citadel": ((64, 82, 54), (114, 92, 78), (150, 124, 104), (74, 58, 48), (42, 34, 30)),
    "mountain": ((56, 84, 52), (96, 92, 86), (130, 124, 114), (62, 60, 56), (36, 36, 36)),
    "mangrove": ((48, 80, 48), (88, 74, 56), (118, 100, 76), (56, 46, 36), (32, 28, 22)),
    "rubber": ((54, 82, 42), (122, 68, 46), (158, 92, 62), (78, 42, 28), (44, 24, 18)),
}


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
    alt_act: Callable[[], None] | None = None
    pay_act: Callable[[], Any] | None = None     # hành động kích hoạt khi thả đủ tiền kiểu Kingdom


@dataclass
class FlyingCoin:
    x0: float
    y0: float
    x1: float
    y1: float
    denom: str
    life: float
    max_life: float
    arc_h: float = 28.0
    to_pouch: bool = False       # True: bay từ thế giới lên thẳng túi tiền góc trên phải


@dataclass
class GroundCoin:
    wx: float
    wy: float
    vx: float
    vy: float
    denom: str
    value: int
    age: float = 0.0


@dataclass
class FloatText:
    wx: float
    wy: float
    text: str
    color: tuple[int, int, int]
    life: float
    max_life: float
    kind: str = "dmg"        # "dmg" | "crit" | "skill" | "heal" | "parry" | "loot"
    base_size: int = 16
    rise_speed: float = 13.0
    delay: float = 0.0
    drift_x: float = 0.0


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
    """Bộ điều khiển & trình vẽ toàn màn hình phong cách Kingdom Two Crowns + nhân vật Not Tonight."""

    def __init__(self, app):
        self.app = app
        self.pg = app.pg
        self.atlas = PixelAtlas(app.pg, headless=app.headless)
        self.time = 0.0
        self.cam_x = 0.0
        self.player_x = SEG_W * 0.5
        self.vel_x = 0.0
        self.facing = 1
        self.walk_anim = 0.0
        self.is_moving = False
        self.walk_target_x: float | None = None
        self.walk_target_ref: Any = None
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
        self.hovered: Interactable | None = None
        self._visible_npcs: list[tuple[float, Any, bool, bool]] = []
        self._outline_cache: dict[tuple[int, tuple[int, int, int], tuple[int, int, int]], Any] = {}
        self.floats: list[FloatText] = []
        self.tracers: list[Tracer] = []
        self.puffs: list[DustPuff] = []
        self._dust_cd = 0.0
        self._actor_x: dict[int, float] = {}
        self._npc_vis: dict[int, list[float]] = {}   # id -> [cur_x, facing, anim, walking]
        self._comp_x: dict[int, float] = {}
        self._comp_vel: dict[int, float] = {}
        self._comp_face: dict[int, int] = {}
        self._foe_x: dict[int, float] = {}
        self._foe_vel: dict[int, float] = {}
        self._foe_face: dict[int, int] = {}
        self._pending_fx: list[tuple[float, Callable[[], None]]] = []
        self._greeted_npcs: set[int] = set()
        self._breath_cd = 0.0
        self._storm_react_cd = 0.0
        self._area_order: list[Any] = []
        self._seg_of_idx: dict[int, int] = {}
        self._embank_cache: dict[str, Any] = {}
        self._interaction_guard = False
        self._explicit_area_change = False
        self._modal_cooldown = 0.0
        self._last_msg_count = 0
        self._toast_text = ""
        self._toast_t = 0.0
        # Hệ thống túi tiền vật lý & tung xu / thối tiền kiểu Kingdom Two Crowns
        self.pouch = CoinPouchPhysics()
        self.cfx = CombatFX()
        self.selected_denom: str = "silver"
        self.pouch_open: bool = False
        self._last_scrap: int = -1
        self._last_change_ref: Any = None
        self.flying_coins: list[FlyingCoin] = []
        self.ground_coins: list[GroundCoin] = []
        self._slot_key: Any = None
        self._slot_wx: float = 0.0
        self._slot_paid: int = 0
        self._slot_coins: list[str] = []
        self._particles: list[list[float]] = []

        pg = app.pg
        self._scene = pg.Surface((VW, VH))
        self._tint = pg.Surface((VW, BG_H), pg.SRCALPHA)
        self._water_tint = pg.Surface((VW, WATER_H), pg.SRCALPHA)
        self._reflect_strip = pg.Surface((VW, WATER_H))
        self._particles = [
            [(i * 73) % VW, (i * 41) % (GROUND_Y - 4), 0.7 + (i % 5) * 0.18, (i * 19) % 100]
            for i in range(56)
        ]

    # --- đồng bộ trạng thái game -> dải ngang ------------------------------------------------

    def reset_for_state(self, state) -> None:
        self.last_region = ""
        self.last_area_idx = -1
        self.vel_x = 0.0
        self.is_moving = False
        self.walk_target_x = None
        self.walk_target_ref = None
        self.pending_act = None
        self._interaction_guard = False
        self._explicit_area_change = False
        self._modal_cooldown = 0.0
        self.floats.clear()
        self.tracers.clear()
        self.puffs.clear()
        self._actor_x.clear()
        self._npc_vis.clear()
        self._comp_x.clear()
        self._comp_vel.clear()
        self._comp_face.clear()
        self._foe_x.clear()
        self._foe_vel.clear()
        self._foe_face.clear()
        self._pending_fx.clear()
        self._greeted_npcs.clear()
        self._breath_cd = 0.0
        self._storm_react_cd = 0.0
        self.last_event_serial = max((e.serial for e in getattr(state, "events", ())), default=0)
        self._last_msg_count = len(getattr(state, "messages", ()))
        self._toast_text = ""
        self._toast_t = 0.0
        self.pouch_open = False
        self._last_scrap = getattr(state, "scrap", 0)
        self.pouch.reset(self._last_scrap)
        self.cfx.reset()
        self._last_change_ref = getattr(state, "last_change", None)
        self.flying_coins.clear()
        self.ground_coins.clear()
        self._slot_key = None
        self._slot_paid = 0
        self._slot_coins.clear()
        self._sync_layout(state, snap=True)

    def _order_areas(self, state) -> list[Any]:
        rank = {pos: i for i, pos in enumerate(SNAKE_ORDER)}
        all_areas = [a for a in areas.areas(state) if not a.blocked]
        all_areas.sort(key=lambda a: (rank.get((a.col, a.row), 99), a.col, a.row))
        return all_areas

    def _run_interaction(self, fn: Callable[[], Any]) -> None:
        """Bọc mọi tương tác tại chỗ (lục hòm, nhặt đồ, nói chuyện, lên xe...) để không bao giờ
        gây giật camera sang khu vực khác nếu `areas.approach` bước chạm ranh giới ô."""
        self._interaction_guard = True
        try:
            fn()
        finally:
            self._interaction_guard = False
            st = self.app.state
            if st is not None and st.world:
                self.last_area_idx = areas.current(st).index

    def _explicit_enter(self, st, idx: int) -> None:
        """Chuyển khu có chủ đích (bấm trên bản đồ local hoặc nút khu vực)."""
        self._explicit_area_change = True
        self.walk_target_x = None
        self.walk_target_ref = None
        self.pending_act = None
        self.vel_x = 0.0
        self.app.act(lambda: areas.enter(st, idx))()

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

        all_areas = self._order_areas(state)
        self._area_order = all_areas
        self._seg_of_idx = {a.index: i for i, a in enumerate(all_areas)}
        here = areas.current(state)
        seg = self._seg_of_idx.get(here.index, 0)

        region_changed = state.region_id != self.last_region
        area_changed = here.index != self.last_area_idx
        if region_changed:
            self._refund_pending_slots(state)
            self._collect_all_ground_coins(state)
            self.last_region = state.region_id
            self.last_area_idx = here.index
            self._explicit_area_change = False
            self.player_x = seg * SEG_W + SEG_W * 0.5
            self.cam_x = self._clamp_cam(self.player_x - VW * 0.5)
            self.vel_x = 0.0
            self.walk_target_x = None
            self.walk_target_ref = None
            self.pending_act = None
            self._comp_x.clear()
            self._comp_vel.clear()
            self._comp_face.clear()
            self._foe_x.clear()
            self._foe_vel.clear()
            self._foe_face.clear()
            self._pending_fx.clear()
            self._npc_vis.clear()
            reg = state.region
            self._show_banner(reg["name"], f"{reg['province']} · {here.name}")
        elif snap:
            self.last_area_idx = here.index
            self._explicit_area_change = False
            self.player_x = seg * SEG_W + SEG_W * 0.5
            self.cam_x = self._clamp_cam(self.player_x - VW * 0.5)
            self.vel_x = 0.0
        elif area_changed:
            old_seg = self._seg_of_idx.get(self.last_area_idx, seg)
            self.last_area_idx = here.index
            # Khóa chống giật khu khi đang lục đồ / nhặt đồ / mở hộp thoại hoặc vừa đóng hộp thoại!
            locked = (self._interaction_guard or bool(self.app.modals) or self._modal_cooldown > 0.0)
            if locked and not self._explicit_area_change:
                return
            self._explicit_area_change = False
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
        self.banner_t = 2.8

    def _world_width(self) -> float:
        return max(float(VW), len(self._area_order) * SEG_W)

    def _clamp_cam(self, cx: float) -> float:
        return max(0.0, min(max(0.0, self._world_width() - VW), cx))

    def _spawn_float(
        self,
        wx: float,
        wy: float,
        text: str,
        color: tuple[int, int, int],
        life: float = 1.55,
        kind: str = "dmg",
        base_size: int = 16,
        rise_speed: float = 13.0,
        delay: float = 0.0,
        drift_x: float = 0.0,
    ) -> None:
        self.floats.append(FloatText(
            wx=wx, wy=wy, text=text, color=color, life=life, max_life=life,
            kind=kind, base_size=base_size, rise_speed=rise_speed, delay=delay, drift_x=drift_x,
        ))

    def _actor_world_x(self, state, actor, default: float | None = None) -> float:
        if actor is state.player:
            return self.player_x
        aid = id(actor)
        if aid in self._comp_x:
            return self._comp_x[aid]
        if aid in self._foe_x:
            return self._foe_x[aid]
        if aid in self._actor_x:
            return self._actor_x[aid]
        return self.player_x + 76.0 if default is None else default

    def _play_combat_event_fx(self, state, ev, fx_on: bool) -> None:
        sx = self._actor_world_x(state, ev.source, self.player_x + 56.0)
        tx = self._actor_world_x(state, ev.target, self.player_x + 82.0)
        if ev.by_player:
            self.facing = 1 if tx >= sx else -1
            self.attack_pose_t = 0.42
        else:
            # Cập nhật hướng mặt 2 bên đánh nhau trực diện kiểu Total War
            d_face = 1 if tx >= sx else -1
            if id(ev.source) in self._comp_x:
                self._comp_face[id(ev.source)] = d_face
            elif id(ev.source) in self._foe_x:
                self._foe_face[id(ev.source)] = d_face
            if id(ev.target) in self._comp_x:
                self._comp_face[id(ev.target)] = -d_face
            elif id(ev.target) in self._foe_x:
                self._foe_face[id(ev.target)] = -d_face

        if fx_on:
            tkind = "blast" if ev.kind == "explosive" else ("bullet" if ev.ranged else "slash")
            self.tracers.append(Tracer(sx, GROUND_Y - 22, tx, GROUND_Y - 22, tkind, 0.34, 0.34))
            self.cfx.trigger_attack(
                id(ev.source), id(ev.target), sx, tx,
                ev.hit, ev.damage, ev.killed, bool(getattr(ev.target, "dying", 0)), GROUND_Y,
            )
            if tkind in ("bullet", "blast"):
                self._startle_nearby_npcs(state, sx, radius=160.0, duration=0.85)
            if ev.killed and ev.target is not state.player:
                for ally in state.companions():
                    self.cfx.set_reaction(id(ally), "cheer", 0.95)

        if ev.hit:
            if fx_on:
                self.shake_t = max(self.shake_t, 0.16 if ev.damage >= 2 or ev.killed else 0.08)
            is_dying = bool(getattr(ev.target, "dying", 0))
            is_big = ev.damage >= 2 or ev.killed or is_dying
            if is_dying:
                txt = f"HẤP HỐI! -{ev.damage}"
            elif ev.killed:
                txt = f"HẠ GỤC! -{ev.damage}"
            elif ev.damage >= 3:
                txt = f"CHÍ MẠNG -{ev.damage}!"
            else:
                txt = f"-{ev.damage}"
            if ev.target is state.player:
                col = (255, 86, 86)
            elif ev.target in getattr(state, "allies", ()):
                col = (255, 134, 92)
            else:
                col = (255, 224, 96) if is_big else (255, 244, 184)
            self._spawn_float(
                tx, GROUND_Y - 44, txt, col,
                life=1.75 if is_big else 1.45,
                kind="crit" if is_big else "dmg",
                base_size=19 if is_big else 16,
                rise_speed=12.5,
                drift_x=6.0 if tx >= sx else -6.0,
            )
            # Hiện tên tuyệt kỹ / chiêu thức khi đánh mạnh hoặc dùng vũ khí tầm xa / thuốc nổ
            skill_lbl = ""
            skill_col = (148, 240, 255)
            if ev.kind == "explosive":
                skill_lbl = "NỔ PHÁ!"
                skill_col = (255, 168, 72)
            elif ev.ranged and ev.damage >= 2:
                skill_lbl = "XẠ KÍCH!"
                skill_col = (255, 224, 128)
            elif ev.killed:
                skill_lbl = "KẾT LIỄU!"
                skill_col = (255, 196, 92)
            elif ev.damage >= 2:
                skill_lbl = "TRẢM KÍCH!" if ev.source in getattr(state, "allies", ()) else "ĐỘT KÍCH!"
                skill_col = (140, 238, 255) if ev.source in getattr(state, "allies", ()) else (255, 138, 122)
            if skill_lbl:
                self._spawn_float(
                    sx, GROUND_Y - 56, skill_lbl, skill_col,
                    life=1.65, kind="skill", base_size=17, rise_speed=11.0,
                )
        else:
            self._spawn_float(
                tx, GROUND_Y - 42, "ĐỠ ĐÒN!", (240, 244, 255),
                life=1.25, kind="parry", base_size=14, rise_speed=11.5,
            )

    def _sync_events(self, state) -> None:
        events = getattr(state, "events", None) or ()
        fx_on = self.app.settings.combat_fx
        npc_stagger = 0
        for ev in events:
            if ev.serial <= self.last_event_serial:
                continue
            self.last_event_serial = ev.serial
            if ev.by_player or npc_stagger == 0:
                self._play_combat_event_fx(state, ev, fx_on)
                if not ev.by_player:
                    npc_stagger += 1
            else:
                # Xếp nhịp từng đòn NPC cách nhau 0.38s để thấy rõ từng pha qua lại kiểu Total War
                delay_s = npc_stagger * 0.38
                npc_stagger += 1
                self._pending_fx.append((delay_s, lambda e=ev, fx=fx_on: self._play_combat_event_fx(state, e, fx)))

        # Theo dõi tiền thối / bán hàng từ thương nhân & mọi biến động tiền để đồng bộ túi tiền vật lý!
        cur_scrap = getattr(state, "scrap", 0)
        lc = getattr(state, "last_change", None)
        lc_handled_gain = False
        lc_handled_spend = False
        if lc is not None and lc is not self._last_change_ref:
            self._last_change_ref = lc
            src_actor, amt = lc[0], int(lc[1])
            lc_kind = lc[4] if len(lc) >= 5 else "change"
            lc_paid = int(lc[5]) if len(lc) >= 6 else 0
            ox = self._actor_x.get(id(src_actor), self.player_x + 30.0)
            if lc_kind == "change" and lc_paid > 0:
                # Người chơi đưa tờ/đồng mệnh giá lớn -> phóng đúng số đồng đã đưa ra khỏi túi!
                self.pouch.spend_amount(lc_paid, cur_scrap, tokens=currency.coin_tokens(lc_paid, max_coins=24))
                lc_handled_spend = True
            if amt > 0:
                self._spawn_change_fx(ox, amt, kind=lc_kind)
                if lc_kind == "sell":
                    lc_handled_gain = True

        if self._last_scrap >= 0 and cur_scrap != self._last_scrap:
            delta = cur_scrap - self._last_scrap
            if delta > 0 and not lc_handled_gain:
                self.pouch.receive_amount(delta, cur_scrap)
            elif delta < 0 and not lc_handled_spend:
                self.pouch.spend_amount(-delta, cur_scrap)
        self._last_scrap = cur_scrap

        # Theo dõi tin nhắn mới để hiển thị gọn 1 dòng tự mờ (không che mặt nước)
        msgs = getattr(state, "messages", ())
        if len(msgs) > self._last_msg_count:
            self._last_msg_count = len(msgs)
            self._toast_text = msgs[-1]
            self._toast_t = 4.5
        elif len(msgs) < self._last_msg_count:
            self._last_msg_count = len(msgs)

    # --- cập nhật 60 FPS, quán tính di chuyển mượt & hành vi NPC ổn định --------------------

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
        if self._toast_t > 0:
            self._toast_t = max(0.0, self._toast_t - dt)
        if self.app.modals:
            self._modal_cooldown = 0.35
        elif self._modal_cooldown > 0:
            self._modal_cooldown = max(0.0, self._modal_cooldown - dt)

        self._sync_layout(st)
        self._sync_events(st)
        self.pouch.update(dt)
        dying_ids = {id(e) for e in getattr(st, "enemies", ()) if getattr(e, "dying", 0)}
        dying_ids |= {id(e) for e in getattr(st, "allies", ()) if getattr(e, "dying", 0)}
        eff_dt = self.cfx.update(dt, dying_ids)

        # Phát lần lượt các pha đánh NPC đã xếp nhịp (Total War choreography)
        if self._pending_fx:
            keep_fx: list[tuple[float, Callable[[], None]]] = []
            for rem_d, cb in self._pending_fx:
                nxt_d = rem_d - eff_dt
                if nxt_d <= 0.0:
                    cb()
                else:
                    keep_fx.append((nxt_d, cb))
            self._pending_fx = keep_fx

        # Giao tranh thời gian thực nhịp chậm rãi kiểu Total War để người chơi quan sát & phản ứng kịp!
        in_fight_rt = bool(st.world and areas.in_combat(st))
        if (in_fight_rt and self.app.view == "hub" and not self.app.modals and not self.app.focus
                and self.app.task is None and not st.game_over):
            self.cfx.rt_clash_cd -= eff_dt
            if self.cfx.rt_clash_cd <= 0.0:
                self.cfx.rt_clash_cd = 2.25
                foes_rt = areas.foes(st)
                if foes_rt:
                    if st.companions():
                        self.app.act(lambda e=foes_rt[0]: areas.command_attack(st, e))()
                    else:
                        self.app.act(lambda: st.command("wait"))()
                    self._sync_events(st)
        else:
            self.cfx.rt_clash_cd = 1.15

        # Cập nhật vật lý xu đang bay (tung xu trả tiền / tiền thối bay vào túi!)
        if self.flying_coins:
            nxt_fc: list[FlyingCoin] = []
            for fc in self.flying_coins:
                rem = fc.life - dt
                if rem > 0:
                    fc.life = rem
                    nxt_fc.append(fc)
                elif fc.to_pouch:
                    self.pouch.drop_coin(fc.denom)
                    self.pouch.bounce = max(self.pouch.bounce, 0.28)
                    self.pouch.flash = max(self.pouch.flash, 0.4)
            self.flying_coins = nxt_fc

        # Cập nhật vật lý xu rơi nảy trên mặt đất & tự nhặt lại khi bước qua
        if self.ground_coins:
            keep_gc: list[GroundCoin] = []
            for gc in self.ground_coins:
                gc.age += dt
                gc.wx = max(12.0, min(self._world_width() - 12.0, gc.wx + gc.vx * dt))
                gc.vy += 290.0 * dt
                gc.wy += gc.vy * dt
                if gc.wy >= GROUND_Y - 2:
                    gc.wy = GROUND_Y - 2
                    if abs(gc.vy) > 28.0:
                        gc.vy = -gc.vy * 0.42
                        gc.vx *= 0.65
                    else:
                        gc.vy = 0.0
                        gc.vx *= max(0.0, 1.0 - dt * 10.0)
                if gc.age > 0.55 and abs(gc.wx - self.player_x) < 14.0:
                    st.scrap += gc.value
                    self._last_scrap = st.scrap
                    self.pouch.total_scrap = st.scrap
                    self.pouch.bounce = max(self.pouch.bounce, 0.24)
                    self.pouch.flash = max(self.pouch.flash, 0.32)
                    self.flying_coins.append(FlyingCoin(
                        gc.wx - self.cam_x, gc.wy, VW - 22.0, 12.0, gc.denom, 0.35, 0.35, arc_h=18.0, to_pouch=True
                    ))
                else:
                    keep_gc.append(gc)
            self.ground_coins = keep_gc

        # Nếu người chơi bỏ đi khỏi đối tượng đang thả dở xu, hoàn trả xu về túi ngay!
        if self._slot_paid > 0 and (abs(self.player_x - self._slot_wx) > 64.0 or (st.world and areas.in_combat(st))):
            self._refund_pending_slots(st)

        if self.floats:
            nxt_fl: list[FloatText] = []
            for f in self.floats:
                if f.delay > 0.0:
                    f.delay = max(0.0, f.delay - dt)
                    nxt_fl.append(f)
                else:
                    rem = f.life - dt
                    if rem > 0.0:
                        frac = rem / max(0.01, f.max_life)
                        spd = f.rise_speed * (0.48 + 0.52 * frac)
                        f.wy -= spd * dt
                        f.wx += f.drift_x * dt
                        f.drift_x *= max(0.0, 1.0 - dt * 3.5)
                        f.life = rem
                        nxt_fl.append(f)
            self.floats = nxt_fl
        if self.tracers:
            self.tracers = [Tracer(t.x0, t.y0, t.x1, t.y1, t.kind, t.life - dt, t.max_life)
                            for t in self.tracers if t.life - dt > 0]
        if self.puffs:
            self.puffs = [DustPuff(p.wx + p.vx * dt, p.wy + p.vy * dt, p.vx, p.vy, p.life - dt, p.max_life, p.color)
                          for p in self.puffs if p.life - dt > 0]

        # Tạm dừng di chuyển nhân vật khi đang mở ngăn kéo hoặc hộp thoại
        can_move = (self.app.view == "hub" and not self.app.modals and not self.app.focus
                    and self.app.task is None and not st.game_over)
        in_fight = bool(st.world and areas.in_combat(st))

        dx = 0.0
        sprint = False
        if can_move:
            held = getattr(self.app, "_held_keys", set())
            if "left" in held:
                dx -= 1.0
            if "right" in held:
                dx += 1.0
            if "shift" in held:
                sprint = True
            if not self.app.headless:
                keys = self.pg.key.get_pressed()
                if keys[self.pg.K_a] or keys[self.pg.K_LEFT]:
                    dx = -1.0 if dx >= 0 else dx
                if keys[self.pg.K_d] or keys[self.pg.K_RIGHT]:
                    dx = 1.0 if dx <= 0 else dx
                if (keys[self.pg.K_a] or keys[self.pg.K_LEFT]) and (keys[self.pg.K_d] or keys[self.pg.K_RIGHT]):
                    dx = 0.0
                if keys[self.pg.K_LSHIFT] or keys[self.pg.K_RSHIFT]:
                    sprint = True
            if dx != 0.0:
                self.walk_target_x = None
                self.walk_target_ref = None
                self.pending_act = None

        # Nếu người chơi click vào 1 NPC, bám theo vị trí mới nhất của NPC đó để không bao giờ trượt
        if dx == 0.0 and can_move and self.walk_target_ref is not None:
            ref_x = self._actor_x.get(id(self.walk_target_ref))
            if ref_x is not None:
                self.walk_target_x = ref_x - (20.0 if ref_x > self.player_x else -20.0)

        if dx == 0.0 and can_move and self.walk_target_x is not None:
            diff = self.walk_target_x - self.player_x
            if abs(diff) <= 8.0:
                self.walk_target_x = None
                self.walk_target_ref = None
                self.vel_x = 0.0
                act = self.pending_act
                self.pending_act = None
                if act is not None and not in_fight:
                    act()
            else:
                dx = 1.0 if diff > 0 else -1.0

        max_speed = 96.0
        if st.vehicle is not None:
            max_speed = 128.0 + st.vehicle.tiles * 24.0
        elif sprint:
            max_speed = 148.0

        # Quán tính tăng tốc / hãm tốc mượt kiểu Kingdom + cho phép di chuyển né/chọn vị trí khi giao tranh kiểu LoL
        if dx != 0.0 and can_move:
            target_v = dx * max_speed
            accel = 10.5 if st.vehicle is None else 8.5
            self.vel_x += (target_v - self.vel_x) * min(1.0, dt * accel)
            self.facing = 1 if dx > 0 else -1
        else:
            self.vel_x *= max(0.0, 1.0 - min(1.0, dt * 13.0))
            if abs(self.vel_x) < 4.0:
                self.vel_x = 0.0

        if abs(self.vel_x) > 3.0 and can_move:
            self.player_x = max(14.0, min(self._world_width() - 14.0, self.player_x + self.vel_x * dt))
            self.is_moving = True
            speed_ratio = abs(self.vel_x) / 96.0
            self.walk_anim += dt * (8.5 * max(0.75, speed_ratio))
            # Bụi đất nhỏ dưới gót chân / vó ngựa khi chạy hoặc cưỡi thú
            if self._dust_cd <= 0 and (abs(self.vel_x) > 105.0 or st.vehicle is not None):
                self._dust_cd = 0.11 if st.vehicle else 0.17
                self.puffs.append(DustPuff(
                    self.player_x - self.facing * 9, GROUND_Y - 1,
                    -self.facing * (16.0 if st.vehicle else 11.0), -8.0,
                    0.42, 0.42, (186, 166, 134),
                ))
            if not in_fight:
                self._check_area_crossing(st)
        else:
            self.is_moving = False
            # Nhịp thở tự nhiên nhanh hơn nhẹ khi máu thấp (<= 35%)
            c_hp = st.player.character
            breath_spd = 3.8 if c_hp.health <= max(1, int(c_hp.health_max * 0.35)) else 2.5
            self.walk_anim += dt * breath_spd

        # Vị trí kẻ địch độc lập (KHÔNG bám dính hay kéo hút người chơi!) & Hộ vệ chủ động lao tới nghênh chiến!
        foes_now = areas.foes(st) if in_fight else []
        guards_now = st.companions()
        foe_ids_now = {id(e) for e in foes_now}
        for stale in list(self._foe_x.keys()):
            if stale not in foe_ids_now:
                self._foe_x.pop(stale, None)
                self._foe_vel.pop(stale, None)
                self._foe_face.pop(stale, None)

        if foes_now:
            here_a = areas.current(st) if st.world else None
            here_seg = self._seg_of_idx.get(here_a.index, 0) if here_a is not None else 0
            default_side = 1 if (self.player_x + 155.0 < self._world_width()) else -1
            for i, e in enumerate(foes_now):
                eid = id(e)
                if eid not in self._foe_x:
                    # Khởi tạo từ vị trí thật của địch trên bản đồ (hoặc phía trước đủ xa để không giật hút người chơi)
                    slot = self._npc_vis.get(eid)
                    if slot is not None:
                        init_x = slot[0]
                    elif here_a is not None:
                        init_x = self._map_x(here_a, here_seg, e.pos)
                    else:
                        init_x = self.player_x + default_side * (108.0 + i * 26.0)
                    if abs(init_x - self.player_x) < 78.0:
                        init_x = self.player_x + default_side * (96.0 + i * 24.0)
                    init_x = max(24.0, min(self._world_width() - 24.0, init_x))
                    self._foe_x[eid] = init_x
                    self._foe_vel[eid] = 0.0
                    self._foe_face[eid] = -1 if init_x >= self.player_x else 1

        # Ghép cặp giao tranh 1-1 / bao vây giữa hộ vệ & kẻ địch
        guard_target: dict[int, Any] = {}
        foe_blocker: dict[int, Any] = {}
        if in_fight and foes_now and guards_now:
            for idx, comp in enumerate(guards_now):
                tgt_foe = foes_now[idx % len(foes_now)]
                guard_target[id(comp)] = tgt_foe
                foe_blocker.setdefault(id(tgt_foe), comp)

        # Hộ vệ: bình thường theo sau lưng; khi gặp địch thì LAO TỚI ĐÁNH ngay lập tức (không phụ thuộc vị trí người chơi!)
        for idx, comp in enumerate(guards_now):
            cid = id(comp)
            cur = self._comp_x.get(cid, self.player_x - self.facing * (24 + idx * 18))
            if in_fight and cid in guard_target:
                tgt_foe = guard_target[cid]
                fx = self._foe_x.get(id(tgt_foe), self.player_x + 100.0)
                w = comp.character.weapon
                is_ranged = w is not None and not w.broken and w.range != "melee"
                g_dir = 1.0 if fx >= cur else -1.0
                stand_off = 66.0 if is_ranged else (20.0 + (idx // max(1, len(foes_now))) * 12.0)
                target = max(18.0, min(self._world_width() - 18.0, fx - g_dir * stand_off))
                diff = target - cur
                max_step = 132.0 * dt
                if abs(diff) > 2.0:
                    step = max(-max_step, min(max_step, diff))
                    nxt = cur + step
                    self._comp_vel[cid] = abs(step) / max(0.001, dt)
                    self._comp_face[cid] = 1 if step >= 0 else -1
                    # Bụi chân khi hộ vệ lao xung phong tới áp sát địch
                    if abs(diff) > 22.0 and int((self.time + idx * 0.23) * 8) % 3 == 0 and len(self.puffs) < 40:
                        self.puffs.append(DustPuff(
                            nxt - self._comp_face[cid] * 6.0, GROUND_Y - 1,
                            -self._comp_face[cid] * 14.0, -7.0, 0.34, 0.34, (186, 166, 134),
                        ))
                else:
                    nxt = cur + diff * min(1.0, dt * 8.0)
                    self._comp_vel[cid] = 0.0
                    self._comp_face[cid] = 1 if fx >= nxt else -1
                self._comp_x[cid] = nxt
            else:
                target = self.player_x - self.facing * (26 + idx * 20)
                nxt = cur + (target - cur) * min(1.0, dt * 6.5)
                self._comp_vel[cid] = abs(nxt - cur) / max(0.001, dt)
                self._comp_face[cid] = self.facing
                self._comp_x[cid] = nxt

        # Kẻ địch: tự bước tới giao chiến với hộ vệ đang chặn mình (chỉ tiến chậm về phía người chơi nếu không có hộ vệ)
        for i, e in enumerate(foes_now):
            eid = id(e)
            cur_fx = self._foe_x[eid]
            blocker = foe_blocker.get(eid)
            w = e.character.weapon
            is_ranged = w is not None and not w.broken and w.range != "melee"
            if blocker is not None:
                gx = self._comp_x.get(id(blocker), cur_fx - 24.0)
                f_dir = 1.0 if gx >= cur_fx else -1.0
                stop_d = 66.0 if is_ranged else 20.0
                target_fx = max(18.0, min(self._world_width() - 18.0, gx - f_dir * stop_d))
                spd_f = 68.0
                look_x = gx
            else:
                # Không có hộ vệ: địch tiến chậm rãi về phía người chơi (không bao giờ giật hút người chơi!)
                f_dir = 1.0 if self.player_x >= cur_fx else -1.0
                stop_d = 76.0 if is_ranged else (26.0 + i * 12.0)
                target_fx = max(18.0, min(self._world_width() - 18.0, self.player_x - f_dir * stop_d))
                spd_f = 54.0
                look_x = self.player_x
            diff_f = target_fx - cur_fx
            if abs(diff_f) > 2.5:
                step_f = max(-spd_f * dt, min(spd_f * dt, diff_f))
                nxt_fx = cur_fx + step_f
                self._foe_vel[eid] = abs(step_f) / max(0.001, dt)
                self._foe_face[eid] = 1 if step_f >= 0 else -1
            else:
                nxt_fx = cur_fx
                self._foe_vel[eid] = 0.0
                self._foe_face[eid] = 1 if look_x >= nxt_fx else -1
            self._foe_x[eid] = nxt_fx
            self._actor_x[eid] = nxt_fx

        # Phản ứng với môi trường: hơi thở trắng vào ban đêm / sương khói, giật mình khi sét đánh lúc giông
        wid_env = st.climate.weather_id if st.climate else "nang"
        phase_env = st.climate.phase if st.climate else "day"
        if self._breath_cd > 0.0:
            self._breath_cd = max(0.0, self._breath_cd - dt)
        elif (phase_env == "night" or wid_env == "suong_khoi") and not in_fight and st.vehicle is None:
            self._breath_cd = 1.65
            self.puffs.append(DustPuff(
                self.player_x + self.facing * 5.0, GROUND_Y - 31.0,
                self.facing * 6.0, -7.0, 0.55, 0.55, (214, 224, 236),
            ))
        if self._storm_react_cd > 0.0:
            self._storm_react_cd = max(0.0, self._storm_react_cd - dt)
        elif wid_env == "giong" and (int(self.time * 7) % 41 == 0):
            self._storm_react_cd = 3.5
            self.cfx.set_reaction(id(st.player), "startle", 0.55)
            self._startle_nearby_npcs(st, self.player_x, radius=220.0, duration=0.75)

        # Cập nhật chuyển động NPC mượt (dừng bước & quay mặt về phía người chơi khi lại gần!)
        if can_move and st.world:
            self._update_npc_motion(st, dt)

        # Camera mượt kiểu Kingdom với khoảng nhìn trước theo hướng chạy
        look_ahead = self.facing * (48.0 if not in_fight else 22.0)
        desired_cam = self._clamp_cam(self.player_x + look_ahead - VW * 0.5)
        self.cam_x += (desired_cam - self.cam_x) * min(1.0, dt * 5.8)

        # Hạt thời tiết (mưa / giông / sương / đom đóm)
        wfx = self.app.settings.weather_fx
        if wfx != "off":
            n_part = len(self._particles) if wfx == "full" else 22
            wid = st.climate.weather_id if st.climate else "nang"
            if wid in ("mua_rao", "giong", "mua_phong_xa"):
                vy = 225.0 if wid == "giong" else 155.0
                vx = -68.0 if wid == "giong" else -28.0
                for p in self._particles[:n_part]:
                    p[0] = (p[0] + vx * p[2] * dt) % VW
                    p[1] = (p[1] + vy * p[2] * dt) % GROUND_Y
            elif wid == "suong_khoi" or (st.climate and st.climate.phase in ("dusk", "night")):
                for p in self._particles[:min(n_part, 16)]:
                    p[0] = (p[0] + (10.0 if wid == "suong_khoi" else 6.0) * p[2] * dt) % VW
                    p[1] = (p[1] + math.sin(self.time * 2.0 + p[3]) * 5.0 * dt) % (GROUND_Y - 14)

    def _map_x(self, area_obj, seg_idx: int, pos) -> float:
        x0, _, x1, _ = area_obj.rect
        frac = (pos[0] - x0) / max(1, (x1 - x0 - 1))
        return seg_idx * SEG_W + 26.0 + max(0.0, min(1.0, frac)) * (SEG_W - 52.0)

    def _update_npc_motion(self, st, dt: float) -> None:
        in_fight = areas.in_combat(st)
        foe_set = set(areas.foes(st)) if in_fight else set()
        nearest_ref = self.nearest.ref if self.nearest is not None else None

        for seg_idx, a in enumerate(self._area_order):
            x0 = seg_idx * SEG_W
            for e in areas.people(st, a):
                if e in st.allies or e in foe_set:
                    continue
                eid = id(e)
                base_x = self._map_x(a, seg_idx, e.pos)
                slot = self._npc_vis.get(eid)
                if slot is None:
                    slot = [base_x, -1.0 if base_x > self.player_x else 1.0, (abs(hash(e.name)) % 8), 0.0]
                    self._npc_vis[eid] = slot
                cur_x, face, anim, _ = slot

                if e.dying:
                    slot[0], slot[1], slot[3] = base_x, 1.0, 0.0
                    continue

                is_merchant = getattr(e, "role", "") == camps.MERCHANT
                dist_p = abs(cur_x - self.player_x)
                is_close = (dist_p < 58.0 or e is self.walk_target_ref or e is nearest_ref)
                if dist_p > 95.0:
                    self._greeted_npcs.discard(eid)
                elif dist_p < 58.0 and eid not in self._greeted_npcs and not in_fight and not st.hostile(e) and "human" in e.tags:
                    self._greeted_npcs.add(eid)
                    self.cfx.set_reaction(eid, "greet", 1.05)

                if is_merchant or is_close:
                    # Đứng yên gọn gàng và quay mặt nhìn người chơi để bấm [E] / click cực ổn định
                    slot[1] = -1.0 if cur_x > self.player_x else 1.0
                    slot[2] = anim + dt * 2.6
                    slot[3] = 0.0
                    continue

                seed_p = (abs(hash(e.name)) & 255) * 0.13
                amp = 14.0 if "human" in e.tags else 22.0
                target_x = max(x0 + 20.0, min(x0 + SEG_W - 20.0, base_x + math.sin(self.time * 0.42 + seed_p) * amp))
                diff = target_x - cur_x
                if abs(diff) > 1.2:
                    step = max(-18.0 * dt, min(18.0 * dt, diff))
                    slot[0] = cur_x + step
                    slot[1] = 1.0 if step >= 0 else -1.0
                    slot[2] = anim + dt * 5.8
                    slot[3] = 1.0
                else:
                    slot[2] = anim + dt * 2.0
                    slot[3] = 0.0

    def _check_area_crossing(self, st) -> None:
        if not st.world or not self._area_order:
            return
        cur_seg = self._seg_of_idx.get(self.last_area_idx, 0)
        new_seg = max(0, min(len(self._area_order) - 1, int(self.player_x // SEG_W)))
        if new_seg == cur_seg:
            return
        dest = self._area_order[new_seg]
        before = areas.current(st).index
        self._explicit_area_change = True
        self.app.act(lambda: areas.enter(st, dest.index))()
        self._explicit_area_change = False
        after = areas.current(st).index
        if after == before:
            lo, hi = cur_seg * SEG_W + 20, (cur_seg + 1) * SEG_W - 20
            self.player_x = max(lo, min(hi, self.player_x))
            self.vel_x = 0.0
            self.walk_target_x = None
            self.walk_target_ref = None
            self.pending_act = None
        else:
            self.last_area_idx = after
            if areas.in_combat(st):
                self.vel_x = 0.0
                self.walk_target_x = None
                self.walk_target_ref = None
                self.pending_act = None
                self._show_banner("BỊ PHỤC KÍCH!", areas.current(st).name)
            else:
                self._show_banner(dest.name, ", ".join(dest.features[:2]) if dest.features else "")

    # --- túi tiền, tung xu & thối tiền kiểu Kingdom Two Crowns ------------------------------

    def select_denom(self, denom: str) -> None:
        if denom not in currency.VALUES:
            return
        self.selected_denom = denom
        self.pouch.bounce = max(self.pouch.bounce, 0.24)
        self.pouch.nudge(0.0, -18.0)
        self._toast_text = f"Chọn mệnh giá thả xu: {currency.TITLES[denom]} (= {currency.VALUES[denom]} đồng)"
        self._toast_t = 2.5

    def _spawn_change_fx(self, origin_wx: float, change_amount: int, kind: str = "change") -> None:
        tokens = currency.coin_tokens(change_amount, max_coins=24)
        sx = max(12.0, min(VW - 12.0, origin_wx - self.cam_x))
        for i, tok in enumerate(tokens):
            dur = 0.45 + i * 0.05
            self.flying_coins.append(FlyingCoin(
                sx + (i % 3 - 1) * 4.0, GROUND_Y - 28.0,
                VW - 22.0, 12.0, tok, dur, dur,
                arc_h=24.0 + (i % 4) * 7.0, to_pouch=True,
            ))
        self.pouch.bounce = max(self.pouch.bounce, 0.36)
        self.pouch.flash = max(self.pouch.flash, 0.65)
        prefix = "Thối lại +" if kind == "change" else "+"
        self.floats.append(FloatText(
            origin_wx, GROUND_Y - 52, f"{prefix}{currency.fmt(change_amount, True)}",
            PAL["gold_h"], 1.5, 1.5,
        ))

    def _refund_pending_slots(self, st) -> None:
        if self._slot_paid <= 0:
            return
        amt = self._slot_paid
        sx = max(12.0, min(VW - 12.0, self._slot_wx - self.cam_x))
        for i, tok in enumerate(self._slot_coins[:16]):
            dur = 0.34 + i * 0.04
            self.flying_coins.append(FlyingCoin(sx, GROUND_Y - 42.0, VW - 22.0, 12.0, tok, dur, dur, arc_h=16.0, to_pouch=True))
        st.scrap += amt
        self._last_scrap = st.scrap
        self.pouch.total_scrap = st.scrap
        self._slot_key = None
        self._slot_paid = 0
        self._slot_coins.clear()

    def _collect_all_ground_coins(self, st) -> None:
        if not self.ground_coins:
            return
        total = sum(gc.value for gc in self.ground_coins)
        st.scrap += total
        self._last_scrap = st.scrap
        self.pouch.reset(st.scrap)
        self.ground_coins.clear()

    def flush_pending_coins(self, st) -> None:
        """Thu hồi toàn bộ xu đang thả dở hoặc rơi trên đất về `state.scrap` trước khi lưu/thoát."""
        if st is None:
            return
        self._refund_pending_slots(st)
        self._collect_all_ground_coins(st)

    def toss_coin(self) -> bool:
        """Nhấn [S] / [↓] để thả 1 xu từ túi kiểu Kingdom Two Crowns:
        - Đứng gần NPC thuê được / bãi dựng trại: thả xu vào ô thanh toán; đủ tiền tự thực thi,
          nếu đưa dư mệnh giá lớn thì đối phương tự thối tiền lại bằng hoạt họa xu bay về túi!
        - Đứng ngoài đường trống: thả xu nảy xuống bờ kè (đi ngang qua tự nhặt lại)."""
        st = self.app.state
        if st is None or st.game_over or self.app.modals or (st.world and areas.in_combat(st)):
            return False
        it = self.nearest
        # Nếu chuyển sang mục tiêu trả tiền khác, hoàn trả xu đang thả dở trước khi kiểm tra số dư!
        if it is not None and it.cost > 0 and it.pay_act is not None:
            key = (it.kind, id(it.ref) if it.ref is not None else it.name)
            if self._slot_key is not None and self._slot_key != key:
                self._refund_pending_slots(st)
        else:
            key = None

        denom = currency.best_affordable_denom(st.scrap, self.selected_denom)
        if denom is None:
            self.pouch.bounce = 0.28
            self._toast_text = "Túi tiền đã hết!"
            self._toast_t = 2.4
            return False
        val = currency.VALUES[denom]
        if it is not None and it.cost > 0 and it.pay_act is not None:
            st.scrap -= val
            self._last_scrap = st.scrap
            self.pouch.spend_amount(val, st.scrap, tokens=[denom])
            self._slot_key = key
            self._slot_wx = it.wx
            self._slot_paid += val
            self._slot_coins.append(denom)
            self.flying_coins.append(FlyingCoin(
                self.player_x, GROUND_Y - 26.0, it.wx, GROUND_Y - 46.0,
                denom, 0.34, 0.34, arc_h=24.0, to_pouch=False,
            ))
            if self._slot_paid >= it.cost:
                paid = self._slot_paid
                cost = it.cost
                change = paid - cost
                wx_origin = it.wx
                target_name = it.name
                self._slot_key = None
                self._slot_paid = 0
                self._slot_coins.clear()
                # Khôi phục phần đã tạm trừ để hành động lõi tự trừ đúng `cost` (không trừ 2 lần!)
                st.scrap += paid
                scrap_before = st.scrap
                self._run_interaction(it.pay_act)
                self._last_scrap = st.scrap
                self.pouch.total_scrap = st.scrap
                if st.scrap < scrap_before:
                    if change > 0:
                        self._spawn_change_fx(wx_origin, change, kind="change")
                        st.log(f"Bạn đưa {currency.fmt(paid)} cho {target_name} ({currency.fmt(cost)}) — "
                               f"nhận thối lại {currency.fmt(change)}!")
                return True
            need = it.cost - self._slot_paid
            self.floats.append(FloatText(it.wx, GROUND_Y - 56, f"-{currency.fmt(val, True)}", PAL["gold_h"], 0.85, 0.85))
            self._toast_text = f"Đã thả {currency.fmt(self._slot_paid)} / {currency.fmt(it.cost)} (còn thiếu {currency.fmt(need)})"
            self._toast_t = 3.0
            return True

        # Thả xu rơi nảy trên bờ kè đá kiểu Kingdom Two Crowns
        st.scrap -= val
        self._last_scrap = st.scrap
        self.pouch.spend_amount(val, st.scrap, tokens=[denom])
        self.ground_coins.append(GroundCoin(
            self.player_x + self.facing * 8.0, GROUND_Y - 24.0,
            self.facing * 32.0, -76.0, denom, val, 0.0,
        ))
        return True

    def _startle_nearby_npcs(self, st, origin_wx: float, radius: float = 150.0, duration: float = 0.85) -> None:
        """Làm dân làng xung quanh giật mình khi có sấm sét, tiếng súng hoặc sóng xung kích [Q]."""
        for eid, ex in list(self._actor_x.items()):
            if abs(ex - origin_wx) <= radius:
                self.cfx.set_reaction(eid, "startle", duration)

    # --- chiến đấu thời gian thực & kỹ năng kiểu League of Legends ([J] Đánh · [Q] Xung kích · [W] Hồi máu AoE) ---

    def _apply_player_hit(self, st, target, dmg: int, tag: str = "") -> None:
        """Gây sát thương lên mục tiêu và kích hoạt đúng cơ chế hấp hối / hạ gục / XP / hiệu ứng."""
        if not target.active:
            return
        tx = self._actor_x.get(id(target), self.player_x + self.facing * 56.0)
        target.character.take_damage(dmg, st.world_rng)
        downed = not target.active
        dying_now = False
        if downed:
            if st.can_spare(target):
                target.dying = st.data.rules["world"]["dying_turns"]
                dying_now = True
                st.log(f"{target.name} gục xuống, đang hấp hối!")
                st._enemy_defeated(target)
                if target.kind:
                    threat = st.data.enemies[target.kind]["threat"]
                    st.gain_xp(threat * st.data.rules["progression"]["xp_per_threat"], f"hạ {target.name}")
                st._after_defeat(st.player, target)
            else:
                st.log(f"{target.name} đã bị hạ gục!")
                st._enemy_down(target)
        self.cfx.trigger_attack(
            id(st.player), id(target), self.player_x, tx,
            True, dmg, downed, dying_now, GROUND_Y,
        )
        self.shake_t = max(self.shake_t, 0.16 if (downed or dmg >= 2) else 0.08)
        is_big = downed or dying_now or dmg >= 3
        if dying_now:
            ftxt = f"HẤP HỐI! -{dmg}"
        elif downed:
            ftxt = f"HẠ GỤC! -{dmg}"
        elif dmg >= 3:
            ftxt = f"{tag}CHÍ MẠNG -{dmg}!" if tag else f"CHÍ MẠNG -{dmg}!"
        else:
            ftxt = f"{tag}-{dmg}" if tag else f"-{dmg}"
        self._spawn_float(
            tx, GROUND_Y - 44, ftxt, (255, 224, 96) if is_big else PAL["gold_h"],
            life=1.75 if is_big else 1.45,
            kind="crit" if is_big else "dmg",
            base_size=20 if is_big else 17,
            rise_speed=12.5,
            drift_x=6.0 if tx >= self.player_x else -6.0,
        )

    def basic_attack(self, target=None) -> bool:
        """Đòn đánh thường kiểu LoL có độ trễ đánh (attack delay theo AGI) + hoạt họa chém sống động."""
        st = self.app.state
        if st is None or st.game_over or self.app.modals:
            return False
        if self.cfx.atk_cd > 0.0:
            return False
        c = st.player.character
        agi = c.effective_attribute("agility")
        str_v = c.effective_attribute("strength")
        self.cfx.atk_cd_max = max(0.50, 1.05 - agi * 0.07)
        foes = areas.foes(st) if st.world else [e for e in st.enemies if e.active and e.pos in st.visible]
        if target is None or not target.active:
            target = min(foes, key=lambda e: abs(self._actor_x.get(id(e), self.player_x + 56.0) - self.player_x)) if foes else None
        if target is None:
            # Chém tập trung hướng mặt khi không có địch
            self.cfx.atk_cd = 0.42
            self.attack_pose_t = 0.26
            self.cfx.get(id(st.player)).lunge_x = self.facing * 8.0
            self.tracers.append(Tracer(self.player_x, GROUND_Y - 22, self.player_x + self.facing * 36, GROUND_Y - 22, "slash", 0.22, 0.22))
            return True
        tx = self._actor_x.get(id(target), self.player_x + self.facing * 54.0)
        self.facing = 1 if tx >= self.player_x else -1
        self.cfx.atk_cd = self.cfx.atk_cd_max
        self.attack_pose_t = 0.30
        w = c.weapon
        wdmg = w.damage if (w is not None and not w.broken) else 1
        dmg = max(1, wdmg + max(0, str_v - 2) // 2)
        tkind = "bullet" if (w is not None and w.range != "melee") else "slash"
        self.tracers.append(Tracer(self.player_x, GROUND_Y - 22, tx, GROUND_Y - 22, tkind, 0.26, 0.26))
        self._apply_player_hit(st, target, dmg)
        return True

    def cast_skill_q(self) -> bool:
        """[Q] Chém Xung Kích (LoL Skill): tung sóng kiếm quét tới 3 kẻ địch phía trước, đẩy lùi và gây sát thương mạnh."""
        st = self.app.state
        if st is None or st.game_over or self.app.modals:
            return False
        if self.cfx.q_cd > 0.0:
            self._toast_text = f"[Q] Xung Kích đang hồi ({self.cfx.q_cd:.1f}s)"
            self._toast_t = 1.2
            return False
        self.cfx.q_cd = self.cfx.q_cd_max
        c = st.player.character
        str_v = c.effective_attribute("strength")
        w = c.weapon
        wdmg = w.damage if (w is not None and not w.broken) else 1
        dmg = max(2, 2 + str_v // 2 + wdmg)
        foes = areas.foes(st) if st.world else [e for e in st.enemies if e.active and e.pos in st.visible]
        if foes:
            nearest_foe = min(foes, key=lambda e: abs(self._actor_x.get(id(e), self.player_x + 56.0) - self.player_x))
            tx0 = self._actor_x.get(id(nearest_foe), self.player_x + self.facing * 54.0)
            self.facing = 1 if tx0 >= self.player_x else -1
        self.attack_pose_t = 0.36
        self.cfx.get(id(st.player)).lunge_x = self.facing * 14.0
        self.cfx.spawn_q_slash(self.player_x, self.facing, GROUND_Y)
        self._startle_nearby_npcs(st, self.player_x, radius=145.0, duration=0.80)
        self.shake_t = max(self.shake_t, 0.18)
        hit_targets = [
            e for e in foes
            if abs(self._actor_x.get(id(e), self.player_x + self.facing * 54.0) - self.player_x) <= 165.0
        ][:3]
        self._spawn_float(
            self.player_x + self.facing * 18, GROUND_Y - 56, "CHÉM XUNG KÍCH!", (132, 242, 255),
            life=1.75, kind="skill", base_size=19, rise_speed=11.5,
        )
        for e in hit_targets:
            self._apply_player_hit(st, e, dmg, tag="Q ")
        if hit_targets:
            st.log(f"Bạn tung [Q] Chém Xung Kích trúng {len(hit_targets)} kẻ địch!")
        return True

    def cast_skill_w(self) -> bool:
        """[W] Hào Quang Hồi Phục: kỹ năng hồi máu đồng đội theo diện tích rộng (cứu đồng đội hấp hối & hồi HP toàn đoàn)."""
        st = self.app.state
        if st is None or st.game_over or self.app.modals:
            return False
        if self.cfx.w_cd > 0.0:
            self._toast_text = f"[W] Hồi Máu AoE đang hồi ({self.cfx.w_cd:.1f}s)"
            self._toast_t = 1.2
            return False
        self.cfx.w_cd = self.cfx.w_cd_max
        c = st.player.character
        emp = c.effective_attribute("empathy")
        heal_amt = max(2, 2 + emp // 2)
        ally_xs: list[float] = [self.player_x]
        healed_n = 0
        # Hồi máu cho tất cả đồng đội / hộ vệ trong khu vực (và nâng dậy nếu đang hấp hối!)
        for ally in list(st.allies):
            if ally.character.dead:
                continue
            ax = self._comp_x.get(id(ally), self.player_x - 24 * self.facing)
            ally_xs.append(ax)
            revived = False
            if getattr(ally, "dying", 0) > 0:
                ally.dying = 0
                revived = True
            before = ally.character.health
            ally.character.restore_health(heal_amt)
            gained = ally.character.health - before
            if gained > 0 or revived:
                healed_n += 1
                self.cfx.set_reaction(id(ally), "cheer", 1.05)
                lbl = f"CỨU +{max(1, gained)} HP" if revived else f"+{gained} HP"
                self._spawn_float(
                    ax, GROUND_Y - 46, lbl, (106, 244, 158),
                    life=1.70, kind="heal", base_size=17, rise_speed=11.5,
                )
        self.cfx.set_reaction(id(st.player), "cheer", 0.75)
        self._spawn_float(
            self.player_x, GROUND_Y - 58, "HÀO QUANG HỒI PHỤC!", (118, 252, 174),
            life=1.80, kind="skill", base_size=19, rise_speed=11.0,
        )
        # Hồi thêm 1 phần sinh lực cho chính người chơi
        p_heal = max(1, heal_amt // 2)
        p_before = c.health
        c.restore_health(p_heal)
        p_gain = c.health - p_before
        if p_gain > 0:
            self._spawn_float(
                self.player_x, GROUND_Y - 44, f"+{p_gain} HP", (132, 250, 174),
                life=1.55, kind="heal", base_size=16, rise_speed=12.0, delay=0.14,
            )
        self.cfx.spawn_heal_aoe(self.player_x, ally_xs, GROUND_Y)
        st.log(f"Bạn thi triển [W] Hào Quang Hồi Phục diện rộng (hồi {healed_n} đồng đội, +{heal_amt} HP)!")
        return True

    # --- nhặt đồ nhanh bằng [E] không cần popup (hiện chữ bay lên chầm chậm theo thời gian thực) ---

    def _spawn_loot_floats(self, wx: float, entries: list[tuple[str, Any]]) -> None:
        from game.ui.hub import _entry_label
        if not entries:
            self._spawn_float(
                wx, GROUND_Y - 44, "Trống rỗng", (182, 192, 206),
                life=1.6, kind="loot", base_size=14, rise_speed=10.5,
            )
            return
        for idx, entry in enumerate(entries):
            kind_e = entry[0]
            lbl = _entry_label(entry)
            if kind_e == "scrap":
                col = (255, 224, 102)
            elif kind_e == "gear":
                col = (142, 238, 255)
            else:
                col = (132, 246, 176)
            self._spawn_float(
                wx, GROUND_Y - 44 - (idx % 3) * 4.0, f"+ {lbl}", col,
                life=2.55, kind="loot", base_size=15, rise_speed=10.5,
                delay=idx * 0.24,
            )

    def _quick_loot_container(self, st, pos, wx: float) -> None:
        """Nhấn [E] lục & gom toàn bộ đồ trong hòm / xác vào túi ngay, không mở popup!"""
        from game.ui import modals

        def _do():
            box = st.search_box(pos)
            if box is None:
                return
            modals._dig(st, pos)
            entries, revealed, _ = st.search_entries(pos)
            found = list(entries[:revealed])
            if found:
                st.command("take", pos, None)
                self.cfx.set_reaction(id(st.player), "cheer", 0.55)
            self._spawn_loot_floats(wx, found)

        self._run_interaction(self.app.act(_do))

    def _quick_loot_pile(self, st, pos, wx: float) -> None:
        """Nhấn [E] nhặt toàn bộ đồ rơi trên đất vào túi ngay, không mở popup!"""
        def _do():
            pile = st.piles.get(pos)
            if pile is None or pile.empty:
                return
            entries = list(st.pile_entries(pos))
            if areas.approach(st, pos, 0):
                st.command("loot", None)
                self.cfx.set_reaction(id(st.player), "cheer", 0.55)
                self._spawn_loot_floats(wx, entries)

        self._run_interaction(self.app.act(_do))

    # --- tương tác trực tiếp (E / click chuột trái & phải) ---------------------------------

    def interact_nearest(self) -> bool:
        if self.nearest is not None and not self.app.modals:
            self.vel_x = 0.0
            self.walk_target_x = None
            self.walk_target_ref = None
            self.pending_act = None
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
        best_d = 26.0
        for it in self.interactables:
            d = abs(it.wx - wx)
            if d < best_d and abs(vy - (it.wy - 22)) < 42:
                best_d = d
                best = it
        if best is not None:
            action = best.alt_act if (button == 3 and best.alt_act is not None) else best.act
            in_fight = bool(st.world and areas.in_combat(st))
            if button == 3 or in_fight or abs(best.wx - self.player_x) <= 44:
                self.vel_x = 0.0
                self.walk_target_x = None
                self.walk_target_ref = None
                self.pending_act = None
                action()
            else:
                self.walk_target_ref = best.ref if best.kind in ("npc", "dying") else None
                self.walk_target_x = best.wx - (20.0 if best.wx > self.player_x else -20.0)
                self.pending_act = action
            return True

        if button == 1:
            # Cho phép đi tự do (kể cả khi đang giao tranh để đứng xa trận đánh tùy thích!)
            self.walk_target_x = max(14.0, min(self._world_width() - 14.0, wx))
            self.walk_target_ref = None
            self.pending_act = None
        return True

    # --- dựng thực thể thế giới sống --------------------------------------------------------

    def _build_entities(self, st):
        from game.ui import hub, modals
        lm_list: list[tuple[float, str, bool]] = []
        prop_list: list[tuple[float, str, str, Interactable | None]] = []
        actor_list: list[tuple[float, Any, str, int, int]] = []   # (wx, actor, pose, facing, frame)
        inter: list[Interactable] = []

        if not st.world:
            foes = [e for e in st.enemies if e.active and e.pos in st.visible]
            for i, e in enumerate(foes):
                ex = self.player_x + 48 + i * 26
                self._actor_x[id(e)] = ex
                actor_list.append((ex, e, "idle", -1, int(self.time * 2.5) % 4))
            return lm_list, prop_list, actor_list, inter

        here = areas.current(st)
        in_fight = areas.in_combat(st)
        foes = areas.foes(st) if in_fight else []
        foe_set = set(foes)
        camp = camps.here(st)
        base = bases.get_map(st).get(st.region_id)
        settle = st.settlement_here()

        for seg_idx, a in enumerate(self._area_order):
            x0 = seg_idx * SEG_W
            mid = x0 + SEG_W * 0.5
            is_here = a.index == here.index

            if a.kind == "camp":
                lm_list.append((mid - 74, "camp", True))
                if camp and camp.tavern and camp.tavern_pos and a.contains(camp.tavern_pos):
                    lm_list.append((mid + 66, "tavern", True))
                else:
                    lm_list.append((mid + 70, "market", False))
            elif a.kind == "settlement" or (settle and a.contains(settle.pos)):
                lm_list.append((mid, "settlement", True))
                if is_here and not in_fight and settle is not None:
                    inter.append(Interactable(mid, GROUND_Y, "settlement", "Quản lý khu định cư", settle.name, "good",
                                              lambda: self.app.go("camp", tab="settle")))
            elif a.kind == "base" or (base and base.center and a.contains(base.center)):
                lm_list.append((mid, "base", True))
            elif any("quán" in f for f in a.features):
                lm_list.append((mid, "tavern", True))
            elif is_here and settle is None and not in_fight and a.kind in ("open", "field", "forest", "terrace"):
                cost = st.data.settlements["found_cost"]
                if len(st.settlements) < st.data.settlements["max_settlements"]:
                    do_found = self.app.act(lambda: st.command("found"))
                    it = Interactable(mid, GROUND_Y, "campfire_site", f"Dựng trại ({currency.fmt(cost, True)})",
                                      "Bãi đất trống", "good",
                                      lambda: self._run_interaction(do_found),
                                      cost=cost, pay_act=do_found)
                    inter.append(it)
                    prop_list.append((mid, "campfire_site", "Dựng trại", it))

            if seg_idx > 0:
                lm_list.append((x0 + 4, "signpost", False))

            for box in areas.boxes(st, a):
                bx = self._map_x(a, seg_idx, box.pos)
                done = st.search_done(box.pos) and st.search_box(box.pos).pile.empty
                it = None
                if is_here and not done and not in_fight:
                    it = Interactable(bx, GROUND_Y, "container", "Nhặt hết", st.search_name(box.pos), "item",
                                      lambda p=box.pos, wx=bx: self._quick_loot_container(st, p, wx),
                                      box)
                    inter.append(it)
                prop_list.append((bx, "container", st.search_name(box.pos), it))

            for e in areas.corpses(st, a):
                box = st.search_box(e.pos)
                if box is None:
                    continue
                cx = self._map_x(a, seg_idx, e.pos)
                done = st.search_done(e.pos) and box.pile.empty
                it = None
                if is_here and not done and not in_fight:
                    it = Interactable(cx, GROUND_Y, "corpse", "Nhặt đồ", f"Xác {e.name}", "item",
                                      lambda p=e.pos, wx=cx: self._quick_loot_container(st, p, wx),
                                      e)
                    inter.append(it)
                prop_list.append((cx, "corpse", f"Xác {e.name}", it))

            for p in areas.piles(st, a):
                px = self._map_x(a, seg_idx, p)
                it = None
                if is_here and not in_fight:
                    it = Interactable(px, GROUND_Y, "pile", "Nhặt hết", "Đồ rơi trên đất", "item",
                                      lambda p=p, wx=px: self._quick_loot_pile(st, p, wx),
                                      p)
                    inter.append(it)
                prop_list.append((px, "pile", "Đồ rơi", it))

            for v in st.vehicles:
                if a.contains(v.pos) and v is not st.vehicle:
                    vx = self._map_x(a, seg_idx, v.pos)
                    it = None
                    if is_here and not in_fight:
                        it = Interactable(vx, GROUND_Y, "vehicle", f"Lên {v.name}", v.name, "good",
                                          lambda v=v: self._run_interaction(self.app.act(lambda: hub._board(st, v))),
                                          v)
                        inter.append(it)
                    prop_list.append((vx, f"vehicle:{v.kind}", v.name, it))

            if is_here and not in_fight:
                clue = hub._clue_here(st, a)
                if clue is not None:
                    qx = self._map_x(a, seg_idx, clue)
                    it = Interactable(qx, GROUND_Y, "clue", "Xem manh mối", "Manh mối", "quest",
                                      lambda p=clue: self._run_interaction(
                                          self.app.act(lambda: areas.approach(st, p, 1) and st.command("clue"))))
                    inter.append(it)
                    prop_list.append((qx, "clue", "Manh mối", it))
                haunt = hub._haunt_here(st, a)
                if haunt is not None:
                    hx = self._map_x(a, seg_idx, haunt.anchor)
                    it = Interactable(hx, GROUND_Y, "haunt", "Làm lễ trừ tà", haunt.case.place, "quest",
                                      lambda anc=haunt.anchor: self._run_interaction(lambda: hub._ritual(self.app, anc)))
                    inter.append(it)
                    prop_list.append((hx, "haunt", "Nơi bị ám", it))

            for e in areas.people(st, a):
                if e in st.allies or e in foe_set:
                    continue
                eid = id(e)
                base_x = self._map_x(a, seg_idx, e.pos)
                slot = self._npc_vis.get(eid)
                if slot is None:
                    slot = [base_x, -1.0 if base_x > self.player_x else 1.0, (abs(hash(e.name)) % 8), 0.0]
                    self._npc_vis[eid] = slot
                ex = slot[0]
                eface = 1 if slot[1] >= 0 else -1
                if e.dying:
                    pose, fr = "dying", 0
                elif slot[3] > 0.5:
                    pose, fr = "walk", int(slot[2]) % 8
                else:
                    pose, fr = "idle", int(slot[2]) % 8
                self._actor_x[eid] = ex
                actor_list.append((ex, e, pose, eface, fr))
                if is_here and not in_fight:
                    from game import companions as comp_mod
                    alt = lambda e=e: self.app.modal(modals.person(e))
                    if e.dying:
                        it = Interactable(ex, GROUND_Y, "dying", "Cứu người", e.name, "good", alt, e, alt_act=alt)
                    elif comp_mod.can_hire_guard(st, e) and len(st.companions()) < st.data.settlements["max_companions"]:
                        hcost = comp_mod.hire_cost(st, e)
                        do_hire = self.app.act(lambda e=e: st.command("hire", e))
                        it = Interactable(
                            ex, GROUND_Y, "npc", f"Thuê hộ vệ ({currency.fmt(hcost, True)}) / Nói chuyện", e.name,
                            "item" if st.scrap >= hcost else "accent",
                            alt, e, cost=hcost, alt_act=alt, pay_act=do_hire,
                        )
                    elif hub.can_talk(st, e):
                        lbl = hub.talk_label(st, e)
                        it = Interactable(
                            ex, GROUND_Y, "npc", lbl, e.name,
                            "good" if getattr(e, "role", "") == camps.MERCHANT else "accent",
                            alt, e, alt_act=alt,
                        )
                    else:
                        it = Interactable(ex, GROUND_Y, "npc", "Quan sát", e.name,
                                          "bad" if st.hostile(e) else "accent", alt, e, alt_act=alt)
                    inter.append(it)

        # Kẻ địch trong giao tranh: đứng ở vị trí thế giới độc lập (_foe_x), KHÔNG bám theo hay kéo hút người chơi!
        if foes:
            here_seg = self._seg_of_idx.get(here.index, 0)
            default_side = 1 if (self.player_x + 155.0 < self._world_width()) else -1
            for i, e in enumerate(foes):
                eid = id(e)
                ex = self._foe_x.get(eid)
                if ex is None:
                    ex = self._map_x(here, here_seg, e.pos)
                    if abs(ex - self.player_x) < 78.0:
                        ex = self.player_x + default_side * (96.0 + i * 24.0)
                    ex = max(24.0, min(self._world_width() - 24.0, ex))
                    self._foe_x[eid] = ex
                eface = self._foe_face.get(eid, -1 if ex >= self.player_x else 1)
                fvel = self._foe_vel.get(eid, 0.0)
                if fvel > 85.0:
                    fpose, ffr = "run", int(self.time * 9.0 + i * 2) % 8
                elif fvel > 8.0:
                    fpose, ffr = "walk", int(self.time * 6.5 + i * 2) % 8
                else:
                    fpose, ffr = "duel", int(self.time * 3.2 + i) % 4
                self._actor_x[eid] = ex
                actor_list.append((ex, e, fpose, eface, ffr))
                inter.append(Interactable(ex, GROUND_Y, "npc", "Đánh", e.name, "bad",
                                          lambda e=e: self.basic_attack(e), e,
                                          alt_act=lambda e=e: self.app.modal(modals.person(e))))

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

    # --- bờ kè đá-đất nổi kiểu Kingdom Two Crowns (lưu đệm 256×18, 0 tốn CPU) ----------------

    def _embankment_tile(self, biome: str):
        surf = self._embank_cache.get(biome)
        if surf is not None:
            return surf
        pg = self.pg
        tw, th = 256, WATER_Y - GROUND_Y
        s = pg.Surface((tw, th))
        grass, stone, stone_h, stone_s, mortar = EMBANK_THEMES.get(biome, EMBANK_THEMES["rice"])
        s.fill(mortar)
        # Lớp đường đất & viền cỏ trên đỉnh bờ kè (y = 0..3)
        pg.draw.rect(s, stone_h, (0, 0, tw, 2))
        pg.draw.rect(s, stone, (0, 2, tw, 2))
        for x in range(0, tw, 6):
            gh = 1 + ((x * 7) % 3)
            pg.draw.rect(s, grass, (x, 0, 3, min(2, gh)))
            if (x // 6) % 3 == 0:
                pg.draw.rect(s, (min(255, grass[0] + 24), min(255, grass[1] + 28), min(255, grass[2] + 16)),
                             (x + 1, 0, 1, 1))
        # 2 hàng đá hộc / gạch đất cổ xếp so le có mạch vữa tối + vệt sáng cạnh trên
        rows = [(4, 6, 0), (11, 5, 10)]
        for ry, rh, xoff in rows:
            x = -xoff
            idx = 0
            while x < tw:
                bw = 14 + ((idx * 11 + ry * 3) % 10)
                bx = x + 1
                col = stone if (idx % 3 != 0) else stone_s
                if idx % 5 == 0:
                    col = stone_h
                pg.draw.rect(s, col, (bx, ry, bw - 2, rh))
                pg.draw.line(s, stone_h, (bx + 1, ry), (bx + bw - 4, ry), 1)
                pg.draw.line(s, stone_s, (bx, ry + rh - 1), (bx + bw - 3, ry + rh - 1), 1)
                x += bw
                idx += 1
        # Bóng mép nước ở 2 pixel đáy bờ kè
        pg.draw.rect(s, (22, 20, 22), (0, th - 2, tw, 2))
        self._embank_cache[biome] = s
        return s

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

        # Chọn mục tiêu tương tác gần nhất có độ trễ 14px (hysteresis) để nhãn [E] không nhấp nháy
        in_fight = bool(st.world and areas.in_combat(st))
        max_d = 48.0 if not in_fight else 155.0
        prev_ref = self.nearest.ref if self.nearest is not None else None
        prev_kind = self.nearest.kind if self.nearest is not None else ""
        self.nearest = None
        self.hovered = None
        best_score = max_d
        for it in inter:
            d = abs(it.wx - self.player_x)
            if d > max_d:
                continue
            bonus = 14.0 if (prev_ref is not None and it.ref is prev_ref and it.kind == prev_kind) else 0.0
            score = d - bonus
            if score < best_score:
                best_score = score
                self.nearest = it

        # Xác định mục tiêu đang rê chuột để highlight trước khi bấm
        if not self.app.modals and cv.mouse[0] >= 0 and rect.collidepoint(cv.mouse):
            mvx = (cv.mouse[0] - rect.x) * VW / max(1, rect.w)
            mvy = (cv.mouse[1] - rect.y) * VH / max(1, rect.h)
            mwx = self.cam_x + mvx
            best_hd = 26.0
            for it in inter:
                hd = abs(it.wx - mwx)
                if hd < best_hd and abs(mvy - (it.wy - 22)) < 42:
                    best_hd = hd
                    self.hovered = it

        shake_x = int(math.sin(self.time * 65.0) * 3.0) if (self.shake_t > 0 and self.app.settings.combat_fx) else 0
        cam = self.cam_x + shake_x

        sc = self._scene
        biome = st.region.get("biome", "rice") if st.world else "urban"
        year = eras.current_year(st.data)
        phase = st.climate.phase if st.climate else "day"
        light = st.climate.light if st.climate else 100
        wid = st.climate.weather_id if st.climate else "nang"

        # 1. Nền panorama parallax 0.48x khâu liền mạch không mối nối (cắt gọn tới chân bờ kè)
        bg = self.atlas.biome_bg(biome)
        bg_w = bg.get_width()
        off = int(cam * 0.48) % bg_w
        sc.blit(bg, (-off, 0), (0, 0, bg_w, GROUND_Y + 2))
        if bg_w - off < VW:
            sc.blit(bg, (bg_w - off, 0), (0, 0, bg_w, GROUND_Y + 2))

        # 2. Bầu trời sống động: mây trôi, chim bay ban ngày, trăng & sao ban đêm
        self._draw_sky_life(sc, phase, wid, cam)

        # 3. Bờ kè đá-đất nổi kiểu Kingdom Two Crowns cuộn 1:1 theo camera!
        emb = self._embankment_tile(biome)
        ew = emb.get_width()
        eoff = int(cam) % ew
        sc.blit(emb, (-eoff, GROUND_Y))
        if ew - eoff < VW:
            sc.blit(emb, (ew - eoff, GROUND_Y))
        if ew * 2 - eoff < VW:
            sc.blit(emb, (ew * 2 - eoff, GROUND_Y))

        # 4. Công trình mốc (ảnh pixel art Gemini tách nền đặt chắc trên bờ kè)
        anim_f = int(self.time * 3.5)
        lit_spots: list[tuple[int, int]] = []
        for lx, lkind, has_light in lm_list:
            surf = self.atlas.landmark(lkind, year, phase, anim_f)
            sw, sh = surf.get_size()
            sx = int(lx - cam) - sw // 2
            if -sw <= sx <= VW + 20:
                sc.blit(surf, (sx, GROUND_Y - sh + 3))
                if has_light and phase in ("dusk", "night"):
                    lit_spots.append((int(lx - cam), GROUND_Y - sh // 3))
                if lkind == "settlement" and (anim_f % 2 == 0):
                    fy = GROUND_Y - 12 - (anim_f % 4) * 2
                    sc.set_at((max(0, min(VW - 1, int(lx - cam))), fy), PAL["fire_h"])

        # 5. Đồ vật & phương tiện đang đỗ
        for px, pkind, _, it in prop_list:
            sx = int(px - cam)
            if -50 <= sx <= VW + 50:
                hi = it is not None and it is self.nearest
                if pkind.startswith("vehicle:"):
                    vk = pkind.split(":", 1)[1]
                    vs = self.atlas.vehicle_sprite(vk, 0, 1, None)
                    sw, sh = vs.get_size()
                    sc.blit(vs, (sx - sw // 2, GROUND_Y - sh + 5))
                else:
                    ps = self.atlas.prop(pkind, highlight=hi)
                    sw, sh = ps.get_size()
                    sc.blit(ps, (sx - sw // 2, GROUND_Y - sh + 2))

        # 6. NPC & Kẻ địch (tạo hình cao thanh mảnh kiểu Not Tonight, 8 nhịp mượt + viền highlight NPC đang chọn!)
        selected_ref = None
        if not self.app.modals:
            if self.walk_target_ref is not None:
                selected_ref = self.walk_target_ref
            elif self.nearest is not None and self.nearest.kind in ("npc", "dying"):
                selected_ref = self.nearest.ref
        hovered_ref = (
            self.hovered.ref
            if (not self.app.modals and self.hovered is not None and self.hovered.kind in ("npc", "dying"))
            else None
        )
        # Vẽ NPC được chọn / rê chuột sau cùng để nổi bật lên trước đám đông
        ordered_actors = sorted(
            actor_list,
            key=lambda item: (2 if item[1] is selected_ref else (1 if item[1] is hovered_ref else 0)),
        )
        pulse = 0.5 + 0.5 * math.sin(self.time * 6.5)
        self._visible_npcs = []
        is_rain = wid in ("mua_rao", "giong", "mua_phong_xa")
        for ex, e, pose, eface, fr in ordered_actors:
            anim = self.cfx.get(id(e))
            sx = int(ex + anim.lunge_x + anim.knock_x - cam)
            if -40 <= sx <= VW + 40:
                style = self.atlas.actor_style(st, e)
                # Hoạt họa gục ngã đầy cảm xúc khi rơi vào trạng thái hấp hối (khụy gối -> đổ gục -> vòng nhịp tim)
                fall_dy = 0
                draw_pose = pose
                draw_fr = fr
                if e.dying:
                    if anim.fall_t < 0.42:
                        draw_pose = "idle"
                        fall_dy = int(7 * (anim.fall_t / 0.42))
                    else:
                        draw_pose = "dying"
                        fall_dy = int(2 * (1.0 - min(1.0, (anim.fall_t - 0.42) / 0.58)))
                    # Vòng nhịp tim đỏ-hổ phách nhấp nhô quanh nhân vật đang hấp hối
                    hb = 0.5 + 0.5 * math.sin(self.time * 4.5 + id(e) % 7)
                    hb_r = 11 + int(hb * 4)
                    hb_s = pg.Surface((hb_r * 2 + 4, 12), pg.SRCALPHA)
                    pg.draw.ellipse(hb_s, (220, 62, 62, int(65 + 70 * hb)), (2, 2, hb_r * 2, 8))
                    pg.draw.ellipse(hb_s, (255, 168, 128, int(140 + 95 * hb)), (2, 2, hb_r * 2, 8), 1)
                    sc.blit(hb_s, (sx - hb_r - 2, GROUND_Y - 5))
                elif anim.attack_t > 0.0:
                    draw_pose = "attack"
                    u_atk = 1.0 - (anim.attack_t / max(0.05, anim.attack_dur))
                    draw_fr = min(3, int(u_atk * 4.0))
                    if anim.duel_face:
                        eface = anim.duel_face
                elif anim.parry_t > 0.0:
                    draw_pose = "parry"
                    draw_fr = min(3, int((1.0 - anim.parry_t / 0.50) * 4.0))
                    if anim.duel_face:
                        eface = anim.duel_face
                elif anim.stagger_t > 0.0:
                    draw_pose = "hit"
                    draw_fr = min(3, int((1.0 - anim.stagger_t / 0.46) * 4.0))
                    if anim.duel_face:
                        eface = anim.duel_face
                elif anim.react_t > 0.0 and anim.react_pose:
                    draw_pose = anim.react_pose
                    draw_fr = int(self.time * 7.0) % 4
                elif draw_pose == "idle" and is_rain and style.body == "human" and not st.hostile(e):
                    draw_pose = "rain"
                sp = self.atlas.actor_sprite(style, draw_pose, draw_fr, eface)
                sw, sh = sp.get_size()
                is_sel = e is selected_ref
                is_hov = (e is hovered_ref) and not is_sel
                self._visible_npcs.append((ex + anim.lunge_x + anim.knock_x, e, is_sel, is_hov))
                if is_sel or is_hov:
                    if st.hostile(e):
                        rim_col = (255, 185, 185) if is_sel else (255, 130, 130)
                        aura_col = (255, 92, 92)
                    elif is_sel:
                        rim_col = (255, 254, 232) if pulse > 0.35 else (255, 240, 168)
                        aura_col = (255, 226, 122)
                    else:
                        rim_col = (218, 248, 255)
                        aura_col = (128, 218, 255)
                    # Quầng hào quang sáng rõ tỏa quanh thân NPC + vòng sáng nổi bật dưới chân
                    glow_big = self.atlas.glow(28 if is_sel else 22, aura_col, int(115 + 35 * pulse) if is_sel else 75)
                    sc.blit(glow_big, (sx - (28 if is_sel else 22), GROUND_Y - sh // 2 - (26 if is_sel else 20)), special_flags=pg.BLEND_RGB_ADD)
                    ring_w = 22 if is_sel else 18
                    ring_surf = pg.Surface((ring_w + 6, 10), pg.SRCALPHA)
                    pg.draw.ellipse(ring_surf, (*aura_col, 95 if is_sel else 65), (2, 2, ring_w + 2, 6))
                    pg.draw.ellipse(ring_surf, (*rim_col, 245), (3, 3, ring_w, 4), 1)
                    sc.blit(ring_surf, (sx - ring_w // 2 - 3, GROUND_Y - 3))
                    out_sp = self._outline_sprite(sp, rim_col, aura_col)
                    sc.blit(out_sp, (sx - sw // 2 - 2, GROUND_Y - sh + 1 + fall_dy))
                sc.blit(sp, (sx - sw // 2, GROUND_Y - sh + 3 + fall_dy))
                if anim.hit_flash > 0.0:
                    fl = self.cfx.flash_sprite(pg, sp)
                    sc.blit(fl, (sx - sw // 2, GROUND_Y - sh + 3 + fall_dy))
                if is_sel:
                    # Vài hạt sáng hào quang bay nhẹ quanh NPC đang chọn
                    for si in range(3):
                        phase_s = (self.time * 1.4 + si * 0.33) % 1.0
                        px_s = sx + int(math.sin(self.time * 4.0 + si * 2.1) * 9)
                        py_s = int(GROUND_Y - 6 - phase_s * (sh - 4))
                        if 0 <= px_s < VW and 0 <= py_s < VH:
                            sc.set_at((px_s, py_s), (255, 254, 232))
                c = e.character
                if (st.hostile(e) or c.health < c.health_max) and not e.dying:
                    bw = 18
                    hx, hy = sx - bw // 2, GROUND_Y - sh - 2
                    pg.draw.rect(sc, PAL["outline"], (hx - 1, hy - 1, bw + 2, 4))
                    frac = max(0.0, min(1.0, c.health / max(1, c.health_max)))
                    pg.draw.rect(sc, PAL["crimson_h"] if st.hostile(e) else PAL["green"], (hx, hy, max(1, int(bw * frac)), 2))

        # 7. Đoàn hộ vệ bước theo sau lưng (và lao tới giao chiến kiểu Total War khi gặp địch!)
        from game import companions as comp_mod
        pf8 = int(self.walk_anim) % 8
        for cidx, comp in enumerate(st.companions()):
            cid = id(comp)
            canim = self.cfx.get(cid)
            cx = self._comp_x.get(cid, self.player_x - 28 * self.facing) + canim.lunge_x + canim.knock_x
            sx = int(cx - cam)
            if -36 <= sx <= VW + 36:
                cstyle = self.atlas.actor_style(st, comp)
                cface = self._comp_face.get(cid, self.facing)
                cvel = self._comp_vel.get(cid, 0.0)
                cfr = int(self.walk_anim + cidx * 2.3) % 8
                if comp.dying:
                    cpose = "dying"
                elif canim.attack_t > 0.0:
                    cpose = "attack"
                    u_atk = 1.0 - (canim.attack_t / max(0.05, canim.attack_dur))
                    cfr = min(3, int(u_atk * 4.0))
                    if canim.duel_face:
                        cface = canim.duel_face
                elif canim.parry_t > 0.0:
                    cpose = "parry"
                    cfr = min(3, int((1.0 - canim.parry_t / 0.50) * 4.0))
                    if canim.duel_face:
                        cface = canim.duel_face
                elif canim.stagger_t > 0.0:
                    cpose = "hit"
                    cfr = min(3, int((1.0 - canim.stagger_t / 0.46) * 4.0))
                    if canim.duel_face:
                        cface = canim.duel_face
                elif canim.react_t > 0.0 and canim.react_pose:
                    cpose = canim.react_pose
                    cfr = int(self.time * 7.0) % 4
                elif cvel > 95.0 or (self.is_moving and abs(self.vel_x) > 112.0 and not in_fight):
                    cpose = "run"
                    cfr = int(self.time * 10.5 + cidx * 2.3) % 8
                elif (self.is_moving and not in_fight) or cvel > 10.0:
                    cpose = "walk"
                    cfr = int(self.time * 7.5 + cidx * 2.3) % 8
                elif in_fight:
                    cpose = "duel"
                    cfr = int(self.time * 3.4 + cidx) % 4
                elif is_rain and not in_fight:
                    cpose = "rain"
                else:
                    cpose = "idle"
                sp = self.atlas.actor_sprite(cstyle, cpose, cfr, cface)
                sw, sh = sp.get_size()
                sc.blit(sp, (sx - sw // 2, GROUND_Y - sh + 3))
                if canim.hit_flash > 0.0:
                    sc.blit(self.cfx.flash_sprite(pg, sp), (sx - sw // 2, GROUND_Y - sh + 3))
                # Chấm sao vàng biểu thị Bậc nâng cấp hộ vệ (II..IV) + thanh máu khi bị thương / giao tranh
                tier = comp_mod.tier_of(comp)
                if tier >= 2:
                    pips = tier - 1
                    px0 = sx - (pips * 3 - 1) // 2
                    for pi in range(pips):
                        pg.draw.rect(sc, PAL["gold_h"], (px0 + pi * 3, GROUND_Y - sh - 2, 2, 2))
                cc = comp.character
                if in_fight or cc.health < cc.health_max:
                    bw = 16
                    hx, hy = sx - bw // 2, GROUND_Y - sh + 1
                    pg.draw.rect(sc, PAL["outline"], (hx - 1, hy - 1, bw + 2, 4))
                    frac = max(0.0, min(1.0, cc.health / max(1, cc.health_max)))
                    pg.draw.rect(sc, PAL["green"], (hx, hy, max(1, int(bw * frac)), 2))

        # 8. Nhân vật chính (đi bộ Not Tonight 8 nhịp hoặc cưỡi ngựa Kingdom 8 nhịp phi!)
        panim = self.cfx.get(id(st.player))
        psx = int(self.player_x + panim.lunge_x + panim.knock_x - cam)
        pstyle = self.atlas.actor_style(st, st.player)
        if st.vehicle is not None:
            vs = self.atlas.vehicle_sprite(st.vehicle.kind, pf8 if self.is_moving else 0, self.facing, pstyle)
            sw, sh = vs.get_size()
            sc.blit(vs, (psx - sw // 2, GROUND_Y - sh + 5))
        else:
            pfr = pf8
            if self.attack_pose_t > 0 or panim.attack_t > 0:
                ppose = "attack"
                u_patk = 1.0 - (panim.attack_t / max(0.05, panim.attack_dur)) if panim.attack_t > 0 else (1.0 - self.attack_pose_t / 0.36)
                pfr = max(0, min(3, int(u_patk * 4.0)))
            elif panim.parry_t > 0.0:
                ppose = "parry"
                pfr = min(3, int((1.0 - panim.parry_t / 0.50) * 4.0))
            elif panim.stagger_t > 0.0:
                ppose = "hit"
                pfr = min(3, int((1.0 - panim.stagger_t / 0.46) * 4.0))
            elif panim.react_t > 0.0 and panim.react_pose and not self.is_moving:
                ppose = panim.react_pose
                pfr = int(self.time * 7.0) % 4
            elif self.is_moving:
                ppose = "run" if abs(self.vel_x) > 112.0 else "walk"
            elif is_rain and not in_fight:
                ppose = "rain"
            else:
                ppose = "idle"
            sp = self.atlas.actor_sprite(pstyle, ppose, pfr, self.facing)
            sw, sh = sp.get_size()
            sc.blit(sp, (psx - sw // 2, GROUND_Y - sh + 3))
            if panim.hit_flash > 0.0:
                sc.blit(self.cfx.flash_sprite(pg, sp, (255, 190, 190)), (psx - sw // 2, GROUND_Y - sh + 3))

        # Mũi tên viền đậm nhấp nhô trên đầu vật thể không phải NPC (NPC đã có phím [E] nổi trên đầu)
        if self.nearest is not None and self.nearest.kind not in ("npc", "dying") and not self.app.modals and not in_fight:
            nx = int(self.nearest.wx - cam)
            if 6 <= nx <= VW - 6:
                ny = GROUND_Y - 50 + int(math.sin(self.time * 6.0) * 2)
                pg.draw.polygon(sc, PAL["outline"], [(nx - 5, ny - 1), (nx + 5, ny - 1), (nx, ny + 6)])
                pg.draw.polygon(sc, PAL["gold_h"], [(nx - 3, ny), (nx + 3, ny), (nx, ny + 4)])

        # 9. Hạt bụi chân ngựa / bước chạy + đồng xu rơi trên bờ kè & xu đang bay kiểu Kingdom!
        for pf_d in self.puffs:
            dx_s = int(pf_d.wx - cam)
            if 0 <= dx_s < VW:
                r_p = 2 if pf_d.life > pf_d.max_life * 0.4 else 1
                pg.draw.circle(sc, pf_d.color, (dx_s, int(pf_d.wy)), r_p)

        coin_f = int(self.time * 9.0) % 4
        for gc in self.ground_coins:
            gx = int(gc.wx - cam)
            if -10 <= gx <= VW + 10:
                cs = self.atlas.coin_sprite(gc.denom, coin_f if abs(gc.vy) > 5 or abs(gc.vx) > 4 else 0)
                sc.blit(cs, (gx - 5, int(gc.wy) - 8))
                if int(self.time * 5 + gc.wx) % 4 == 0:
                    sc.set_at((max(0, min(VW - 1, gx)), max(0, int(gc.wy) - 9)), PAL["white"])

        for fc in self.flying_coins:
            u = 1.0 - max(0.0, min(1.0, fc.life / max(0.01, fc.max_life)))
            arc = -4.0 * fc.arc_h * u * (1.0 - u)
            if fc.to_pouch:
                fx = fc.x0 + (fc.x1 - fc.x0) * u
                fy = fc.y0 + (fc.y1 - fc.y0) * u + arc
            else:
                fx = (fc.x0 + (fc.x1 - fc.x0) * u) - cam
                fy = fc.y0 + (fc.y1 - fc.y0) * u + arc
            if -12 <= fx <= VW + 12 and -12 <= fy <= VH + 12:
                cs = self.atlas.coin_sprite(fc.denom, int(u * 12) % 4)
                sc.blit(cs, (int(fx) - 5, int(fy) - 5))

        # 10. Hiệu ứng giao tranh (lưỡi chém, đạn, sóng xung kích [Q], hào quang hồi máu [W], tia lửa)
        self.cfx.draw_world_fx(pg, sc, cam, GROUND_Y, VW, VH)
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

        # 11. Bụi cỏ / lau sậy tiền cảnh parallax 1.08x dọc chân bờ kè
        fg_off = int(cam * 1.08)
        for gx in range(-(fg_off % 44), VW + 44, 44):
            gh = 3 + ((gx + fg_off) // 44 * 5) % 4
            pg.draw.line(sc, (26, 38, 24), (gx, GROUND_Y + 1), (gx - 2, GROUND_Y - gh), 1)
            pg.draw.line(sc, (32, 46, 28), (gx + 3, GROUND_Y + 1), (gx + 4, GROUND_Y - gh + 1), 1)

        # 12. Ánh sáng ngày/đêm + quầng đèn lồng ấm kiểu Kingdom
        self._apply_lighting(sc, phase, light, wid, lit_spots, psx)

        # 13. Thời tiết (mưa / giông / sương / đom đóm)
        self._draw_weather(sc, wid, phase)

        # 14. Mặt nước phản chiếu 76px sâu trong trẻo (chữ ký Kingdom Two Crowns!)
        self._draw_water_reflection(sc, phase, light)

        # 15. Phóng đại pixel sắc nét toàn màn hình
        scaled = pg.transform.scale(sc, (rect.w, rect.h))
        cv.surface.blit(scaled, rect.topleft)

        # 16. Lớp HUD tối giản Kingdom Two Crowns (túi tiền vàng + bản đồ local rõ nét)
        if show_hud:
            self._draw_kingdom_hud(rect, cv, st, cam)

    def _outline_sprite(self, sp, rim_color: tuple[int, int, int], aura_color: tuple[int, int, int] | None = None):
        """Tạo viền sáng 2 lớp (hào quang ngoài mềm 2px + viền trong sáng rực 1px) quanh dáng NPC đang chọn."""
        acol = aura_color or rim_color
        key = (id(sp), rim_color, acol)
        cached = self._outline_cache.get(key)
        if cached is not None:
            return cached
        pg = self.pg
        sw, sh = sp.get_size()
        mask = pg.mask.from_surface(sp)
        out = pg.Surface((sw + 4, sh + 4), pg.SRCALPHA)
        # Lớp hào quang ngoài 2px bán trong suốt
        sil_outer = mask.to_surface(setcolor=(*acol, 128), unsetcolor=(0, 0, 0, 0))
        for ox, oy in ((0, 2), (4, 2), (2, 0), (2, 4), (1, 1), (3, 1), (1, 3), (3, 3)):
            out.blit(sil_outer, (ox, oy))
        # Lớp viền sát thân 1px sáng rực nổi bật
        sil_inner = mask.to_surface(setcolor=(*rim_color, 255), unsetcolor=(0, 0, 0, 0))
        for ox, oy in ((1, 2), (3, 2), (2, 1), (2, 3)):
            out.blit(sil_inner, (ox, oy))
        if len(self._outline_cache) > 128:
            self._outline_cache.clear()
        self._outline_cache[key] = out
        return out

    def _draw_sky_life(self, sc, phase: str, wid: str, cam: float) -> None:
        pg = self.pg
        if phase in ("dusk", "night") and wid in ("nang", "nhieu_may"):
            mx = int((390 - cam * 0.04) % VW)
            pg.draw.circle(sc, (242, 236, 206), (mx, 28), 9)
            pg.draw.circle(sc, (46, 58, 88), (mx + 3, 26), 7)
            for i in range(22):
                sx = (i * 53 + 19) % VW
                sy = 5 + (i * 23) % 54
                if (int(self.time * 2 + i) % 3) != 0:
                    sc.set_at((sx, sy), PAL["white"])
        elif phase in ("dawn", "day") and wid in ("nang", "nhieu_may"):
            for i in range(4):
                bx = int((i * 125 + self.time * (14 + i * 2) - cam * 0.2) % (VW + 40)) - 20
                by = 20 + (i * 13) % 30 + int(math.sin(self.time * 4 + i) * 2)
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
            sc.blit(glow_p, (psx - 24, GROUND_Y - 40), special_flags=pg.BLEND_RGB_ADD)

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
        pg.draw.rect(sc, (18, 22, 26), (0, WATER_Y - 1, VW, 2))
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
            band_h = 3
            t = self.time * 2.2
            for i in range(0, WATER_H, band_h):
                wave = int(math.sin(t + i * 0.22) * (1.0 + i * 0.032))
                sc.blit(flipped, (wave, WATER_Y + i), (0, i, VW, band_h))
        wcol = (8, 16, 30, 128) if phase == "night" else (16, 32, 44, 98)
        self._water_tint.fill(wcol)
        sc.blit(self._water_tint, (0, WATER_Y))
        shimmer = (158, 186, 212) if phase != "dusk" else (226, 158, 104)
        for i in range(14):
            sx = int((i * 43 + self.time * (8 + i % 3)) % VW)
            sy = WATER_Y + 5 + (i * 5) % (WATER_H - 10)
            pg.draw.line(sc, shimmer, (sx, sy), (sx + 8 + (i % 7), sy), 1)

    # --- HUD tối giản Kingdom Two Crowns phủ trực tiếp lên cảnh toàn màn hình --------------

    def _pill(self, cv, r, bg=(14, 18, 25, 200), border="line", radius=7):
        pg = self.pg
        surf = pg.Surface((r.w, r.h), pg.SRCALPHA)
        pg.draw.rect(surf, bg, (0, 0, r.w, r.h), border_radius=radius)
        cv.surface.blit(surf, r.topleft)
        if border:
            cv.rect(r, border, radius, 1)

    def _draw_float_texts(self, rect, cv, cam: float, sx_scale: float, sy_scale: float) -> None:
        """Vẽ chữ nổi đẹp mắt (điểm mất máu, tuyệt kỹ, đỡ đòn, nhặt đồ):
        phóng to ra -> thu vừa lại -> bay lên từ từ -> tan biến dần bằng alpha + viền nổi sắc nét."""
        pg = self.pg
        for f in self.floats:
            if f.delay > 0.0:
                continue
            fx = rect.x + int((f.wx - cam) * sx_scale)
            fy = rect.y + int(f.wy * sy_scale)
            if not (rect.x - 120 <= fx <= rect.right + 120 and rect.y - 40 <= fy <= rect.bottom + 20):
                continue
            age = max(0.0, f.max_life - f.life)
            u = min(1.0, age / max(0.01, f.max_life))

            # Đường cong phóng to ra và thu vừa lại (pop-in overshoot -> settle)
            peak = 1.52 if f.kind in ("skill", "crit") else (1.38 if f.kind in ("dmg", "heal", "parry") else 1.26)
            if u < 0.14:
                t = u / 0.14
                ease = 1.0 - (1.0 - t) * (1.0 - t)
                scale = 0.55 + (peak - 0.55) * ease
            elif u < 0.32:
                t = (u - 0.14) / 0.18
                ease = t * t * (3.0 - 2.0 * t)
                scale = peak - (peak - 1.0) * ease
            else:
                scale = 1.0 - 0.08 * ((u - 0.32) / 0.68)

            # Đường cong hiện nhanh và tan biến từ từ (smooth fade-out)
            if u < 0.07:
                alpha = int(255 * (u / 0.07))
            elif u > 0.58:
                t = (u - 0.58) / 0.42
                alpha = int(255 * ((1.0 - t) ** 1.45))
            else:
                alpha = 255
            alpha = max(0, min(255, alpha))
            if alpha <= 4:
                continue

            fsz = max(11, min(34, int(round(f.base_size * scale))))
            main_s = cv.render(f.text, fsz, f.color, True)
            out_s = cv.render(f.text, fsz, (10, 12, 18), True)
            tw, th = main_s.get_size()
            pad = 6 if f.kind in ("skill", "crit") else 4
            comp = pg.Surface((tw + pad * 2, th + pad * 2), pg.SRCALPHA)

            # Quầng nền mờ tinh tế cho tuyệt kỹ / chí mạng / nhặt đồ giúp chữ nổi bật rực rỡ
            if f.kind in ("skill", "crit", "loot"):
                bg_a = 135 if f.kind == "skill" else (105 if f.kind == "crit" else 118)
                pg.draw.rect(comp, (10, 14, 22, bg_a), (0, 1, tw + pad * 2, th + pad * 2 - 2), border_radius=7)
                if f.kind == "skill":
                    pg.draw.rect(comp, (*f.color, 180), (0, 1, tw + pad * 2, th + pad * 2 - 2), width=1, border_radius=7)

            # Viền chữ đậm 4 hướng + bóng đổ dưới
            ox_base, oy_base = pad, pad
            for dx_o, dy_o in ((-1, 0), (1, 0), (0, -1), (0, 1), (1, 2)):
                comp.blit(out_s, (ox_base + dx_o, oy_base + dy_o))
            comp.blit(main_s, (ox_base, oy_base))
            comp.set_alpha(alpha)

            draw_x = max(rect.x + 6, min(rect.right - comp.get_width() - 6, fx - comp.get_width() // 2))
            draw_y = fy - comp.get_height() // 2
            cv.surface.blit(comp, (draw_x, draw_y))

    def _draw_kingdom_hud(self, rect, cv, st, cam: float) -> None:
        pg = self.pg
        sx_scale = rect.w / VW
        sy_scale = rect.h / VH
        c = st.player.character
        in_fight = bool(st.world and areas.in_combat(st))

        # --- Góc trên trái: Ngày tháng, Vị trí & Bản đồ con đường Local có màu + chú giải ---
        d_txt = (f"{dates.short(dates.today(st))} · {st.climate.clock} · {st.climate.weather['name']}"
                 if st.climate else f"Lượt {st.turn}")
        here = areas.current(st) if st.world else None
        loc_txt = (f"{st.region['name']} ({st.region['province']}) · {here.name}"
                   if st.world else (st.map.name or "Bản đồ"))
        lw = max(cv.size_of(d_txt, 13, True)[0], cv.size_of(loc_txt, 14, True)[0],
                 len(self._area_order) * 24 + 24) + 28
        lr = pg.Rect(rect.x + 14, rect.y + 12, max(265, lw), 70 if (st.world and self._area_order) else 48)
        self._pill(cv, lr, (14, 18, 26, 198), "bad" if in_fight else "line", 8)
        cv.text(d_txt, lr.x + 12, lr.y + 6, "item", 13, True)
        cv.text(loc_txt, lr.x + 12, lr.y + 24, "title", 14, True)

        hovered_area = None
        if st.world and self._area_order and here is not None:
            px = lr.x + 12
            py = lr.y + 49
            # Đường nối giữa các trạm khu vực
            if len(self._area_order) > 1:
                total_w = sum((26 if a.index == here.index else 16) + 6 for a in self._area_order) - 6
                pg.draw.line(cv.surface, (72, 82, 98), (px + 4, py + 5), (px + total_w - 4, py + 5), 2)
            for a in self._area_order:
                is_here = a.index == here.index
                has_foe = any(e.active and st.hostile(e) and (e.pos in st.visible or e.last_seen_player)
                              for e in areas.people(st, a))
                wp = 26 if is_here else 16
                pr = pg.Rect(px, py, wp, 11)
                if is_here:
                    col = "accent"
                elif has_foe:
                    col = "bad"
                elif a.kind in ("camp", "settlement"):
                    col = "good"
                elif a.kind == "base":
                    col = "quest"
                else:
                    col = "panel3"
                cv.rect(pr, col, 4)
                if is_here or cv.hover(pr):
                    cv.rect(pr, "title", 4, 1)
                if cv.hover(pr):
                    hovered_area = (a, has_foe, is_here)
                if not is_here and not in_fight:
                    cv.hit(pr, lambda i=a.index: self._explicit_enter(st, i), a.name)
                px += wp + 6

        if hovered_area is not None and here is not None:
            ha, has_foe, is_here = hovered_area
            feats = ", ".join(ha.features[:2]) if ha.features else "đường làng"
            if is_here:
                tip = f"{ha.name} (đang đứng) · {feats}"
            else:
                mins = areas.travel_turns(st, here, ha) * st.data.rules["world"]["minutes_per_turn"]
                extra = " · CÓ KẺ ĐỊCH!" if has_foe else f" · ~{mins} phút (nhấn để đi)"
                tip = f"{ha.name} · {feats}{extra}"
            tw = cv.size_of(tip, 12, True)[0] + 18
            tr = pg.Rect(lr.x, lr.bottom + 5, tw, 24)
            self._pill(cv, tr, (14, 18, 26, 225), "bad" if has_foe else "item", 6)
            cv.text(tip, tr.x + 9, tr.y + 4, "bad" if has_foe else "title", 12, True)

        # --- Góc trên phải: Túi tiền vật lý Kingdom Two Crowns (đồng xu & kim cương rơi vào / bay ra thực) ---
        pouch_x = rect.right - POUCH_W - 12
        pouch_y = rect.y + 6
        hit_rect = pg.Rect(pouch_x, pouch_y, POUCH_W, POUCH_H + 18)
        pouch_rect = self.pouch.draw(pg, cv.surface, pouch_x, pouch_y, hovered=cv.hover(hit_rect))
        q_txt = currency.fmt(st.scrap, compact=True)
        qw = cv.size_of(q_txt, 12, True)[0]
        qx = min(rect.right - qw - 8, pouch_rect.centerx - qw // 2)
        cv.text(q_txt, qx + 1, pouch_rect.bottom + 2, (8, 10, 14), 12, True)
        cv.text(q_txt, qx, pouch_rect.bottom + 1, "item", 12, True)
        cv.hit(hit_rect, lambda: setattr(self, "pouch_open", not self.pouch_open), "pouch:toggle")

        # Khay chi tiết túi tiền 4 mệnh giá khi bấm vào túi (chọn mệnh giá thả xu 1-4 & xem tỷ giá)
        if self.pouch_open:
            parts = currency.breakdown(st.scrap)
            tray_w, tray_h = 330, 152
            tray = pg.Rect(rect.right - tray_w - 14, hit_rect.bottom + 6, tray_w, tray_h)
            self._pill(cv, tray, (14, 18, 26, 236), "item", 9)
            cv.text(f"TÚI TIỀN · {currency.fmt(st.scrap)}", tray.x + 12, tray.y + 8, "item", 13, True)
            cv.text("1 KC = 5 Vàng · 1 Vàng = 5 Bạc · 1 Bạc = 10 Đồng", tray.x + 12, tray.y + 27, "muted", 11)
            # 4 thẻ mệnh giá bấm chọn để thả xu bằng [S] / [↓]
            coin_f = int(self.time * 6.0) % 4
            dx0 = tray.x + 12
            dy0 = tray.y + 48
            cw_card = 72
            for idx_d, dkey in enumerate(("copper", "silver", "gold", "diamond")):
                cr = pg.Rect(dx0 + idx_d * (cw_card + 6), dy0, cw_card, 58)
                sel_d = self.selected_denom == dkey
                hov_d = cv.hover(cr)
                self._pill(cv, cr, (36, 48, 66, 230) if (sel_d or hov_d) else (20, 26, 36, 210),
                           "item" if sel_d else "line", 6)
                csp = pg.transform.scale(self.atlas.coin_sprite(dkey, coin_f if sel_d else 0), (20, 20))
                cv.surface.blit(csp, (cr.centerx - 10, cr.y + 5))
                cnt_txt = f"×{parts[dkey]}"
                ctw = cv.size_of(cnt_txt, 13, True)[0]
                cv.text(cnt_txt, cr.centerx - ctw // 2, cr.y + 26, "title" if parts[dkey] > 0 else "muted", 13, True)
                sub_txt = f"[{idx_d + 1}] {currency.SHORT[dkey]} ({currency.VALUES[dkey]})"
                stw = cv.size_of(sub_txt, 10)[0]
                cv.text(sub_txt, cr.centerx - stw // 2, cr.y + 42, "item" if sel_d else "muted", 10)
                cv.hit(cr, lambda dk=dkey: self.select_denom(dk), f"coin:{dkey}")
            # Hàng nút Thả xu & Đóng khay
            b_toss = pg.Rect(tray.x + 12, tray.y + 114, 196, 28)
            sel_name = currency.TITLES[self.selected_denom]
            self._pill(cv, b_toss, (42, 54, 72, 230) if cv.hover(b_toss) else (22, 30, 42, 220), "item", 6)
            cv.text(f"[S/↓] Thả 1 {sel_name} ({currency.VALUES[self.selected_denom]})", b_toss.x + 10, b_toss.y + 6, "title", 12, True)
            cv.hit(b_toss, self.toss_coin, "pouch:toss")
            b_bag = pg.Rect(b_toss.right + 8, tray.y + 114, 102, 28)
            self._pill(cv, b_bag, (34, 42, 56, 220) if cv.hover(b_bag) else (20, 26, 36, 210), "line", 6)
            cv.text("Hành trang", b_bag.x + 18, b_bag.y + 6, "text", 12, True)
            cv.hit(b_bag, lambda: (setattr(self, "pouch_open", False), self.app.toggle_drawer("bag")), "pouch:bag")

        # --- Bên trái túi tiền: 5 nút Ngăn kéo đồng bộ + Sinh lực/Vũ khí & Thời gian ---
        rx = pouch_rect.x - 10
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
            bw = cv.size_of(label, 13, True)[0] + 16
            bx -= bw
            br = pg.Rect(bx, rect.y + 12, bw, 28)
            hov = cv.hover(br)
            sel = self.app.view == key
            self._pill(cv, br, (38, 48, 66, 225) if (hov or sel) else (16, 21, 30, 198),
                       "accent" if sel else "line", 6)
            cv.text(label, br.x + 8, br.y + 5, "title" if (sel or hov) else "text", 13, True)
            cv.hit(br, lambda k=key: self.app.toggle_drawer(k), f"nav:{key}")
            bx -= 5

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
            self._pill(cv, tr, (36, 46, 62, 210) if (en and cv.hover(tr)) else (16, 20, 28, 190),
                       "accent" if lbl == "Qua ngày" and en else "line", 5)
            cv.text(lbl, tr.x + 7, tr.y + 4, "title" if en else "muted", 12, True)
            if en:
                cv.hit(tr, fn, lbl)
            tx -= 5

        # Sinh lực + Trạng thái Đoàn hộ vệ (bấm để mở bảng nâng cấp hộ vệ!)
        guards = st.companions()
        max_g = st.data.settlements["max_companions"]
        hp_txt = f"{c.health}/{c.health_max}"
        g_txt = f"Hộ vệ {len(guards)}/{max_g}" if guards else "Chưa có hộ vệ!"
        sw = cv.size_of(hp_txt, 13, True)[0] + cv.size_of(g_txt, 12, True)[0] + 44
        sr = pg.Rect(tx - sw - 4, rect.y + 46, sw, 24)
        self._pill(cv, sr, (14, 18, 26, 198), "good" if guards else "warn", 6)
        cv.surface.blit(self.atlas.icon("heart"), (sr.x + 6, sr.y + 4))
        cv.text(hp_txt, sr.x + 24, sr.y + 4, "hp", 13, True)
        cx_g = sr.x + 24 + cv.size_of(hp_txt, 13, True)[0] + 10
        cv.text(g_txt, cx_g, sr.y + 4, "good" if guards else "warn", 12, True)
        cv.hit(sr, lambda: self.app.go("camp", tab="team"), "status:guards")

        # Nút xuống phương tiện / ngựa khi đang cưỡi
        if st.vehicle is not None and not in_fight and not st.game_over:
            dlbl = f"Xuống {st.vehicle.name}"
            dw = cv.size_of(dlbl, 12, True)[0] + 16
            dr = pg.Rect(sr.x - dw - 6, rect.y + 46, dw, 24)
            self._pill(cv, dr, (36, 46, 62, 215) if cv.hover(dr) else (16, 20, 28, 195), "item", 6)
            cv.text(dlbl, dr.x + 8, dr.y + 4, "item", 12, True)
            cv.hit(dr, self.app.act(lambda: st.command("interact")), "vehicle:dismount")

        if self.app.settings.show_fps:
            fps_txt = f"{int(round(self.app.fps_now))}/{self.app.settings.fps_limit} FPS · {self.app.frame_ms:.1f}ms"
            fw = cv.size_of(fps_txt, 12)[0] + 14
            fr = pg.Rect(rect.right - fw - 14, hit_rect.bottom + 6, fw, 22)
            self._pill(cv, fr, (14, 18, 24, 190), "good" if self.app.frame_ms < 12 else "warn", 5)
            cv.text(fps_txt, fr.x + 7, fr.y + 3, "good" if self.app.frame_ms < 12 else "warn", 12)

        # Chữ nổi chiến đấu (mất máu, tuyệt kỹ, đỡ đòn) & chữ nhặt đồ bay lên chầm chậm: phóng to -> thu vừa -> tan biến!
        self._draw_float_texts(rect, cv, cam, sx_scale, sy_scale)

        # Tên các NPC hiển thị gọn bên dưới chân (tự tách hàng nếu đứng sát nhau để không chồng chữ)
        if self._visible_npcs and not self.app.modals:
            # Ưu tiên đặt tên NPC đang chọn ở hàng trên cùng sát chân trước
            placed: list[tuple[int, int, int]] = []  # (x0, x1, row)
            base_ny = rect.y + int((GROUND_Y + 5) * sy_scale)
            for ex, e, is_sel, is_hov in sorted(self._visible_npcs, key=lambda t: (0 if t[2] else (1 if t[3] else 2), t[0])):
                nx = rect.x + int((ex - cam) * sx_scale)
                if not (rect.x + 16 <= nx <= rect.right - 16):
                    continue
                n_txt = e.name
                fsz = 12 if is_sel else 11
                nw = cv.size_of(n_txt, fsz, is_sel)[0] + 10
                x0 = max(rect.x + 6, min(rect.right - nw - 6, nx - nw // 2))
                x1 = x0 + nw
                row = 0
                while any(r == row and not (x1 + 4 < px0 or x0 > px1 + 4) for px0, px1, r in placed) and row < 3:
                    row += 1
                placed.append((x0, x1, row))
                ny = base_ny + row * 19
                nr = pg.Rect(x0, ny, nw, 17)
                if is_sel:
                    bcol = "bad" if st.hostile(e) else "item"
                    self._pill(cv, nr, (14, 18, 26, 220), bcol, 5)
                    cv.text(n_txt, nr.x + 5, nr.y + 1, "bad" if st.hostile(e) else "item", fsz, True)
                else:
                    self._pill(cv, nr, (10, 14, 20, 155), "line" if is_hov else None, 4)
                    cv.text(n_txt, nr.x + 5, nr.y + 1, "title" if is_hov else (216, 224, 236), fsz, is_hov)

        # Gợi ý tương tác: với NPC chỉ hiện phím [E] gọn trên đầu (bấm mở popup đối thoại); đồ vật hiện đầy đủ
        if self.nearest is not None and not self.app.modals and not in_fight:
            it = self.nearest
            ix = rect.x + int((it.wx - cam) * sx_scale)
            is_npc = it.kind in ("npc", "dying")
            if is_npc:
                bob = int(math.sin(self.time * 6.0) * 3)
                bw, bh = 28, 26
                bx = max(rect.x + 12, min(rect.right - bw - 12, ix - bw // 2))
                by = max(rect.y + 110 if it.cost > 0 else rect.y + 84,
                         min(rect.bottom - 140, rect.y + int((it.wy - 56) * sy_scale) + bob))
                br = pg.Rect(bx, by, bw, bh)
                self._pill(cv, br, (16, 20, 28, 236), "item", 6)
                ew = cv.size_of("E", 14, True)[0]
                cv.text("E", br.centerx - ew // 2, br.y + 4, "item", 14, True)
                cv.hit(br, it.act, "interact:e")
            else:
                iy = rect.y + int((it.wy - 66) * sy_scale)
                tag = f"[E] {it.label} — {it.name}"
                extra_w = 22 if it.cost > 0 else 0
                bw = cv.size_of(tag, 14, True)[0] + 20 + extra_w
                bx = max(rect.x + 12, min(rect.right - bw - 12, ix - bw // 2))
                by = max(rect.y + 114 if it.cost > 0 else rect.y + 88, min(rect.bottom - 140, iy))
                br = pg.Rect(bx, by, bw, 28)
                self._pill(cv, br, (14, 18, 26, 224), it.accent, 7)
                tx_off = br.x + 10
                if it.cost > 0:
                    cv.surface.blit(self.atlas.icon("coin"), (br.x + 8, br.y + 6))
                    tx_off += 20
                cv.text(tag, tx_off, br.y + 5, "title", 14, True)
                cv.hit(br, it.act, it.label)

            # Ô đồng xu nổi kiểu Kingdom phía trên đối tượng có thể trả tiền trực tiếp bằng [S/↓]!
            if it.cost > 0 and it.pay_act is not None:
                key = (it.kind, id(it.ref) if it.ref is not None else it.name)
                paid_here = self._slot_paid if self._slot_key == key else 0
                rem_need = max(0, it.cost - paid_here)
                sel_d = currency.best_affordable_denom(st.scrap, self.selected_denom) or self.selected_denom
                sel_val = currency.VALUES[sel_d]
                will_change = max(0, paid_here + sel_val - it.cost)
                slot_txt = (
                    f"[S/↓] Thả {currency.TITLES[sel_d]} ({sel_val}Đ)"
                    + (f" → thối {currency.fmt(will_change, True)}" if will_change > 0 else f" · còn {currency.fmt(rem_need, True)}")
                )
                sw_s = cv.size_of(slot_txt, 12, True)[0] + 42
                sr_s = pg.Rect(max(rect.x + 12, min(rect.right - sw_s - 12, br.centerx - sw_s // 2)),
                               br.y - 30, sw_s, 25)
                self._pill(cv, sr_s, (18, 22, 32, 228), "item", 12)
                csp = pg.transform.scale(self.atlas.coin_sprite(sel_d, int(self.time * 6) % 4), (16, 16))
                cv.surface.blit(csp, (sr_s.x + 8, sr_s.y + 4))
                cv.text(slot_txt, sr_s.x + 28, sr_s.y + 4, "item", 12, True)
                cv.hit(sr_s, self.toss_coin, "slot:toss")

        # Banner tên vùng / khu vực trang trọng kiểu Kingdom Two Crowns
        if self.banner_t > 0 and self.banner_text:
            bw = max(cv.size_of(self.banner_text, 22, True)[0], cv.size_of(self.banner_sub, 14)[0]) + 48
            bh = 56 if self.banner_sub else 38
            br = pg.Rect(rect.centerx - bw // 2, rect.y + 88, bw, bh)
            self._pill(cv, br, (12, 16, 24, 210), "item", 9)
            tw1 = cv.size_of(self.banner_text, 22, True)[0]
            cv.text(self.banner_text, br.centerx - tw1 // 2, br.y + 6, "title", 22, True)
            if self.banner_sub:
                tw2 = cv.size_of(self.banner_sub, 14)[0]
                cv.text(self.banner_sub, br.centerx - tw2 // 2, br.y + 33, "item", 14)

        # Đáy màn hình: Thanh giao tranh khi gặp địch HOẶC 1 dòng tin tự mờ giữ sạch mặt nước phản chiếu!
        if in_fight:
            self._draw_combat_bar(rect, cv, st)
        else:
            self._draw_clean_footer(rect, cv)

    def _draw_skill_bar(self, rect, cv, bottom_y: int) -> None:
        """Thanh kỹ năng kiểu League of Legends: [J] Đánh thường (delay), [Q] Xung Kích, [W] Hồi Máu AoE."""
        pg = self.pg
        slots = [
            ("J", "Đánh", self.cfx.atk_cd, self.cfx.atk_cd_max, "item", self.basic_attack, "skill:atk"),
            ("Q", "Xung Kích", self.cfx.q_cd, self.cfx.q_cd_max, "accent", self.cast_skill_q, "skill:q"),
            ("W", "Hồi Máu AoE", self.cfx.w_cd, self.cfx.w_cd_max, "good", self.cast_skill_w, "skill:w"),
        ]
        sw, sh, gap = 110, 38, 8
        total_w = len(slots) * sw + (len(slots) - 1) * gap
        x0 = rect.centerx - total_w // 2
        y0 = bottom_y - sh
        for idx, (hk, name, cd, cd_max, accent, fn, hit_lbl) in enumerate(slots):
            sr = pg.Rect(x0 + idx * (sw + gap), y0, sw, sh)
            ready = cd <= 0.0
            bg = (22, 30, 42, 224) if (ready and cv.hover(sr)) else ((16, 22, 32, 212) if ready else (14, 16, 22, 200))
            self._pill(cv, sr, bg, accent if ready else "line", 7)
            if not ready and cd_max > 0.0:
                frac = max(0.0, min(1.0, cd / cd_max))
                ch = max(2, int(sr.h * frac))
                ov = pg.Surface((sr.w - 2, ch), pg.SRCALPHA)
                ov.fill((8, 10, 16, 150))
                cv.surface.blit(ov, (sr.x + 1, sr.bottom - ch - 1))
            # Phím tắt góc trái
            kr = pg.Rect(sr.x + 5, sr.y + 6, 20, 20)
            self._pill(cv, kr, (30, 38, 52, 230), accent if ready else "line", 4)
            kw = cv.size_of(hk, 12, True)[0]
            cv.text(hk, kr.centerx - kw // 2, kr.y + 2, accent if ready else "muted", 12, True)
            cv.text(name, sr.x + 30, sr.y + 5, "title" if ready else "muted", 11, True)
            sub = "Sẵn sàng" if ready else f"{cd:.1f}s"
            cv.text(sub, sr.x + 30, sr.y + 21, accent if ready else "warn", 10, not ready)
            cv.hit(sr, fn, hit_lbl)

    def _draw_clean_footer(self, rect, cv) -> None:
        """Giữ mặt nước phản chiếu trong trẻo: thanh kỹ năng LoL gọn ở đáy + 1 dòng tin tự ẩn."""
        self._draw_skill_bar(rect, cv, rect.bottom - 24)
        if self._toast_t > 0 and self._toast_text:
            from game.ui.panels import log_color
            msg = self._toast_text if len(self._toast_text) <= 92 else self._toast_text[:91] + "…"
            tw = cv.size_of(msg, 13, True)[0] + 24
            tr = self.pg.Rect(rect.centerx - tw // 2, rect.bottom - 94, tw, 26)
            self._pill(cv, tr, (12, 16, 24, 185), "line", 6)
            cv.text(msg, tr.x + 12, tr.y + 4, log_color(msg), 13, True)
        hint = "A/D đi · Shift chạy · [J] Đánh · [Q] Xung Kích · [W] Hồi Máu AoE · [E] Tương tác · [S/↓] Thả xu · I/T/N/M Menu"
        cv.text(hint, rect.x + 15, rect.bottom - 18, (8, 10, 14), 11)
        cv.text(hint, rect.x + 14, rect.bottom - 19, (180, 194, 210), 11)

    def _draw_combat_bar(self, rect, cv, st) -> None:
        """Thanh chỉ huy giao tranh thời gian thực + thanh kỹ năng LoL ([J]/[Q]/[W]) phía trên."""
        from game.ui import hub
        from game.ui.widgets import Btn
        pg = self.pg
        foes = areas.foes(st)
        if not foes:
            return
        guards = st.companions()
        max_g = st.data.settlements["max_companions"]
        w = min(rect.w - 32, 960)
        h = 92
        r = pg.Rect(rect.centerx - w // 2, rect.bottom - h - 10, w, h)
        self._draw_skill_bar(rect, cv, r.y - 6)
        self._pill(cv, r, (24, 14, 16, 228), "bad", 10)
        e0 = foes[0]
        g_info = f"Hộ vệ: {len(guards)}/{max_g}" if guards else "Chiến đấu trực tiếp ([J]/[Q]/[W])"
        title = f"GIAO TRANH THỜI GIAN THỰC · {len(foes)} kẻ địch · {g_info} · {e0.name} ({e0.character.health}/{e0.character.health_max} HP)"
        cv.text(title, r.x + 16, r.y + 9, "title", 14, True)

        btns = [
            Btn("Ra lệnh hộ vệ đánh", self.app.act(lambda e=e0: areas.command_attack(st, e)),
                bool(guards), "" if guards else "Cần thuê hộ vệ", kind="danger" if guards else ""),
        ]
        if hub.can_talk(st, e0):
            btns.append(Btn("Thuyết phục", lambda e=e0: self._run_interaction(self.app.act(lambda: hub.do_talk(self.app, e)))))
        btns += [
            Btn("Thủ thế, chờ một lượt", self.app.act(lambda: st.command("wait"))),
            Btn(f"Đoàn hộ vệ ({len(guards)})", lambda: self.app.go("camp", tab="team")),
            Btn("Bỏ chạy sang khu khác", lambda: self._flee_clean(st)),
        ]
        bx = r.x + 16
        by = r.y + 40
        for b in btns:
            bw = b.width(cv)
            if bx + bw > r.right - 12:
                break
            b.draw(cv, bx, by, bw, 32)
            bx += bw + 8

    def _flee_clean(self, st) -> None:
        from game.ui import hub
        self._explicit_area_change = True
        self.app.act(lambda: hub._flee(st))()
