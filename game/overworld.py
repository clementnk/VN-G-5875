"""Thế giới mở: 61 vùng cả nước từ Lai Châu tới Cà Mau, sinh ngẫu nhiên theo seed (Phần 6).

Bối cảnh: Việt Nam 1858–1975. Mỗi vùng trong regions.json (Hà Nội, Huế, Thành Gia Định,
Chợ Lớn, Cần Giờ...) nằm trên một ô của lưới thế giới; đi ra mép bản đồ là sang vùng kề
bên. Bản đồ vùng sinh theo địa hình và theo năm đang chơi (mapgen.py).

- `World`: lưới vùng + seed. Bản đồ của mỗi vùng sinh từ RNG riêng
  `Random(f"{seed}:{region_id}")`, nên cùng seed thì cùng thế giới, và thứ tự
  ghé thăm các vùng không làm đổi bản đồ.
- `build_zone`: sinh bản đồ, chọn ô xuất phát, đặt thùng đồ (bảng loot của
  vùng) và các nhóm kẻ địch ban đầu (1 + danger nhóm).
- Gặp gỡ: `encounter_entries` lọc bảng theo ngày/đêm, `roll_encounter` tung
  một nhóm theo trọng số, `place_group` tìm chỗ đặt nhóm ngoài tầm nhìn.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from game.data import GameData
from game.eras import available, current_year
from game.containers import place_containers
from game.history import History, generate_history
from game.vehicles import Vehicle, roll_vehicle
from game.loot import Pile, roll_loot, weighted_choice
from game.mapgen import center_cell, generate_rows, reachable
from game.world_map import GameMap, Point, distance

START_SAFE_DISTANCE = 14  # nhóm kẻ địch ban đầu đứng cách ô xuất phát ít nhất chừng này
DIRECTION_NAMES = {
    (0, -1): "bắc", (0, 1): "nam", (1, 0): "đông", (-1, 0): "tây",
    (1, -1): "đông bắc", (-1, -1): "tây bắc", (1, 1): "đông nam", (-1, 1): "tây nam",
}


def direction_name(src: Point, dst: Point) -> str:
    dx, dy = dst[0] - src[0], dst[1] - src[1]
    # chia 8 hướng: hướng chéo khi hai trục gần bằng nhau
    sx = (dx > 0) - (dx < 0) if abs(dx) * 2 >= abs(dy) else 0
    sy = (dy > 0) - (dy < 0) if abs(dy) * 2 >= abs(dx) else 0
    return DIRECTION_NAMES.get((sx, sy), "quanh đây")


@dataclass
class ZoneLayout:
    """Kết quả sinh một vùng: bản đồ + nội dung ban đầu."""
    region: dict
    game_map: GameMap
    start: Point
    cells: set[Point]                                   # ô đi được nối với ô xuất phát
    piles: dict[Point, Pile] = field(default_factory=dict)
    groups: list[list[tuple[str, Point]]] = field(default_factory=list)  # [(enemy_id, ô)]
    vehicles: list[Vehicle] = field(default_factory=list)                # xe đỗ sẵn
    containers: dict = field(default_factory=dict)                       # chỗ chứa đồ lục được (containers.py)
    camp: object = None                                                  # khu dân cư (camps.CampPlan) hoặc None


class World:
    def __init__(self, data: GameData, seed: int, years: int | None = None, start_region: str | None = None,
                 history: History | None = None):
        """`start_region`: vùng người chơi chọn để bắt đầu (None = mặc định trong rules.json).
        `history`: lịch sử đã sinh sẵn (màn sinh thế giới), phải cùng seed và số năm."""
        self.data = data
        self.seed = seed
        self.years = years if years is not None else data.history["min_years"]
        self.start_region = start_region or data.rules["world"]["start_region"]
        # Lịch sử sinh theo seed + số năm: cùng hai số thì cùng phe, cùng cốt truyện.
        self.history: History = history or generate_history(data, seed, self.years, self.start_region)
        self.years = self.history.years
        self.by_pos = {(r["x"], r["y"]): r for r in data.regions.values()}

    def region(self, region_id: str) -> dict:
        return self.data.regions[region_id]

    def radiation(self, region_id: str) -> int:
        """Lam chướng nền của vùng: phân rã dần, cứ 80 năm sau mốc tối thiểu giảm 1 bậc."""
        decay = (self.years - self.data.history["min_years"]) // 80
        return max(0, self.region(region_id)["radiation"] - decay)

    def neighbor(self, region_id: str, dx: int, dy: int) -> dict | None:
        r = self.region(region_id)
        return self.by_pos.get((r["x"] + dx, r["y"] + dy))

    def zone_rng(self, region_id: str) -> random.Random:
        return random.Random(f"{self.seed}:{region_id}")

    def build_zone(self, region_id: str, phase: str = "day") -> ZoneLayout:
        region = self.region(region_id)
        rng = self.zone_rng(region_id)
        w, h = self.data.rules["world"]["zone_size"]
        rows = generate_rows(region["biome"], w, h, rng, region["radiation"], current_year(self.data))
        gmap = GameMap.from_rows(self.data, rows, region_id, region["name"])
        start = center_cell(gmap)
        cells = reachable(gmap, start)
        zone = ZoneLayout(region, gmap, start, cells)

        lo, hi = self.data.rules["world"]["caches_per_zone"]
        indoor = sorted(p for p in cells if gmap.tile(*p).roof)
        anywhere = sorted(cells - {start})
        for _ in range(rng.randint(lo, hi)):
            spot = rng.choice(indoor or anywhere)
            pile = roll_loot(self.data, region["loot"], rng)
            if not pile.empty:
                zone.piles.setdefault(spot, Pile()).merge(pile)

        taken = {start}
        for _ in range(1 + region["danger"]):
            members = roll_encounter(self.data, region["encounters"], phase, rng)
            far = [p for p in anywhere if distance(p, start) >= START_SAFE_DISTANCE and p not in taken]
            spots = place_group(len(members), far, cells, taken, rng)
            if spots:
                zone.groups.append(list(zip(members, spots)))
                taken.update(spots)
        self._place_machines(zone, region, anywhere, taken, rng)
        # Chỗ chứa đồ đặt sau cùng, bằng RNG riêng, để không làm đổi phần còn lại của vùng.
        busy = taken | set(zone.piles) | {v.pos for v in zone.vehicles}
        zone.containers = place_containers(self.data, gmap, cells, random.Random(f"{self.seed}:{region_id}:box"),
                                           f"{self.seed}:{region_id}", busy)
        # Khu dân cư: RNG riêng, đặt sau cùng, xa ô xuất phát và các nhóm kẻ địch.
        from game.camps import plan_camp
        zone.camp = plan_camp(self.data, self.seed, {**region, "id": region_id}, cells, start, taken,
                              busy | set(zone.containers))
        return zone

    def _place_machines(self, zone: ZoneLayout, region: dict, anywhere: list[Point], taken: set[Point],
                        rng: random.Random) -> None:
        """Xe, ngựa đỗ sẵn (có theo thời kỳ). Gọi sau cùng để không làm đổi phần còn lại của vùng."""
        v = self.data.vehicles
        free = [p for p in anywhere if p not in taken and p not in zone.piles]
        kind = roll_vehicle(self.data, region["biome"], rng)
        if kind and free:
            spot = rng.choice(free)
            vd = next(x for x in v["vehicles"] if x["id"] == kind)
            lo, hi = v["start_fuel"]
            fuel = round(vd["fuel_max"] * (lo + (hi - lo) * rng.random()))
            zone.vehicles.append(Vehicle.from_data(self.data, kind, *spot, fuel))


# --- gặp gỡ -----------------------------------------------------------------

def encounter_entries(data: GameData, table_id: str, phase: str) -> list[dict]:
    """Các mục dùng được lúc này (ngày/đêm, và đúng thời kỳ: kẻ địch có `era`). Bình minh/chạng vạng tính là ban ngày."""
    time = "night" if phase == "night" else "day"
    now = [e for e in data.encounters[table_id]["entries"] if e["time"] in ("any", time)]
    year = current_year(data)
    fit = [e for e in now if available(e, year) and all(available(data.enemies[m["enemy"]], year) for m in e["group"])]
    return fit or now


def roll_encounter_entry(data: GameData, table_id: str, phase: str, rng: random.Random) -> dict:
    return weighted_choice(encounter_entries(data, table_id, phase), rng)


def roll_encounter(data: GameData, table_id: str, phase: str, rng: random.Random) -> list[str]:
    """Danh sách id kẻ địch của một nhóm gặp gỡ."""
    entry = roll_encounter_entry(data, table_id, phase, rng)
    members: list[str] = []
    for m in entry["group"]:
        members += [m["enemy"]] * rng.randint(*m["count"])
    return members


def place_group(count: int, candidates: list[Point], cells: set[Point], taken: set[Point],
                rng: random.Random) -> list[Point]:
    """Chọn ô cho cả nhóm: con đầu ở một ô ngẫu nhiên trong `candidates`, các con
    sau ở ô trống gần đó. Rỗng nếu không còn chỗ."""
    free = [p for p in candidates if p not in taken]
    if not free or count <= 0:
        return []
    leader = rng.choice(free)
    spots = [leader]
    ring = sorted((p for p in cells if p not in taken and p != leader and distance(p, leader) <= 3),
                  key=lambda p: (distance(p, leader), p[1], p[0]))
    for p in ring:
        if len(spots) == count:
            break
        spots.append(p)
    return spots
