"""Chỗ chứa đồ lục được: tủ, thùng xe bò, chum vại, kiện hàng, xác xe hơi, giỏ xe đạp,
ngách ẩn trên tường, hốc cây (data/containers.json).

Đồ nằm trên mặt đất thì nhìn là thấy, nhặt ngay (`g`). Còn đồ trong chỗ chứa
(và trên xác) phải lục mới biết: chỗ chứa chưa lục hiện dấu `?` trên bản đồ,
người chơi bấm Lục ở mục Đồ vật của khu. Màn lục
đồ có túi đồ người chơi bên trái, đồ trong chỗ chứa bên phải; từng món lần
lượt hiện ra (dòng "..." là đang lục), giống kiểu lục đồ trong các game sinh
tồn. Mỗi món tốn vài lượt (`search.entry_turns`: vũ khí, giáp lâu hơn vật
phẩm nhỏ), nhân với `speed` của loại chỗ chứa; WITS cao lục nhanh hơn. Trong
lúc lục, thế giới vẫn chạy: kẻ địch xuất hiện thì việc lục bị ngắt, món chưa
hiện vẫn nằm đó chờ lục tiếp.

Ngách ẩn và hốc cây (`hidden`) trông như tường/cây bình thường cho tới khi
người chơi để ý thấy: mỗi lượt đứng trong `notice_radius` ô có xác suất
`notice_chance + notice_per_wits × WITS` phát hiện.

Đồ bên trong chỉ được sinh lúc lục lần đầu, từ RNG riêng theo seed thế giới +
vùng + toạ độ, nên cùng seed thì cùng đồ và không làm lệch các RNG khác.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from game.data import GameData
from game.gear import Weapon
from game.loot import Pile, roll_loot
from game.world_map import DIRECTIONS_8, GameMap, Point

SEARCH_KEY = "o"


@dataclass(eq=False)
class Container:
    kind: str                      # id trong containers.json
    x: int
    y: int
    seed: str                      # hạt giống sinh đồ bên trong
    found: bool = True             # chỗ chứa ẩn: người chơi đã phát hiện chưa
    pile: Pile | None = None       # đồ bên trong; None = chưa lục lần nào
    revealed: int = 0              # số món đầu danh sách đã hiện ra
    progress: int = 0              # số lượt đã lục cho món kế tiếp

    @property
    def pos(self) -> Point:
        return (self.x, self.y)

    @property
    def opened(self) -> bool:
        return self.pile is not None

    def fill(self, data: GameData) -> Pile:
        """Sinh đồ bên trong (chỉ lần đầu)."""
        if self.pile is None:
            rule = data.containers["kinds"][self.kind]
            self.pile = roll_loot(data, rule["loot"], random.Random(self.seed))
        return self.pile


def entry_list(pile: Pile) -> list[tuple[str, object]]:
    """Thứ tự các món: trang bị, vật phẩm (theo tên), quan tiền. Cùng thứ tự với màn lục đồ."""
    out: list[tuple[str, object]] = [("gear", g) for g in pile.gear]
    out += [("item", s) for s in sorted((s for s, n in pile.items.items() if n > 0), key=lambda s: s.name)]
    if pile.scrap:
        out.append(("scrap", pile.scrap))
    return out


def entry_turns(data: GameData, kind: str, entry: tuple[str, object], wits: int, force: int = 0) -> int:
    """Số lượt để một món hiện ra khi lục."""
    rules = data.containers["search"]
    what, ref = entry
    if what == "gear":
        base = rules["entry_turns"]["weapon" if isinstance(ref, Weapon) else "armor"]
    else:
        base = rules["entry_turns"][what]
    speed = data.containers["kinds"][kind]["speed"] if kind in data.containers["kinds"] else 1.0
    turns = round(base * speed) - (1 if wits >= rules["wits_fast"] else 0)
    if speed > 1:     # chỗ chứa nặng (kiện hàng, xác xe hơi): Dùng sức cạy nhanh hơn
        turns -= force // data.rules["skill_effects"]["force_heavy_per"]
    return max(1, turns)


def _neighbors(gmap: GameMap, p: Point) -> list[Point]:
    return [(p[0] + dx, p[1] + dy) for dx, dy in DIRECTIONS_8 if gmap.in_bounds(p[0] + dx, p[1] + dy)]


def place_containers(data: GameData, gmap: GameMap, cells: set[Point], rng: random.Random,
                     seed_prefix: str, taken: set[Point] = frozenset()) -> dict[Point, Container]:
    """Chọn chỗ chứa trong một vùng. Chỉ chọn ô người chơi tới sát được (cạnh một ô
    trong `cells`). Loại có `convert: indoor` thì biến ô sàn trong nhà sát tường thành ô
    của loại đó (vd. tủ). Đổi bản đồ tại chỗ."""
    from game.world_map import Tile
    out: dict[Point, Container] = {}
    by_id = {t["id"]: t for t in data.tiles.values()}
    for kind in data.containers["kinds"].values():
        lo, hi = kind["count"]
        want = rng.randint(lo, hi)
        if not want:
            continue
        if kind.get("convert") == "indoor":
            tile = Tile.from_data(by_id[kind["tiles"][0]])
            cands = sorted(p for p in cells if p not in taken and p not in out and gmap.tile(*p).roof
                           and gmap.tile(*p).walkable
                           and any(not gmap.tile(*q).walkable and gmap.tile(*q).id != "cabinet"
                                   for q in _neighbors(gmap, p))
                           and sum(1 for q in _neighbors(gmap, p) if q in cells) >= 3)
        else:
            tile = None
            ids = set(kind["tiles"])
            cands = sorted({q for p in cells for q in _neighbors(gmap, p)
                            if q not in cells and q not in out and gmap.tile(*q).id in ids})
        rng.shuffle(cands)
        placed = 0
        for p in cands:
            if placed >= want:
                break
            if tile is not None:
                # nhà nhỏ (nhà sàn): tủ đặt trước có thể bịt lối tới chỗ này, xét lại lúc đặt
                if sum(1 for q in _neighbors(gmap, p) if q in cells) < 3 or                         any(gmap.tile(*q).id == tile.id for q in _neighbors(gmap, p)):
                    continue
                gmap.set_tile(*p, tile)
                cells.discard(p)
            placed += 1
            out[p] = Container(kind["id"], p[0], p[1], f"{seed_prefix}:{p[0]},{p[1]}:{kind['id']}",
                               found=not kind["hidden"])
    return out
