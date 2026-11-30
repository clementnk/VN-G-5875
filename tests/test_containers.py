"""Chỗ chứa đồ lục được (tủ, xác xe, ngách ẩn...) và màn lục đồ hiện dần."""

import random
from collections import Counter


from game.character import Character
from game.containers import Container, entry_list, entry_turns, place_containers
from game.data import load_game_data
from game.gear import Weapon
from game.world import GameState

DATA = load_game_data()


def state(rows, spawns=None, wits=2):
    c = Character(data=DATA, name="Bạn",
                  attributes={"strength": 2, "agility": 2, "wits": wits, "empathy": 2})
    c.weapon = Weapon.from_data(DATA, "sung_kip")
    return GameState.from_rows(DATA, rows, spawns or {}, rng=random.Random(0), player_character=c)


def with_box(kind="cabinet", rows=("@=..",), pos=(1, 0), found=True, seed="t:1"):
    s = state(list(rows))
    box = Container(kind, pos[0], pos[1], seed, found=found)
    s.containers[pos] = box
    return s, box


# --- dữ liệu: đồ có thật, 80% Việt Nam -------------------------------------------------

def test_every_product_has_origin_and_mostly_vietnamese():
    groups = [DATA.weapons.values(), DATA.armor.values(), DATA.items.values(), DATA.vehicles["vehicles"]]
    origins = Counter(x["origin"] for g in groups for x in g)
    assert set(origins) <= {"vn", "foreign", "natural"}
    assert origins["vn"] > origins["foreign"], origins         # bối cảnh 1858–1975: đồ ta nhiều hơn đồ Tây
    gear = Counter(x["origin"] for g in groups[:2] for x in g if x["origin"] != "natural")
    assert gear["foreign"] >= 1 and gear["vn"] > gear["foreign"]


def test_natural_only_for_non_products():
    for w in DATA.weapons.values():
        if w["category"] == "natural" or w["id"] == "fists":
            assert w["origin"] == "natural"
        else:
            assert w["origin"] in ("vn", "foreign"), w["id"]


# --- đặt chỗ chứa trong thế giới mở ---------------------------------------------------

def test_open_world_zones_have_reachable_containers():
    s = GameState.new_world(DATA, 42, years=40, name="A")
    kinds = Counter()
    for rid in list(DATA.regions)[:6]:
        layout = s.world.build_zone(rid)
        for p, box in layout.containers.items():
            kinds[box.kind] += 1
            assert any((p[0] + dx, p[1] + dy) in layout.cells for dx in (-1, 0, 1) for dy in (-1, 0, 1))
            assert p not in layout.cells                     # chỗ chứa là vật cản, không đứng lên được
            if box.kind == "cabinet":
                assert layout.game_map.tile(*p).id == "cabinet"
            assert box.found == (not DATA.containers["kinds"][box.kind]["hidden"])
            assert not box.opened
    assert len(kinds) >= 4, kinds


def test_container_placement_is_deterministic():
    s = GameState.new_world(DATA, 5, years=40, name="A")
    a = s.world.build_zone("quan_1")
    b = s.world.build_zone("quan_1")
    assert sorted((p, c.kind) for p, c in a.containers.items()) == sorted((p, c.kind) for p, c in b.containers.items())


def test_place_containers_converts_indoor_floor_to_cabinet():
    rows = ["#######",
            "#IIIII#",
            "#IIIII#",
            "###+###",
            "......."]
    s = state(rows[:4] + ["..@...."])
    cells = {(x, y) for y in range(len(rows)) for x in range(7) if s.map.tile(x, y).walkable}
    boxes = place_containers(DATA, s.map, cells, random.Random(1), "x")
    cabinets = [p for p, b in boxes.items() if b.kind == "cabinet"]
    assert cabinets and all(s.map.tile(*p).id == "cabinet" for p in cabinets)
    assert all(p not in cells for p in cabinets)


# --- lục dần ------------------------------------------------------------------

def test_items_appear_one_by_one_and_cost_turns():
    s, box = with_box(seed="t:many")
    entries, revealed, need = s.search_entries(box.pos)
    while not entries:                                    # tìm hạt giống có đồ
        box.seed += "x"
        box.pile = None
        entries, revealed, need = s.search_entries(box.pos)
    assert revealed == 0 and need == entry_turns(DATA, "cabinet", entries[0], 2)
    turn = s.turn
    for i in range(need - 1):
        assert s.command("search", box.pos)
        assert s.search_entries(box.pos)[1] == 0          # chưa đủ lượt thì chưa hiện
    s.command("search", box.pos)
    assert s.search_entries(box.pos)[1] == 1
    assert s.turn == turn + need                          # mỗi nhịp lục là một lượt game


def test_search_until_done_then_take_all():
    s, box = with_box(seed="t:full")
    entries, _, _ = s.search_entries(box.pos)
    for _ in range(60):
        if not s.command("search", box.pos):
            break
    entries, revealed, need = s.search_entries(box.pos)
    assert need == 0 and revealed == len(entries)
    before = len(s.inventory) + sum(s.supplies.values()) + s.scrap
    if entries:
        assert s.command("take", box.pos, None)
        assert box.pile.empty and box.revealed == 0
        assert len(s.inventory) + sum(s.supplies.values()) + s.scrap > before
    assert s.search_done(box.pos)


def test_take_only_revealed_and_single_pick():
    s, box = with_box(seed="t:pick")
    from game.loot import Pile
    from game.items import Supply
    box.pile = Pile(scrap=4)
    box.pile.items[Supply.from_data(DATA, "bang_gac")] += 2
    assert not s.command("take", box.pos, None)           # chưa hiện món nào thì không lấy được
    while s.search_entries(box.pos)[1] < 1:
        s.command("search", box.pos)
    assert s.command("take", box.pos, [0])
    assert s.supplies["bang_gac"] == 2 and box.revealed == 0 and box.pile.scrap == 4


def test_must_stand_next_to_container():
    s, box = with_box(rows=("@..=",), pos=(3, 0))
    assert not s.command("search", box.pos)
    assert s.searchable_near() == []
    s.player.x = 2
    assert s.searchable_near() == [box.pos]


def test_contents_seeded_and_do_not_touch_game_rng():
    s, box = with_box(seed="w:hoc_mon:3,4:cabinet")
    rng_before, world_before = s.rng.getstate(), s.world_rng.getstate()
    a = entry_list(box.fill(DATA))
    assert s.rng.getstate() == rng_before and s.world_rng.getstate() == world_before
    b = entry_list(Container("cabinet", 1, 0, "w:hoc_mon:3,4:cabinet").fill(DATA))
    assert [(k, getattr(r, "id", r)) for k, r in a] == [(k, getattr(r, "id", r)) for k, r in b]


def test_wits_speeds_up_search():
    slow = entry_turns(DATA, "shipping", ("scrap", 3), 2)
    fast = entry_turns(DATA, "shipping", ("scrap", 3), DATA.containers["search"]["wits_fast"])
    assert fast == slow - 1 and fast >= 1


def test_corpse_is_searched_not_seen():
    s = state(["@r.......#r"], {"r": "scavver"})   # con thứ hai để ván chưa "thắng"
    e = s.enemies[0]
    e.character.kill()
    s._enemy_down(e)
    s.piles.setdefault(e.pos, s.corpse_loot(e))
    pile = s.piles[e.pos]
    assert not pile.empty
    box = s.search_box(e.pos)
    assert box.kind == "corpse" and box.revealed == 0
    assert e.pos in s.searchable_near()
    for _ in range(40):
        if not s.command("search", e.pos):
            break
    assert s.search_done(e.pos)
    s.command("take", e.pos, None)
    assert e.pos not in s.piles


def test_hidden_cache_is_noticed_nearby(monkeypatch):
    s, box = with_box(kind="wall_cache", rows=("@#..",), pos=(1, 0), found=False)
    assert s.search_box(box.pos) is None and s.searchable_near() == []
    monkeypatch.setitem(DATA.containers["search"], "notice_chance", 1.0)
    s.command("wait")
    assert box.found and any("ngách ẩn" in m for m in s.messages)
    assert s.searchable_near() == [box.pos]


def test_footsteps_noise_no_longer_uses_question_mark():
    assert all(k["glyph"] != "?" for k in DATA.rules["noise"]["kinds"].values())


# --- màn lục đồ chạy với terminal giả ---------------------------------------------------

class Key(str):
    def __new__(cls, ch="", name=None):
        k = super().__new__(cls, ch)
        k.name = name
        return k


class FakeTerm:
    def __init__(self, keys):
        self.keys = list(keys)

    def inkey(self, timeout=None):
        if self.keys:
            return self.keys.pop(0)
        return Key("\x1b", "KEY_ESCAPE")

    def kbhit(self, timeout=None):
        return False


