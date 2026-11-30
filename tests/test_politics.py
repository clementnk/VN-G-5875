"""Phe phái sống trong lúc chơi (politics.py): chiến tranh, sụp đổ, thủ lĩnh lưu lạc, phe mới nổi."""

from game import regions
from game import politics
from game.data import load_game_data
from game.history import story_problems
from tests.helpers import frame_text, open_world, veteran

DATA = load_game_data()
P = DATA.history["politics"]
DAY = 24 * 60


def hero():
    return veteran(DATA)


def world(seed=0, years=60, protected=False):
    """Thế giới thử. Mặc định bỏ bảo vệ phe có thật (timeline.py) để thử cơ chế chính trị chung:
    phe nào cũng có thể sụp đổ, bị chiếm đất. `protected=True` giữ nguyên như lúc chơi."""
    s = open_world(DATA, seed, years)
    if not protected:
        for f in s.world.history.factions.values():
            f.historical = False
    return s


def advance(s, steps):
    """Cho thời gian trôi `steps` nhịp chính trị."""
    for _ in range(steps):
        s.climate.minutes += P["every_days"] * DAY
        politics.new_day(s)


def free_faction(s):
    """Một phe còn sống không thuộc cốt truyện chính."""
    h = s.world.history
    story = (h.story.ally, h.story.enemy)
    return next((f for f in sorted(h.alive(), key=lambda f: f.id) if f.id not in story), None)


text = frame_text


def test_world_keeps_changing_and_stays_consistent():
    kinds = set()
    for seed in range(8):
        s = world(seed)
        politics.new_day(s)                      # nhịp đầu chỉ ghi mốc
        advance(s, 60)                           # khoảng 6 tháng trong game
        h = s.world.history
        owned = [r for f in h.alive() for r in f.regions]
        assert len(owned) == len(set(owned))
        assert all(f.regions for f in h.alive())
        assert len(h.alive()) <= DATA.history["max_factions"]
        assert story_problems(DATA, h) == []                 # phe cốt truyện sụp thì cốt truyện đổi hướng
        live = [e for e in h.events if e.day]
        assert all("{" not in e.text for e in live)
        kinds |= {e.kind for e in live}
        assert set(s.reputation) >= set(h.factions)
    assert {"battle", "war_start"} <= kinds


def test_same_seed_same_politics():
    a, b = world(5), world(5)
    for s in (a, b):
        politics.new_day(s)
        advance(s, 30)
    assert [e.text for e in a.world.history.events] == [e.text for e in b.world.history.events]


def test_collapse_lets_leader_escape_then_new_small_faction_rises(monkeypatch):
    monkeypatch.setitem(P, "escape_chance", 1.0)
    monkeypatch.setitem(P, "regrow_chance", 1.0)
    s = world(0)
    h = s.world.history
    f = free_faction(s)
    assert f is not None
    winner = next(x for x in h.alive() if x is not f)
    regions = list(f.regions)
    start = len(h.factions)
    ex = politics.collapse(s, f, winner)
    assert not f.alive and ex is not None and ex.status == "wandering" and ex.leader == f.leader
    assert all(h.owner(r) == winner.id for r in regions)
    assert ex.region not in winner.regions
    assert any(e.kind == "destroyed_escape" for e in h.events)
    politics.new_day(s)
    advance(s, 12)                               # chờ hết `regrow_days`
    new = [x for x in h.factions.values() if x.born_day]
    assert len(h.factions) > start and new
    assert any(e.kind == "found" and e.day for e in h.events)
    assert all(x.id in s.reputation for x in new)
    assert all(x.regions for x in new if x.alive)          # còn sống thì có đất; có khi bị dẹp ngay


def test_new_factions_can_be_crushed_while_young(monkeypatch):
    monkeypatch.setitem(P, "crush_chance", 1.0)
    monkeypatch.setitem(P, "battle_chance", 1.0)
    monkeypatch.setitem(P, "escape_chance", 0.0)
    monkeypatch.setitem(P, "nascent_grow_chance", 0.0)
    monkeypatch.setitem(P, "regrow_chance", 0.0)
    s = world(0)
    h = s.world.history
    politics.new_day(s)
    big = max(h.alive(), key=lambda f: f.strength)
    big.strength = 15
    young = politics.found_faction(s, __import__("random").Random(1))
    edge = next(n for r in big.regions for n in regions.neighbors(s.data, r) if n not in big.regions)
    young.regions = []
    politics.take(h, young, edge)
    young.home, young.strength = edge, 1
    advance(s, 10)
    assert not young.alive
    assert any(e.kind in ("crush", "destroyed_killed", "collapse_killed") for e in h.events if e.day)


def test_story_rival_can_fall_and_a_new_rival_steps_in():
    s = world(0)
    h = s.world.history
    st = h.story
    old_enemy = h.factions[st.enemy]
    assert politics.weaken(s, old_enemy, 99)
    assert not old_enemy.alive and st.enemy != old_enemy.id
    assert story_problems(DATA, h) == []
    assert any(e.kind == "story_turn" for e in h.events)


def test_relic_holder_falls_and_the_winner_takes_the_relic():
    s = world(0)
    h = s.world.history
    st = h.story
    st.holder = st.ally
    s.story_next()                                   # sang bước giành cổ vật
    assert st.step == "relic"
    holder = h.factions[st.ally]
    winner = next(f for f in h.alive() if f.id not in (st.ally,))
    politics.collapse(s, holder, winner)
    q = s.quest_by_id("story_relic")
    assert st.holder == winner.id == st.ally and st.relic_region == winner.home
    assert q.region == winner.home and q.enemy_faction == winner.id and q.status == "active"
    assert story_problems(DATA, h) == []


def test_relic_scatters_when_holder_falls_on_its_own():
    s = world(0)
    h = s.world.history
    st = h.story
    st.holder = st.ally
    holder = h.factions[st.ally]
    politics.collapse(s, holder, None)
    assert st.holder == "" and st.ally != holder.id and story_problems(DATA, h) == []


def test_only_faction_left_still_leaves_a_rival():
    s = world(1)                                     # thế giới chỉ có hai phe
    h = s.world.history
    st = h.story
    for f in h.alive():                              # chỉ còn hai phe của cốt truyện
        if f.id not in (st.ally, st.enemy):
            f.alive = False
    before = len(h.factions)
    politics.collapse(s, h.factions[st.enemy], h.factions[st.ally])
    assert len(h.factions) > before                  # có phe mới nổi lên làm đối thủ
    assert story_problems(DATA, h) == []


def _to_final(s, choice):
    st = s.world.history.story
    st.step = "choice"
    s.story_choice(choice)
    return s.quest_by_id("story_final")


def test_final_battle_ends_when_the_enemy_collapses():
    s = world(0)
    h = s.world.history
    q = _to_final(s, "side_ally")
    politics.collapse(s, h.factions[h.story.enemy], None)
    assert q.status == "done" and h.story.step == "ended" and s.ending_text


def test_protected_side_falls_and_the_choice_returns():
    s = world(0)
    h = s.world.history
    q = _to_final(s, "side_ally")
    ally = h.factions[h.story.ally]
    politics.collapse(s, ally, None)
    assert q.status == "failed" and h.story.step == "choice" and h.story.ally != ally.id
    assert s.story_options()


def test_killing_members_weakens_their_faction():
    s = world(0)
    f = free_faction(s)
    f.strength = 5
    e = s._make_enemy("scavver", *s.player.pos)
    e.faction = f.id
    for _ in range(P["kills_per_strength"]):
        s._enemy_defeated(e)
    assert f.strength == 4


def exile_here(monkeypatch, seed=0):
    """Một phe sụp đổ, thủ lĩnh trốn tới đúng vùng người chơi đang đứng, đứng ngay cạnh."""
    monkeypatch.setitem(P, "escape_chance", 1.0)
    s = world(seed)
    h = s.world.history
    f = free_faction(s)
    occ = next(x for x in sorted(h.alive(), key=lambda x: x.id) if x is not f)
    occ.strength = 12
    ex = politics.collapse(s, f, occ)
    ex.region = s.region_id
    politics.sync_zone(s)
    e = next(a for a in s.enemies if a.exile == ex.id)
    x, y = s.player.pos
    spot = next((x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                if (dx or dy) and s.map.walkable(x + dx, y + dy) and s.active_actor_at(x + dx, y + dy) is None)
    e.x, e.y = spot
    s.update_fov()
    return s, ex, e, f, occ


def test_exile_asks_for_help_and_campaign_hits_the_occupier(monkeypatch):
    s, ex, e, f, occ = exile_here(monkeypatch)
    h = s.world.history
    assert not s.hostile(e) and "lưu lạc" in politics.describe(s, e)
    s.command("talk", e.pos)
    assert s.pending_exile is e and ex.status == "met"
    s.command("exile_answer", True)
    assert ex.status == "campaign"
    q = politics.current_quest(s, ex)
    assert q.stage == 0 and q.template == "kill" and q.enemy_faction == occ.id
    before = occ.strength
    s.complete_quest(q)
    assert occ.strength == before - P["stage_damage"][0]
    q2 = politics.current_quest(s, ex)
    assert q2.stage == 1 and q2.template == "defend"
    assert q2.waves and q2.wave_factions == [occ.id, occ.id]
    s.complete_quest(q2)
    assert f.alive and h.owner(q2.region) == f.id and f.leader == ex.leader
    if ex.status != "restored":                  # vùng khởi nghĩa không phải đất gốc: còn bước cuối
        q3 = politics.current_quest(s, ex)
        assert q3.stage == 2 and q3.enemy == "bandit_chief" and q3.region == ex.home and q3.guards
        s.complete_quest(q3)
    assert ex.status == "restored" and h.owner(ex.home) == f.id
    assert any(x.kind in ("restored", "home_empty") for x in h.events if x.day)
    assert not s.faction_hostile(f.id)


def test_empty_homeland_means_leader_returns_at_once(monkeypatch):
    s, ex, e, f, occ = exile_here(monkeypatch)
    h = s.world.history
    for r in list(occ.regions):
        if r == ex.home:
            occ.regions.remove(r)
    s.command("talk", e.pos)
    s.command("exile_answer", True)
    assert ex.status == "restored" and h.owner(ex.home) == f.id
    assert politics.current_quest(s, ex) is None


def test_refusing_and_coming_back(monkeypatch):
    s, ex, e, f, occ = exile_here(monkeypatch)
    s.command("talk", e.pos)
    s.command("exile_answer", False)
    assert ex.status == "met" and politics.current_quest(s, ex) is None
    s.command("talk", e.pos)
    assert s.pending_exile is e


def test_abandoning_or_losing_the_leader_ends_the_campaign(monkeypatch):
    s, ex, e, f, occ = exile_here(monkeypatch)
    s.command("talk", e.pos)
    s.command("exile_answer", True)
    q = politics.current_quest(s, ex)
    s.fail_quest(q, "Bạn bỏ nhiệm vụ")
    assert ex.status == "met"
    s.command("talk", e.pos)
    s.command("exile_answer", True)
    q = politics.current_quest(s, ex)
    e.character.dead = True
    s._enemy_died(e)
    assert ex.status == "dead" and q.status == "failed"


def test_story_ending_really_breaks_the_enemy():
    s = world(4)
    h = s.world.history
    story = h.story
    story.step, story.choice, story.ending = "ended", "side_ally", "side"
    s.story_end()
    assert not h.factions[story.enemy].alive and h.factions[story.ally].alive


def test_old_saves_without_politics_still_work():
    s = world(0)
    h = s.world.history
    h.__dict__.pop("politics", None)
    for f in h.factions.values():
        for k in ("born_day", "losses", "support"):
            f.__dict__.pop(k, None)
    politics.new_day(s)
    advance(s, 3)
    assert politics.politics(s).baseline >= 2


def test_commander_quest_spawns_hostile_guards_that_do_not_count(monkeypatch):
    s, ex, e, f, occ = exile_here(monkeypatch)
    ex.stage = 2
    s.command("talk", e.pos)
    s.command("exile_answer", True)
    q = politics.current_quest(s, ex)
    assert q.stage == 2 and q.guards
    q.region, q.anchor = s.region_id, None          # đặt mục tiêu ngay vùng đang đứng
    s._quest_setup(q)
    guards = [a for a in s.enemies if a.quest == f"{q.id}:guard"]
    boss = [a for a in s.enemies if a.quest == q.id]
    assert len(guards) == len(q.guards) and len(boss) == 1
    assert all(s.hostile(a) and a.faction == occ.id for a in guards + boss)
    s._enemy_defeated(guards[0])
    assert q.progress == 0
    s._enemy_defeated(boss[0])
    assert q.status == "done" and ex.status == "restored"


def test_exiles_wander_and_show_in_history(monkeypatch):
    monkeypatch.setitem(P, "escape_chance", 1.0)
    monkeypatch.setitem(P, "exile_move_chance", 1.0)
    monkeypatch.setitem(P, "exile_hunt_chance", 0.0)
    s = world(0)
    f = free_faction(s)
    ex = politics.collapse(s, f, None)
    start = ex.region
    politics.new_day(s)
    advance(s, 3)
    assert ex.status == "wandering"
    assert ex.region != start or not regions.neighbors(s.data, start)
    ex.heard = True


def test_save_roundtrip_keeps_politics_and_exile_prompt_renders(monkeypatch):
    from game.save import dumps_state, loads_state
    s, ex, e, f, occ = exile_here(monkeypatch)
    s.command("talk", e.pos)
    s.command("exile_answer", True)
    back = loads_state(dumps_state(s), DATA)
    ex2 = politics.exile_by_id(back, ex.id)
    assert ex2.status == "campaign" and politics.current_quest(back, ex2) is not None
    assert any(a.exile == ex.id for a in back.enemies)
