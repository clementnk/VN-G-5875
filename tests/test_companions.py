"""Đồng đội có tính cách: thiện cảm, can đảm, bỏ chạy, lệnh, lên cấp, tự trang bị, tự chế, nhặt đồ."""

import random


from game import companions as comp
from game.character import Character, enemy_character
from game.containers import Container
from game.data import load_game_data
from game.gear import Armor, Weapon
from game.loot import Pile
from game.world import Actor, GameState

DATA = load_game_data()


def setup(rows=("@&........r",), spawns=None, traits=("tot_bung", "can_trong"), kind="scavver"):
    c = Character(data=DATA, name="Bạn", attributes={"strength": 3, "agility": 3, "wits": 2, "empathy": 2})
    c.weapon = Weapon.from_data(DATA, "sung_kip")
    s = GameState.from_rows(DATA, list(rows), spawns or {"r": "glow_rat"}, rng=random.Random(0), player_character=c)
    x = rows[0].index("&")
    mate = Actor(enemy_character(DATA, kind), x, 0, "&", companion=True, speed=s.player.speed)
    mate.character.name = "Út"
    s.allies.append(mate)
    s.make_companion(mate)
    base = DATA.companions["base_courage"] + sum(DATA.companions["traits"][t]["courage"] for t in traits)
    mate.mind.traits, mate.mind.base_courage, mate.mind.courage = list(traits), base, base
    return s, mate


def test_minds_get_two_compatible_traits():
    s, _ = setup()
    for i in range(60):
        a = Actor(enemy_character(DATA, "scavver"), 0, 0, "&")
        m = comp.make_mind(s, a, random.Random(i))
        assert len(set(m.traits)) == 2
        for x, y in DATA.companions["conflicts"]:
            assert not {x, y} <= set(m.traits)


def test_affinity_follows_personality():
    s, kind = setup(traits=("tot_bung", "can_trong"))
    before = kind.mind.affinity
    s.companion_event("spare")
    assert kind.mind.affinity > before
    s.companion_event("execute")
    assert kind.mind.affinity < before + 4
    s2, cruel = setup(traits=("lieu_linh", "tham_lam"))
    b2 = cruel.mind.affinity
    s2.companion_event("execute")
    assert cruel.mind.affinity > b2


def test_companion_leaves_when_affinity_collapses():
    s, mate = setup(traits=("tot_bung", "nhut_nhat"))
    for _ in range(20):
        s.companion_event("execute")
    assert mate not in s.allies and mate in s.enemies and mate.attitude == "neutral"
    assert any("bỏ đi" in m for m in s.messages)


def test_loyal_at_high_affinity():
    s, mate = setup(traits=("tot_bung", "can_trong"))
    for _ in range(20):
        s.companion_event("spare")
    assert mate.mind.loyal and comp.affinity_word(s, mate.mind) == "trung thành"


def test_coward_flees_brave_fights():
    rows = ("@&...hh.....",)
    s, coward = setup(rows, {"h": "hulk_brute"}, traits=("nhut_nhat", "me_tin"))
    for e in s.enemies:
        e.last_seen_player = s.player.pos
    s.update_fov()
    start = coward.x
    s.allies_turn()
    assert coward.mind.fleeing and coward.x <= start
    s2, hero = setup(rows, {"h": "hulk_brute"}, traits=("gan_da", "lieu_linh"))
    s2.update_fov()
    s2.allies_turn()
    assert not hero.mind.fleeing


def test_fleeing_companion_calms_down_when_safe():
    s, mate = setup(traits=("nhut_nhat", "me_tin"))
    mate.mind.fleeing = True
    s.enemies.clear()
    comp.turn(s, mate)
    assert not mate.mind.fleeing


def test_orders_wait_and_follow():
    s, mate = setup()
    assert s.command("order", 0, "wait") is False
    assert mate.mind.order == "wait" and mate.mind.wait_pos == mate.pos
    pos = mate.pos
    s.player.x += 0
    for _ in range(3):
        s.command("move", 0, 0) or s.command("wait")
    assert mate.pos == pos
    s.command("order", 0, "follow")
    assert mate.mind.order == "follow"


def test_coward_refuses_attack_order_when_scared():
    rows = ("@&...hh.....",)
    s, coward = setup(rows, {"h": "hulk_brute"}, traits=("nhut_nhat", "me_tin"))
    s.update_fov()
    assert not comp.give_order(s, coward, "attack")
    assert coward.mind.order == "follow"


def test_scavenge_order_loots_container():
    s, mate = setup(rows=("@&.....=r",))
    box = Container("cabinet", 7, 0, "t:s")
    box.pile = Pile(scrap=6)
    s.containers[box.pos] = box
    s.enemies.clear()
    assert comp.give_order(s, mate, "scavenge")
    for _ in range(30):
        s.command("wait")
        if mate.mind.order == "follow":
            break
    assert mate.mind.scrap == 6 and box.pile.empty
    assert any("lục xong" in m for m in s.messages)


def test_level_up_follows_preferences():
    s, mate = setup(traits=("gan_da", "lieu_linh"))
    before = dict(mate.character.attributes)
    comp.gain_xp(s, mate, 10)
    assert mate.mind.level == 2
    assert mate.character.attributes["strength"] == min(5, before["strength"] + 1)


def test_player_xp_is_shared():
    s, mate = setup()
    s.gain_xp(20, "thử")
    assert mate.mind.xp == round(20 * DATA.companions["xp_share"])


def test_auto_equip_picks_better_weapon():
    s, mate = setup()
    mate.character.weapon = Weapon.from_data(DATA, "dao_gam")
    mate.mind.inventory.append(Weapon.from_data(DATA, "sung_minie"))
    changed = comp.best_equipment(s, mate)
    assert mate.character.weapon.id == "sung_minie" and changed
    assert any(g.id == "dao_gam" for g in mate.mind.inventory)


def test_uses_medicine_when_hurt():
    s, mate = setup()
    mate.character.health = 1
    mate.mind.supplies["tui_cuu_thuong"] = 1
    assert comp._use_medicine(s, mate)
    assert mate.character.health > 1 and "tui_cuu_thuong" not in mate.mind.supplies


def test_picks_up_nearby_useful_items():
    s, mate = setup()
    from game.items import Supply
    p = Pile()
    p.items[Supply.from_data(DATA, "bang_gac")] += 2
    s.piles[(3, 0)] = p
    got = comp._loot_nearby(s, mate)
    assert got and mate.mind.supplies["bang_gac"] == 2 and (3, 0) not in s.piles


def test_tinker_crafts_from_own_materials():
    s, mate = setup(traits=("thuc_dung", "can_trong"))
    mate.character.weapon = Weapon.from_data(DATA, "fists")
    mate.character.skills["tech"] = 2
    mate.mind.supplies.update({"ong_sat": 2, "lo_xo": 2, "thuoc_sung": 2, "nhua_cay": 1})
    mate.mind.scrap = 20
    made = comp._craft(s, mate)
    assert made and any(isinstance(g, (Weapon, Armor)) for g in mate.mind.inventory)


def test_give_and_take_items():
    s, mate = setup()
    s.inventory.append(Weapon.from_data(DATA, "dao_rua"))
    s.supplies["bang_gac"] = 2
    s.command("give", 0, "gear", 0)
    s.command("give", 0, "item", "bang_gac")
    assert mate.mind.supplies["bang_gac"] == 1 and s.supplies["bang_gac"] == 1
    assert any(g.id == "dao_rua" for g in mate.mind.inventory) or mate.character.weapon.id == "dao_rua"
    s.command("take_back", 0, "item", "bang_gac")
    assert s.supplies["bang_gac"] == 2


def test_dead_companion_drops_belongings():
    s, mate = setup()
    mate.mind.supplies["bang_gac"] = 3
    mate.mind.scrap = 4
    mate.character.kill()
    s.allies_turn()
    assert mate not in s.allies
    pile = s.piles[mate.pos]
    assert pile.scrap == 4


def test_spared_person_becomes_companion_with_mind(monkeypatch):
    s, _ = setup()
    e = s._make_enemy("scavver", 3, 0)
    s.enemies.append(e)
    e.character.health = 0
    e.dying = 10
    s.supplies["bang_gac"] = 1
    monkeypatch.setitem(DATA.rules["world"], "spare_join_chance", 1.0)
    s.player.x = 2
    s.command("spare", e.pos)
    s.command("recruit", True)
    assert e.companion and e.mind is not None and e.mind.affinity >= 30


def test_hire_and_upgrade_guard_to_tier_4():
    from game import areas
    s = GameState.new_world(DATA, 42, name="Chỉ huy")
    s.scrap = 1000
    hireable = next(e for e in s.enemies if comp.can_hire_guard(s, e))
    assert comp.hire(s, hireable)
    assert hireable in s.allies and hireable.companion and hireable.mind.order == "defend"
    assert hireable.character.weapon is not None and hireable.character.weapon.id != "fists"

    # Nâng đủ 3 nhánh để thăng bậc liên tiếp lên Bậc 4 (Hộ vệ Tinh nhuệ)
    hp_start = hireable.character.health_max
    for _ in range(3):
        assert comp.upgrade(s, hireable, "combat")
        assert comp.upgrade(s, hireable, "vitality")
        assert comp.upgrade(s, hireable, "morale")
    assert hireable.character.health_max >= hp_start + 6
    assert comp.upgrade(s, hireable, "promote") and comp.tier_of(hireable) == 2
    assert comp.upgrade(s, hireable, "promote") and comp.tier_of(hireable) == 3
    assert comp.upgrade(s, hireable, "promote") and comp.tier_of(hireable) == 4
    assert comp.tier_name(hireable) == "Hộ vệ Tinh nhuệ"
    assert comp.attack_bonus(s, hireable) >= 3

    # Đổi vai sang Xạ thủ -> nhận vũ khí tầm xa + đạn
    assert comp.upgrade(s, hireable, "switch_role")
    assert comp.role_class_of(hireable) == "marksman"
    assert hireable.character.weapon.category == "ballistic"

    # Hồi máu bằng tiền
    hireable.character.health = 1
    assert comp.upgrade(s, hireable, "heal")
    assert hireable.character.health == 5

    # Cho nghỉ việc -> quay về dân thường
    assert comp.dismiss(s, hireable)
    assert hireable not in s.allies and not hireable.companion
    # Không còn hộ vệ -> không thể ra lệnh tấn công
    foe = s._make_enemy("feral_hound", s.player.x + 1, s.player.y)
    s.enemies.append(foe)
    assert not areas.command_attack(s, foe)
