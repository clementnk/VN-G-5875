"""Phần 9: nhiệm vụ lặp lại (tìm đồ, tiêu diệt, bảo vệ, hộ tống)."""
import random
from collections import Counter


from game.data import load_game_data
from game.overworld import World
from game.quests import generate_quest, quest_problems
from game.world import GameState
from game.world_map import distance
from tests.helpers import veteran

DATA = load_game_data()
WORLD = World(DATA, 1)


def hero():
    return veteran(DATA)


# --- sinh nhiệm vụ ----------------------------------------------------------------------

def test_1000_generated_quests_are_all_valid():
    rng = random.Random(0)
    kinds = Counter()
    for i in range(1000):
        origin = rng.choice(sorted(DATA.regions))
        q = generate_quest(DATA, WORLD, origin, rng, f"q{i}")
        assert quest_problems(DATA, WORLD, q) == [], (q.template, q.region, quest_problems(DATA, WORLD, q))
        kinds[q.template] += 1
    weights = {t["id"]: t["weight"] for t in DATA.quests["templates"]}
    total = sum(weights.values())
    for kind, w in weights.items():          # tần suất khớp trọng số
        assert abs(kinds[kind] / 1000 - w / total) < 0.05, kind


def test_same_seed_same_quests():
    def run(seed):
        rng = random.Random(seed)
        return [(q.template, q.title, q.region, q.reward_scrap)
                for q in (generate_quest(DATA, WORLD, "quan_1", rng, f"q{i}") for i in range(20))]
    assert run(3) == run(3) and run(3) != run(4)


def test_quest_targets_stay_near_and_escort_goes_next_door():
    rng = random.Random(1)
    here = DATA.regions["quan_1"]
    for i in range(300):
        q = generate_quest(DATA, WORLD, "quan_1", rng, f"q{i}")
        target = DATA.regions[q.target_region]
        d = max(abs(target["x"] - here["x"]), abs(target["y"] - here["y"]))
        assert d == 1 if q.template == "escort" else d <= DATA.quests["search_radius"]


def test_problems_are_detected():
    q = generate_quest(DATA, WORLD, "quan_1", random.Random(2), "q1")
    q.title = "Tìm {object}"
    q.reward_loot = "khong_co"
    probs = quest_problems(DATA, WORLD, q)
    assert any("chỗ trống" in p for p in probs) and any("phần thưởng" in p for p in probs)


# --- trong game ------------------------------------------------------------------------------

def world_state(seed=1):
    s = GameState.new_world(DATA, seed, player_character=hero())
    s.enemies = []
    s.update_fov()
    return s


def make(s, template, **overrides):
    """Nhiệm vụ khuôn `template` đặt ở vùng hiện tại (hoặc vùng kề với hộ tống)."""
    s.radio_offers()                  # bật đài trước (đài phát lượt của ngày), rồi thay tin bằng nhiệm vụ thử
    rng = random.Random(7)
    while True:
        s.quest_counter += 1
        q = generate_quest(DATA, s.world, s.region_id, rng, f"t{s.quest_counter}")
        if q.template == template:
            break
    if template != "escort":
        q.region = s.region_id
    for k, v in overrides.items():
        setattr(q, k, v)
    s.quest_offers = [q]
    assert s.command("accept_quest", 0) is False      # nhận nhiệm vụ không tốn lượt
    return q


def test_accept_limit_and_abandon():
    s = world_state()
    for _ in range(DATA.quests["max_active"]):
        make(s, "kill")
    q = generate_quest(DATA, s.world, s.region_id, random.Random(0), "extra")
    s.radio_offers()
    s.quest_offers = [q]
    s.command("accept_quest", 0)
    assert len(s.side_quests()) == DATA.quests["max_active"] and "rồi" in s.messages[-1]
    s.command("abandon_quest", 0)
    assert len(s.side_quests()) == DATA.quests["max_active"] - 1
    assert "THẤT BẠI" in s.messages[-1]


def test_fetch_quest():
    s = world_state()
    q = make(s, "fetch")
    assert q.anchor is not None and distance(q.anchor, s.player.pos) >= 12
    pile = s.piles[q.anchor]
    assert any(sp.id == q.item_id for sp in pile.items)
    scrap, xp = s.scrap, s.player.character.xp
    s.player.x, s.player.y = q.anchor
    s.command("loot", None)
    assert q.status == "done" and q.item_id not in s.supplies
    assert s.scrap >= scrap + q.reward_scrap and s.player.character.xp >= xp + q.reward_xp
    assert any("HOÀN THÀNH" in m for m in s.messages)


def test_kill_quest_counts_marked_enemies():
    s = world_state()
    q = make(s, "kill")
    marked = [e for e in s.enemies if e.quest == q.id]
    assert len(marked) == q.count and all(e.kind == q.enemy for e in marked)
    for e in marked:
        e.character.take_damage(99, s.rng)
        e.character.kill()
        s._enemy_down(e)
    assert q.status == "done" and q.progress == q.count


def test_defend_quest_waves_and_timer():
    s = world_state()
    q = make(s, "defend", turns=10)
    assert q.anchor is not None and not q.started
    s.command("wait")                         # chưa tới nơi: đồng hồ chưa chạy
    assert q.progress == 0
    s.player.x, s.player.y = q.anchor
    s.command("wait")
    assert q.started and q.wave == 1 and q.progress == 1
    hunters = [e for e in s.enemies if e.last_seen_player == q.anchor]
    assert hunters                            # đợt 1 kéo thẳng tới vị trí
    for e in s.enemies:                       # cho kẻ địch đứng yên để thử đồng hồ
        e.speed = 0
    away = next(p for p in sorted(s.zone_cells) if distance(p, q.anchor) > q.radius + 2)
    s.player.x, s.player.y = away
    s.command("wait")
    assert q.progress == 1 and "rời" in " ".join(s.messages[-3:])   # ra khỏi vòng: đồng hồ dừng
    s.player.x, s.player.y = q.anchor
    while q.status == "active" and s.player.active:
        s.command("wait")
    assert q.status == "done" and q.wave == 2


def test_escort_follows_travels_and_completes():
    s = world_state()
    east = s.world.neighbor(s.region_id, 1, 0)
    q = make(s, "escort", dest=east["id"])
    ally = s.allies[0]
    assert ally.quest == q.id and distance(ally.pos, s.player.pos) <= 2
    s.player.x = min(s.player.x + 3, s.map.width - 2)
    for _ in range(10):                                      # mỗi lượt đi 1 bước, có thể phải vòng
        s.command("wait")
        if distance(ally.pos, s.player.pos) <= 1:
            break
    assert distance(ally.pos, s.player.pos) <= 1           # đi theo người chơi
    s.player.x = s.map.width - 1
    s.command("move", 1, 0)                                  # sang vùng đích
    assert s.region_id == east["id"] and q.status == "done" and not s.allies


def test_escort_fails_when_person_dies():
    s = world_state()
    east = s.world.neighbor(s.region_id, 1, 0)
    q = make(s, "escort", dest=east["id"])
    s.allies[0].character.take_damage(99, s.rng)
    s.allies[0].character.kill()
    s.command("wait")
    assert q.status == "failed" and not s.allies


def test_enemies_attack_escort_and_bump_swaps():
    s = world_state()
    east = s.world.neighbor(s.region_id, 1, 0)
    make(s, "escort", dest=east["id"])
    ally = s.allies[0]
    px, py = s.player.pos
    ally.x, ally.y = px + 1, py
    s.command("move", 1, 0)                                  # đâm vào người đi theo: đổi chỗ
    assert s.player.pos == (px + 1, py) and ally.pos == (px, py)
    hp = ally.character.health
    rat = s._make_enemy("feral_hound", ally.x - 1, ally.y)
    s.enemies.append(rat)
    s.player.x, s.player.y = px + 6, py                      # người chơi ở xa, chó chỉ đánh được người kia
    s.rng = random.Random(0)
    for _ in range(20):
        s.command("wait")
        if ally.character.health < hp or not ally.active:
            break
    assert ally.character.health < hp or not ally.active


def test_radio_offers_daily_and_only_in_world():
    s = world_state()
    first = [q.title for q in s.radio_offers()]
    assert len(first) == DATA.quests["offers"]
    assert [q.title for q in s.radio_offers()] == first        # cùng ngày: cùng tin
    s.climate.minutes += 24 * 60
    assert [q.id for q in s.radio_offers()] != []
    ruins = GameState.load(DATA, "ruins", random.Random(1))
    assert ruins.radio_offers() == []                          # bản đồ vẽ tay: không có tin
