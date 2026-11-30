"""Phương tiện đi lại (data/vehicles.json): ngựa thồ, xe trâu ăn cỏ gạo; xe hơi, xe Jeep,
xe gắn máy chạy xăng (có theo thời kỳ, `era`).

Đứng lên hoặc cạnh xe, nhấn `e` để lên xe; `e` lần nữa để xuống (xe đỗ lại tại chỗ). Khi
lái, mỗi lệnh đi tiến tối đa `tiles` ô theo hướng đó (dừng khi gặp vật cản), mỗi ô tốn `cost`
nhiên liệu; kẻ địch vẫn chỉ được một lượt, nên đi xe nhanh hơn hẳn đi bộ. Ngồi trong xe được
cộng `armor` xúc xắc giáp. Xe đi cùng bạn sang vùng khác; xe đỗ thì ở lại vùng đó.

Nhiên liệu (`fuels`): cỏ, gạo cho ngựa và trâu; dầu lửa, xăng cho xe hơi, xe Jeep, xe gắn máy.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from game.data import GameData

FUEL_NAMES = {"gas": "xăng", "fodder": "sức"}


@dataclass
class Vehicle:
    kind: str
    name: str
    glyph: str
    x: int
    y: int
    fuel: int
    fuel_max: int
    fuel_kind: str
    tiles: int
    cost: int
    armor: int

    @property
    def pos(self) -> tuple[int, int]:
        return (self.x, self.y)

    @classmethod
    def from_data(cls, data: GameData, kind: str, x: int, y: int, fuel: int | None = None) -> "Vehicle":
        v = next(v for v in data.vehicles["vehicles"] if v["id"] == kind)
        return cls(kind, v["name"], v["glyph"], x, y, v["fuel_max"] if fuel is None else fuel, v["fuel_max"],
                   v["fuel"], v["tiles"], v["cost"], v["armor"])

    def fuel_text(self) -> str:
        return f"{FUEL_NAMES[self.fuel_kind]} {self.fuel}/{self.fuel_max}"


def fuel_amount(data: GameData, fuel_kind: str, item_id: str) -> int:
    """Một món nạp được bao nhiêu nhiên liệu loại `fuel_kind` (0 nếu không dùng được)."""
    return data.vehicles["fuels"].get(fuel_kind, {}).get(item_id, 0)


def roll_vehicle(data: GameData, biome: str, rng: random.Random) -> str | None:
    """Loại xe đỗ sẵn trong một vùng có địa hình `biome` (hoặc None)."""
    if rng.random() >= data.vehicles["zone_chance"]:
        return None
    from game.eras import available, current_year
    year = current_year(data)
    options = [(v["id"], v["biomes"][biome]) for v in data.vehicles["vehicles"]
               if biome in v["biomes"] and available(v, year)]
    if not options:
        return None
    total = sum(w for _, w in options)
    pick = rng.random() * total
    for kind, w in options:
        pick -= w
        if pick < 0:
            return kind
    return options[-1][0]
