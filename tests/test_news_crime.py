"""Bối cảnh theo thời kỳ (địa hình, kẻ địch, hình ảnh), tin tức đi bằng người, tố giác tội phạm,
Sống qua ngày cho ngày trôi từ từ."""

import random
from collections import Counter

import pytest

from game import camps, crime, news, politics, rest
from game.containers import Container
from game.data import load_game_data
from game.mapgen import BIOMES, generate_rows
from game.overworld import encounter_entries
from game.world import GameState
from game.world_map import Tile, distance

DATA = load_game_data()


@pytest.fixture(autouse=True)
def year_1858():
    DATA.runtime["year"] = 1858
    yield
    DATA.runtime["year"] = 1858


def world(seed=0):
    s = GameState.new_world(DATA, seed, years=20, name="T")
    s.player.character.immortal = True
    return s


# --- địa hình, đồ vật, kẻ địch theo thời kỳ ---------------------------------------------------------

def _count(biome, year, seeds=6):
    c = Counter()
    for seed in range(seeds):
        for row in generate_rows(biome, 64, 32, random.Random(seed), 0, year):
            c.update(row)
    return c


def test_new_biomes_exist_and_old_industrial_is_gone():
    assert {"mountain", "forest", "citadel"} <= set(BIOMES) and "industrial" not in BIOMES
    biomes = {r["biome"] for r in DATA.regions.values()}
    assert {"mountain", "forest", "citadel"} <= biomes
    assert DATA.regions["hue"]["biome"] == "citadel" and DATA.regions["lai_chau"]["biome"] == "mountain"
    mountain, citadel = _count("mountain", 1858), _count("citadel", 1858)
    assert mountain["A"] > 200 and mountain["F"] > 50 and mountain["L"] > 0      # vách đá, cây rừng, nhà sàn
    assert citadel["Z"] > 100 and citadel["V"] > 50 and citadel["G"] >= 4         # tường thành, hào, cổng


def test_street_clutter_follows_the_year():
    old, new = _count("urban", 1858), _count("urban", 1968)
    assert old["="] == 0 and old["M"] == 0 and old["Q"] > 0 and old["J"] > 0     # 1858: xe bò, chum vại
    assert new["="] > 0 and new["M"] > 0                                          # 1968: xe hơi, xe đạp
    assert _count("rubber", 1880)["R"] == 0 < _count("rubber", 1920)["R"]       # đồn điền cao su từ 1905
    assert _count("rice", 1950)["∩"] > _count("rice", 1900)["∩"]                 # chiến tranh: lũy đất


def test_encounters_follow_the_era():
    def kinds(table, year):
        DATA.runtime["year"] = year
        return {m["enemy"] for e in encounter_entries(DATA, table, "day") for m in e["group"]}
    assert "scrap_drone" in kinds("rural", 1860) and "linh_nhat" not in kinds("rural", 1860)
    assert "linh_nhat" in kinds("rural", 1943) and "scrap_drone" not in kinds("rural", 1943)
    assert "linh_le_duong" in kinds("forest", 1950) and "biet_kich" in kinds("mountain", 1968)
    assert "cuop_bien" in kinds("mangrove", 1870) and "cuop_bien" not in kinds("mangrove", 1930)


# --- tin tức ---------------------------------------------------------------------------------------

def test_far_news_travels_by_people():
    s = world()
    s.turn = 5
    before = len(s.messages)
    politics.chronicle(s, "test", "Kinh thành có biến lớn.", near=("lai_chau",), big=True)
    assert not any("Kinh thành có biến" in m for m in s.messages[before:])      # ở xa: chưa biết
    n = news.items(s)[-1]
    assert not n.heard and n.regions == {"lai_chau"}
    assert len(s.world.history.events) - 1 in news.hidden_events(s)
    for _ in range(200):                                                         # tin lan dần từng vùng
        s.climate.minutes += 24 * 60
        news.new_day(s)
        if s.region_id in n.regions:
            break
    assert s.region_id in n.regions
    assert news.send(s, [n], random.Random(1))
    m = next(e for e in s.enemies if getattr(e, "news_ids", None))
    m.x, m.y = next(p for p in sorted(s.zone_cells) if distance(p, s.player.pos) == 1 and s.active_actor_at(*p) is None)
    news.arrived(s, m)
    assert n.heard and any("Kinh thành có biến" in x for x in s.messages[-3:])
    assert not news.hidden_events(s)


def test_news_near_you_is_known_at_once():
    s = world()
    s.turn = 5
    politics.chronicle(s, "test", "Ngay cạnh nhà có chuyện.", near=(s.region_id,), big=True)
    assert any("Ngay cạnh nhà" in m for m in s.messages[-2:]) and not news.pending_here(s)


def test_messenger_stops_living_through_the_days():
    s = world()
    s.turn = 5
    s.enemies = [e for e in s.enemies if not s.hostile(e)]
    news.publish(s, "Tin từ kinh đô.", (s.region_id,))
    report = rest.live(s, 30)
    assert report.days == 1 and "mang tin" in report.stop
    assert any("Tin từ kinh đô" in m for m in s.messages)


def test_talking_to_locals_tells_the_news():
    s = world()
    s.turn = 5
    n = news.publish(s, "Chợ huyện bị cháy.", (s.region_id, "binh_chanh"))
    who = next(e for e in camps.members(s, camps.here(s)) if e.role == camps.RESIDENT)
    s.player.x, s.player.y = next(p for p in sorted(s.zone_cells) if distance(p, who.pos) == 1
                                  and s.active_actor_at(*p) is None)
    s.update_fov()
    s.talk(who.pos)
    assert n.heard


# --- tố giác tội phạm ----------------------------------------------------------------------------------

def _far_from_guards(s):
    """Dời lính canh ra xa một người dân, trả về (người dân, lính canh)."""
    camp = camps.here(s)
    guards = [e for e in camps.members(s, camp) if e.role == camps.GUARD]
    res = [e for e in camps.members(s, camp) if e.role == camps.RESIDENT]
    r = res[0]
    corners = sorted(s.zone_cells, key=lambda p: -distance(p, r.pos))
    for g, spot in zip(guards, [c for c in corners if s.active_actor_at(*c) is None]):
        g.x, g.y = spot
        g.post = spot
    return r, guards


def test_witness_runs_to_the_guard_who_comes_to_arrest():
    s = world()
    r, guards = _far_from_guards(s)
    s.player.x, s.player.y = next(p for p in sorted(s.zone_cells) if distance(p, r.pos) == 1
                                  and s.active_actor_at(*p) is None)
    s.update_fov()
    s.player.character.weapon = None
    s.attack(s.player, r, *s.attack_option(s.player, r))
    c = crime.crimes(s)[-1]
    assert c.by_player and c.reporters and c.status == "reported"
    assert not camps.here(s).angry and s.hostile(r)                 # cả xóm chưa biết, người bị đánh thì giận
    for _ in range(150):
        s.command("wait")
        if s.pending_arrest is not None:
            break
    assert s.pending_arrest in guards and c.status == "investigating"
    s.scrap = 100
    cost = crime.fine(s)
    assert cost == crime.cfg(s)["fine_per_severity"] * c.severity
    assert s.command("arrest", "fine")
    assert c.status == "closed" and s.scrap == 100 - cost and s.pending_arrest is None


def test_cannot_pay_without_money_and_resisting_makes_you_wanted():
    s = world()
    s.scrap = 0
    g = next(e for e in s.enemies if crime.is_guard(e))
    s.player.x, s.player.y = next(p for p in sorted(s.zone_cells) if distance(p, g.pos) == 1
                                  and s.active_actor_at(*p) is None)
    s.update_fov()
    c = crime.commit(s, "theft", "lục trộm chum vại", s.player.pos)
    assert c is not None and g in c.guards
    for _ in range(5):
        s.command("wait")
        if s.pending_arrest is not None:
            break
    assert s.pending_arrest is g
    assert not s.command("arrest", "fine") and s.pending_arrest is g    # không đủ tiền: vẫn bị giữ
    s.command("arrest", "resist")
    assert crime.is_wanted(s) and camps.here(s).angry and s.hostile(g)


def test_npc_crime_is_punished_by_the_guards():
    s = world()
    camp = camps.here(s)
    r = [e for e in camps.members(s, camp) if e.role == camps.RESIDENT][-1]
    thug = s._make_enemy("scavver", *next(p for p in sorted(s.zone_cells) if distance(p, r.pos) == 1
                                          and s.active_actor_at(*p) is None))
    s.enemies.append(thug)
    s.attack(thug, r, *s.attack_option(thug, r))
    c = crime.crimes(s)[-1]
    assert not c.by_player and c.offender is thug
    for _ in range(80):
        s.command("wait")
        if c.status == "closed":
            break
    assert c.status == "closed" and (thug not in s.enemies or not thug.active)


def test_no_guard_means_reporting_to_the_district_and_wanted():
    s = world()
    camp = camps.here(s)
    for g in [e for e in s.enemies if crime.is_guard(e)]:
        s.enemies.remove(g)
    r = [e for e in camps.members(s, camp) if e.role == camps.RESIDENT][0]
    box = next(p for p in sorted(s.zone_cells) if distance(p, r.pos) == 2 and s.active_actor_at(*p) is None)
    s.containers[box] = Container("jar", *box, "t")
    s.map.set_tile(*box, Tile.from_data(DATA.tiles["jars"]))
    s.zone_cells.discard(box)
    s.player.x, s.player.y = next(p for p in sorted(s.zone_cells) if distance(p, box) == 1
                                  and s.active_actor_at(*p) is None)
    s.update_fov()
    s.command("search", box)
    c = crime.crimes(s)[-1]
    assert c.reporters
    for _ in range(200):
        s.command("wait")
        if c.status == "closed":
            break
    assert c.status == "closed" and crime.is_wanted(s)
    assert not any(x in s.enemies for x in c.reporters)              # đã rời vùng đi báo quan


def test_authorities_change_with_the_era():
    s = world()
    assert crime.guard_title(s, "hoc_mon") == "lính lệ" and crime.punishment(s)[0] == "roi"
    DATA.runtime["year"] = 1900
    assert crime.guard_title(s, "hoc_mon") == "tuần đinh" and crime.punishment(s)[0] == "tu"
    DATA.runtime["year"] = 1965
    assert crime.guard_title(s, "hoc_mon") == "dân vệ" and crime.guard_title(s, "ha_noi") == "dân quân"
    assert crime.era(s, "ha_noi")["bribe"] < crime.era(s, "hoc_mon")["bribe"]


def test_jail_passes_days_quietly():
    s = world()
    day = s.climate.day
    crime.jail(s, 4)
    assert s.climate.day == day + 4 and any("4 ngày trôi qua" in m for m in s.messages[-20:])


# --- Sống qua ngày cho ngày trôi từ từ ----------------------------------------------------------------

def test_living_through_days_is_paced_and_stepwise():
    s = world()
    s.enemies = [e for e in s.enemies if not s.hostile(e)]
    c = DATA.rules["live"]
    assert c["min_seconds"] <= rest.pace(s, 7) * 7 <= c["max_seconds"]
    assert rest.pace(s, 91) * 91 == pytest.approx(c["max_seconds"])            # một mùa: không quá nhanh, không quá lâu
    report = rest.begin(s, 3)
    day = s.climate.day
    assert rest.step(s, report) and s.climate.day == day + 1                    # từng ngày một
    while rest.step(s, report):
        pass
    rest.finish(s, report)
    assert report.days <= 3 and any("Bạn sống qua" in m for m in s.messages[-10:])


def test_every_period_has_its_own_jobs_and_plantations_wait_for_their_time():
    from game import economy, origins
    eras = [(1858, 1884), (1885, 1929), (1930, 1944), (1945, 1954), (1955, 1975)]
    for lo, hi in eras:
        only = [o for o in DATA.origins["occupations"] if "era" in o and o["era"][0] >= lo - 30 and lo <= o["era"][1]
                and origins.fits(o, (lo + hi) // 2)]
        assert len(only) >= 3, (lo, hi)
    s = world()
    f = next(f for f in economy.get(s).facilities if f.kind == "vuon_cao_su")
    assert not economy.work(s, f, random.Random(0)) and f.idle == "chưa có ở thời này"
    DATA.runtime["year"] = 1920
    economy.work(s, f, random.Random(0))
    assert f.idle != "chưa có ở thời này"
