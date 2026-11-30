"""Sinh bản đồ ngẫu nhiên theo địa hình và theo năm (Phần 6, bối cảnh 1858–1975).

`generate_rows(biome, width, height, rng, radiation, year)` trả về các hàng ký tự ô (cùng
ký tự với tiles.json), để dựng GameMap bằng `GameMap.from_rows`. Cùng RNG (cùng seed) và
cùng năm thì ra cùng bản đồ.

Địa hình:
- `urban`: phố chợ dày đặc (Gia Định, Chợ Lớn, Hà Nội): lưới đường, dãy nhà gạch có cửa,
  chum vại trước hiên, xe bò; từ 1910 có xe đạp, từ 1930 có xe hơi trên đường.
- `urban_open`: như trên nhưng thưa, đường rộng, nhiều vườn và bãi trống cỏ dại.
- `rice`: ruộng lúa, bờ ruộng, sông rạch, xóm nhà vách tre trát đất với bụi tre.
- `rubber`: đồn điền cao su trồng thẳng hàng (từ 1905); trước đó là rừng chồi đồng bằng.
- `forest`: rừng trung du: cây rừng, tre nứa, suối, làng nhỏ trong rừng.
- `mountain`: núi rừng: vách đá vôi, rừng già, suối, ruộng bậc thang, bản nhà sàn.
- `mangrove`: rừng đước, bùn lầy, lạch nước.
- `citadel`: thành lũy: hào nước, tường thành có cổng bốn phía, trong thành là dinh thự,
  doanh trại, sân gạch; ngoài thành là phố chợ và ruộng.

Năm có chiến tranh (`war_level`) thì nhà sập, gạch vụn, lũy đất nhiều hơn.

Bản đồ không có tường bao: đi ra mép là sang vùng bên cạnh. Mỗi bản đồ luôn có lối đi từ
giữa tới giữa 4 mép (`_carve_path`; trong phố, đường đào xuyên tường để lại gạch vụn như
tường bị phá; trong thành lũy có sẵn hai trục đường qua bốn cổng). Ô đi được nhưng không nối
tới giữa bản đồ vẫn có thể còn sót; overworld.py chỉ đặt kẻ địch và đồ ở những ô nối được
(`reachable`).
"""

from __future__ import annotations

import random
from collections import deque
from typing import Callable

from game.world_map import DIRECTIONS_8, GameMap, Point

Grid = list[list[str]]

FLOOR, ROAD, INDOOR, WALL, DOOR, RUBBLE = ".", "_", "I", "#", "+", ","
WEEDS, TREE, CAR, BIKE, TOXIC = '"', "T", "=", "M", "~"
TIN, CONTAINER, PADDY, DIKE, CANAL = "H", "C", "P", "D", "W"
RUBBER, BAMBOO, MANGROVE, MUD, HOT, DRUM = "R", "U", "N", "K", "X", "O"
ROCK, JUNGLE, STREAM, TERRACE, PLANK = "A", "F", "S", "E", "L"
CWALL, MOAT, GATE, YARD, CART, JARS, EARTH = "Z", "V", "G", "Y", "Q", "J", "∩"

BLOCKING = {WALL, TIN, CONTAINER, CANAL, RUBBER, BAMBOO, MANGROVE, TREE, CAR, TOXIC, DRUM,
            ROCK, JUNGLE, PLANK, CWALL, MOAT, CART, JARS}

# Những năm có chiến sự lớn (mức 1–3): nhà sập, gạch vụn, lũy đất nhiều hơn.
WARS = [(1858, 1862, 2), (1867, 1867, 1), (1873, 1874, 1), (1882, 1886, 2), (1940, 1945, 1),
        (1946, 1954, 2), (1960, 1964, 1), (1965, 1975, 3)]


def war_level(year: int) -> int:
    return max((lvl for lo, hi, lvl in WARS if lo <= year <= hi), default=0)


# --- tiện ích lưới -----------------------------------------------------------

def _grid(w: int, h: int, ch: str) -> Grid:
    return [[ch] * w for _ in range(h)]


def _inside(g: Grid, x: int, y: int) -> bool:
    return 0 <= y < len(g) and 0 <= x < len(g[0])


def _rect(g: Grid, x0: int, y0: int, x1: int, y1: int, ch: str) -> None:
    for y in range(max(0, y0), min(len(g), y1 + 1)):
        for x in range(max(0, x0), min(len(g[0]), x1 + 1)):
            g[y][x] = ch


def _blob(g: Grid, rng: random.Random, cx: int, cy: int, size: int, ch: str,
          only: set[str] | None = None) -> None:
    """Vệt loang hình dạng tự nhiên (đi ngẫu nhiên `size` bước)."""
    x, y = cx, cy
    for _ in range(size):
        if _inside(g, x, y) and (only is None or g[y][x] in only):
            g[y][x] = ch
        dx, dy = rng.choice(DIRECTIONS_8)
        x, y = x + dx, y + dy
        if not _inside(g, x, y):
            x, y = cx, cy


def _scatter(g: Grid, rng: random.Random, chance: float, ch: str, on: set[str]) -> None:
    for y, row in enumerate(g):
        for x, c in enumerate(row):
            if c in on and rng.random() < chance:
                g[y][x] = ch


def _scatter_rect(g: Grid, rng: random.Random, x0: int, y0: int, x1: int, y1: int, chance: float, ch: str) -> None:
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if _inside(g, x, y) and rng.random() < chance:
                g[y][x] = ch


def _building(g: Grid, rng: random.Random, x0: int, y0: int, x1: int, y1: int,
              wall: str = WALL, ruin: float = 0.0, doors: int = 1) -> None:
    """Nhà chữ nhật: tường, sàn trong nhà, cửa trên các cạnh, có thể sập một phần."""
    if x1 - x0 < 2 or y1 - y0 < 2:
        return
    _rect(g, x0, y0, x1, y1, wall)
    _rect(g, x0 + 1, y0 + 1, x1 - 1, y1 - 1, INDOOR)
    if x1 - x0 >= 9 and rng.random() < 0.6:  # vách ngăn có lối đi
        px = rng.randint(x0 + 3, x1 - 3)
        _rect(g, px, y0 + 1, px, y1 - 1, wall)
        g[rng.randint(y0 + 1, y1 - 1)][px] = DOOR
    sides = ["top", "bottom", "left", "right"]
    rng.shuffle(sides)
    for side in sides[:max(1, doors)]:
        if side in ("top", "bottom"):
            x, y = rng.randint(x0 + 1, x1 - 1), (y0 if side == "top" else y1)
        else:
            x, y = (x0 if side == "left" else x1), rng.randint(y0 + 1, y1 - 1)
        if _inside(g, x, y):
            g[y][x] = DOOR
    if ruin:
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                if _inside(g, x, y) and g[y][x] == wall and rng.random() < ruin:
                    g[y][x] = RUBBLE


def _carve_path(g: Grid, rng: random.Random, a: Point, b: Point, ch: str,
                walkable: Callable[[str], bool]) -> None:
    """Đường đi ngoằn ngoèo từ a tới b; ô không đi được trên đường thành `ch`."""
    x, y = a
    for _ in range(len(g) * len(g[0])):
        if not walkable(g[y][x]):
            g[y][x] = ch
        if (x, y) == b:
            return
        if rng.random() < 0.75:
            dx = (b[0] > x) - (b[0] < x)
            dy = (b[1] > y) - (b[1] < y)
            if dx and dy:
                if rng.random() < 0.5:
                    dx = 0
                else:
                    dy = 0
        else:
            dx, dy = rng.choice([(1, 0), (-1, 0), (0, 1), (0, -1)])
        if _inside(g, x + dx, y + dy):
            x, y = x + dx, y + dy


def _connect_edges(g: Grid, rng: random.Random, ch: str, walkable: Callable[[str], bool]) -> None:
    h, w = len(g), len(g[0])
    c = (w // 2, h // 2)
    for edge in [(w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2)]:
        _carve_path(g, rng, c, edge, ch, walkable)


def _cellular(w: int, h: int, rng: random.Random, fill: float, steps: int,
              border: bool = False) -> list[list[bool]]:
    """Mặt nạ ngẫu nhiên làm mượt kiểu cellular automata (đảo, hồ, dãy núi tự nhiên)."""
    m = [[rng.random() < fill for _ in range(w)] for _ in range(h)]
    for _ in range(steps):
        n = [[False] * w for _ in range(h)]
        for y in range(h):
            for x in range(w):
                count = sum(
                    m[y + dy][x + dx] if 0 <= y + dy < h and 0 <= x + dx < w else border
                    for dx, dy in DIRECTIONS_8
                )
                n[y][x] = count >= 5 or (m[y][x] and count >= 4)
        m = n
    return m


def _hot_zone(g: Grid, rng: random.Random, level: int, on: set[str]) -> None:
    """Vùng lam chướng: đầm lầy hơi độc bốc lên quanh vài gốc cây mục."""
    h, w = len(g), len(g[0])
    for _ in range(level + rng.randint(0, 1)):
        cx, cy = rng.randrange(4, w - 4), rng.randrange(3, h - 3)
        _blob(g, rng, cx, cy, rng.randint(10, 25), HOT, on)
        for _ in range(rng.randint(1, 3)):
            x, y = cx + rng.randint(-2, 2), cy + rng.randint(-1, 1)
            if _inside(g, x, y) and g[y][x] in on | {HOT}:
                g[y][x] = DRUM


def _walkable_default(c: str) -> bool:
    return c not in BLOCKING


def _lines(rng: random.Random, size: int, first: tuple[int, int], gap: tuple[int, int]) -> list[int]:
    out, pos = [], rng.randint(*first)
    while pos < size - 2:
        out.append(pos)
        pos += rng.randint(*gap)
    return out


def _river(g: Grid, rng: random.Random, ch: str, width: int = 2, keep: set[str] = frozenset()) -> None:
    """Sông / suối chảy ngang hoặc dọc, uốn khúc."""
    h, w = len(g), len(g[0])
    horizontal = rng.random() < 0.5
    pos = rng.randrange(4, (h if horizontal else w) - 4)
    for t in range(w if horizontal else h):
        pos += rng.choice([-1, 0, 0, 0, 1])
        pos = max(2, min((h if horizontal else w) - 3, pos))
        for k in range(width):
            x, y = (t, pos + k) if horizontal else (pos + k, t)
            if _inside(g, x, y) and g[y][x] not in keep:
                g[y][x] = ch


def _trenches(g: Grid, rng: random.Random, war: int, on: set[str]) -> None:
    """Chiến sự: vài đoạn lũy đất, giao thông hào ngoài đồng ngoài rừng."""
    h, w = len(g), len(g[0])
    for _ in range(war * rng.randint(1, 2)):
        x, y = rng.randrange(2, w - 2), rng.randrange(2, h - 2)
        dx, dy = rng.choice([(1, 0), (0, 1), (1, 1), (1, -1)])
        for _ in range(rng.randint(4, 10)):
            if _inside(g, x, y) and g[y][x] in on:
                g[y][x] = EARTH
            x, y = x + dx, y + dy
            if rng.random() < 0.3:
                dx, dy = rng.choice([(1, 0), (0, 1), (1, 1), (1, -1)])


def _jars_by_doors(g: Grid, rng: random.Random, chance: float) -> None:
    """Chum vại kê trước hiên nhà (ô đất sát cửa)."""
    h, w = len(g), len(g[0])
    for y in range(h):
        for x in range(w):
            if g[y][x] != DOOR:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                for side in (-1, 1):
                    px, py = x + dx + (side if dy else 0), y + dy + (side if dx else 0)
                    if _inside(g, px, py) and g[py][px] == FLOOR and rng.random() < chance:
                        g[py][px] = JARS


# --- các địa hình ------------------------------------------------------------

def _urban(w: int, h: int, rng: random.Random, open_: bool, year: int) -> Grid:
    g = _grid(w, h, FLOOR)
    war = war_level(year)
    road_w = 3 if open_ else 2
    rows = _lines(rng, h, (3, 6), (10, 13) if open_ else (8, 11))
    cols = _lines(rng, w, (4, 9), (16, 22) if open_ else (12, 17))
    for y in rows:
        _rect(g, 0, y, w - 1, y + road_w - 1, ROAD)
    for x in cols:
        _rect(g, x, 0, x + road_w - 1, h - 1, ROAD)
    ys = [-road_w] + rows + [h]
    xs = [-road_w] + cols + [w]
    density = 0.45 if open_ else 0.85
    ruin = (0.05 if open_ else 0.03) + 0.05 * war
    collapse = 0.03 + 0.05 * war
    brick = 0.35 if year < 1885 else 0.6 if year < 1930 else 0.8      # phố gạch dày dần theo thời gian
    for by0, by1 in zip(ys, ys[1:]):
        for bx0, bx1 in zip(xs, xs[1:]):
            top, bottom = by0 + road_w + 1, by1 - 2
            left, right = bx0 + road_w + 1, bx1 - 2
            if bottom - top < 3 or right - left < 4:
                continue
            x = left
            while x < right - 3:
                lot = min(right, x + rng.randint(5, 10))
                if rng.random() < density:
                    if rng.random() < collapse:  # nhà cháy, sập hẳn
                        _rect(g, x, top, lot, bottom, RUBBLE)
                        _scatter_rect(g, rng, x, top, lot, bottom, 0.3, FLOOR)
                    else:
                        wall = WALL if rng.random() < brick else TIN
                        _building(g, rng, x, top, lot, bottom, wall, ruin, doors=rng.randint(1, 2))
                else:
                    _blob(g, rng, (x + lot) // 2, (top + bottom) // 2, rng.randint(6, 16), WEEDS, {FLOOR})
                    if rng.random() < 0.4:
                        g[rng.randint(top, bottom)][rng.randint(x, lot)] = TREE
                x = lot + 2
    _street_clutter(g, rng, year, open_)
    _scatter(g, rng, 0.02 + 0.02 * war, RUBBLE, {FLOOR})
    _scatter(g, rng, 0.03, WEEDS, {FLOOR, ROAD})
    for _ in range(rng.randint(0, 1) + (1 if open_ else 0)):      # ao tù sau xóm
        _blob(g, rng, rng.randrange(w), rng.randrange(h), rng.randint(4, 9), TOXIC, {FLOOR, WEEDS})
    if rng.random() < 0.5:                                         # bến hàng: kiện hàng chất đống
        x0, y0 = rng.randrange(1, w - 8), rng.randrange(1, h - 4)
        _scatter_rect(g, rng, x0, y0, x0 + rng.randint(3, 6), y0 + rng.randint(1, 2), 0.6, CONTAINER)
        for y in range(h):
            for x in range(w):
                if g[y][x] == CONTAINER and not any(_inside(g, x + dx, y + dy) and g[y + dy][x + dx] in (FLOOR, ROAD)
                                                     for dx, dy in DIRECTIONS_8):
                    g[y][x] = FLOOR
    return g


def _street_clutter(g: Grid, rng: random.Random, year: int, open_: bool) -> None:
    """Đồ ngoài phố theo thời kỳ: chum vại, xe bò (mọi thời); xe đạp từ 1910; xe hơi từ 1930."""
    war = war_level(year)
    _jars_by_doors(g, rng, 0.25)
    _scatter(g, rng, 0.006 if year < 1930 else 0.003, CART, {ROAD})
    if year >= 1910:
        _scatter(g, rng, 0.006 if year < 1945 else 0.015, BIKE, {ROAD})
    if year >= 1930:
        _scatter(g, rng, 0.002 + 0.003 * war, CAR, {ROAD})


def _hut(g: Grid, rng: random.Random, cx: int, cy: int, wall: str = TIN) -> None:
    bw, bh = rng.randint(4, 6), rng.randint(3, 4)
    x0, y0 = cx - bw // 2, cy - bh // 2
    _rect(g, x0 - 1, y0 - 1, x0 + bw + 1, y0 + bh + 1, FLOOR)  # sân
    _building(g, rng, x0, y0, x0 + bw, y0 + bh, wall, 0.0, doors=1)
    if rng.random() < 0.6:
        x, y = x0 + bw + 1, y0 + rng.randint(0, bh)
        if _inside(g, x, y):
            g[y][x] = JARS
    for _ in range(rng.randint(1, 3)):  # bụi tre quanh nhà
        _blob(g, rng, cx + rng.choice([-1, 1]) * rng.randint(4, 6), cy + rng.randint(-3, 3),
              rng.randint(3, 7), BAMBOO, {PADDY, DIKE, FLOOR, MUD, WEEDS})


def _rice(w: int, h: int, rng: random.Random, year: int) -> Grid:
    g = _grid(w, h, PADDY)
    for y in _lines(rng, h, (2, 5), (5, 8)):
        _rect(g, 0, y, w - 1, y, DIKE)
    for x in _lines(rng, w, (3, 8), (8, 14)):
        _rect(g, x, 0, x, h - 1, DIKE)
    for _ in range(rng.randint(1, 2)):  # sông rạch chảy ngang hoặc dọc, có cầu ở bờ ruộng
        _river(g, rng, CANAL, 2, keep={DIKE})
    for _ in range(rng.randint(2, 4)):
        _hut(g, rng, rng.randrange(6, w - 6), rng.randrange(4, h - 4))
    _scatter(g, rng, 0.03, WEEDS, {PADDY})
    _scatter(g, rng, 0.006, TREE, {PADDY})
    _scatter(g, rng, 0.006, TOXIC, {PADDY})
    _scatter(g, rng, 0.002, CART, {DIKE})
    _trenches(g, rng, war_level(year), {PADDY, DIKE})
    return g


def _plantation(w: int, h: int, rng: random.Random) -> Grid:
    g = _grid(w, h, FLOOR)
    ox, oy = rng.randrange(3), rng.randrange(2)
    for y in range(h):
        for x in range(w):
            if (x + ox) % 3 == 0 and (y + oy) % 2 == 0 and rng.random() < 0.85:
                g[y][x] = RUBBER
    for _ in range(rng.randint(2, 4)):  # khoảng trống
        cx, cy, r = rng.randrange(w), rng.randrange(h), rng.randint(3, 5)
        for y in range(cy - r, cy + r + 1):
            for x in range(cx - 2 * r, cx + 2 * r + 1):
                if _inside(g, x, y) and ((x - cx) / 2) ** 2 + (y - cy) ** 2 <= r * r:
                    g[y][x] = WEEDS if rng.random() < 0.3 else FLOOR
    for _ in range(rng.randint(1, 2)):        # dãy nhà phu đồn điền
        _hut(g, rng, rng.randrange(6, w - 6), rng.randrange(4, h - 4), WALL if rng.random() < 0.5 else TIN)
    for _ in range(rng.randint(3, 6)):
        _blob(g, rng, rng.randrange(w), rng.randrange(h), rng.randint(4, 10), BAMBOO, {FLOOR})
    _scatter(g, rng, 0.06, WEEDS, {FLOOR})
    _scatter(g, rng, 0.02, RUBBLE, {FLOOR})
    return g


def _rubber(w: int, h: int, rng: random.Random, year: int) -> Grid:
    """Đồn điền cao su có từ đầu thế kỷ 20; trước đó vùng này còn là rừng chồi."""
    g = _plantation(w, h, rng) if year >= 1905 else _forest(w, h, rng, year, sparse=True)
    _trenches(g, rng, war_level(year), {FLOOR, WEEDS})
    return g


def _forest(w: int, h: int, rng: random.Random, year: int, sparse: bool = False) -> Grid:
    g = _grid(w, h, FLOOR)
    _scatter(g, rng, 0.18 if sparse else 0.3, JUNGLE, {FLOOR})
    _scatter(g, rng, 0.08, WEEDS, {FLOOR})
    for _ in range(rng.randint(4, 8)):
        _blob(g, rng, rng.randrange(w), rng.randrange(h), rng.randint(6, 14), BAMBOO, {FLOOR, WEEDS})
    for _ in range(rng.randint(2, 4)):  # trảng trống
        cx, cy, r = rng.randrange(w), rng.randrange(h), rng.randint(2, 4)
        for y in range(cy - r, cy + r + 1):
            for x in range(cx - 2 * r, cx + 2 * r + 1):
                if _inside(g, x, y) and ((x - cx) / 2) ** 2 + (y - cy) ** 2 <= r * r:
                    g[y][x] = WEEDS if rng.random() < 0.5 else FLOOR
    if rng.random() < 0.7:
        _river(g, rng, STREAM, 1)
    for _ in range(rng.randint(1, 2)):          # làng nhỏ trong rừng, có vạt ruộng
        cx, cy = rng.randrange(8, w - 8), rng.randrange(5, h - 5)
        _blob(g, rng, cx + rng.randint(-6, 6), cy + rng.randint(-3, 3), rng.randint(10, 20), PADDY, {FLOOR, WEEDS, JUNGLE})
        _hut(g, rng, cx, cy)
    _scatter(g, rng, 0.01, TREE, {FLOOR})
    _trenches(g, rng, war_level(year), {FLOOR, WEEDS})
    return g


def _stilt_house(g: Grid, rng: random.Random, cx: int, cy: int) -> None:
    """Nhà sàn vách gỗ, sân đất trước nhà, chum nước bên cầu thang."""
    bw, bh = rng.randint(5, 7), 3
    x0, y0 = cx - bw // 2, cy - 1
    _rect(g, x0 - 1, y0 - 1, x0 + bw + 1, y0 + bh + 1, FLOOR)
    _building(g, rng, x0, y0, x0 + bw, y0 + bh, PLANK, 0.0, doors=1)
    x, y = x0 - 1, y0 + bh + 1
    if _inside(g, x, y):
        g[y][x] = JARS


def _mountain(w: int, h: int, rng: random.Random, year: int) -> Grid:
    rocks = _cellular(w, h, rng, 0.43, 4, border=True)
    g = [[ROCK if rocks[y][x] else FLOOR for x in range(w)] for y in range(h)]
    _scatter(g, rng, 0.28, JUNGLE, {FLOOR})
    _scatter(g, rng, 0.1, WEEDS, {FLOOR})
    for _ in range(rng.randint(2, 4)):
        _blob(g, rng, rng.randrange(w), rng.randrange(h), rng.randint(5, 12), BAMBOO, {FLOOR, WEEDS})
    _river(g, rng, STREAM, 1, keep={ROCK})
    if rng.random() < 0.4:                       # vực sâu: một đoạn suối thành vũng nước
        _blob(g, rng, rng.randrange(6, w - 6), rng.randrange(4, h - 4), rng.randint(4, 8), CANAL, {STREAM, FLOOR})
    for _ in range(rng.randint(1, 2)):           # bản người miền núi: ruộng bậc thang, nhà sàn
        cx, cy = rng.randrange(8, w - 8), rng.randrange(5, h - 5)
        for k in range(rng.randint(2, 4)):
            y = cy + 3 + k
            _rect(g, cx - rng.randint(5, 9), y, cx + rng.randint(5, 9), y, TERRACE)
        _stilt_house(g, rng, cx, cy)
        if rng.random() < 0.6:
            _stilt_house(g, rng, cx + rng.choice([-9, 9]), cy + rng.randint(-1, 1))
    _scatter(g, rng, 0.01, TREE, {FLOOR})
    _trenches(g, rng, war_level(year), {FLOOR, WEEDS})
    return g


def _mangrove(w: int, h: int, rng: random.Random, year: int) -> Grid:
    water = _cellular(w, h, rng, 0.45, 4)
    g = [[CANAL if water[y][x] else MUD for x in range(w)] for y in range(h)]
    for y in range(h):
        for x in range(w):
            if g[y][x] != MUD:
                continue
            near_water = any(_inside(g, x + dx, y + dy) and water[y + dy][x + dx] for dx, dy in DIRECTIONS_8)
            if rng.random() < (0.4 if near_water else 0.12):
                g[y][x] = MANGROVE
    for _ in range(rng.randint(1, 2)):
        _hut(g, rng, rng.randrange(6, w - 6), rng.randrange(4, h - 4))
    _scatter(g, rng, 0.03, WEEDS, {MUD})
    _scatter(g, rng, 0.004, TOXIC, {MUD})
    return g


def _citadel(w: int, h: int, rng: random.Random, year: int) -> Grid:
    """Thành vuông kiểu Vauban của nhà Nguyễn: hào, tường dày, cổng giữa bốn mặt, pháo đài góc."""
    war = war_level(year)
    g = _rice(w, h, rng, year)                    # ngoài thành: ruộng, xóm
    cx, cy = w // 2, h // 2
    hw, hh = min(w // 2 - 6, rng.randint(17, 21)), min(h // 2 - 4, rng.randint(9, 11))
    x0, x1, y0, y1 = cx - hw, cx + hw, cy - hh, cy + hh
    _rect(g, x0 - 4, y0 - 3, x1 + 4, y1 + 3, FLOOR)             # bãi đất trống quanh hào
    _rect(g, x0 - 3, y0 - 2, x1 + 3, y1 + 2, MOAT)
    _rect(g, x0 - 1, y0 - 1, x1 + 1, y1 + 1, EARTH)             # chân lũy
    _rect(g, x0, y0, x1, y1, CWALL)
    for bx, by in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):     # pháo đài góc
        _rect(g, bx - 2, by - 1, bx + 2, by + 1, CWALL)
    _rect(g, x0 + 2, y0 + 1, x1 - 2, y1 - 1, YARD)               # trong thành
    # hai trục đường xuyên bốn cổng, cầu đá qua hào, đường ra tận mép bản đồ
    _rect(g, 0, cy, w - 1, cy, ROAD)
    _rect(g, cx, 0, cx, h - 1, ROAD)
    for gx, gy in ((cx, y0), (cx, y1), (x0, cy), (x1, cy)):
        g[gy][gx] = GATE
        if gx == cx:
            for dx in (-1, 1):
                g[gy][gx + dx] = CWALL
    # dinh thự, doanh trại, kho trong thành (chừa trục đường giữa)
    for qx0, qx1 in ((x0 + 3, cx - 2), (cx + 2, x1 - 3)):
        for qy0, qy1 in ((y0 + 2, cy - 2), (cy + 2, y1 - 2)):
            if qx1 - qx0 < 5 or qy1 - qy0 < 3:
                continue
            x = qx0
            while x < qx1 - 4:
                lot = min(qx1, x + rng.randint(6, 10))
                if rng.random() < 0.8:
                    _building(g, rng, x, qy0, lot, qy1, WALL, 0.04 * war, doors=rng.randint(1, 2))
                else:
                    _blob(g, rng, (x + lot) // 2, (qy0 + qy1) // 2, rng.randint(5, 10), WEEDS, {YARD})
                    g[(qy0 + qy1) // 2][(x + lot) // 2] = TREE
                x = lot + 2
    if war >= 2:                                   # thành bị công phá: tường lở, gạch vụn
        for _ in range(rng.randint(2, 4) * war):
            x, y = rng.randint(x0, x1), rng.choice([y0, y1])
            if rng.random() < 0.5:
                x, y = rng.choice([x0, x1]), rng.randint(y0, y1)
            _blob(g, rng, x, y, rng.randint(2, 5), RUBBLE, {CWALL})
        _scatter(g, rng, 0.04, RUBBLE, {YARD})
    # phố chợ trước cổng chính (nam)
    for x in range(2, w - 2, rng.randint(6, 8)):
        if (x + 4 < cx or x > cx) and y1 + 4 < h - 2:
            _building(g, rng, x, y1 + 4, min(w - 2, x + 4), min(h - 1, y1 + 6), TIN, 0.0, doors=1)
    _jars_by_doors(g, rng, 0.15)
    return g


BIOMES: dict[str, Callable[[int, int, random.Random, int], Grid]] = {
    "urban": lambda w, h, rng, year: _urban(w, h, rng, False, year),
    "urban_open": lambda w, h, rng, year: _urban(w, h, rng, True, year),
    "rice": _rice,
    "rubber": _rubber,
    "forest": lambda w, h, rng, year: _forest(w, h, rng, year),
    "mountain": _mountain,
    "mangrove": _mangrove,
    "citadel": _citadel,
}
PATH_TILE = {"urban": RUBBLE, "urban_open": RUBBLE, "rice": DIKE, "rubber": FLOOR, "forest": FLOOR,
             "mountain": FLOOR, "mangrove": MUD, "citadel": ROAD}
NO_CARVE = {"citadel"}          # có sẵn hai trục đường xuyên cổng: không đào thêm qua tường thành


def generate_rows(biome: str, width: int, height: int, rng: random.Random, radiation: int = 0,
                  year: int = 1858) -> list[str]:
    """Các hàng ký tự ô của một bản đồ mới."""
    try:
        make = BIOMES[biome]
    except KeyError:
        raise ValueError(f"Không có địa hình '{biome}'") from None
    g = make(width, height, rng, year)
    if radiation:
        _hot_zone(g, rng, radiation, {FLOOR, PADDY, MUD, WEEDS, DIKE} | ({ROAD} if biome not in NO_CARVE else set()))
    if biome not in NO_CARVE:
        _connect_edges(g, rng, PATH_TILE[biome], _walkable_default)
    return ["".join(row) for row in g]


# --- truy vấn trên bản đồ đã dựng ---------------------------------------------

def reachable(game_map: GameMap, start: Point) -> set[Point]:
    """Mọi ô đi được nối tới `start` (8 hướng)."""
    if not game_map.walkable(*start):
        return set()
    seen = {start}
    queue = deque([start])
    while queue:
        x, y = queue.popleft()
        for dx, dy in DIRECTIONS_8:
            p = (x + dx, y + dy)
            if p not in seen and game_map.walkable(*p):
                seen.add(p)
                queue.append(p)
    return seen


def nearest(cells: set[Point], target: Point) -> Point:
    """Ô trong `cells` gần `target` nhất (hoà thì lấy ô nhỏ nhất theo (y, x), cho ổn định)."""
    return min(cells, key=lambda p: (max(abs(p[0] - target[0]), abs(p[1] - target[1])), p[1], p[0]))


def center_cell(game_map: GameMap) -> Point:
    """Ô đi được gần giữa bản đồ nhất (luôn có vì _connect_edges đào qua giữa)."""
    c = (game_map.width // 2, game_map.height // 2)
    cells = {(x, y) for y in range(game_map.height) for x in range(game_map.width) if game_map.walkable(x, y)}
    return nearest(cells, c)
