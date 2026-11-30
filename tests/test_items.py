"""Phần 7: vật phẩm và trạng thái."""
import random
from collections import Counter

import pytest

from game.character import Character
from game.data import load_game_data
from game.gear import Weapon
from game.items import Status, Supply, add_status, status_modifier, tick_statuses, use_item
from game.loot import Pile, roll_loot
from game.world import GameState

DATA = load_game_data()
CAP = DATA.rules["items"]["status_bonus_cap"]


def hero(**attrs):
    a = {"strength": 2, "agility": 2, "wits": 2, "empathy": 2} | attrs
    return Character(data=DATA, name="Bạn", attributes=a, skills={"fight": 1, "shoot": 1})


def tick(c, n):
    msgs = []
    for _ in range(n):
        msgs += tick_statuses(c)
    return msgs


# --- thời hạn tính theo lượt --------------------------------------------------

def test_status_lasts_exactly_its_turns():
    c = hero()
    before = c.effective_skill("fight")
    use_item(c, "ong_hang_mau", random.Random(1))
    turns = DATA.items["ong_hang_mau"]["effects"][0]["turns"]
    assert c.effective_skill("fight") == before + 2
    assert c.effective_attribute("strength") == 3
    tick(c, turns - 1)
    assert c.effective_skill("fight") == before + 2          # lượt cuối vẫn còn
    msgs = tick(c, 1)
    assert c.effective_skill("fight") == before and not c.statuses
    assert any("Hết tác dụng" in m for m in msgs)


def test_armor_status_adds_armor_dice():
    c = hero()
    use_item(c, "nha_phien", random.Random(1))
    assert c.armor_dice == 2


# --- cộng dồn ----------------------------------------------------------------------

def test_same_item_refreshes_instead_of_doubling():
    c = hero()
    rng = random.Random(1)
    use_item(c, "mat_cu", rng)
    tick(c, 20)
    use_item(c, "mat_cu", rng)
    assert len(c.statuses) == 1 and c.statuses[0].turns_left == 30
    assert c.status_modifier("skill:shoot") == 2


def test_different_statuses_stack_up_to_cap():
    statuses = []
    for i in range(3):
        add_status(statuses, Status(f"s{i}", f"S{i}", {"skill:shoot": 2}, 10))
    assert status_modifier(DATA, statuses, "skill:shoot") == CAP           # 6 bị chặn ở trần
    add_status(statuses, Status("bad", "Cai", {"skill:shoot": -1}, None, harmful=True))
    assert status_modifier(DATA, statuses, "skill:shoot") == CAP - 1       # phần trừ không bị trần
    assert status_modifier(DATA, statuses, "skill:fight") == 0


def test_stacked_statuses_expire_independently():
    c = hero()
    add_status(c.statuses, Status("a", "A", {"skill:fight": 1}, 2))
    add_status(c.statuses, Status("b", "B", {"skill:fight": 1}, 5))
    assert c.status_modifier("skill:fight") == 2
    tick(c, 2)
    assert c.status_modifier("skill:fight") == 1 and [s.id for s in c.statuses] == ["b"]
    tick(c, 3)
    assert c.status_modifier("skill:fight") == 0


def test_rad_resist_caps_at_100():
    statuses = [Status("a", "A", {"rad_resist": 75}, 5), Status("b", "B", {"rad_resist": 75}, 5)]
    assert status_modifier(DATA, statuses, "rad_resist") == 100


# --- nghiện ----------------------------------------------------------------------

@pytest.mark.parametrize("item_id", ["ong_hang_mau", "mat_cu", "nha_phien", "trau_cau"])
def test_addiction_rate_matches_data(item_id):
    n = 20_000
    rng = random.Random(7)
    hits = sum(use_item(hero(), item_id, rng).addicted for _ in range(n))
    chance = DATA.items[item_id]["addiction"]["chance"]
    assert abs(hits / n - chance) < 0.015


def test_withdrawal_starts_after_delay_and_dose_or_cure_ends_it():
    c = hero()
    rng = random.Random(0)
    while "nha_phien" not in c.addictions:                 # dùng tới khi nghiện
        use_item(c, "nha_phien", rng)
    info = DATA.items["nha_phien"]["addiction"]
    tick(c, info["withdrawal_after"] - 1)
    assert not any(s.harmful for s in c.statuses)
    msgs = tick(c, 1)
    assert any(s.harmful for s in c.statuses) and any(info["name"] in m for m in msgs)
    assert c.effective_attribute("strength") == 1       # STR 2, cơn cai -1
    tick(c, 500)
    assert any(s.harmful for s in c.statuses)           # cơn cai không tự hết
    use_item(c, "nha_phien", rng)                          # dùng lại: tạm lắng
    assert not any(s.harmful for s in c.statuses)
    tick(c, info["withdrawal_after"])
    assert any(s.harmful for s in c.statuses)
    use_item(c, "thuoc_cai", rng)                       # thuốc cai: hết hẳn
    assert not c.addictions and not any(s.harmful for s in c.statuses)


# --- thuốc ---------------------------------------------------------------------------

def test_medicine_heals_health_resolve_and_trauma():
    c = hero()
    c.health, c.resolve = 1, 1
    c.apply_trauma("wits", 1)
    c.apply_trauma("strength", 2)
    use_item(c, "tui_cuu_thuong", random.Random(3))
    assert c.health >= 4 and c.trauma["strength"] == 1     # hồi chỉ số bị nặng nhất trước
    use_item(c, "thuoc_an_than", random.Random(3))
    assert c.resolve == 3 and sum(c.trauma.values()) == 1
    use_item(c, "cao_thuoc_nam", random.Random(3))
    assert sum(c.trauma.values()) == 0 and c.resolve == 2


def test_heal_skill_adds_health_per_six():
    c = hero(empathy=4)
    c.skills["heal"] = 3
    c.health = 1
    gained = []
    for seed in range(200):
        c.health = 1
        use_item(c, "bang_gac", random.Random(seed))
        gained.append(c.health - 1)
    assert min(gained) == 1 and max(gained) > 1         # có lần tung ra 6 hồi thêm


def test_bitter_medicine_never_breaks_you():
    c = hero()
    c.resolve = 1
    use_item(c, "cao_thuoc_nam", random.Random(0))
    assert c.resolve == 1


def test_rad_medicine_reports_amount_removed():
    c = hero()
    assert use_item(c, "thuong_son", random.Random(0), rads=40).rads_removed == 15
    assert use_item(c, "thuong_son", random.Random(0), rads=4).rads_removed == 4


# --- vật phẩm sưu tầm --------------------------------------------------------------------

def test_collectible_is_permanent_and_works_once():
    c = hero()
    out = use_item(c, "so_tay_co_khi", random.Random(0))
    assert out.used and c.skill_level("tech") == 1
    tick(c, 1000)
    assert c.skill_level("tech") == 1                   # không hết hạn
    again = use_item(c, "so_tay_co_khi", random.Random(0))
    assert not again.used and c.skill_level("tech") == 1


def test_attribute_collectible_raises_resolve_max_and_respects_cap():
    c = hero()
    rmax, res = c.resolve_max, c.resolve
    use_item(c, "chuoi_bo_de", random.Random(0))
    assert c.attributes["empathy"] == 3 and c.resolve_max == rmax + 1 and c.resolve == res + 1
    capped = hero(empathy=DATA.rules["items"]["permanent_attribute_max"])
    out = use_item(capped, "chuoi_bo_de", random.Random(0))
    assert capped.attributes["empathy"] == DATA.rules["items"]["permanent_attribute_max"]
    assert "cao nhất" in " ".join(out.messages)


# --- loot và đống đồ ------------------------------------------------------------------

def test_pile_counts_supplies():
    bandage = Supply.from_data(DATA, "bang_gac")
    a, b = Pile(items=Counter({bandage: 2})), Pile(3)
    assert not a.empty and Pile().empty
    b.merge(a)
    b.merge(Pile(items=Counter({bandage: 1})))
    assert b.items[bandage] == 3 and "Vải băng x3" in b.describe()


def test_loot_tables_drop_supplies():
    """Bảng loot chỉ trả về trang bị hoặc tiền (không rơi vật liệu chế tạo)."""
    rng = random.Random(5)
    piles = [roll_loot(DATA, "cache_city", rng) for _ in range(120)]
    assert all(not p.items for p in piles)
    assert any(p.gear for p in piles) and any(p.scrap > 0 for p in piles)


# --- trong GameState ------------------------------------------------------------------------

def state(rows=("@....",), spawns=None):
    c = hero()
    c.weapon = Weapon.from_data(DATA, "sung_kip")
    return GameState.from_rows(DATA, list(rows), spawns or {}, rng=random.Random(0), player_character=c)


def test_pickup_and_use_supply_costs_a_turn():
    s = state()
    s.piles[(0, 0)] = Pile(items=Counter({Supply.from_data(DATA, "bang_gac"): 2}))
    s.command("pickup")
    assert s.supplies["bang_gac"] == 2
    s.player.character.health = 1
    turn = s.turn
    assert s.command("use", "bang_gac")
    assert s.turn == turn + 1 and s.supplies["bang_gac"] == 1 and s.player.character.health > 1
    s.command("use", "bang_gac")
    assert "bang_gac" not in s.supplies
    assert not s.command("use", "bang_gac")             # hết rồi: không tốn lượt
    assert s.turn == turn + 2


def test_used_collectible_stays_in_bag_when_useless():
    s = state()
    s.supplies["so_tay_co_khi"] = 2
    s.command("use", "so_tay_co_khi")
    turn = s.turn
    assert not s.command("use", "so_tay_co_khi")
    assert s.supplies["so_tay_co_khi"] == 1 and s.turn == turn


def test_status_ticks_with_game_turns():
    s = state()
    s.supplies["mat_cu"] = 1
    s.command("use", "mat_cu")
    assert s.player.character.statuses[0].turns_left == 29   # lượt dùng thuốc cũng tính
    for _ in range(29):
        s.command("wait")
    assert not s.player.character.statuses


def test_rad_pill_blocks_radiation():
    s = GameState.new_world(DATA, 3, player_character=state().player.character)
    s.enemies = []
    level = 5
    s.radiation_level = lambda p: level
    for _ in range(200):
        s.radiation_turn()
    unprotected = s.rads
    s.rads = 0
    s.player.character.statuses.append(Status("ky_ninh", "Chặn xạ", {"rad_resist": 100}, None))
    for _ in range(200):
        s.radiation_turn()
    assert unprotected > 0 and s.rads == 0


def test_rad_medicine_lowers_rads_in_state():
    s = state()
    s.rads, s.supplies["thuong_son"] = 20, 1
    s.command("use", "thuong_son")
    assert s.rads == 5


def test_inventory_entries_order():
    s = state()
    s.supplies.clear()                                         # bỏ đạn có sẵn lúc đầu ván
    s.inventory.append(Weapon.from_data(DATA, "dao_rua"))
    s.supplies.update({"thuong_son": 1, "bang_gac": 3})
    assert s.inventory_entries() == [("gear", 0), ("item", "bang_gac"), ("item", "thuong_son")]
