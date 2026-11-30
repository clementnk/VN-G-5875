"""Bản đồ lưới ô (Phần 5): ô, đường ngắm, tầm nhìn, tìm đường, khoảng cách.

Toạ độ là (x, y), gốc ở góc trên trái. Khoảng cách dùng Chebyshev
(đi chéo tính 1 bước), khớp với việc di chuyển 8 hướng.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

from game.data import SPAWN_PLAYER, GameData

Point = tuple[int, int]

DIRECTIONS_8: tuple[Point, ...] = (
    (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1),
)


class MapError(ValueError):
    """Thao tác sai với bản đồ."""


@dataclass(frozen=True)
class Tile:
    glyph: str
    id: str
    name: str
    walkable: bool
    transparent: bool
    cover: int
    color: str
    anim: str = ""     # ký tự luân phiên theo lượt; rỗng = đứng yên
    emits: str = ""    # loại khí ô này thỉnh thoảng sinh ra; rỗng = không
    bg: str = ""       # màu nền riêng; rỗng = nền chung
    variants: str = ""                 # ký tự hiển thị, chọn theo vị trí ô
    colors: tuple[str, ...] = ()       # màu thay thế, chọn theo vị trí ô
    roof: bool = False                 # trong nhà: không mưa
    radiation: int = 0                 # mức lam chướng của ô

    @classmethod
    def from_data(cls, d: dict) -> "Tile":
        base = {k: d[k] for k in ("glyph", "id", "name", "walkable", "transparent", "cover", "color")}
        return cls(**base, anim=d.get("anim", ""), emits=d.get("emits", ""), bg=d.get("bg", ""),
                   variants=d.get("variants", ""), colors=tuple(d.get("colors", ())),
                   roof=d.get("roof", False), radiation=d.get("radiation", 0))

    def glyph_at(self, x: int, y: int, turn: int) -> str:
        """Ký tự hiển thị ở lượt `turn`: sóng chạy chéo qua các ô có `anim`,
        còn ô có `variants` thì mỗi chỗ một kiểu nhưng cố định theo vị trí."""
        if self.anim:
            return self.anim[(x + y + turn) % len(self.anim)]
        if self.variants:
            return self.variants[cell_hash(x, y) % len(self.variants)]
        return self.glyph

    def color_at(self, x: int, y: int) -> str:
        if self.colors:
            return self.colors[(cell_hash(x, y) // 7) % len(self.colors)]
        return self.color


def cell_hash(x: int, y: int) -> int:
    """Số giả ngẫu nhiên cố định theo toạ độ, để ô cùng loại trông khác nhau
    mà lần nào vẽ cũng ra như nhau."""
    h = (x * 73856093) ^ (y * 19349663)
    h ^= h >> 13
    return (h * 0x5BD1E995) & 0xFFFF


@dataclass
class Spawn:
    x: int
    y: int
    key: str
    enemy_id: str


_GLYPH_CACHE: dict[int, tuple[Tile, dict[str, Tile]]] = {}


class GameMap:
    def __init__(self, tiles: list[list[Tile]], map_id: str = "", name: str = ""):
        if not tiles or not tiles[0]:
            raise MapError("Bản đồ rỗng")
        if len({len(row) for row in tiles}) != 1:
            raise MapError("Các hàng của bản đồ phải dài bằng nhau")
        self._tiles = tiles
        self.id = map_id
        self.name = name
        self._size()

    def _size(self) -> None:
        # Cỡ bản đồ không đổi (set_tile chỉ thay ô): lưu sẵn, vì in_bounds bị gọi hàng triệu lần.
        self._w, self._h = len(self._tiles[0]), len(self._tiles)

    def __setstate__(self, state: dict) -> None:
        self.__dict__.update(state)
        self._size()                     # ván lưu cũ chưa có _w, _h

    @property
    def width(self) -> int:
        return self._w

    @property
    def height(self) -> int:
        return self._h

    @classmethod
    def from_rows(cls, data: GameData, rows: list[str], map_id: str = "", name: str = "") -> "GameMap":
        """Dựng bản đồ từ các hàng ký tự; ký tự không phải ô (vd. '@', chữ thường) thành nền."""
        key = id(data.tiles)
        cached = _GLYPH_CACHE.get(key)
        if cached is None:
            floor = Tile.from_data(data.tiles["floor"])
            by_glyph = {t["glyph"]: Tile.from_data(t) for t in data.tiles.values()}
            if len(_GLYPH_CACHE) > 8:
                _GLYPH_CACHE.clear()
            _GLYPH_CACHE[key] = (floor, by_glyph)
        else:
            floor, by_glyph = cached
        get = by_glyph.get
        return cls([[get(c, floor) for c in row] for row in rows], map_id, name)

    @classmethod
    def parse(
        cls, data: GameData, rows: list[str], spawn_keys: dict[str, str], map_id: str = "", name: str = ""
    ) -> tuple["GameMap", Point, list[Spawn]]:
        """Đọc '@' (xuất phát) và chữ thường (điểm sinh địch) từ các hàng ký tự."""
        start: Point | None = None
        spawns: list[Spawn] = []
        for y, row in enumerate(rows):
            for x, c in enumerate(row):
                if c == SPAWN_PLAYER:
                    if start is not None:
                        raise MapError("Bản đồ có nhiều hơn một '@'")
                    start = (x, y)
                elif c in spawn_keys:
                    spawns.append(Spawn(x, y, c, spawn_keys[c]))
        if start is None:
            raise MapError("Bản đồ thiếu điểm xuất phát '@'")
        return cls.from_rows(data, rows, map_id, name), start, spawns

    @classmethod
    def load(cls, data: GameData, map_id: str) -> tuple["GameMap", Point, list[Spawn]]:
        """Nạp bản đồ từ data/maps. Trả về (bản đồ, điểm xuất phát, các điểm sinh địch)."""
        try:
            m = data.maps[map_id]
        except KeyError:
            raise MapError(f"Không có bản đồ '{map_id}'") from None
        return cls.parse(data, m["rows"], m["spawns"], m["id"], m["name"])

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self._w and 0 <= y < self._h

    def tile(self, x: int, y: int) -> Tile:
        if not self.in_bounds(x, y):
            raise MapError(f"({x}, {y}) nằm ngoài bản đồ")
        return self._tiles[y][x]

    def set_tile(self, x: int, y: int, tile: Tile) -> None:
        self.tile(x, y)
        self._tiles[y][x] = tile

    def walkable(self, x: int, y: int) -> bool:
        return 0 <= x < self._w and 0 <= y < self._h and self._tiles[y][x].walkable

    def transparent(self, x: int, y: int) -> bool:
        return 0 <= x < self._w and 0 <= y < self._h and self._tiles[y][x].transparent

    def rows(self) -> list[str]:
        return ["".join(t.glyph for t in row) for row in self._tiles]


def distance(a: Point, b: Point) -> int:
    """Khoảng cách Chebyshev."""
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def line(a: Point, b: Point) -> list[Point]:
    """Các ô trên đoạn thẳng từ a tới b (Bresenham), gồm cả hai đầu."""
    (x0, y0), (x1, y1) = a, b
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err = dx + dy
    points = []
    while True:
        points.append((x0, y0))
        if (x0, y0) == (x1, y1):
            return points
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def has_los(game_map: GameMap, a: Point, b: Point) -> bool:
    """Có đường ngắm nếu mọi ô giữa a và b (không tính hai đầu) đều trong suốt."""
    x0, y0 = a
    x1, y1 = b
    if x0 == x1 and y0 == y1:
        return True
    dx = x1 - x0
    if dx < 0:
        dx = -dx
        sx = -1
    else:
        sx = 1
    dy = y1 - y0
    if dy < 0:
        sy = -1
    else:
        dy = -dy
        sy = 1
    err = dx + dy
    tiles = game_map._tiles
    w, h = game_map._w, game_map._h
    while True:
        e2 = err + err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy
        if x0 == x1 and y0 == y1:
            return True
        if not (0 <= x0 < w and 0 <= y0 < h) or not tiles[y0][x0].transparent:
            return False


def view_distance(a: Point, b: Point, aspect: float = 1.0) -> float:
    """Khoảng cách "nhìn" (Euclid) từ a tới b, đo bằng số ô theo chiều dọc.

    Ô chữ trong terminal cao gần gấp đôi bề ngang, nên `aspect` (bề cao / bề
    ngang của một ô) chia bớt chiều ngang: vùng nhìn `view_distance <= r` là
    elip rộng `r * aspect` ô, cao `r` ô, nhưng trên màn hình trông tròn.
    """
    return math.hypot((b[0] - a[0]) / aspect, b[1] - a[1])


def field_of_view(game_map: GameMap, origin: Point, radius: int, aspect: float = 1.0) -> set[Point]:
    """Các ô nhìn thấy từ `origin` trong bán kính `radius` (xem view_distance).

    Ô chắn tầm nhìn (tường) vẫn được nhìn thấy, nhưng che các ô phía sau.
    Ô chắn nằm cạnh một ô trong suốt đang thấy cũng được tính là thấy, để
    tường không bị lỗ chỗ do sai số của đường Bresenham.
    """
    ox, oy = origin
    limit = radius * radius + radius  # bo tròn đẹp hơn r²
    inv_a2 = 1.0 / (aspect * aspect)
    reach_x = int(radius * aspect) + 1
    tiles = game_map._tiles
    w, h = game_map._w, game_map._h

    seen: set[Point] = set()
    seen_transparent: list[Point] = []
    y_lo = 0 if oy - radius < 0 else oy - radius
    y_hi = h if oy + radius + 1 > h else oy + radius + 1
    x_lo = 0 if ox - reach_x < 0 else ox - reach_x
    x_hi = w if ox + reach_x + 1 > w else ox + reach_x + 1

    for y in range(y_lo, y_hi):
        dy_sq = (y - oy) * (y - oy)
        row = tiles[y]
        for x in range(x_lo, x_hi):
            dx_o = x - ox
            if dx_o * dx_o * inv_a2 + dy_sq > limit:
                continue
            if x == ox and y == oy:
                seen.add((x, y))
                if row[x].transparent:
                    seen_transparent.append((x, y))
                continue
            # Bresenham LOS trực tiếp không cấp phát list
            cx, cy = ox, oy
            bdx = x - cx
            if bdx < 0:
                bdx = -bdx
                sx = -1
            else:
                sx = 1
            bdy = y - cy
            if bdy < 0:
                sy = -1
            else:
                bdy = -bdy
                sy = 1
            err = bdx + bdy
            clear = True
            while True:
                e2 = err + err
                if e2 >= bdy:
                    err += bdy
                    cx += sx
                if e2 <= bdx:
                    err += bdx
                    cy += sy
                if cx == x and cy == y:
                    break
                if not (0 <= cx < w and 0 <= cy < h) or not tiles[cy][cx].transparent:
                    clear = False
                    break
            if clear:
                p = (x, y)
                seen.add(p)
                if row[x].transparent:
                    seen_transparent.append(p)

    for x, y in seen_transparent:
        for dx, dy in DIRECTIONS_8:
            nx, ny = x + dx, y + dy
            if 0 <= nx < w and 0 <= ny < h and not tiles[ny][nx].transparent:
                if (nx - ox) * (nx - ox) * inv_a2 + (ny - oy) * (ny - oy) <= limit:
                    seen.add((nx, ny))
    return seen


def band_for_distance(data: GameData, dist: int) -> str | None:
    """Đổi khoảng cách ô sang nấc tầm chiến đấu; None nếu xa hơn 'far'."""
    limits = data.rules["combat"]["band_max_distance"]
    for band in ("melee", "near", "far"):
        if dist <= limits[band]:
            return band
    return None


def next_step(game_map: GameMap, start: Point, goal: Point, blocked: set[Point] = frozenset()) -> Point | None:
    """Bước đầu tiên trên đường ngắn nhất (BFS, 8 hướng) từ start tới goal.

    Ô trong `blocked` không đi qua được, trừ chính `goal`. None nếu không có đường.
    """
    if start == goal:
        return None
    w, h = game_map._w, game_map._h
    gx, gy = goal
    if not (0 <= gx < w and 0 <= gy < h):
        return None
    tiles = game_map._tiles
    first: dict[Point, Point] = {start: start}
    queue = deque([start])
    while queue:
        cx, cy = queue.popleft()
        cur = (cx, cy)
        fstep = first[cur]
        is_start = cur == start
        for dx, dy in DIRECTIONS_8:
            nx, ny = cx + dx, cy + dy
            if nx == gx and ny == gy:
                return goal if is_start else fstep
            if not (0 <= nx < w and 0 <= ny < h):
                continue
            nxt = (nx, ny)
            if nxt in first:
                continue
            if not tiles[ny][nx].walkable or nxt in blocked:
                continue
            first[nxt] = nxt if is_start else fstep
            queue.append(nxt)
    return None
