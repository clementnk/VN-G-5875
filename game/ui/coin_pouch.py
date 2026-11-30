"""Túi tiền vật lý phong cách Kingdom Two Crowns cho 4 mệnh giá (Đồng · Bạc · Vàng · Kim cương).

- Mỗi đồng xu / viên kim cương bên trong túi là một vật thể 2D có trọng lực, nảy nhẹ và va chạm
  với thành túi da lẫn các đồng xu khác đang nằm bên trong.
- Khi người chơi nhận tiền: số đồng xu tương ứng mệnh giá rơi từ miệng túi mở xuống và xếp chồng
  cùng các đồng xu đang có bên trong.
- Khi người chơi tiêu tiền: đúng loại đồng xu (hoặc kim cương) với số lượng tương ứng bật bay ra
  khỏi miệng túi theo quỹ đạo parabol.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from game import currency
from game.ui.pixel_sprites import PAL

PW, PH = 84, 92
CX, CY = 42.0, 58.0          # Tâm khoang bụng túi
RX, RY = 27.5, 25.5          # Bán kính trong khoang bụng túi
NECK_Y = 23.0                # Cao độ cổ túi thắt dây
MOUTH_HALF_W = 11.5          # Nửa bề rộng miệng túi

GRAVITY = 520.0
OUT_GRAVITY = 420.0
DEPTH_LAYERS = 3             # 3 lớp chiều sâu (sau · giữa · trước) giúp xếp chồng nhiều xu không tràn túi
MAX_PER_LAYER = 18
MAX_VISIBLE = DEPTH_LAYERS * MAX_PER_LAYER  # 54 đồng xu/kim cương vật lý cùng lúc (tổng tiền thực tế không giới hạn)
MAX_BURST = 24

COIN_RADIUS: dict[str, float] = {
    "copper": 5.8,
    "silver": 6.0,
    "gold": 6.2,
    "diamond": 6.6,
}


@dataclass
class PouchCoin:
    denom: str
    x: float
    y: float
    vx: float
    vy: float
    radius: float
    spin: float = 0.0
    spin_vel: float = 0.0
    state: str = "inside"    # "falling_in" | "inside" | "flying_out"
    delay: float = 0.0
    life: float = 0.0
    layer: int = 2           # 0 = lớp sâu, 1 = lớp giữa, 2 = lớp trước (sáng nhất)


def _capped_tokens(scrap: int, limit: int = MAX_VISIBLE) -> list[str]:
    """Chuyển tổng tiền thành danh sách đồng xu hiển thị trong túi (ưu tiên mệnh giá lớn nếu quá đông)."""
    parts = currency.breakdown(scrap)
    tokens: list[str] = []
    for denom in currency.DESC_DENOMS:
        cnt = parts[denom]
        if cnt <= 0:
            continue
        room = limit - len(tokens)
        if room <= 0:
            break
        tokens.extend([denom] * min(cnt, room))
    return tokens


class CoinPouchPhysics:
    """Mô phỏng túi tiền mở miệng kiểu Kingdom Two Crowns với vật lý va chạm đồng xu thực."""

    def __init__(self, seed: int = 1858):
        self._rng = random.Random(seed)
        self.coins: list[PouchCoin] = []
        self.bounce: float = 0.0
        self.flash: float = 0.0
        self.total_scrap: int = 0
        self._time: float = 0.0
        self._back_surf = None
        self._front_surf = None
        self._coin_cache: dict[tuple[str, int, int], object] = {}

    def _pick_layer(self) -> int:
        """Chọn lớp chiều sâu ít đông nhất (ưu tiên lớp trước khi túi còn thưa)."""
        counts = [0] * DEPTH_LAYERS
        for c in self.coins:
            if c.state in ("inside", "falling_in") and 0 <= c.layer < DEPTH_LAYERS:
                counts[c.layer] += 1
        if counts[2] < 10:
            return 2
        # Chọn lớp có ít xu nhất; nếu bằng nhau ưu tiên lớp trước (2 -> 1 -> 0)
        return min((2, 1, 0), key=lambda l: (counts[l], -l))

    # --- truy vấn nhanh (phục vụ HUD & kiểm thử) -------------------------------------------

    @property
    def inside_coins(self) -> list[PouchCoin]:
        return [c for c in self.coins if c.state == "inside"]

    @property
    def falling_coins(self) -> list[PouchCoin]:
        return [c for c in self.coins if c.state == "falling_in"]

    @property
    def flying_out_coins(self) -> list[PouchCoin]:
        return [c for c in self.coins if c.state == "flying_out"]

    # --- đồng bộ số tiền & sinh hiệu ứng rơi vào / bay ra ----------------------------------

    def reset(self, scrap: int) -> None:
        self.coins.clear()
        self.bounce = 0.0
        self.flash = 0.0
        self.total_scrap = max(0, int(scrap))
        tokens = _capped_tokens(self.total_scrap, MAX_VISIBLE)
        # Đặt sẵn từ đáy túi lên (mệnh giá thấp ở dưới, vàng/kim cương nổi bật phía trên)
        ordered = list(reversed(tokens))
        use_multi = len(ordered) > 12
        for i, denom in enumerate(ordered):
            r = COIN_RADIUS.get(denom, 6.0)
            layer = (i % DEPTH_LAYERS) if use_multi else 2
            idx_in_layer = (i // DEPTH_LAYERS) if use_multi else i
            col = (idx_in_layer % 5) - 2.0
            row = idx_in_layer // 5
            x = CX + col * 9.5 + self._rng.uniform(-2.5, 2.5)
            y = (CY + RY - r - 2.0) - row * 8.5 + self._rng.uniform(-1.5, 1.5)
            self.coins.append(PouchCoin(
                denom=denom,
                x=max(CX - RX + r, min(CX + RX - r, x)),
                y=max(NECK_Y + r + 2.0, min(CY + RY - r, y)),
                vx=0.0,
                vy=0.0,
                radius=r,
                spin=self._rng.uniform(0.0, 6.28),
                state="inside",
                layer=layer,
            ))
        # Cho ổn định nhanh vài nhịp để các đồng xu xếp tự nhiên sát đáy túi
        for _ in range(26):
            self._step_physics(0.016)
        for c in self.coins:
            c.vx = 0.0
            c.vy = 0.0

    def drop_coin(self, denom: str, delay: float = 0.0) -> None:
        """Thả 1 đồng xu / kim cương rơi từ phía trên miệng túi vào trong túi."""
        if denom not in COIN_RADIUS:
            denom = "copper"
        r = COIN_RADIUS[denom]
        layer = self._pick_layer()
        self.coins.append(PouchCoin(
            denom=denom,
            x=CX + self._rng.uniform(-7.0, 7.0),
            y=-6.0 - self._rng.uniform(0.0, 6.0),
            vx=self._rng.uniform(-18.0, 18.0),
            vy=self._rng.uniform(55.0, 95.0),
            radius=r,
            spin=self._rng.uniform(0.0, 6.28),
            spin_vel=self._rng.uniform(-9.0, 9.0),
            state="falling_in",
            delay=max(0.0, delay),
            layer=layer,
        ))
        self._trim_excess()

    def receive_amount(self, amount: int, new_total: int, tokens: list[str] | None = None) -> list[str]:
        """Nhận tiền: thả đúng các đồng xu tương ứng mệnh giá rơi vào túi."""
        self.total_scrap = max(0, int(new_total))
        toks = list(tokens) if tokens is not None else currency.coin_tokens(max(0, int(amount)), max_coins=MAX_BURST)
        if not toks and amount > 0:
            toks = ["copper"]
        for i, denom in enumerate(toks):
            self.drop_coin(denom, delay=i * 0.045)
        self.bounce = max(self.bounce, 0.34)
        self.flash = max(self.flash, 0.58)
        return toks

    def spend_amount(self, amount: int, new_total: int, tokens: list[str] | None = None) -> list[str]:
        """Tiêu tiền: phóng đúng các đồng xu / kim cương tương ứng bay ra khỏi miệng túi."""
        self.total_scrap = max(0, int(new_total))
        toks = list(tokens) if tokens is not None else currency.coin_tokens(max(0, int(amount)), max_coins=MAX_BURST)
        if not toks and amount > 0:
            toks = ["copper"]

        broke_denom = False
        for i, denom in enumerate(toks):
            r = COIN_RADIUS.get(denom, 6.4)
            # Tìm đồng xu cùng mệnh giá nằm lớp trước & cao nhất trong túi để rút ra bay đi
            candidates = [c for c in self.coins if c.state == "inside" and c.denom == denom]
            if candidates:
                coin = min(candidates, key=lambda c: (-c.layer, c.y))
            else:
                # Nếu phải đổi từ mệnh giá lớn hơn (vd đang cầm 1 Vàng, tiêu 1 Bạc) -> sinh xu bay ra và đồng bộ lại túi
                broke_denom = True
                coin = PouchCoin(
                    denom=denom,
                    x=CX + self._rng.uniform(-6.0, 6.0),
                    y=NECK_Y + 10.0,
                    vx=0.0,
                    vy=0.0,
                    radius=r,
                )
                self.coins.append(coin)

            coin.state = "flying_out"
            coin.delay = i * 0.045
            coin.life = 0.0
            coin.vx = self._rng.uniform(-135.0, -55.0)
            coin.vy = self._rng.uniform(-230.0, -165.0)
            coin.spin_vel = self._rng.uniform(-16.0, -9.0)

        # Nếu phải đổi tiền lẻ hoặc túi còn dư đồng xu không khớp tổng mới, đồng bộ gọn các đồng bên trong
        if broke_denom or self.total_scrap == 0:
            self._reconcile_inside(self.total_scrap)
        else:
            # Kiểm tra nhanh nếu tổng số xu trong túi chênh quá nhiều với mệnh giá thực thì đồng bộ
            in_cnt = sum(1 for c in self.coins if c.state in ("inside", "falling_in"))
            target_cnt = len(_capped_tokens(self.total_scrap, MAX_VISIBLE))
            if abs(in_cnt - target_cnt) > 6:
                self._reconcile_inside(self.total_scrap)

        self.bounce = max(self.bounce, 0.30)
        return toks

    def _reconcile_inside(self, target_scrap: int) -> None:
        """Đồng bộ lại các đồng xu đang nằm yên trong túi cho khớp mệnh giá thực tế (giữ nguyên xu đang bay ra)."""
        flying = [c for c in self.coins if c.state == "flying_out"]
        falling = [c for c in self.coins if c.state == "falling_in"]
        inside = [c for c in self.coins if c.state == "inside"]

        desired = _capped_tokens(max(0, int(target_scrap)), MAX_VISIBLE)
        # Trừ đi các đồng đang rơi vào để không bị trùng
        want_counts: dict[str, int] = {}
        for d in desired:
            want_counts[d] = want_counts.get(d, 0) + 1
        for c in falling:
            if want_counts.get(c.denom, 0) > 0:
                want_counts[c.denom] -= 1

        kept: list[PouchCoin] = []
        # Giữ lại các đồng đã nằm ổn định có mệnh giá khớp
        for c in inside:
            if want_counts.get(c.denom, 0) > 0:
                want_counts[c.denom] -= 1
                kept.append(c)

        # Bổ sung các đồng mới (vd tiền lẻ sinh ra sau khi xé 1 đồng lớn) ngay bên trong túi
        layer_counts = [0] * DEPTH_LAYERS
        for c in kept + falling:
            if 0 <= c.layer < DEPTH_LAYERS:
                layer_counts[c.layer] += 1
        for denom in currency.DESC_DENOMS:
            for _ in range(want_counts.get(denom, 0)):
                r = COIN_RADIUS.get(denom, 6.0)
                lv = 2 if layer_counts[2] < 10 else min((2, 1, 0), key=lambda l: (layer_counts[l], -l))
                layer_counts[lv] += 1
                kept.append(PouchCoin(
                    denom=denom,
                    x=CX + self._rng.uniform(-14.0, 14.0),
                    y=CY + self._rng.uniform(-6.0, 14.0),
                    vx=self._rng.uniform(-22.0, 22.0),
                    vy=self._rng.uniform(-25.0, 10.0),
                    radius=r,
                    spin=self._rng.uniform(0.0, 6.28),
                    state="inside",
                    layer=lv,
                ))
        self.coins = kept + falling + flying

    def _trim_excess(self) -> None:
        inside = [c for c in self.coins if c.state == "inside"]
        falling = [c for c in self.coins if c.state == "falling_in"]
        overflow = (len(inside) + len(falling)) - MAX_VISIBLE
        if overflow <= 0:
            return
        # Ưu tiên bỏ bớt đồng mệnh giá thấp nằm sâu nhất ở đáy túi để luôn mượt 60 FPS
        rank = {"copper": 0, "silver": 1, "gold": 2, "diamond": 3}
        removable = sorted(inside, key=lambda c: (rank.get(c.denom, 0), -c.y))
        to_drop = set(id(c) for c in removable[:overflow])
        self.coins = [c for c in self.coins if id(c) not in to_drop]

    def nudge(self, ix: float = 0.0, iy: float = 0.0) -> None:
        """Tạo rung chấn nhẹ lên các đồng xu trong túi khi túi nảy."""
        for c in self.coins:
            if c.state == "inside":
                c.vx += ix + self._rng.uniform(-8.0, 8.0)
                c.vy += iy

    # --- bước mô phỏng vật lý 2D ------------------------------------------------------------

    def update(self, dt: float) -> None:
        self._time += dt
        if self.bounce > 0.0:
            self.bounce = max(0.0, self.bounce - dt)
        if self.flash > 0.0:
            self.flash = max(0.0, self.flash - dt)
        if not self.coins:
            return
        # Chia nhỏ bước thời gian nếu dt lớn để va chạm luôn ổn định
        rem = min(dt, 0.1)
        while rem > 0.0:
            step = min(rem, 0.02)
            self._step_physics(step)
            rem -= step

    def _step_physics(self, dt: float) -> None:
        alive: list[PouchCoin] = []
        inside: list[PouchCoin] = []

        for c in self.coins:
            if c.delay > 0.0:
                c.delay = max(0.0, c.delay - dt)
                alive.append(c)
                continue

            if c.state == "falling_in":
                c.vy += GRAVITY * dt
                c.x += c.vx * dt
                c.y += c.vy * dt
                c.spin += c.spin_vel * dt
                # Hút nhẹ vào miệng túi khi rơi xuống
                if c.y < NECK_Y + 6.0:
                    c.x += (CX - c.x) * min(1.0, dt * 4.5)
                    c.x = max(CX - MOUTH_HALF_W + 2.0, min(CX + MOUTH_HALF_W - 2.0, c.x))
                if c.y >= NECK_Y + 6.0:
                    c.state = "inside"
                    self.bounce = max(self.bounce, 0.18)
                    self.flash = max(self.flash, 0.25)
                    inside.append(c)
                alive.append(c)

            elif c.state == "inside":
                c.vy += GRAVITY * dt
                c.vx *= max(0.0, 1.0 - 1.8 * dt)
                c.vy *= max(0.0, 1.0 - 0.5 * dt)
                c.x += c.vx * dt
                c.y += c.vy * dt
                if abs(c.vx) > 6.0 or abs(c.vy) > 6.0:
                    c.spin += (c.vx * 0.08) * dt
                self._constrain_to_pouch(c)
                inside.append(c)
                alive.append(c)

            elif c.state == "flying_out":
                c.life += dt
                c.vy += OUT_GRAVITY * dt
                c.x += c.vx * dt
                c.y += c.vy * dt
                c.spin += c.spin_vel * dt
                if c.life < 0.72 and c.x > -180.0 and c.y < PH + 140.0:
                    alive.append(c)

        # Giải va chạm theo từng lớp chiều sâu (0, 1, 2) để xếp được số lượng lớn mà không bao giờ tràn túi!
        if len(inside) > 1:
            by_layer: list[list[PouchCoin]] = [[] for _ in range(DEPTH_LAYERS)]
            for c in inside:
                by_layer[max(0, min(DEPTH_LAYERS - 1, c.layer))].append(c)

            for group in by_layer:
                gn = len(group)
                if gn <= 1:
                    continue
                # Nén khoảng cách va chạm mượt khi lớp dày để các đồng xu gối nhẹ lên nhau như túi thật
                pack = 0.94 if gn <= 10 else (0.82 if gn <= 14 else 0.72)
                for _ in range(3):
                    for i in range(gn):
                        a = group[i]
                        for j in range(i + 1, gn):
                            b = group[j]
                            dx = b.x - a.x
                            dy = b.y - a.y
                            min_d = (a.radius + b.radius) * pack
                            d2 = dx * dx + dy * dy
                            if d2 < min_d * min_d:
                                if d2 < 1e-6:
                                    nx, ny, dist = 1.0, 0.0, 0.0
                                else:
                                    dist = math.sqrt(d2)
                                    nx, ny = dx / dist, dy / dist
                                overlap = (min_d - dist) * 0.5
                                a.x -= nx * overlap
                                a.y -= ny * overlap
                                b.x += nx * overlap
                                b.y += ny * overlap

                                rvx = b.vx - a.vx
                                rvy = b.vy - a.vy
                                vn = rvx * nx + rvy * ny
                                if vn < 0.0:
                                    imp = -(1.0 + 0.20) * vn * 0.5
                                    a.vx -= imp * nx
                                    a.vy -= imp * ny
                                    b.vx += imp * nx
                                    b.vy += imp * ny
                                    tx, ty = -ny, nx
                                    vt = rvx * tx + rvy * ty
                                    fric = vt * 0.16
                                    a.vx += fric * tx
                                    a.vy += fric * ty
                                    b.vx -= fric * tx
                                    b.vy -= fric * ty
                    for c in group:
                        self._constrain_to_pouch(c)

        # Khử rung vi mô khi đồng xu đã yên vị
        for c in inside:
            if abs(c.vx) < 3.5 and abs(c.vy) < 3.5:
                c.vx *= 0.5
                c.vy *= 0.5

        self.coins = alive

    def _constrain_to_pouch(self, c: PouchCoin) -> None:
        """Khóa chặt mọi đồng xu nằm bên trong khoang bầu dục dưới cổ túi — tuyệt đối không tràn ra ngoài."""
        r = c.radius
        min_y = NECK_Y + r + 1.5
        if c.y < min_y:
            c.y = min_y
            if c.vy < 0.0:
                c.vy = -c.vy * 0.15

        # Bụng túi hình bầu dục mềm kiểu Kingdom Two Crowns
        erx = max(6.0, RX - r)
        ery = max(6.0, RY - r)
        dx = (c.x - CX) / erx
        dy = (c.y - CY) / ery
        d2 = dx * dx + dy * dy
        if d2 > 1.0:
            dist = math.sqrt(d2)
            c.x = CX + (dx / dist) * erx
            c.y = max(min_y, CY + (dy / dist) * ery)
            nx = (c.x - CX) / (erx * erx)
            ny = (c.y - CY) / (ery * ery)
            nlen = math.hypot(nx, ny) or 1.0
            nx /= nlen
            ny /= nlen
            vn = c.vx * nx + c.vy * ny
            if vn > 0.0:
                c.vx -= (1.0 + 0.24) * vn * nx
                c.vy -= (1.0 + 0.24) * vn * ny
                tx, ty = -ny, nx
                vt = c.vx * tx + c.vy * ty
                c.vx -= vt * 0.26 * tx
                c.vy -= vt * 0.26 * ty

    # --- vẽ túi tiền Kingdom Two Crowns 3 lớp (nền túi -> đồng xu vật lý -> viền trước) -----

    def _ensure_surfaces(self, pg) -> None:
        if self._back_surf is not None:
            return
        back = pg.Surface((PW, PH), pg.SRCALPHA)
        front = pg.Surface((PW, PH), pg.SRCALPHA)

        outline = (22, 16, 12, 245)
        leather_dark = (68, 48, 30, 238)
        leather_mid = (106, 76, 48, 238)
        leather_hi = (146, 108, 70, 240)
        interior = (32, 22, 15, 235)
        cord_s = (146, 104, 30, 250)
        cord_m = (226, 178, 66, 255)
        cord_h = (254, 232, 138, 255)

        # --- Lớp sau: miệng túi xòe + thân túi da + hốc tối chứa tiền ---
        # Miệng túi loe rộng phía trên
        ruffle_out = [(22, 6), (34, 4), (42, 7), (50, 4), (62, 6), (55, 22), (29, 22)]
        pg.draw.polygon(back, outline, [(x, y) for x, y in ruffle_out])
        ruffle_in = [(25, 8), (35, 6), (42, 9), (49, 6), (59, 8), (53, 21), (31, 21)]
        pg.draw.polygon(back, leather_mid, ruffle_in)
        pg.draw.polygon(back, leather_hi, [(27, 9), (35, 7), (42, 10), (49, 7), (57, 9), (53, 14), (31, 14)])
        # Khe miệng tối phía sau để xu rơi xuyên qua
        pg.draw.ellipse(back, interior, (29, 13, 26, 10))

        # Thân bầu túi da ngoài + hốc tối sâu bên trong
        pg.draw.ellipse(back, outline, (6, 20, 72, 70))
        pg.draw.ellipse(back, leather_dark, (8, 22, 68, 66))
        pg.draw.ellipse(back, leather_mid, (10, 24, 64, 61))
        pg.draw.ellipse(back, interior, (13, 27, 58, 56))
        # Đường khâu tinh tế trên nền da bên trong
        pg.draw.arc(back, (86, 62, 38, 170), (14, 29, 56, 52), 3.4, 6.0, 2)

        # --- Lớp trước: viền da bán trong suốt ôm lấy tiền + dây rút vàng ---
        # Phủ nhẹ viền dưới thân túi để các đồng xu nhìn nằm hẳn TRONG túi
        pg.draw.ellipse(front, (118, 86, 54, 52), (12, 30, 60, 54))
        pg.draw.arc(front, leather_hi, (9, 23, 66, 64), 2.35, 3.85, 2)
        pg.draw.arc(front, leather_dark, (9, 23, 66, 64), 5.2, 6.2, 2)
        pg.draw.ellipse(front, outline, (7, 21, 70, 68), 2)
        pg.draw.ellipse(front, leather_hi, (9, 23, 66, 64), 1)

        # Dây rút vàng thắt quanh cổ túi + 2 đầu dây rủ xuống bên phải
        pg.draw.line(front, outline, (25, 23), (59, 23), 5)
        pg.draw.line(front, cord_s, (26, 23), (58, 23), 4)
        pg.draw.line(front, cord_m, (27, 22), (57, 22), 2)
        pg.draw.line(front, cord_h, (31, 21), (53, 21), 1)
        # Nút thắt & hai tua dây rút kiểu Kingdom Two Crowns
        pg.draw.circle(front, outline, (57, 23), 4)
        pg.draw.circle(front, cord_m, (57, 23), 3)
        pg.draw.line(front, outline, (58, 25), (65, 34), 3)
        pg.draw.line(front, cord_m, (58, 25), (65, 34), 2)
        pg.draw.line(front, outline, (56, 25), (60, 36), 3)
        pg.draw.line(front, cord_h, (56, 25), (60, 36), 1)

        self._back_surf = back
        self._front_surf = front

    def _coin_surf(self, pg, denom: str, spin_phase: int, layer: int = 2):
        f4 = spin_phase % 4
        lv = max(0, min(DEPTH_LAYERS - 1, layer))
        key = (denom, f4, lv)
        s = self._coin_cache.get(key)
        if s is not None:
            return s
        size = 16
        s = pg.Surface((size, size), pg.SRCALPHA)
        cx, cy = 8, 8
        rx = (6, 5, 3, 5)[f4]
        O = (22, 16, 12, 255)
        # Làm tối nhẹ lớp sâu (0, 1) để tạo chiều sâu chồng tiền 3D rõ nét
        shade = (0.68, 0.84, 1.0)[lv]

        def sh(col: tuple[int, int, int]) -> tuple[int, int, int]:
            return (int(col[0] * shade), int(col[1] * shade), int(col[2] * shade))

        if denom == "diamond":
            w = max(3, rx)
            pg.draw.polygon(s, O, [(cx, 1), (cx + w + 1, cy), (cx, 15), (cx - w - 1, cy)])
            pg.draw.polygon(s, sh((34, 156, 214)), [(cx, 2), (cx + w, cy), (cx, 14), (cx - w, cy)])
            pg.draw.polygon(s, sh((124, 228, 255)), [(cx, 3), (cx + max(1, w - 1), cy - 1), (cx, cy + 2), (cx - max(1, w - 1), cy - 1)])
            pg.draw.polygon(s, sh((226, 252, 255)), [(cx, 3), (cx + max(1, w - 2), cy - 2), (cx, cy - 1), (cx - max(1, w - 2), cy - 2)])
            if lv == 2:
                s.set_at((cx, 4), PAL["white"])
        elif denom == "gold":
            pg.draw.ellipse(s, O, (cx - rx - 1, 1, rx * 2 + 3, 14))
            pg.draw.ellipse(s, sh(PAL["gold_s"]), (cx - rx, 2, rx * 2 + 1, 12))
            if rx >= 3:
                pg.draw.ellipse(s, sh(PAL["gold"]), (cx - rx + 1, 3, max(1, rx * 2 - 1), 10))
                pg.draw.ellipse(s, sh(PAL["gold_h"]), (cx - rx + 2, 4, max(1, rx - 1), 4))
                if lv == 2:
                    s.set_at((cx - 1, 5), PAL["white"])
        elif denom == "silver":
            pg.draw.ellipse(s, O, (cx - rx - 1, 1, rx * 2 + 3, 14))
            pg.draw.ellipse(s, sh((108, 120, 136)), (cx - rx, 2, rx * 2 + 1, 12))
            if rx >= 3:
                pg.draw.ellipse(s, sh((208, 220, 234)), (cx - rx + 1, 3, max(1, rx * 2 - 1), 10))
                pg.draw.ellipse(s, sh(PAL["white"]), (cx - rx + 2, 4, max(1, rx - 1), 4))
        else:  # copper (đồng tiền lỗ vuông cổ)
            pg.draw.ellipse(s, O, (cx - rx - 1, 1, rx * 2 + 3, 14))
            pg.draw.ellipse(s, sh((108, 54, 28)), (cx - rx, 2, rx * 2 + 1, 12))
            if rx >= 3:
                pg.draw.ellipse(s, sh((198, 118, 64)), (cx - rx + 1, 3, max(1, rx * 2 - 1), 10))
                pg.draw.rect(s, sh((238, 168, 108)), (cx - rx + 2, 4, max(1, rx - 1), 2))
                if rx >= 5:
                    pg.draw.rect(s, sh((58, 28, 14)), (cx - 2, cy - 2, 4, 4))
                    pg.draw.rect(s, sh((124, 68, 36)), (cx - 2, cy - 2, 4, 4), 1)

        self._coin_cache[key] = s
        return s

    def draw(self, pg, surface, x: int, y: int, hovered: bool = False):
        """Vẽ túi tiền và toàn bộ đồng xu vật lý tại góc trên phải màn hình."""
        self._ensure_surfaces(pg)
        bounce_y = int(round(math.sin(self.bounce * 24.0) * (self.bounce * 10.0))) if self.bounce > 0.0 else 0
        ox, oy = x, y + bounce_y

        # Hào quang ấm khi có tiền rơi vào hoặc rê chuột
        if self.flash > 0.0 or hovered:
            a = int(min(110, self.flash * 135)) if self.flash > 0.0 else 45
            glow = pg.Surface((PW + 10, PH + 8), pg.SRCALPHA)
            pg.draw.ellipse(glow, (242, 198, 82, a), (2, 16, PW + 6, PH - 14))
            surface.blit(glow, (ox - 5, oy - 4))

        # 1. Nền sau túi da
        surface.blit(self._back_surf, (ox, oy))

        # 2. Đồng xu đang nằm trong túi vẽ theo thứ tự lớp chiều sâu (0 -> 1 -> 2)
        in_pouch = [
            c for c in self.coins
            if c.delay <= 0.0 and (c.state == "inside" or (c.state == "falling_in" and c.y >= NECK_Y))
        ]
        in_pouch.sort(key=lambda c: (c.layer, c.y))
        for c in in_pouch:
            sp = self._coin_surf(pg, c.denom, 0, c.layer)
            surface.blit(sp, (int(ox + c.x) - 8, int(oy + c.y) - 8))
            if c.layer == 2 and c.denom in ("gold", "diamond") and int(self._time * 3.5 + c.x * 0.3 + c.y * 0.2) % 9 == 0:
                sx, sy = int(ox + c.x) - 2, int(oy + c.y) - 3
                if 0 <= sx < surface.get_width() and 0 <= sy < surface.get_height():
                    surface.set_at((sx, sy), PAL["white"])

        # 3. Viền trước bán trong suốt + dây rút vàng
        surface.blit(self._front_surf, (ox, oy))

        # 4. Đồng xu đang rơi vào miệng túi (trên cổ) và đồng xu đang bay ra ngoài
        for c in self.coins:
            if c.delay > 0.0:
                continue
            if (c.state == "falling_in" and c.y < NECK_Y) or c.state == "flying_out":
                phase = int(abs(c.spin) * 2.0) % 4
                sp = self._coin_surf(pg, c.denom, phase, 2)
                surface.blit(sp, (int(ox + c.x) - 8, int(oy + c.y) - 8))

        return pg.Rect(x, y, PW, PH)
