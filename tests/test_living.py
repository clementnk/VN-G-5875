"""Thế giới sống: nhóm A-life (alife.py), chốt tự rút kinh nghiệm (bases.py), xếp hạng (ranking.py)."""
import random

from game import regions
from game import alife, bases, politics, ranking
from game.data import load_game_data
from game.gear import Weapon
from tests.helpers import open_world, veteran

DATA = load_game_data()
L = DATA.living


def hero():
    return veteran(DATA)


def world(seed=0, years=60):
    return open_world(DATA, seed, years)


def hours(s, n):
    """Cho thời gian trôi `n` nhịp A-life (không chạy lượt người chơi)."""
    for _ in range(n):
        s.climate.minutes += L["alife"]["tick_minutes"]
        alife.turn(s)


def test_data_members_exist():
    for kind, k in L["alife"]["kinds"].items():
        for m in k.get("members", []):
            assert m in DATA.enemies, (kind, m)
    for style in L["bases"]["styles"].values():
        assert style["measure"] in L["bases"]["measures"]


# --- A-life ---------------------------------------------------------------------------------

def test_population_lives_moves_and_fights_off_screen():
    kinds = set()
    for seed in (0, 2, 11):
        s = world(seed)
        alife.turn(s)                                  # lần đầu: sinh quần thể
        al = alife.get(s)
        assert len(al.squads) == L["alife"]["population"]
        assert all(sq.region != s.region_id for sq in al.squads)
        start = {sq.id: sq.region for sq in al.squads}
        hours(s, 120)                                  # 10 ngày
        moved = [sq for sq in al.squads if sq.id in start and sq.region != start[sq.id]]
        assert moved
        assert all(sq.alive() for sq in al.squads)
        kinds |= {e.kind for e in s.world.history.events if e.kind.startswith("alife_")}
    assert {"alife_battle", "alife_wiped"} & kinds


def test_same_seed_same_alife():
    a, b = world(2), world(2)
    for s in (a, b):
        alife.turn(s)
        hours(s, 40)
    sig = lambda s: [(q.id, q.region, len(q.alive())) for q in alife.get(s).squads]
    assert sig(a) == sig(b)


def test_squad_appears_walks_across_and_leaves():
    s = world(0)
    alife.turn(s)
    rng = random.Random(1)
    nb = regions.neighbors(s.data, s.region_id)
    sq = alife.spawn(s, "scavengers", rng, region=nb[0])
    sq.goal = nb[-1] if len(nb) > 1 else nb[0]
    sq.came_from, sq.region = nb[0], s.region_id
    alife.arrive(s, sq)
    actors = alife.present(s, sq)
    assert len(actors) == len(sq.alive()) and all(not s.hostile(e) for e in actors)
    for _ in range(400):
        if not alife.present(s, sq):
            break
        s.command("wait")
    assert not alife.present(s, sq) and sq.region != s.region_id


def test_leaving_the_zone_keeps_squad_state():
    s = world(0)
    alife.turn(s)
    nb = regions.neighbors(s.data, s.region_id)
    sq = alife.spawn(s, "beasts", random.Random(3), region=nb[0])
    sq.region, sq.goal, sq.status = s.region_id, s.region_id, "rest"
    alife.enter_zone(s)
    e = alife.present(s, sq)[0]
    e.character.health = 1
    alife.leave_zone(s)
    assert not alife.present(s, sq) and sq.members[e.squad_slot].health == 1


def test_rival_squads_fight_in_front_of_the_player():
    s = world(0)
    alife.turn(s)
    rng = random.Random(5)
    nb = regions.neighbors(s.data, s.region_id)[0]
    a = alife.spawn(s, "hunters", rng, region=nb)
    b = alife.spawn(s, "beasts", rng, region=nb)
    for sq in (a, b):
        sq.region = sq.goal = s.region_id
        sq.status = "rest"
    ea = alife.materialize(s, a)
    eb = alife.materialize(s, b)
    from game import tavern
    inside = set(tavern.cells(s) or ())                   # trong quán thì chỉ đánh khi ẩu đả: đứng ngoài quán
    ea[0].x, ea[0].y = next(p for p in sorted(s.zone_cells) if p not in inside and s.active_actor_at(*p) is None
                            and sum((p[0] + dx, p[1] + dy) in s.zone_cells and (p[0] + dx, p[1] + dy) not in inside
                                    for dx in (-2, -1, 1, 2) for dy in (-2, -1, 1, 2)) >= 4)
    x, y = ea[0].pos
    eb[0].x, eb[0].y = next(p for p in sorted(s.zone_cells) if 1 <= max(abs(p[0] - x), abs(p[1] - y)) <= 2
                            and s.active_actor_at(*p) is None and p not in inside)
    assert alife.foe(s, ea[0], eb[0])
    before = len(s.events)
    assert alife.fight_rivals(s, ea[0])
    assert len(s.events) > before or ea[0].pos != (x, y)


def test_ordinary_locals_keep_old_behaviour():
    s = world(0)
    plain = [e for e in s.enemies if not e.squad and not e.base]
    assert all(not alife.foe(s, a, b) for a in plain for b in plain)


def test_raid_hits_the_target_faction():
    s = world(0)
    h = s.world.history
    alife.turn(s)
    fs = sorted(h.alive(), key=lambda f: f.id)
    a, t = fs[0], next(f for f in fs[1:] if any(r != s.region_id for r in f.regions))
    h.wars.add(tuple(sorted((a.id, t.id))))
    target_region = next(r for r in t.regions if r != s.region_id)
    sq = alife.spawn(s, "raid", random.Random(2), a.id, target_region)
    sq.members = sq.members * 4                        # quân đông, gần như chắc thắng
    sq.target, sq.goal = t.id, target_region
    t.strength = 3
    alife.arrive_goal(s, sq, random.Random(0))
    assert t.strength < 3 or not t.alive
    assert any(e.kind in ("alife_raid_win", "alife_raid_lost") for e in h.events)


def test_dead_faction_squads_turn_into_bandits():
    s = world(0)
    h = s.world.history
    alife.turn(s)
    f = next(f for f in h.alive() if f.id not in (h.story.ally, h.story.enemy))
    sq = alife.spawn(s, "patrol", random.Random(4), f.id)
    politics.collapse(s, f, None)
    alife.choose_goal(s, sq, random.Random(0))
    assert sq.kind == "bandits" and sq.faction == ""


# --- chốt ----------------------------------------------------------------------------------------

def owned_world():
    for seed in range(20):
        s = world(seed)
        if s.world.history.owner(s.region_id):
            return s
    raise AssertionError("không có vùng xuất phát nào có chủ")


def test_owned_region_has_a_base_with_guards_and_commander():
    s = owned_world()
    b = bases.get_map(s)[s.region_id]
    guards = [e for e in s.enemies if e.base == s.region_id]
    assert b.center is not None and len(guards) == b.garrison >= L["bases"]["outpost_guards"]
    assert any(e.base_role in ("leader", "commander") for e in guards)
    if b.kind == "hq":
        boss = next(e for e in guards if e.base_role == "leader")
        assert boss.name == s.world.history.factions[b.faction].leader


def _hit(s, b, styles, kills=0):
    for st in styles:
        b.incident[st] += 2
    b.losses += kills
    return bases.close_incident(s, b)


def test_base_adapts_to_how_it_was_attacked():
    s = owned_world()
    b = bases.get_map(s)[s.region_id]
    v = b.version
    added = _hit(s, b, ["night", "headshot"])
    assert set(added) == {"lights", "helmets"} and b.version > v and "đuốc" in b.announce
    added = _hit(s, b, ["stealth"], kills=b.garrison)
    assert "dogs" in added and "more_guards" in added
    # lần sau vào vùng: lứa lính mới theo cách phòng thủ mới
    old = b.garrison
    s.climate.minutes += 2 * 24 * 60
    for e in [e for e in s.enemies if e.base == s.region_id]:
        s.enemies.remove(e)
    bases.sync(s)
    assert b.garrison > old
    assert any(e.base_role == "dog" for e in s.enemies if e.base == s.region_id)
    guard = next(e for e in s.enemies if e.base == s.region_id and e.base_role == "guard")
    assert bases.vigilant(s, guard)
    s.climate.minutes = (s.climate.minutes // 1440) * 1440 + 23 * 60      # 23 giờ: ban đêm
    assert bases.sight(s, guard, 3) >= DATA.rules["world"]["enemy_sight_radius"]


def test_attack_records_style_and_measures_cap_then_decay():
    s = owned_world()
    b = bases.get_map(s)[s.region_id]
    guard = next(e for e in s.enemies if e.base == s.region_id and e.base_role == "guard")
    rifle = Weapon.from_data(DATA, "sung_minie")
    guard.x, guard.y = s.player.pos[0] + 9, s.player.pos[1]
    bases.record(s, s.player, guard, rifle, "head", sneak=True)
    assert b.incident["sniper"] and b.incident["headshot"] and b.incident["stealth"]
    for _ in range(5):
        _hit(s, b, ["gunfight"])
    assert b.measures["armor"] == L["bases"]["max_level"]
    s.climate.minutes += (L["bases"]["decay_days"] + 1) * 24 * 60
    bases.decay(s)
    assert b.measures.get("armor", 0) < L["bases"]["max_level"]


def test_helmets_can_save_headshots():
    s = owned_world()
    b = bases.get_map(s)[s.region_id]
    b.measures["helmets"] = 2
    guard = next(e for e in s.enemies if e.base == s.region_id and e.base_role == "guard")
    saves = sum(bases.helmet_saves(s, guard, "head", random.Random(i)) for i in range(200))
    assert 100 < saves < 180 and not bases.helmet_saves(s, guard, "torso", random.Random(0))


# --- xếp hạng ---------------------------------------------------------------------------------------

def test_ranking_is_unique_and_within_bounds():
    s = owned_world()
    alife.turn(s)
    rows = ranking.table(s)
    ranks = [r.rank for r in rows]
    assert len(ranks) == len(set(ranks)) and all(1 <= r <= 10000 for r in ranks)
    assert ranks == sorted(ranks)
    keys = {r.key.split(":")[0] for r in rows}
    assert {"player", "leader", "squad"} <= keys
    top = rows[0]
    assert top.key.startswith("leader:")                # thủ lĩnh phe mạnh nhất đứng đầu
    assert ranking.player_rank(s) > 5000                 # mới vào đời: hạng thấp


def test_player_rank_rises_with_deeds():
    s = world(0)
    before = ranking.player_rank(s)
    s.kills += 30
    s.player.character.level = 6
    assert ranking.player_rank(s) < before


def test_killing_a_ranked_leader_shakes_their_faction():
    s = owned_world()
    h = s.world.history
    b = bases.get_map(s)[s.region_id]
    boss = next(e for e in s.enemies if e.base == s.region_id and e.base_role in ("leader", "commander"))
    f = h.factions[b.faction]
    strength, leader = f.strength, f.leader
    before = ranking.player_score(s)
    boss.downed_by = "player"
    boss.character.dead = True
    s._enemy_died(boss)
    assert ranking.player_score(s) > before
    if boss.base_role == "leader":
        assert f.leader != leader
    assert f.strength < strength or not f.alive


def test_squad_leader_death_scatters_the_squad():
    s = world(0)
    alife.turn(s)
    nb = regions.neighbors(s.data, s.region_id)[0]
    sq = alife.spawn(s, "bandits", random.Random(9), region=nb)
    sq.members = sq.members[:1] * 3 if len(sq.members) < 3 else sq.members
    sq.region = sq.goal = s.region_id
    made = alife.materialize(s, sq)
    lead = made[0]
    assert ranking.key_of(s, lead) == f"squad:{sq.id}"
    lead.downed_by, lead.character.dead = "player", True
    s._enemy_died(lead)
    assert all(e.attitude == "neutral" for e in alife.present(s, sq))


def test_high_rank_and_hostile_faction_send_bounty_hunters(monkeypatch):
    monkeypatch.setitem(L["alife"], "bounty_chance", 1.0)
    s = world(0)
    h = s.world.history
    alife.turn(s)
    f = next(f for f in h.alive())
    s.reputation[f.id] = -100
    ranking.add_renown(s, "player", 1000)
    alife._bounty(s, random.Random(0))
    hunters = [q for q in alife.get(s).squads if q.kind == "bounty"]
    assert hunters and hunters[0].goal == s.region_id
    assert any(e.kind == "alife_bounty" for e in h.events)


def test_old_save_without_living_state():
    s = world(0)
    for k in ("alife", "bases", "ranking"):
        s.__dict__.pop(k, None)
    s.command("wait")
    assert ranking.player_rank(s) > 0 and alife.get(s) is not None
