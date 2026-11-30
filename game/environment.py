"""Môi trường sống trên bản đồ: thay đổi mỗi khi thời gian trôi.

Thời gian chỉ trôi khi người chơi hành động (giống roguelike kiểu Caves of
Qud): mỗi lượt của người chơi, `Environment.tick()` chạy một lần. Hiện có:

- Khí độc: ô có `emits: "gas"` (vd. nước nhiễm độc) thỉnh thoảng bốc khí.
  Khí là một lớp phủ (ô -> mật độ). Mỗi lượt khí trôi theo gió, loang sang ô
  bên cạnh và loãng dần. Đứng trong khí đặc thì có thể mất máu.
- Gió: đổi hướng ngẫu nhiên, thỉnh thoảng lặng.
- Ô có `anim` (nước gợn) đổi ký tự theo lượt, xem `Tile.glyph_at`.

Mọi ngẫu nhiên ở đây dùng RNG riêng của thế giới, tách khỏi RNG xúc xắc chiến
đấu, để thêm hiệu ứng môi trường không làm lệch kết quả các đòn đánh.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from game.world_map import GameMap, Point

WINDS: list[Point] = [(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)]
WIND_NAMES = {
    (0, 0): "lặng gió", (1, 0): "gió đông", (-1, 0): "gió tây", (0, 1): "gió nam", (0, -1): "gió bắc",
    (1, 1): "gió đông nam", (-1, -1): "gió tây bắc", (1, -1): "gió đông bắc", (-1, 1): "gió tây nam",
}
NEIGHBORS: list[Point] = [(1, 0), (-1, 0), (0, 1), (0, -1)]


@dataclass
class Environment:
    game_map: GameMap
    rules: dict  # rules["world"]["gas"]
    rng: random.Random
    gas: dict[Point, int] = field(default_factory=dict)
    wind: Point = (0, 0)
    decay_bonus: float = 0.0  # mưa rửa khí: cộng vào xác suất khí loãng đi (thời tiết đặt)

    def __post_init__(self) -> None:
        self.emitters: list[Point] = [
            (x, y)
            for y in range(self.game_map.height)
            for x in range(self.game_map.width)
            if self.game_map.tile(x, y).emits == "gas"
        ]

    def holds_gas(self, p: Point) -> bool:
        """Khí bay qua được ô không chắn tầm nhìn (không xuyên tường)."""
        return self.game_map.in_bounds(*p) and self.game_map.transparent(*p)

    def density(self, p: Point) -> int:
        return self.gas.get(p, 0)

    def tick(self) -> None:
        g = self.rules
        if self.rng.random() < g["wind_change_chance"]:
            self.wind = self.rng.choice(WINDS)
        for p in self.emitters:
            if self.rng.random() < g["emit_chance"]:
                self.gas[p] = max(self.gas.get(p, 0), g["emit_density"])

        new: dict[Point, int] = {}

        def add(p: Point, amount: int) -> None:
            if amount > 0:
                new[p] = min(9, new.get(p, 0) + amount)

        for (x, y), d in sorted(self.gas.items()):
            dest = (x + self.wind[0], y + self.wind[1])
            if not self.holds_gas(dest):
                dest = (x, y)
            if d >= 2 and self.rng.random() < g["spread_chance"]:
                nx, ny = self.rng.choice(NEIGHBORS)
                side = (dest[0] + nx, dest[1] + ny)
                if self.holds_gas(side):
                    add(side, d // 2)
                    d -= d // 2
            if self.rng.random() < g["decay_chance"] + self.decay_bonus:
                d -= 1
            add(dest, d)
        self.gas = new

    def harms(self, p: Point, tags: list[str]) -> bool:
        """Đứng ở `p` lượt này có bị khí làm hại không."""
        g = self.rules
        if any(t in g["immune_tags"] for t in tags):
            return False
        return self.density(p) >= g["harm_density"] and self.rng.random() < g["harm_chance"]

    @property
    def wind_name(self) -> str:
        return WIND_NAMES[self.wind]
