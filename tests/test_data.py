import json
import shutil

import pytest

from game.data import DATA_DIR, FILES, DataError, load_game_data, main, validate


@pytest.fixture
def data_copy(tmp_path):
    """Bản sao thư mục data/ để làm hỏng có chủ đích."""
    for name in FILES:
        shutil.copy(DATA_DIR / f"{name}.json", tmp_path / f"{name}.json")
    shutil.copytree(DATA_DIR / "maps", tmp_path / "maps")
    return tmp_path


def edit(data_dir, name, fn):
    path = data_dir / f"{name}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    fn(data)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def find(items, item_id):
    return next(i for i in items if i["id"] == item_id)


def assert_problem(data_dir, *fragments):
    problems = validate(data_dir)
    joined = "\n".join(problems)
    for frag in fragments:
        assert frag in joined, f"Không thấy '{frag}' trong:\n{joined}"
    with pytest.raises(DataError):
        load_game_data(data_dir)


# --- dữ liệu thật -----------------------------------------------------------

def test_real_data_is_valid():
    assert validate() == []


def test_load_indexes_by_id():
    data = load_game_data()
    assert data.rules["attributes"] == ["strength", "agility", "wits", "empathy"]
    assert len(data.skills) == 12
    assert data.weapons["sung_minie"]["skill"] == "shoot"
    assert set(data.injury_tables) >= {"physical", "mental"}


def test_every_attribute_has_three_skills():
    data = load_game_data()
    for attr in data.rules["attributes"]:
        assert sum(s["attribute"] == attr for s in data.skills.values()) == 3


def test_cli_ok(capsys):
    assert main([]) == 0
    assert "Dữ liệu hợp lệ" in capsys.readouterr().out


def test_cli_reports_errors(data_copy, capsys):
    (data_copy / "armor.json").unlink()
    assert main([str(data_copy)]) == 1
    assert "armor.json: thiếu file" in capsys.readouterr().out


# --- lỗi schema -------------------------------------------------------------

def test_missing_file(data_copy):
    (data_copy / "skills.json").unlink()
    assert_problem(data_copy, "skills.json: thiếu file")


def test_broken_json(data_copy):
    (data_copy / "weapons.json").write_text("[{", encoding="utf-8")
    assert_problem(data_copy, "weapons.json: JSON lỗi")


def test_weapon_damage_out_of_range(data_copy):
    edit(data_copy, "weapons", lambda d: find(d, "sung_mat49").update(damage=9))
    index = [w["id"] for w in json.loads((data_copy / "weapons.json").read_text(encoding="utf-8"))].index("sung_mat49")
    assert_problem(data_copy, f"weapons.json: {index}/damage")


def test_unknown_field_rejected(data_copy):
    edit(data_copy, "armor", lambda d: find(d, "ao_vai").update(colour="red"))
    assert_problem(data_copy, "armor.json: 0", "colour")


def test_bad_mutation_effect(data_copy):
    edit(data_copy, "mutations", lambda d: d[0].update(effect={"type": "skill_bonus"}))
    assert_problem(data_copy, "mutations.json: 0/effect")


# --- lỗi tham chiếu chéo -----------------------------------------------------

def test_duplicate_id(data_copy):
    edit(data_copy, "skills", lambda d: d.append(dict(d[0])))
    assert_problem(data_copy, "id trùng 'fight'")


def test_skill_with_unknown_attribute(data_copy):
    edit(data_copy, "skills", lambda d: find(d, "tech").update(attribute="luck"))
    assert_problem(data_copy, "'tech' gắn với chỉ số không tồn tại 'luck'")


def test_weapon_unknown_skill(data_copy):
    edit(data_copy, "weapons", lambda d: find(d, "sung_mat49").update(skill="hacking"))
    assert_problem(data_copy, "'sung_mat49' dùng kỹ năng không tồn tại 'hacking'")


def test_melee_weapon_must_use_fight(data_copy):
    edit(data_copy, "weapons", lambda d: find(d, "bua_ta").update(skill="shoot"))
    assert_problem(data_copy, "'bua_ta' là vũ khí cận chiến")


def test_ranged_weapon_cannot_be_melee_range(data_copy):
    edit(data_copy, "weapons", lambda d: find(d, "sung_mat49").update(range="melee"))
    assert_problem(data_copy, "'sung_mat49' là vũ khí tầm xa")


def test_mutation_unknown_skill(data_copy):
    edit(data_copy, "mutations", lambda d: find(d, "night_eyes")["effect"].update(skill="x"))
    assert_problem(data_copy, "'night_eyes' cộng cho kỹ năng không tồn tại 'x'")


def test_enemy_references(data_copy):
    def corrupt(d):
        e = find(d, "scavver")
        e.update(weapon="laser_sword", armor="cape", loot_table="nope")
        e["skills"]["juggle"] = 1
        del e["attributes"]["empathy"]
    edit(data_copy, "enemies", corrupt)
    assert_problem(
        data_copy,
        "vũ khí không tồn tại 'laser_sword'",
        "giáp không tồn tại 'cape'",
        "bảng loot không tồn tại 'nope'",
        "kỹ năng không tồn tại 'juggle'",
        "thiếu ['empathy']",
    )


def test_enemy_without_armor_is_fine(data_copy):
    edit(data_copy, "enemies", lambda d: find(d, "scavver").update(armor=None))
    assert validate(data_copy) == []


def test_loot_unknown_item(data_copy):
    edit(data_copy, "loot_tables", lambda d: find(d, "human_common")["entries"].append(
        {"kind": "weapon", "id": "ghost_gun", "weight": 1}))
    assert_problem(data_copy, "weapon không tồn tại 'ghost_gun'")


def test_loot_scrap_needs_valid_qty(data_copy):
    def corrupt(d):
        entries = find(d, "critter_drop")["entries"]
        entries.append({"kind": "scrap", "weight": 1})
        entries.append({"kind": "scrap", "weight": 1, "qty": [5, 2]})
    edit(data_copy, "loot_tables", corrupt)
    assert_problem(data_copy, "kind 'scrap' cần có qty", "qty min lớn hơn max")


def test_loot_item_needs_id(data_copy):
    edit(data_copy, "loot_tables", lambda d: find(d, "critter_drop")["entries"].append(
        {"kind": "armor", "weight": 1}))
    assert_problem(data_copy, "kind 'armor' cần có id")


def test_injury_table_must_cover_all_faces(data_copy):
    edit(data_copy, "injury_tables", lambda d: find(d, "physical")["entries"].pop(3))
    assert_problem(data_copy, "'physical' phải có đúng mỗi mặt 1..6")


def test_injury_table_duplicate_face(data_copy):
    edit(data_copy, "injury_tables", lambda d: find(d, "mental")["entries"][1].update(roll=1))
    assert_problem(data_copy, "'mental' phải có đúng mỗi mặt 1..6")


def test_injury_penalty_target(data_copy):
    edit(data_copy, "injury_tables", lambda d: find(d, "physical")["entries"][1]["penalty"].update(
        target="charisma"))
    assert_problem(data_copy, "phạt vào mục không tồn tại 'charisma'")


def test_required_injury_table(data_copy):
    edit(data_copy, "injury_tables", lambda d: d.remove(find(d, "mental")))
    assert_problem(data_copy, "thiếu bảng bắt buộc 'mental'")


def test_impossible_creation_rules(data_copy):
    edit(data_copy, "rules", lambda d: d["character_creation"].update(attribute_total=20))
    assert_problem(data_copy, "attribute_total=20")


def test_derived_unknown_attribute(data_copy):
    edit(data_copy, "rules", lambda d: d["derived"].update(health_max=["endurance"]))
    assert_problem(data_copy, "derived.health_max dùng chỉ số không tồn tại 'endurance'")


def test_enemy_armor_slot_mismatch(data_copy):
    edit(data_copy, "enemies", lambda d: find(d, "scavver").update(armor="khien_may"))
    assert_problem(data_copy, "ô 'armor' cần đồ slot 'body'")


def test_enemy_shield_slot_mismatch(data_copy):
    edit(data_copy, "enemies", lambda d: find(d, "scavver").update(shield="ao_da_trau"))
    assert_problem(data_copy, "ô 'shield' cần đồ slot 'shield'")


def test_body_parts_need_torso(data_copy):
    edit(data_copy, "rules", lambda d: d["combat"].update(
        body_parts=[bp for bp in d["combat"]["body_parts"] if bp["id"] != "torso"]))
    assert_problem(data_copy, "phải có 'torso'")


def test_body_parts_unique(data_copy):
    edit(data_copy, "rules", lambda d: d["combat"]["body_parts"].append(dict(d["combat"]["body_parts"][0])))
    assert_problem(data_copy, "body_parts có id trùng")


# --- ô và bản đồ ------------------------------------------------------------

def edit_map(data_dir, fn, name="ruins"):
    path = data_dir / "maps" / f"{name}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    fn(data)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_map_rows_same_width(data_copy):
    edit_map(data_copy, lambda m: m["rows"].__setitem__(1, m["rows"][1] + "#"))
    assert_problem(data_copy, "các hàng phải dài bằng nhau")


def test_map_unknown_glyph(data_copy):
    edit_map(data_copy, lambda m: m["rows"].__setitem__(1, "#?" + m["rows"][1][2:]))
    assert_problem(data_copy, "ký tự không rõ nghĩa ['?']")


def test_map_needs_one_start(data_copy):
    edit_map(data_copy, lambda m: m["rows"].__setitem__(1, "#@" + m["rows"][1][2:]))
    assert_problem(data_copy, "cần đúng 1 điểm xuất phát '@', đang có 2")


def test_map_spawn_unknown_enemy(data_copy):
    edit_map(data_copy, lambda m: m["spawns"].update(r="dragon"))
    assert_problem(data_copy, "kẻ địch không tồn tại 'dragon'")


def test_map_spawn_key_must_be_lowercase_letter(data_copy):
    edit_map(data_copy, lambda m: m["spawns"].update(R="glow_rat"))
    assert_problem(data_copy, "maps/ruins.json: spawns")


def test_missing_maps_dir(data_copy):
    shutil.rmtree(data_copy / "maps")
    assert_problem(data_copy, "thiếu thư mục bản đồ")


def test_tile_reserved_glyph(data_copy):
    edit(data_copy, "tiles", lambda d: find(d, "rubble").update(glyph="x"))
    assert_problem(data_copy, "ký tự dành riêng 'x'")


def test_tile_duplicate_glyph(data_copy):
    edit(data_copy, "tiles", lambda d: find(d, "rubble").update(glyph="#"))
    assert_problem(data_copy, "ký tự '#' dùng cho cả")


def test_tiles_need_floor(data_copy):
    edit(data_copy, "tiles", lambda d: find(d, "floor").update(id="ground"))
    assert_problem(data_copy, "phải có ô 'floor'")


def test_band_distances_increase(data_copy):
    edit(data_copy, "rules", lambda d: d["combat"]["band_max_distance"].update(near=20))
    assert_problem(data_copy, "band_max_distance phải tăng dần")


# --- Phần 6: vùng, gặp gỡ, thời tiết ---------------------------------------------

def test_region_references(data_copy):
    def broken(regions):
        find(regions, "quan_1")["encounters"] = "nope"
        find(regions, "cho_lon")["loot"] = "nope"
        find(regions, "thu_duc")["x"], find(regions, "thu_duc")["y"] = 2, 1   # trùng ô Quận 1
    edit(data_copy, "regions", broken)
    assert_problem(data_copy, "bảng gặp gỡ không tồn tại 'nope'", "bảng loot không tồn tại 'nope'", "trùng ô (2, 1)")


def test_start_region_and_weather_must_exist(data_copy):
    def broken(rules):
        rules["world"]["start_region"] = "atlantis"
        rules["world"]["start_weather"] = "tuyet"
    edit(data_copy, "rules", broken)
    assert_problem(data_copy, "start_region không tồn tại 'atlantis'", "start_weather không tồn tại 'tuyet'")


def test_encounter_references(data_copy):
    def broken(tables):
        find(tables, "rural")["entries"][0]["group"][0]["enemy"] = "dragon"
        find(tables, "rural")["entries"][1]["group"][0]["count"] = [3, 1]
        find(tables, "city")["entries"] = [e for e in find(tables, "city")["entries"] if e["time"] == "night"]
    edit(data_copy, "encounters", broken)
    assert_problem(data_copy, "kẻ địch không tồn tại 'dragon'", "count min lớn hơn max", "'city' không có mục nào cho 'day'")


def test_encounter_enemy_needs_glyph(data_copy):
    edit(data_copy, "enemies", lambda es: find(es, "glow_rat").pop("glyph"))
    assert_problem(data_copy, "'glow_rat' cần có 'glyph'")


def test_weather_references(data_copy):
    def broken(ws):
        find(ws, "nang")["next"]["tuyet"] = 1
        find(ws, "giong")["rain_color"] = "neon"
    edit(data_copy, "weather", broken)
    assert_problem(data_copy, "chuyển sang thời tiết không tồn tại 'tuyet'")


# --- Phần 7: vật phẩm ----------------------------------------------------------

def test_loot_item_must_exist(data_copy):
    edit(data_copy, "loot_tables", lambda d: d[0]["entries"].append({"kind": "item", "id": "khong_co", "weight": 1}))
    assert_problem(data_copy, "item không tồn tại 'khong_co'")


def test_item_targets_must_exist(data_copy):
    def bad(d):
        find(d, "mat_cu")["effects"][0]["modifiers"]["skill:bay"] = 1
        find(d, "so_tay_co_khi")["effects"][0]["target"] = "attribute:luck"
    edit(data_copy, "items", bad)
    assert_problem(data_copy, "'skill:bay'", "'attribute:luck'")


def test_chem_needs_addiction(data_copy):
    edit(data_copy, "items", lambda d: find(d, "nha_phien").pop("addiction"))
    assert_problem(data_copy, "chem phải có 'addiction'")


# --- lục xác + chế tạo --------------------------------------------------------------

def test_corpse_drops_must_exist(data_copy):
    edit(data_copy, "corpses", lambda d: d[0]["drops"].append({"id": "khong_co", "qty": [1, 1], "chance": 1}))
    assert_problem(data_copy, "không tồn tại 'khong_co'")


def test_material_needs_traits_and_crafting_refs(data_copy):
    edit(data_copy, "items", lambda d: find(d, "xuong").pop("traits"))
    edit(data_copy, "crafting", lambda d: d["focus"].append({"key": "skill:bay", "keywords": ["bay"]}))
    assert_problem(data_copy, "nguyên liệu phải có 'traits'", "focus 'skill:bay'")


# --- Phần 8: tiến triển ----------------------------------------------------------------

def test_talent_targets_and_xp_table(data_copy):
    edit(data_copy, "talents", lambda d: d[0]["ranks"][0]["effects"].append(
        {"type": "modifier", "key": "skill:bay", "value": 1}))
    def bad_table(d):
        d["progression"]["level_xp"] = [0, 10, 5]
    edit(data_copy, "rules", bad_table)
    assert_problem(data_copy, "talents.json", "'skill:bay'", "level_xp phải bắt đầu từ 0 và tăng dần")


# --- Phần 9: nhiệm vụ ------------------------------------------------------------------

def test_quests_need_all_templates(data_copy):
    edit(data_copy, "quests", lambda d: d["templates"].pop())
    assert_problem(data_copy, "cần đúng 5 khuôn")


# --- lịch sử, phương tiện ------------------------------------------------------------

def test_history_and_vehicle_references(data_copy):
    edit(data_copy, "history", lambda d: d["faction_kinds"][0]["members"].append("khong_co"))
    edit(data_copy, "vehicles", lambda d: d["fuels"]["gas"].update({"khong_co": 5}))
    assert_problem(data_copy, "kiểu phe", "'khong_co'", "nhiên liệu 'gas'")


def test_vehicle_glyph_must_not_clash(data_copy):
    edit(data_copy, "vehicles", lambda d: d["vehicles"][0].update({"glyph": "r"}))
    assert_problem(data_copy, "ký tự 'r'")


def test_background_must_follow_creation_rules(data_copy):
    edit(data_copy, "backgrounds", lambda d: d[0]["attributes"].update({"strength": 1}))
    assert_problem(data_copy, "tổng chỉ số phải là")


def test_settlement_references(data_copy):
    edit(data_copy, "settlements", lambda d: d["food_items"].update({"khong_co": 1}))
    assert_problem(data_copy, "đồ ăn không tồn tại 'khong_co'")
