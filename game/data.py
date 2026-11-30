"""Nạp và kiểm tra dữ liệu game (Phần 0).

Hai lớp kiểm tra:
1. Schema: mỗi file JSON đúng cấu trúc (game/schemas/*.schema.json).
2. Tham chiếu chéo: mọi id được nhắc tới đều tồn tại, id không trùng,
   các bảng tung xúc xắc phủ đủ mặt, luật tạo nhân vật khả thi.

Chạy `python -m game.data` để kiểm tra thư mục data/.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

PACKAGE_DIR = Path(__file__).resolve().parent
DATA_DIR = PACKAGE_DIR.parent / "data"
SCHEMA_DIR = PACKAGE_DIR / "schemas"

FILES = (
    "rules",
    "skills",
    "weapons",
    "armor",
    "mutations",
    "enemies",
    "loot_tables",
    "injury_tables",
    "tiles",
    "regions",
    "encounters",
    "weather",
    "items",
    "corpses",
    "crafting",
    "talents",
    "quests",
    "history",
    "vehicles",
    "backgrounds",
    "settlements",
    "examine",
    "containers",
    "travel",
    "cases",
    "companions",
    "origins",
    "famous",
    "wounds",
    "sex",
    "camps",
    "workshop",
    "rumors",
    "living",
    "economy",
    "areas",
)
MAPS_SUBDIR = "maps"
SPAWN_PLAYER = "@"

DIE_FACES = {"d6": 6}
REQUIRED_INJURY_TABLES = ("physical", "mental")
MELEE_CATEGORIES = {"melee", "natural"}


class DataError(Exception):
    """Dữ liệu không hợp lệ. `problems` là danh sách mọi lỗi tìm được."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("Dữ liệu không hợp lệ:\n- " + "\n- ".join(problems))


@dataclass(frozen=True)
class GameData:
    rules: dict[str, Any]
    skills: dict[str, dict]
    weapons: dict[str, dict]
    armor: dict[str, dict]
    mutations: dict[str, dict]
    enemies: dict[str, dict]
    loot_tables: dict[str, dict]
    injury_tables: dict[str, dict]
    tiles: dict[str, dict]  # theo id
    maps: dict[str, dict]
    regions: dict[str, dict]
    encounters: dict[str, dict]
    weather: dict[str, dict]
    items: dict[str, dict]   # vật phẩm dùng được (Phần 7): thuốc, chem, sách, nguyên liệu
    corpses: dict[str, dict]  # đồ lục được trên xác, theo tag kẻ địch
    crafting: dict[str, Any]  # từ khoá chế tạo
    talents: dict[str, dict]  # bảng talent mở khoá bằng điểm talent (Phần 8)
    quests: dict[str, Any]    # khuôn nhiệm vụ lặp lại (Phần 9)
    history: dict[str, Any]   # chữ và luật sinh lịch sử, phe, cốt truyện (Phần 9)
    vehicles: dict[str, Any]  # phương tiện, nhiên liệu
    backgrounds: dict[str, dict]  # xuất thân chọn khi tạo nhân vật
    settlements: dict[str, Any]   # luật định cư và đồng đội (Phần 10)
    examine: dict[str, Any]       # mẫu câu xem kỹ đồ vật theo trí thông minh (game/examine.py)
    containers: dict[str, Any] = None  # chỗ chứa đồ lục được: tủ, xe bò, chum vại, ngách ẩn (game/containers.py)
    travel: dict[str, Any] = None      # luật đi nhanh từ bản đồ tổng (game/fast_travel.py)
    cases: dict[str, Any] = None       # vụ án điều tra, thật và tâm linh (game/cases.py)
    companions: dict[str, Any] = None  # tính cách đồng đội (game/companions.py)
    origins: dict[str, Any] = None     # nghề, tên cho nhân vật ngẫu nhiên (game/origins.py)
    famous: dict[str, Any] = None      # người nổi tiếng có thật, sống/chết theo số năm (game/famous.py)
    wounds: dict[str, Any] = None      # vết thương theo bộ phận cơ thể (game/wounds.py)
    sex: dict[str, Any] = None         # giới tính: tên, xưng hô, NPC phản ứng theo giới (game/sex.py)
    camps: dict[str, Any] = None       # khu dân cư: người buôn, dân, lính an ninh, mua bán (game/camps.py)
    workshop: dict[str, Any] = None    # phân rã, đập bể, đạn, ném (game/workshop.py)
    rumors: dict[str, Any] = None      # tin đồn, đời sống NPC (game/rumors.py)
    living: dict[str, Any] = None      # A-life, phòng thủ chốt, xếp hạng (alife.py, bases.py, ranking.py)
    runtime: dict[str, Any] = field(default_factory=dict)   # trạng thái đổi trong lúc chơi: "year" (eras.py)
    economy: dict[str, Any] = None     # chợ, xưởng, hậu cần, kinh doanh (economy.py, business.py)
    areas: dict[str, Any] = None       # khu vực trong vùng, phục kích, sự kiện mỗi ngày (areas.py, events.py)

    def tile_by_glyph(self, glyph: str) -> dict:
        for tile in self.tiles.values():
            if tile["glyph"] == glyph:
                return tile
        raise KeyError(glyph)


def _load_schema(name: str) -> dict:
    with open(SCHEMA_DIR / f"{name}.schema.json", encoding="utf-8") as f:
        return json.load(f)


def _read_and_check_schema(data_dir: Path) -> tuple[dict[str, Any], list[str]]:
    raw: dict[str, Any] = {}
    problems: list[str] = []
    for name in FILES:
        path = data_dir / f"{name}.json"
        if not path.exists():
            problems.append(f"{name}.json: thiếu file")
            continue
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            problems.append(f"{name}.json: JSON lỗi ở dòng {e.lineno}: {e.msg}")
            continue
        validator = Draft202012Validator(_load_schema(name))
        errors = sorted(validator.iter_errors(data), key=lambda e: list(map(str, e.absolute_path)))
        for err in errors:
            where = "/".join(map(str, err.absolute_path)) or "<gốc>"
            problems.append(f"{name}.json: {where}: {err.message}")
        raw[name] = data

    maps_dir = data_dir / MAPS_SUBDIR
    raw["maps"] = []
    if not maps_dir.is_dir():
        problems.append(f"{MAPS_SUBDIR}/: thiếu thư mục bản đồ")
        return raw, problems
    map_validator = Draft202012Validator(_load_schema("map"))
    for path in sorted(maps_dir.glob("*.json")):
        label = f"{MAPS_SUBDIR}/{path.name}"
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            problems.append(f"{label}: JSON lỗi ở dòng {e.lineno}: {e.msg}")
            continue
        for err in map_validator.iter_errors(data):
            where = "/".join(map(str, err.absolute_path)) or "<gốc>"
            problems.append(f"{label}: {where}: {err.message}")
        raw["maps"].append(data)
    if not raw["maps"] and not problems:
        problems.append(f"{MAPS_SUBDIR}/: chưa có bản đồ nào")
    return raw, problems


def _index(name: str, items: list[dict], problems: list[str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for item in items:
        if item["id"] in out:
            problems.append(f"{name}.json: id trùng '{item['id']}'")
        out[item["id"]] = item
    return out


def _cross_check(raw: dict[str, Any]) -> tuple[GameData, list[str]]:
    p: list[str] = []
    rules = raw["rules"]
    attrs = set(rules["attributes"])

    # rules: luật tạo nhân vật phải khả thi
    cc = rules["character_creation"]
    n = len(rules["attributes"])
    if cc["attribute_min"] > cc["attribute_max"]:
        p.append("rules.json: attribute_min lớn hơn attribute_max")
    if not (cc["attribute_min"] * n <= cc["attribute_total"] <= cc["attribute_max"] * n):
        p.append(
            f"rules.json: attribute_total={cc['attribute_total']} không chia được cho "
            f"{n} chỉ số trong khoảng [{cc['attribute_min']}, {cc['attribute_max']}]"
        )
    for key, parts in rules["derived"].items():
        for a in parts:
            if a not in attrs:
                p.append(f"rules.json: derived.{key} dùng chỉ số không tồn tại '{a}'")

    parts = rules["combat"]["body_parts"]
    part_ids = [bp["id"] for bp in parts]
    if len(set(part_ids)) != len(part_ids):
        p.append("rules.json: combat.body_parts có id trùng")
    if "torso" not in part_ids:
        p.append("rules.json: combat.body_parts phải có 'torso' (mục tiêu mặc định)")

    bands = rules["combat"]["band_max_distance"]
    if not bands["melee"] < bands["near"] < bands["far"]:
        p.append("rules.json: band_max_distance phải tăng dần melee < near < far")

    skills = _index("skills", raw["skills"], p)
    weapons = _index("weapons", raw["weapons"], p)
    armor = _index("armor", raw["armor"], p)
    mutations = _index("mutations", raw["mutations"], p)
    enemies = _index("enemies", raw["enemies"], p)
    loot_tables = _index("loot_tables", raw["loot_tables"], p)
    injury_tables = _index("injury_tables", raw["injury_tables"], p)

    for s in skills.values():
        if s["attribute"] not in attrs:
            p.append(f"skills.json: '{s['id']}' gắn với chỉ số không tồn tại '{s['attribute']}'")

    for w in weapons.values():
        wid = w["id"]
        if w["skill"] not in skills:
            p.append(f"weapons.json: '{wid}' dùng kỹ năng không tồn tại '{w['skill']}'")
        if w["category"] in MELEE_CATEGORIES:
            if w["skill"] != "fight" or w["range"] != "melee":
                p.append(f"weapons.json: '{wid}' là vũ khí cận chiến, phải dùng skill 'fight' và range 'melee'")
        elif w["skill"] != "shoot" or w["range"] == "melee":
            p.append(f"weapons.json: '{wid}' là vũ khí tầm xa, phải dùng skill 'shoot' và range khác 'melee'")

    for m in mutations.values():
        eff = m["effect"]
        if eff["type"] == "skill_bonus" and eff["skill"] not in skills:
            p.append(f"mutations.json: '{m['id']}' cộng cho kỹ năng không tồn tại '{eff['skill']}'")
        if eff["type"] == "attribute_bonus" and eff["attribute"] not in attrs:
            p.append(f"mutations.json: '{m['id']}' cộng cho chỉ số không tồn tại '{eff['attribute']}'")

    for e in enemies.values():
        eid = e["id"]
        if set(e["attributes"]) != attrs:
            missing = sorted(attrs - set(e["attributes"]))
            extra = sorted(set(e["attributes"]) - attrs)
            p.append(f"enemies.json: '{eid}' chỉ số sai (thiếu {missing}, thừa {extra})")
        for sk in e["skills"]:
            if sk not in skills:
                p.append(f"enemies.json: '{eid}' có kỹ năng không tồn tại '{sk}'")
        if e["weapon"] not in weapons:
            p.append(f"enemies.json: '{eid}' dùng vũ khí không tồn tại '{e['weapon']}'")
        for slot_key, slot in (("armor", "body"), ("shield", "shield")):
            item_id = e.get(slot_key)
            if item_id is None:
                continue
            if item_id not in armor:
                p.append(f"enemies.json: '{eid}' mặc giáp không tồn tại '{item_id}'")
            elif armor[item_id]["slot"] != slot:
                p.append(f"enemies.json: '{eid}' ô '{slot_key}' cần đồ slot '{slot}', '{item_id}' là '{armor[item_id]['slot']}'")
        if e["loot_table"] not in loot_tables:
            p.append(f"enemies.json: '{eid}' dùng bảng loot không tồn tại '{e['loot_table']}'")

    items = _index("items", raw["items"], p)
    stat_targets = {f"attribute:{a}" for a in attrs} | {f"skill:{s}" for s in skills}
    for it in items.values():
        where = f"items.json: '{it['id']}'"
        if "skill" in it and it["skill"] not in skills:
            p.append(f"{where}: kỹ năng không tồn tại '{it['skill']}'")
        effects = it.get("effects", [])
        mods = [m for e in effects if e["type"] == "status" for m in e["modifiers"]]
        mods += list(it.get("addiction", {}).get("modifiers", {}))
        targets = [e["target"] for e in effects if e["type"] == "permanent"]
        for key in mods + targets:
            if ":" in key and key not in stat_targets:
                p.append(f"{where}: chỉ số/kỹ năng không tồn tại '{key}'")
        if it["kind"] == "material":
            if "traits" not in it:
                p.append(f"{where}: nguyên liệu phải có 'traits'")
        elif it["kind"] == "ritual":
            pass                                   # đồ trừ tà: dùng ở nơi có vong (game/cases.py)
        elif it["kind"] == "ammo":
            pass                                   # đạn: súng tiêu mỗi phát một viên (weapons.json `ammo`)
        elif it["kind"] == "tool":
            if not it.get("uses"):
                p.append(f"{where}: dụng cụ phải có 'uses'")
        elif "effects" not in it:
            p.append(f"{where}: vật phẩm phải có 'effects'")
        elif "traits" in it:
            p.append(f"{where}: chỉ nguyên liệu mới có 'traits'")
        if it["kind"] == "chem" and "addiction" not in it:
            p.append(f"{where}: chem phải có 'addiction'")
        if it["kind"] == "collectible" and any(e["type"] != "permanent" for e in effects):
            p.append(f"{where}: collectible chỉ được có hiệu ứng 'permanent'")

        if it["kind"] == "prewar" and "lore" not in it:
            p.append(f"{where}: đồ thời trước chiến tranh phải có 'lore' (low/mid/high)")

    item_sources = {"weapon": weapons, "armor": armor, "item": items, "table": loot_tables}

    corpses = {}
    for c in raw["corpses"]:
        if c["tag"] in corpses:
            p.append(f"corpses.json: tag '{c['tag']}' bị lặp")
        corpses[c["tag"]] = c
        for d in c["drops"]:
            if d["id"] not in items:
                p.append(f"corpses.json: '{c['tag']}' rơi vật phẩm không tồn tại '{d['id']}'")
            if d["qty"][0] > d["qty"][1]:
                p.append(f"corpses.json: '{c['tag']}' qty min lớn hơn max")
    talents = _index("talents", raw["talents"], p)
    for t in talents.values():
        if t["attribute"] not in attrs:
            p.append(f"talents.json: '{t['id']}' gắn với chỉ số không tồn tại '{t['attribute']}'")
        levels = [r["level"] for r in t["ranks"]]
        if levels != sorted(levels) or len(set(levels)) != len(levels):
            p.append(f"talents.json: '{t['id']}' cấp yêu cầu của các bậc phải tăng dần")
        for r in t["ranks"]:
            for e in r["effects"]:
                if e["type"] == "modifier" and ":" in e["key"] and e["key"] not in stat_targets:
                    p.append(f"talents.json: '{t['id']}' cộng cho chỉ số/kỹ năng không tồn tại '{e['key']}'")
    lx = rules["progression"]["level_xp"]
    if lx[0] != 0 or any(b <= a for a, b in zip(lx, lx[1:])):
        p.append("rules.json: progression.level_xp phải bắt đầu từ 0 và tăng dần")
    quests = raw["quests"]
    ids = [t["id"] for t in quests["templates"]]
    if sorted(ids) != ["defend", "escort", "fetch", "investigate", "kill"]:
        p.append("quests.json: cần đúng 5 khuôn fetch, kill, defend, escort, investigate")
    for t in quests["templates"]:
        for key in ("scrap", "count", "turns"):
            if key in t and t[key][0] > t[key][1]:
                p.append(f"quests.json: '{t['id']}' {key} min lớn hơn max")
    hist = raw["history"]
    if hist["min_years"] > hist["max_years"]:
        p.append("history.json: min_years lớn hơn max_years")
    for k in hist["faction_kinds"]:
        for eid in k["members"]:
            if eid not in enemies:
                p.append(f"history.json: kiểu phe '{k['id']}' dùng kẻ địch không tồn tại '{eid}'")
    veh = raw["vehicles"]
    for kind, fuels in veh["fuels"].items():
        for iid in fuels:
            if iid not in items:
                p.append(f"vehicles.json: nhiên liệu '{kind}' dùng vật phẩm không tồn tại '{iid}'")
    for v in veh["vehicles"]:
        if v["fuel"] not in veh["fuels"]:
            p.append(f"vehicles.json: '{v['id']}' dùng loại nhiên liệu không có '{v['fuel']}'")
        tile_glyphs = {t["glyph"] for t in raw["tiles"]} | {ch for t in raw["tiles"] for ch in t.get("variants", "")}
        if v["glyph"] in tile_glyphs or (v["glyph"].islower() and v["glyph"].isascii()):
            p.append(f"vehicles.json: ký tự '{v['glyph']}' của '{v['id']}' trùng ô hoặc kẻ địch")
    backgrounds = _index("backgrounds", raw["backgrounds"], p)
    for b in backgrounds.values():
        where = f"backgrounds.json: '{b['id']}'"
        if set(b["attributes"]) != attrs:
            p.append(f"{where}: phải có đủ và chỉ 4 chỉ số")
        if sum(b["attributes"].values()) != cc["attribute_total"]:
            p.append(f"{where}: tổng chỉ số phải là {cc['attribute_total']}")
        if any(not cc["attribute_min"] <= v <= cc["attribute_max"] for v in b["attributes"].values()):
            p.append(f"{where}: chỉ số ngoài [{cc['attribute_min']}, {cc['attribute_max']}]")
        if sum(b["skills"].values()) != cc["skill_points"]:
            p.append(f"{where}: tổng điểm kỹ năng phải là {cc['skill_points']}")
        if any(v > cc["skill_max_at_creation"] for v in b["skills"].values()):
            p.append(f"{where}: kỹ năng vượt {cc['skill_max_at_creation']} lúc tạo")
        for sk in b["skills"]:
            if sk not in skills:
                p.append(f"{where}: kỹ năng không tồn tại '{sk}'")
        if b["weapon"] not in weapons or b["armor"] not in armor:
            p.append(f"{where}: vũ khí hoặc giáp không tồn tại")
        for iid in b["items"]:
            if iid not in items:
                p.append(f"{where}: vật phẩm không tồn tại '{iid}'")
    st = raw["settlements"]
    for iid in st["food_items"]:
        if iid not in items:
            p.append(f"settlements.json: đồ ăn không tồn tại '{iid}'")
    for jid, job in st["jobs"].items():
        if job["skill"] and job["skill"] not in skills:
            p.append(f"settlements.json: việc '{jid}' dùng kỹ năng không tồn tại '{job['skill']}'")
    crafting = raw["crafting"]
    traits = {t for it in items.values() for t in it.get("traits", {})}
    for el in crafting["elements"]:
        if el["trait"] not in traits:
            p.append(f"crafting.json: nguyên tố '{el['id']}' dùng tính chất không nguyên liệu nào có '{el['trait']}'")
    for f in crafting["focus"]:
        if f["key"] not in stat_targets | {"armor"}:
            p.append(f"crafting.json: focus '{f['key']}' không phải chỉ số/kỹ năng")
    for t in loot_tables.values():
        for i, entry in enumerate(t["entries"]):
            where = f"loot_tables.json: '{t['id']}' mục {i}"
            kind = entry["kind"]
            if kind in item_sources:
                if "id" not in entry:
                    p.append(f"{where}: kind '{kind}' cần có id")
                elif entry["id"] not in item_sources[kind]:
                    p.append(f"{where}: {kind} không tồn tại '{entry['id']}'")
                if "qty" in entry and kind != "item":
                    p.append(f"{where}: kind '{kind}' không dùng qty")
                elif "qty" in entry and entry["qty"][0] > entry["qty"][1]:
                    p.append(f"{where}: qty min lớn hơn max")
            else:
                if "id" in entry:
                    p.append(f"{where}: kind '{kind}' không được có id")
                if kind == "scrap":
                    if "qty" not in entry:
                        p.append(f"{where}: kind 'scrap' cần có qty")
                    elif entry["qty"][0] > entry["qty"][1]:
                        p.append(f"{where}: qty min lớn hơn max")
                elif "qty" in entry:
                    p.append(f"{where}: kind '{kind}' không dùng qty")

    penalty_targets = attrs | set(skills)
    for req in REQUIRED_INJURY_TABLES:
        if req not in injury_tables:
            p.append(f"injury_tables.json: thiếu bảng bắt buộc '{req}'")
    for t in injury_tables.values():
        faces = DIE_FACES[t["die"]]
        rolls = [e["roll"] for e in t["entries"]]
        if sorted(rolls) != list(range(1, faces + 1)):
            p.append(
                f"injury_tables.json: '{t['id']}' phải có đúng mỗi mặt 1..{faces} một lần, "
                f"đang có {sorted(rolls)}"
            )
        for e in t["entries"]:
            pen = e.get("penalty")
            if pen and pen["target"] not in penalty_targets:
                p.append(
                    f"injury_tables.json: '{t['id']}' mặt {e['roll']} phạt vào mục không tồn tại '{pen['target']}'"
                )

    tiles = _index("tiles", raw["tiles"], p)
    glyphs: dict[str, str] = {}
    for tile in tiles.values():
        g = tile["glyph"]
        if g in glyphs:
            p.append(f"tiles.json: ký tự '{g}' dùng cho cả '{glyphs[g]}' và '{tile['id']}'")
        glyphs[g] = tile["id"]
        if g == SPAWN_PLAYER or g.islower() or g == " ":
            p.append(f"tiles.json: '{tile['id']}' dùng ký tự dành riêng '{g}' (khoảng trắng, '@' và chữ thường)")
    if "floor" not in tiles:
        p.append("tiles.json: phải có ô 'floor' (đặt dưới điểm xuất phát và điểm sinh địch)")

    maps: dict[str, dict] = {}
    for m in raw["maps"]:
        label = f"maps/'{m['id']}'"
        if m["id"] in maps:
            p.append(f"{label}: id bản đồ trùng")
        maps[m["id"]] = m
        widths = {len(r) for r in m["rows"]}
        if len(widths) != 1:
            p.append(f"{label}: các hàng phải dài bằng nhau, đang có độ dài {sorted(widths)}")
        starts = sum(r.count(SPAWN_PLAYER) for r in m["rows"])
        if starts != 1:
            p.append(f"{label}: cần đúng 1 điểm xuất phát '@', đang có {starts}")
        unknown = sorted({c for r in m["rows"] for c in r} - set(glyphs) - set(m["spawns"]) - {SPAWN_PLAYER})
        if unknown:
            p.append(f"{label}: ký tự không rõ nghĩa {unknown}")
        for key, enemy_id in m["spawns"].items():
            if enemy_id not in enemies:
                p.append(f"{label}: điểm sinh '{key}' trỏ tới kẻ địch không tồn tại '{enemy_id}'")

    # Phần 6: vùng, gặp gỡ, thời tiết
    regions = _index("regions", raw["regions"], p)
    encounters = _index("encounters", raw["encounters"], p)
    weather = _index("weather", raw["weather"], p)
    cells: dict[tuple[int, int], str] = {}
    for r in regions.values():
        where = f"regions.json: '{r['id']}'"
        if (r["x"], r["y"]) in cells:
            p.append(f"{where}: trùng ô ({r['x']}, {r['y']}) với '{cells[(r['x'], r['y'])]}'")
        cells[(r["x"], r["y"])] = r["id"]
        if r["encounters"] not in encounters:
            p.append(f"{where}: bảng gặp gỡ không tồn tại '{r['encounters']}'")
        if r["loot"] not in loot_tables:
            p.append(f"{where}: bảng loot không tồn tại '{r['loot']}'")
    world = rules["world"]
    if world["start_region"] not in regions:
        p.append(f"rules.json: start_region không tồn tại '{world['start_region']}'")
    if world["start_weather"] not in weather:
        p.append(f"rules.json: start_weather không tồn tại '{world['start_weather']}'")
    if world["caches_per_zone"][0] > world["caches_per_zone"][1]:
        p.append("rules.json: caches_per_zone min lớn hơn max")
    for t in encounters.values():
        for i, entry in enumerate(t["entries"]):
            for member in entry["group"]:
                where = f"encounters.json: '{t['id']}' mục {i}"
                if member["enemy"] not in enemies:
                    p.append(f"{where}: kẻ địch không tồn tại '{member['enemy']}'")
                elif "glyph" not in enemies[member["enemy"]]:
                    p.append(f"{where}: '{member['enemy']}' cần có 'glyph' để sinh ngẫu nhiên")
                if member["count"][0] > member["count"][1]:
                    p.append(f"{where}: count min lớn hơn max")
        for phase in ("day", "night"):
            if not any(e["time"] in ("any", phase) for e in t["entries"]):
                p.append(f"encounters.json: '{t['id']}' không có mục nào cho '{phase}'")
    for w in weather.values():
        for nxt in w["next"]:
            if nxt not in weather:
                p.append(f"weather.json: '{w['id']}' chuyển sang thời tiết không tồn tại '{nxt}'")

    ex = raw["examine"]
    if ex["attribute"] not in attrs:
        p.append(f"examine.json: chỉ số không tồn tại '{ex['attribute']}'")
    if ex["thresholds"]["mid"] > ex["thresholds"]["high"]:
        p.append("examine.json: ngưỡng 'mid' phải nhỏ hơn hoặc bằng 'high'")
    needed = {it["kind"] for it in items.values()}
    needed |= {w["category"] for w in weapons.values() if w["category"] != "natural"} | {"body", "shield"}
    for kind in sorted(needed - set(ex["low"])):
        p.append(f"examine.json: thiếu câu đoán mò cho loại '{kind}'")
    for w in weapons.values():
        for sp in w["special"]:
            if sp not in ex["special"]:
                p.append(f"examine.json: thiếu tên hiệu ứng vũ khí '{sp}'")

    cont = raw["containers"]
    cont_kinds = {}
    for k in cont["kinds"]:
        if k["id"] in cont_kinds:
            p.append(f"containers.json: id trùng '{k['id']}'")
        cont_kinds[k["id"]] = k
        for t in k["tiles"]:
            if t not in tiles:
                p.append(f"containers.json: '{k['id']}' dùng ô không tồn tại '{t}'")
        if k["loot"] not in loot_tables:
            p.append(f"containers.json: '{k['id']}' dùng bảng loot không tồn tại '{k['loot']}'")
        if k["count"][0] > k["count"][1]:
            p.append(f"containers.json: '{k['id']}' count phải là [ít nhất, nhiều nhất]")
    containers = {"search": cont["search"], "kinds": cont_kinds}
    travel = raw["travel"]
    for level, imp in raw["rules"]["important"].items():
        if imp.get("armor") and imp["armor"] not in armor:
            p.append(f"rules.json: important.{level} dùng giáp không tồn tại '{imp['armor']}'")
    famous = raw["famous"]
    seen_famous: set[str] = set()
    for person in famous["people"]:
        if person["id"] in seen_famous:
            p.append(f"famous.json: trùng id '{person['id']}'")
        seen_famous.add(person["id"])
        if person["region"] not in regions:
            p.append(f"famous.json: '{person['id']}' ở vùng không tồn tại '{person['region']}'")
        item = person["gift"].get("item")
        if item and item not in items:
            p.append(f"famous.json: '{person['id']}' tặng vật phẩm không tồn tại '{item}'")
    if famous["death_age"][0] > famous["death_age"][1]:
        p.append("famous.json: death_age phải là [ít nhất, nhiều nhất]")
    wraw = raw["wounds"]
    by_id: dict[str, dict] = {}
    stat_keys = set(raw["rules"]["attributes"]) | set(skills) | {"speed"}
    for wd in wraw["wounds"]:
        if wd["id"] in by_id:
            p.append(f"wounds.json: trùng id '{wd['id']}'")
        by_id[wd["id"]] = wd
        for iid in wd["treat"]["items"]:
            if iid not in items:
                p.append(f"wounds.json: '{wd['id']}' cần vật phẩm không tồn tại '{iid}'")
        for key in [*wd["fx"], *(wd.get("perm") or {}).get("fx", {})]:
            if key not in stat_keys:
                p.append(f"wounds.json: '{wd['id']}' tác động lên chỉ số/kỹ năng không có '{key}'")
        if wd.get("lethal") and wd["part"] not in ("head", "torso"):
            p.append(f"wounds.json: '{wd['id']}' chỉ đầu và thân mới có vết thương chết ngay")
    for part in ("head", "torso", "arm", "leg"):
        sevs = {wd["sev"] for wd in wraw["wounds"] if wd["part"] == part}
        if sevs != {1, 2, 3, 4, 5}:
            p.append(f"wounds.json: bộ phận '{part}' phải có đủ 5 mức nặng, đang có {sorted(sevs)}")
    for wid, w in weapons.items():
        if not w.get("wound_type") and w["category"] not in wraw["rules"]["default_types"]:
            p.append(f"weapons.json: '{wid}' cần wound_type (nhóm '{w['category']}' không có loại mặc định)")
    wounds = {**wraw, "by_id": by_id}
    cases = raw["cases"]
    sp = cases["spirit"]
    for tid, t in sp["types"].items():
        if items.get(t["item"], {}).get("kind") != "ritual":
            p.append(f"cases.json: vong '{tid}' cần đồ trừ tà không tồn tại '{t['item']}'")
        for sign in t["signs"]:
            if sign not in sp["signs"]:
                p.append(f"cases.json: vong '{tid}' dùng dấu hiệu không tồn tại '{sign}'")
    sets = [frozenset(t["signs"]) for t in sp["types"].values()]
    if len(set(sets)) != len(sets):
        p.append("cases.json: hai loại vong có cùng bộ dấu hiệu, không phân biệt được")
    for sc in sp["scenarios"]:
        for tid in sc["types"]:
            if tid not in sp["types"]:
                p.append(f"cases.json: vụ '{sc['id']}' dùng loại vong không tồn tại '{tid}'")
    for r in cases["rituals"]:
        if items.get(r["item"], {}).get("kind") != "ritual":
            p.append(f"cases.json: công thức trừ tà ra món không tồn tại '{r['item']}'")
        for mid in r["needs"]:
            if items.get(mid, {}).get("kind") != "material":
                p.append(f"cases.json: công thức '{r['item']}' cần nguyên liệu không tồn tại '{mid}'")
    for tid, t in sp["types"].items():
        if t["item"] not in {r["item"] for r in cases["rituals"]}:
            p.append(f"cases.json: không có công thức chế '{t['item']}'")
    for occ in raw["origins"]["occupations"]:
        where = f"origins.json: nghề '{occ['name']}'"
        if occ["weapon"] not in weapons or occ["armor"] not in armor:
            p.append(f"{where}: vũ khí/giáp không tồn tại")
        for k in occ["items"]:
            if k not in items:
                p.append(f"{where}: vật phẩm không tồn tại '{k}'")
        for k in occ["skills"]:
            if k not in skills:
                p.append(f"{where}: kỹ năng không tồn tại '{k}'")
        for k in occ["attributes"]:
            if k not in attrs:
                p.append(f"{where}: chỉ số không tồn tại '{k}'")
        if occ["name"] in {b["name"] for b in backgrounds.values()}:
            p.append(f"{where}: trùng tên với xuất thân có sẵn")
    eco = raw["economy"]
    named = set(eco["consumption"]) | set(eco["faction_upkeep"]) | set(eco["ruins"]["books"])
    for y in eco["ruins"]["yields"].values():
        named |= {i for i in y if i != "sach"}
    for fid, f in eco["facilities"].items():
        named |= set(f.get("outputs", {})) | set(f.get("inputs", {}))
        for r in f.get("recipes", []):
            named |= set(r["inputs"]) | set(r["outputs"])
        for b in f["biomes"]:
            if b not in {r["biome"] for r in regions.values()}:
                p.append(f"economy.json: xưởng '{fid}' có địa hình lạ '{b}'")
    for iid in sorted(named - set(items)):
        p.append(f"economy.json: vật phẩm không tồn tại '{iid}'")
    camps = raw["camps"]
    for sid, shop in camps["shops"].items():
        for iid, (lo, hi) in shop["stock"].items():
            if iid not in items:
                p.append(f"camps.json: sạp '{sid}' bán vật phẩm không tồn tại '{iid}'")
            if lo > hi:
                p.append(f"camps.json: sạp '{sid}' có số lượng '{iid}' sai ({lo} > {hi})")
    for iid in camps["trade"]["item_prices"]:
        if iid not in items:
            p.append(f"camps.json: giá cho vật phẩm không tồn tại '{iid}'")
    for iid, it in items.items():
        if it.get("kind") not in camps["trade"]["kind_prices"] and iid not in camps["trade"]["item_prices"]:
            p.append(f"camps.json: vật phẩm '{iid}' không có giá")
    for kind in ("nguoi_buon", "dan_cu", "linh_an_ninh"):
        if kind not in enemies:
            p.append(f"enemies.json: thiếu loại người của khu dân cư '{kind}'")
    ws = raw["workshop"]
    caps = set(ws["capabilities"])
    tiles_ids = {t["id"] for t in (raw["tiles"] if isinstance(raw["tiles"], list) else raw["tiles"].values())}

    def check_recipe(where_: str, r: dict) -> None:
        for group in r["needs"]:
            for cap in group:
                if cap not in caps:
                    p.append(f"workshop.json: {where_} cần việc không có '{cap}'")
        for iid, (lo, hi) in r["yield"].items():
            if iid not in items:
                p.append(f"workshop.json: {where_} ra vật phẩm không có '{iid}'")
            if lo > hi:
                p.append(f"workshop.json: {where_} số lượng '{iid}' sai ({lo} > {hi})")
    for wid, uses in ws["weapon_tools"].items():
        if wid not in weapons:
            p.append(f"workshop.json: dụng cụ là vũ khí không có '{wid}'")
        for cap in uses:
            if cap not in caps:
                p.append(f"workshop.json: vũ khí '{wid}' làm việc không có '{cap}'")
    for iid, it in items.items():
        for cap in it.get("uses", []):
            if cap not in caps:
                p.append(f"items.json: dụng cụ '{iid}' làm việc không có '{cap}'")
    for tid, o in ws["objects"].items():
        if tid not in tiles_ids:
            p.append(f"workshop.json: ô không có '{tid}'")
        if o["into"] not in tiles_ids:
            p.append(f"workshop.json: '{tid}' thành ô không có '{o['into']}'")
        for cap in o.get("smash", []):
            if cap not in caps:
                p.append(f"workshop.json: đập '{tid}' cần việc không có '{cap}'")
        check_recipe(f"ô '{tid}'", o)
    for gid, r in ws["gear"]["by_id"].items():
        if gid not in weapons and gid not in armor:
            p.append(f"workshop.json: trang bị không có '{gid}'")
        if r:
            check_recipe(f"trang bị '{gid}'", r)
    for cat, r in ws["gear"]["weapon"].items():
        check_recipe(f"nhóm vũ khí '{cat}'", r)
    check_recipe("áo giáp", ws["gear"]["armor"])
    for iid, r in ws["items"]["by_id"].items():
        if iid not in items:
            p.append(f"workshop.json: vật phẩm không có '{iid}'")
        check_recipe(f"vật phẩm '{iid}'", r)
    for kind, r in ws["items"]["kind"].items():
        check_recipe(f"loại vật phẩm '{kind}'", r)
    for r in ws["recipes"]:
        for iid in [r["item"], *r["needs"]]:
            if iid not in items:
                p.append(f"workshop.json: công thức dùng vật phẩm không có '{iid}'")
    for w in weapons.values():
        ammo = w.get("ammo")
        if ammo and ammo != "self" and items.get(ammo, {}).get("kind") != "ammo":
            p.append(f"weapons.json: '{w['id']}' dùng đạn không có '{ammo}'")
    rm = raw["rumors"]
    for did, d in rm["deeds"].items():
        for ev in d["events"]:
            if not isinstance(rm["events"].get(ev), dict):
                p.append(f"rumors.json: việc '{did}' dẫn tới sự kiện không có '{ev}'")
    for eid, ev in rm["events"].items():
        if isinstance(ev, dict) and ev.get("kind") not in enemies:
            p.append(f"rumors.json: sự kiện '{eid}' dùng loại người không có '{ev.get('kind')}'")
    for iid in rm["gifts"]["items"]:
        if iid not in items:
            p.append(f"rumors.json: quà là vật phẩm không có '{iid}'")
    for kind in raw["sex"]["reactions"]:
        if kind != "famous" and kind not in enemies:
            p.append(f"sex.json: phản ứng cho loại NPC không tồn tại '{kind}'")
    for tid, t in raw["companions"]["traits"].items():
        for pref in t["prefers"]:
            if pref not in attrs and pref not in skills:
                p.append(f"companions.json: tính cách '{tid}' ưa thứ không tồn tại '{pref}'")
    for a, b in raw["companions"]["conflicts"]:
        for t in (a, b):
            if t not in raw["companions"]["traits"]:
                p.append(f"companions.json: tính cách không tồn tại '{t}'")
    _check_areas(raw["areas"], items, enemies, skills, p)
    if travel["find_table"] not in loot_tables:
        p.append(f"travel.json: bảng loot không tồn tại '{travel['find_table']}'")
    for b in {r["biome"] for r in regions.values()}:
        if b not in travel["hours_per_hop"]:
            p.append(f"travel.json: thiếu thời gian đi cho địa hình '{b}'")

    data = GameData(
        rules=rules,
        skills=skills,
        weapons=weapons,
        armor=armor,
        mutations=mutations,
        enemies=enemies,
        loot_tables=loot_tables,
        injury_tables=injury_tables,
        tiles=tiles,
        maps=maps,
        regions=regions,
        encounters=encounters,
        weather=weather,
        items=items,
        corpses=corpses,
        crafting=crafting,
        talents=talents,
        quests=quests,
        history=hist,
        vehicles=veh,
        backgrounds=backgrounds,
        settlements=st,
        containers=containers,
        travel=travel,
        cases=cases,
        companions=raw["companions"],
        origins=raw["origins"],
        famous=famous,
        wounds=wounds,
        sex=raw["sex"],
        camps=raw["camps"],
        workshop=raw["workshop"],
        rumors=raw["rumors"],
        living=raw["living"],
        economy=raw["economy"],
        areas=raw["areas"],
        examine=ex,
    )
    return data, p


def _check_areas(areas: dict, items: dict, enemies: dict, skills: dict, p: list[str]) -> None:
    """Sự kiện mỗi ngày: đồ, kẻ địch, kỹ năng phải có thật; lựa chọn có kết quả."""
    seen: set[str] = set()
    kinds = set(areas["areas"]["kinds"])
    for ev in areas["daily"]["events"]:
        where = f"areas.json: sự kiện '{ev['id']}'"
        if ev["id"] in seen:
            p.append(f"{where}: id trùng")
        seen.add(ev["id"])
        for k in ev.get("where", []):
            if k not in kinds:
                p.append(f"{where}: kiểu khu vực không tồn tại '{k}'")
        for ch in ev["choices"]:
            if ch.get("need_item") and ch["need_item"] not in items:
                p.append(f"{where}: vật phẩm không tồn tại '{ch['need_item']}'")
            check = ch.get("check")
            if check and check["skill"] not in skills:
                p.append(f"{where}: kỹ năng không tồn tại '{check['skill']}'")
            outs = [ch[k] for k in ("result", "success", "fail") if k in ch]
            if check and not ("success" in ch and "fail" in ch):
                p.append(f"{where}: lựa chọn có tung xúc xắc phải có success và fail")
            if not check and "result" not in ch:
                p.append(f"{where}: lựa chọn '{ch['text']}' thiếu result")
            for o in outs:
                for iid in o.get("items", {}):
                    if iid not in items:
                        p.append(f"{where}: vật phẩm không tồn tại '{iid}'")
                for eid in o.get("fight", []):
                    if eid not in enemies:
                        p.append(f"{where}: kẻ địch không tồn tại '{eid}'")


def validate(data_dir: Path | str = DATA_DIR) -> list[str]:
    """Trả về danh sách lỗi; rỗng nghĩa là dữ liệu hợp lệ."""
    raw, problems = _read_and_check_schema(Path(data_dir))
    if problems:
        # Không kiểm tra chéo khi cấu trúc còn sai, tránh lỗi dây chuyền.
        return problems
    _, problems = _cross_check(raw)
    return problems


def load_game_data(data_dir: Path | str = DATA_DIR) -> GameData:
    """Nạp toàn bộ dữ liệu. Ném DataError nếu có bất kỳ lỗi nào."""
    raw, problems = _read_and_check_schema(Path(data_dir))
    if problems:
        raise DataError(problems)
    data, problems = _cross_check(raw)
    if problems:
        raise DataError(problems)
    return data


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    data_dir = Path(argv[0]) if argv else DATA_DIR
    try:
        data = load_game_data(data_dir)
    except DataError as e:
        print(e)
        return 1
    print(
        f"Dữ liệu hợp lệ: {len(data.skills)} kỹ năng, {len(data.weapons)} vũ khí, "
        f"{len(data.armor)} giáp, {len(data.mutations)} mutation, {len(data.enemies)} kẻ địch, "
        f"{len(data.loot_tables)} bảng loot, {len(data.injury_tables)} bảng thương tích, "
        f"{len(data.tiles)} loại ô, {len(data.maps)} bản đồ, {len(data.regions)} vùng, "
        f"{len(data.encounters)} bảng gặp gỡ, {len(data.weather)} kiểu thời tiết, "
        f"{len(data.items)} vật phẩm."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
