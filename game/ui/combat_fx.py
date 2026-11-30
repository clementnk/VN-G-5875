"""Hệ thống hiệu ứng & hoạt họa chiến đấu thời gian thực (Kingdom Two Crowns + kỹ năng kiểu LoL).

- Hoạt họa lao tới chém/bắn (`lunge_x`), giật lùi khi trúng đòn (`knock_x`), chớp sáng trúng đòn (`hit_flash`).
- Hoạt họa gục ngã đầy cảm xúc khi rơi vào trạng thái hấp hối (`fall_t`: khụy gối -> đổ gục -> vòng nhịp tim).
- Hạt tia lửa, máu, đốm hào quang hồi máu diện rộng `[W]` và sóng xung kích `[Q]`.
- Quản lý hồi chiêu kiểu League of Legends: Đánh thường có delay `[J]`, `[Q]` Xung kích, `[W]` Hồi máu đồng đội AoE.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from game.ui.pixel_sprites import PAL


@dataclass
class ActorAnim:
    lunge_x: float = 0.0
    knock_x: float = 0.0
    hit_flash: float = 0.0
    attack_t: float = 0.0
    attack_dur: float = 0.62   # tổng thời lượng đòn chém để ánh xạ đủ 4 nhịp Total War
    parry_t: float = 0.0       # hoạt họa đỡ đòn / gạt kiếm khi đối thủ đánh hụt
    stagger_t: float = 0.0     # hoạt họa giật lùi khi trúng đòn
    duel_target_id: int = 0    # đối thủ đang giao đấu trực diện
    duel_face: int = 0         # hướng mặt giao đấu (-1 / 1)
    fall_t: float = 0.0        # 0..1: quá trình khụy gối & gục ngã khi hấp hối
    was_dying: bool = False
    react_pose: str = ""       # "greet" | "cheer" | "startle"
    react_t: float = 0.0


@dataclass
class CombatParticle:
    wx: float
    wy: float
    vx: float
    vy: float
    life: float
    max_life: float
    color: tuple[int, int, int]
    size: int = 2
    gravity: float = 190.0


@dataclass
class Shockwave:
    wx: float
    wy: float
    radius: float
    max_radius: float
    life: float
    max_life: float
    color: tuple[int, int, int]
    kind: str = "heal"         # "heal" | "slash" | "collapse"
    facing: int = 1


class CombatFX:
    """Bộ điều khiển hoạt họa giao tranh thời gian thực & hồi chiêu kỹ năng người chơi."""

    def __init__(self, seed: int = 1945):
        self._rng = random.Random(seed)
        self.anims: dict[int, ActorAnim] = {}
        self.particles: list[CombatParticle] = []
        self.waves: list[Shockwave] = []
        self.hitstop_t: float = 0.0
        # Hồi chiêu kiểu League of Legends
        self.atk_cd: float = 0.0
        self.atk_cd_max: float = 0.85
        self.q_cd: float = 0.0
        self.q_cd_max: float = 3.5
        self.w_cd: float = 0.0
        self.w_cd_max: float = 8.0
        # Nhịp giao tranh thời gian thực giữa hộ vệ & kẻ địch (chậm rãi kiểu Total War để dễ quan sát & phản ứng)
        self.rt_clash_cd: float = 1.35
        self._flash_cache: dict[tuple[int, tuple[int, int, int]], object] = {}

    def reset(self) -> None:
        self.anims.clear()
        self.particles.clear()
        self.waves.clear()
        self.hitstop_t = 0.0
        self.atk_cd = 0.0
        self.q_cd = 0.0
        self.w_cd = 0.0
        self.rt_clash_cd = 1.35

    def get(self, actor_id: int) -> ActorAnim:
        a = self.anims.get(actor_id)
        if a is None:
            a = ActorAnim()
            self.anims[actor_id] = a
        return a

    def set_reaction(self, actor_id: int, pose: str, duration: float = 0.9) -> None:
        """Kích hoạt hoạt họa phản ứng với môi trường / sự kiện (`greet`, `cheer`, `startle`)."""
        a = self.get(actor_id)
        a.react_pose = pose
        a.react_t = max(a.react_t, duration)

    def trigger_attack(self, src_id: int, dst_id: int, sx: float, tx: float,
                       hit: bool, damage: int, killed: bool, dying: bool, ground_y: int) -> None:
        direction = 1.0 if tx >= sx else -1.0
        sa = self.get(src_id)
        sa.attack_dur = 0.62
        sa.attack_t = 0.62
        sa.lunge_x = direction * 15.0
        sa.duel_target_id = dst_id
        sa.duel_face = int(direction)

        ta = self.get(dst_id)
        ta.duel_target_id = src_id
        ta.duel_face = -int(direction)

        # Vệt chém / chạm vũ khí giữa người đánh và người bị đánh để thấy rõ ai đang đánh ai
        mid_x = sx + (tx - sx) * 0.62 if abs(tx - sx) <= 72.0 else tx - direction * 10.0
        if not hit:
            # Đỡ đòn / gạt kiếm kiểu Total War: đối thủ giơ vũ khí đỡ + tia lửa thép tóe ra giữa hai người!
            ta.parry_t = 0.50
            ta.knock_x = direction * 4.0
            self.waves.append(Shockwave(
                mid_x, ground_y - 22.0, 3.0, 20.0, 0.34, 0.34, (255, 244, 178), kind="parry", facing=int(direction),
            ))
            for _ in range(9):
                ang = self._rng.uniform(-2.8, -0.3)
                spd = self._rng.uniform(42.0, 105.0)
                self.particles.append(CombatParticle(
                    mid_x, ground_y - self._rng.uniform(16.0, 28.0),
                    math.cos(ang) * spd, math.sin(ang) * spd - 12.0,
                    self._rng.uniform(0.22, 0.45), 0.45,
                    self._rng.choice((PAL["white"], PAL["gold_h"], (255, 224, 130))),
                    size=1, gravity=220.0,
                ))
            return

        ta.stagger_t = 0.46
        ta.hit_flash = 0.24
        ta.knock_x = direction * (13.5 if damage >= 2 or killed else 8.5)
        self.waves.append(Shockwave(
            mid_x, ground_y - 21.0, 4.0, 24.0, 0.32, 0.32,
            PAL["gold_h"] if damage >= 2 else PAL["white"], kind="melee_clash", facing=int(direction),
        ))

        # Tia lửa va chạm & vệt máu sống động
        n_sparks = 14 if (killed or damage >= 2) else 9
        for _ in range(n_sparks):
            ang = self._rng.uniform(-2.6, -0.5)
            spd = self._rng.uniform(35.0, 115.0)
            vx = direction * abs(math.cos(ang)) * spd + self._rng.uniform(-25.0, 25.0)
            vy = math.sin(ang) * spd - 20.0
            col = self._rng.choice((PAL["gold_h"], PAL["white"], PAL["crimson_h"], (255, 168, 72)))
            self.particles.append(CombatParticle(
                tx, ground_y - self._rng.uniform(14.0, 28.0),
                vx, vy, self._rng.uniform(0.26, 0.56), 0.56, col,
                size=2 if damage >= 2 else 1, gravity=240.0,
            ))

        if killed or dying:
            ta.was_dying = True
            if ta.fall_t <= 0.0:
                ta.fall_t = 0.01
            self.hitstop_t = max(self.hitstop_t, 0.065)
            self.waves.append(Shockwave(
                tx, ground_y - 10.0, 4.0, 34.0, 0.55, 0.55, PAL["crimson_h"], kind="collapse",
            ))
            # Hạt tro/tàn lửa trầm buồn bay lên khi nhân vật gục ngã
            for _ in range(10):
                self.particles.append(CombatParticle(
                    tx + self._rng.uniform(-10.0, 10.0), ground_y - self._rng.uniform(4.0, 18.0),
                    self._rng.uniform(-14.0, 14.0), self._rng.uniform(-42.0, -16.0),
                    self._rng.uniform(0.65, 1.15), 1.15,
                    self._rng.choice((PAL["crimson_h"], (255, 196, 118), (220, 120, 120))),
                    size=2, gravity=-12.0,
                ))

    def spawn_q_slash(self, wx: float, facing: int, ground_y: int) -> None:
        """Hiệu ứng sóng xung kích chém rộng [Q] kiểu LoL."""
        self.waves.append(Shockwave(
            wx + facing * 16.0, ground_y - 20.0, 8.0, 92.0, 0.36, 0.36, (132, 238, 255), kind="slash", facing=facing,
        ))
        self.waves.append(Shockwave(
            wx + facing * 12.0, ground_y - 20.0, 6.0, 74.0, 0.30, 0.30, PAL["gold_h"], kind="slash", facing=facing,
        ))
        for _ in range(16):
            spd = self._rng.uniform(70.0, 185.0)
            self.particles.append(CombatParticle(
                wx + facing * self._rng.uniform(6.0, 22.0), ground_y - self._rng.uniform(10.0, 32.0),
                facing * spd, self._rng.uniform(-35.0, 25.0),
                self._rng.uniform(0.22, 0.44), 0.44,
                self._rng.choice(((148, 242, 255), PAL["gold_h"], PAL["white"])),
                size=2, gravity=40.0,
            ))

    def spawn_heal_aoe(self, wx: float, ally_xs: list[float], ground_y: int) -> None:
        """Hiệu ứng hào quang hồi máu đồng đội diện rộng [W]."""
        self.waves.append(Shockwave(
            wx, ground_y - 4.0, 10.0, 165.0, 0.72, 0.72, (92, 238, 148), kind="heal",
        ))
        self.waves.append(Shockwave(
            wx, ground_y - 4.0, 4.0, 125.0, 0.56, 0.56, PAL["gold_h"], kind="heal",
        ))
        targets = ally_xs or [wx]
        for ax in targets:
            for _ in range(9):
                self.particles.append(CombatParticle(
                    ax + self._rng.uniform(-12.0, 12.0), ground_y - self._rng.uniform(2.0, 18.0),
                    self._rng.uniform(-12.0, 12.0), self._rng.uniform(-58.0, -24.0),
                    self._rng.uniform(0.55, 1.05), 1.05,
                    self._rng.choice(((106, 244, 158), (192, 255, 206), PAL["gold_h"])),
                    size=2, gravity=-18.0,
                ))

    def update(self, dt: float, dying_ids: set[int]) -> float:
        """Cập nhật hồi chiêu, hoạt họa nhân vật và hạt hiệu ứng; trả về dt hiệu dụng sau hit-stop."""
        if self.atk_cd > 0.0:
            self.atk_cd = max(0.0, self.atk_cd - dt)
        if self.q_cd > 0.0:
            self.q_cd = max(0.0, self.q_cd - dt)
        if self.w_cd > 0.0:
            self.w_cd = max(0.0, self.w_cd - dt)

        eff_dt = dt
        if self.hitstop_t > 0.0:
            self.hitstop_t = max(0.0, self.hitstop_t - dt)
            eff_dt = dt * 0.25

        for aid in dying_ids:
            a = self.get(aid)
            if not a.was_dying:
                a.was_dying = True
                a.fall_t = max(a.fall_t, 0.01)

        decay = max(0.0, 1.0 - min(1.0, eff_dt * 5.2))
        for aid, a in list(self.anims.items()):
            a.lunge_x *= decay
            a.knock_x *= decay
            if abs(a.lunge_x) < 0.2:
                a.lunge_x = 0.0
            if abs(a.knock_x) < 0.2:
                a.knock_x = 0.0
            if a.hit_flash > 0.0:
                a.hit_flash = max(0.0, a.hit_flash - dt)
            if a.attack_t > 0.0:
                a.attack_t = max(0.0, a.attack_t - eff_dt)
            if a.parry_t > 0.0:
                a.parry_t = max(0.0, a.parry_t - eff_dt)
            if a.stagger_t > 0.0:
                a.stagger_t = max(0.0, a.stagger_t - eff_dt)
            if a.react_t > 0.0:
                a.react_t = max(0.0, a.react_t - dt)
                if a.react_t <= 0.0:
                    a.react_pose = ""
            if aid in dying_ids:
                a.fall_t = min(1.0, a.fall_t + dt * 1.15)
            elif a.was_dying and a.fall_t > 0.0:
                a.fall_t = max(0.0, a.fall_t - dt * 2.5)
                if a.fall_t == 0.0:
                    a.was_dying = False

        if self.particles:
            nxt_p: list[CombatParticle] = []
            for p in self.particles:
                rem = p.life - eff_dt
                if rem > 0.0:
                    p.life = rem
                    p.vy += p.gravity * eff_dt
                    p.wx += p.vx * eff_dt
                    p.wy += p.vy * eff_dt
                    nxt_p.append(p)
            self.particles = nxt_p

        if self.waves:
            nxt_w: list[Shockwave] = []
            for w in self.waves:
                rem = w.life - eff_dt
                if rem > 0.0:
                    w.life = rem
                    u = 1.0 - rem / max(0.01, w.max_life)
                    w.radius = w.max_radius * (1.0 - (1.0 - u) * (1.0 - u))
                    nxt_w.append(w)
            self.waves = nxt_w

        return eff_dt

    def flash_sprite(self, pg, sp, color: tuple[int, int, int] = (255, 240, 230)):
        key = (id(sp), color)
        cached = self._flash_cache.get(key)
        if cached is not None:
            return cached
        mask = pg.mask.from_surface(sp)
        fl = mask.to_surface(setcolor=(*color, 210), unsetcolor=(0, 0, 0, 0))
        if len(self._flash_cache) > 128:
            self._flash_cache.clear()
        self._flash_cache[key] = fl
        return fl

    def draw_world_fx(self, pg, sc, cam: float, ground_y: int, vw: int, vh: int) -> None:
        """Vẽ sóng hồi máu [W], sóng xung kích [Q], vòng hấp hối & toàn bộ hạt chiến đấu lên scene."""
        for w in self.waves:
            sx = int(w.wx - cam)
            sy = int(w.wy)
            frac = max(0.0, min(1.0, w.life / max(0.01, w.max_life)))
            rad = max(2, int(w.radius))
            if w.kind == "heal":
                # Vòng hồi máu diện rộng trải trên mặt đất + vầng sáng đứng
                rx = rad
                ry = max(4, int(rad * 0.22))
                ring = pg.Surface((rx * 2 + 4, ry * 2 + 4), pg.SRCALPHA)
                pg.draw.ellipse(ring, (*w.color, int(55 * frac)), (2, 2, rx * 2, ry * 2))
                pg.draw.ellipse(ring, (*w.color, int(225 * frac)), (2, 2, rx * 2, ry * 2), 2)
                sc.blit(ring, (sx - rx - 2, sy - ry - 2))
                # Vầng sáng vòm mềm phía trên
                dome_r = max(4, int(rad * 0.55))
                dome = pg.Surface((dome_r * 2 + 4, dome_r + 4), pg.SRCALPHA)
                pg.draw.arc(dome, (*w.color, int(150 * frac)), (2, 2, dome_r * 2, dome_r * 2), 0.0, math.pi, 2)
                sc.blit(dome, (sx - dome_r - 2, sy - dome_r - 2))
            elif w.kind == "slash":
                # Lưỡi sóng xung kích lưỡi liềm quét về phía trước
                cx = sx + int(w.facing * rad * 0.65)
                arc_s = pg.Surface((32, 36), pg.SRCALPHA)
                start_a = -1.15 if w.facing > 0 else math.pi - 1.15
                end_a = 1.15 if w.facing > 0 else math.pi + 1.15
                pg.draw.arc(arc_s, (*w.color, int(240 * frac)), (2, 2, 28, 32), start_a, end_a, 3)
                pg.draw.arc(arc_s, (*PAL["white"], int(200 * frac)), (5, 5, 22, 26), start_a, end_a, 1)
                sc.blit(arc_s, (cx - 16, sy - 18))
            elif w.kind == "melee_clash":
                # Vệt chém cận chiến uốn cong hướng về phía đối thủ
                arc_s = pg.Surface((26, 28), pg.SRCALPHA)
                start_a = -1.1 if w.facing > 0 else math.pi - 1.1
                end_a = 1.1 if w.facing > 0 else math.pi + 1.1
                pg.draw.arc(arc_s, (*w.color, int(235 * frac)), (2, 2, 22, 24), start_a, end_a, 2)
                pg.draw.arc(arc_s, (*PAL["white"], int(190 * frac)), (4, 4, 18, 20), start_a, end_a, 1)
                sc.blit(arc_s, (sx - 13, sy - 14))
            elif w.kind == "parry":
                # Tia chữ X thép chạm nhau sáng chói khi đỡ đòn kiểu Total War
                arm = max(3, int(rad * 0.55))
                col_a = (*w.color, int(245 * frac))
                ps = pg.Surface((arm * 2 + 6, arm * 2 + 6), pg.SRCALPHA)
                cxy = arm + 3
                pg.draw.line(ps, col_a, (cxy - arm, cxy - arm), (cxy + arm, cxy + arm), 2)
                pg.draw.line(ps, col_a, (cxy - arm, cxy + arm), (cxy + arm, cxy - arm), 2)
                pg.draw.circle(ps, (*PAL["white"], int(220 * frac)), (cxy, cxy), max(2, arm // 3))
                sc.blit(ps, (sx - cxy, sy - cxy))
            else:  # collapse
                ring = pg.Surface((rad * 2 + 4, max(8, rad // 2 + 4)), pg.SRCALPHA)
                rh = max(4, rad // 2)
                pg.draw.ellipse(ring, (*w.color, int(175 * frac)), (2, 2, rad * 2, rh), 1)
                sc.blit(ring, (sx - rad - 2, sy - rh // 2 - 2))

        for p in self.particles:
            px = int(p.wx - cam)
            py = int(p.wy)
            if 0 <= px < vw and 0 <= py < vh:
                r = p.size if p.life > p.max_life * 0.35 else 1
                pg.draw.rect(sc, p.color, (px, py, r, r))
