"""Bảng loot có trọng số và đống đồ trên bản đồ (Phần 6).

- `weighted_choice`: chọn một mục theo trường `weight`. Dùng chung cho loot,
  gặp gỡ (encounters.json) và thời tiết.
- `roll_loot`: tung một bảng trong loot_tables.json `rolls` lần, ra một
  `Pile` (quan tiền + đồ). Đồ nhặt được không còn mới: độ bền (`rating`) tung
  ngẫu nhiên từ 1 tới mức tối đa.
- `Pile`: đống đồ nằm trên một ô (xác kẻ địch, thùng đồ). Người chơi nhặt
  bằng nút Nhặt. Có quan tiền, trang bị và vật phẩm dùng được (Phần 7,
  `kind: "item"` trong bảng loot, đếm theo số lượng).

Mọi hàm nhận RNG từ ngoài vào, không dùng `random` toàn cục.
"""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, field
from typing import Sequence, TypeVar

from game.data import GameData
from game.gear import Armor, Weapon
from game.items import Supply

T = TypeVar("T")
Gear = Weapon | Armor


def weighted_choice(entries: Sequence[T], rng: random.Random, weight=lambda e: e["weight"]) -> T:
    """Chọn một mục, xác suất tỉ lệ với trọng số."""
    total = sum(weight(e) for e in entries)
    if total <= 0:
        raise ValueError("Tổng trọng số phải lớn hơn 0")
    pick = rng.random() * total
    for e in entries:
        pick -= weight(e)
        if pick < 0:
            return e
    return entries[-1]


@dataclass
class Pile:
    scrap: int = 0
    gear: list[Gear] = field(default_factory=list)
    items: Counter[Supply] = field(default_factory=Counter)

    @property
    def empty(self) -> bool:
        return self.scrap == 0 and not self.gear and not +self.items

    def merge(self, other: "Pile") -> None:
        self.scrap += other.scrap
        self.gear.extend(other.gear)
        self.items.update(other.items)

    def describe(self) -> str:
        parts = ([f"{self.scrap} quan tiền"] if self.scrap else []) + [gear_label(g) for g in self.gear]
        parts += [supply_label(s, n) for s, n in sorted(self.items.items(), key=lambda kv: kv[0].name) if n > 0]
        return ", ".join(parts) if parts else "không có gì"


def supply_label(s: Supply, count: int) -> str:
    return f"{s.name} x{count}" if count > 1 else s.name


def gear_label(g: Gear) -> str:
    if g.broken:
        return f"{g.name} (hỏng)"
    return f"{g.name} ({g.rating}/{g.max_rating})" if g.max_rating else g.name


def make_gear(data: GameData, kind: str, item_id: str, rng: random.Random) -> Gear:
    g = Weapon.from_data(data, item_id) if kind == "weapon" else Armor.from_data(data, item_id)
    if g.max_rating > 1:
        g.rating = rng.randint(1, g.max_rating)
    return g


def roll_entries(data: GameData, table_id: str, rng: random.Random) -> list[dict]:
    """Các mục trúng khi tung bảng (dùng để đo tần suất trong test)."""
    from game.eras import entry_ok
    table = data.loot_tables[table_id]
    entries = [e for e in table["entries"] if entry_ok(data, e)]     # đồ chưa ra đời / hết thời thì bỏ
    if not entries:
        return []
    return [weighted_choice(entries, rng) for _ in range(table["rolls"])]


def roll_loot(data: GameData, table_id: str, rng: random.Random) -> Pile:
    """Loot chỉ gồm trang bị (vũ khí/giáp/khiên) hoặc tiền (`scrap`) — không rơi vật liệu chế tạo."""
    pile = Pile()
    for entry in roll_entries(data, table_id, rng):
        kind = entry["kind"]
        if kind == "scrap":
            pile.scrap += rng.randint(*entry["qty"])
        elif kind in ("weapon", "armor"):
            pile.gear.append(make_gear(data, kind, entry["id"], rng))
        elif kind == "table":
            sub = roll_loot(data, entry["id"], rng)
            pile.scrap += sub.scrap
            pile.gear += sub.gear
        elif kind == "item":
            # Quy đổi các mục vật liệu/đồ lẻ thành tiền (giữ nguyên chuỗi RNG ổn định)
            qty = rng.randint(*entry["qty"]) if "qty" in entry else 1
            unit = max(1, int(data.items.get(entry["id"], {}).get("value", 2)) // 2)
            pile.scrap += unit * max(1, qty)
    return pile
