"""Xưng hô của NPC, người nổi tiếng theo số năm, màn sinh thế giới và chọn nơi bắt đầu."""

import json

from game import famous, speech
from game.data import DATA_DIR, load_game_data
from game.history import HistoryBuilder, generate_history
from game.world import GameState

DATA = load_game_data()


def _world(years=20, seed=7, start="quan_1"):
    return GameState.new_world(DATA, seed, years=years, name="T", start_region=start)


def _neutral(s):
    e = s._make_enemy("lu_khach", *s.player.pos)
    e.x += 1
    s.enemies.append(e)
    return e


# --- xưng hô ----------------------------------------------------------------------------

def test_companion_and_acquaintance_are_polite():
    s = _world()
    e = _neutral(s)
    e.attitude = ""
    e.faction = ""                      # vô chủ: thù địch
    assert speech.pronouns(s, e) == speech.RUDE
    e.acquainted = True
    assert speech.pronouns(s, e) == speech.POLITE
    e.acquainted, e.companion = False, True
    assert speech.pronouns(s, e) == speech.POLITE


def test_stranger_depends_on_goodwill():
    s = _world()
    e = _neutral(s)
    fid = next(iter(s.world.history.factions))
    e.faction = fid
    s.reputation[fid] = 60
    assert speech.pronouns(s, e) == speech.POLITE
    s.reputation[fid] = -45
    e.attitude = "neutral"               # trung lập nhưng phe ghét người chơi: gọi mày, xưng tao
    assert speech.pronouns(s, e) == speech.RUDE
    assert speech.line(s, e, "{Toi} nói {cau} nghe") == "Tao nói mày nghe"


def test_polite_talk_makes_acquaintance():
    s = _world()
    e = _neutral(s)
    e.faction, e.attitude = "", "neutral"
    base = speech.goodwill(s, e)
    if base < 0:                          # người này tính khí xấu: cho thiện cảm cao qua phe
        fid = next(iter(s.world.history.factions))
        e.faction, s.reputation[fid] = fid, 80
    assert s.talk(e.pos)
    assert e.acquainted
    assert any("cậu" in m.lower() or "tôi" in m.lower() for m in s.messages[-3:])


def test_companion_lines_use_placeholders():
    raw = json.loads((DATA_DIR / "companions.json").read_text(encoding="utf-8"))
    text = json.dumps(raw["lines"], ensure_ascii=False)
    assert "anh/chị" not in text and "{toi}" in text.lower() and "{cau}" in text.lower()


# --- người nổi tiếng --------------------------------------------------------------------

def test_famous_alive_depends_on_year():
    alive = lambda y: {p["id"] for p in DATA.famous["people"] if famous.place(p, y)}
    assert "tu_duc" in alive(1858) and "ho_chi_minh" not in alive(1858)
    assert "ho_chi_minh" in alive(1950) and "tu_duc" not in alive(1950)
    assert len(alive(1858)) >= 4


def test_famous_fate_same_seed_any_years():
    a = generate_history(DATA, 9, 30).famous
    b = generate_history(DATA, 9, 200).famous
    for fid in a:
        assert a[fid].death_year == b[fid].death_year
        if a[fid].status != "alive":
            assert b[fid].status == a[fid].status and b[fid].year == a[fid].year


def test_famous_fate_uses_real_death_year():
    h = generate_history(DATA, 7, 20)
    war = DATA.history["war_year"]
    assert h.famous["tu_duc"].death_year == 1883 - war
    assert all(f.status == "alive" for f in h.famous.values())      # chưa ai mất trước 1858


def test_famous_spawn_talk_gift():
    for seed in range(1, 40):
        s = _world(20, seed, "quan_1")
        here = [e for e in s.enemies if e.famous]
        if here:
            break
    assert here, "không gặp người nổi tiếng nào ở Quận 1 năm 20"
    e = here[0]
    e.x, e.y = s.player.x + 1, s.player.y
    assert e.active and not s.hostile(e)
    assert s.talk(e.pos)
    assert e.famous in s.famous_met and e.acquainted
    n = len(s.messages)
    assert s.talk(e.pos)                 # lần sau chỉ trò chuyện, không tặng nữa
    p = famous.person(DATA, e.famous)
    assert p["gift"]["text"] not in s.messages[n:]


# --- màn sinh thế giới, nơi bắt đầu -------------------------------------------------------

def test_builder_matches_generate_history():
    b = HistoryBuilder(DATA, 13, 80)
    years = list(b.steps())
    assert years == list(range(1, DATA.history["max_years"] + 1))
    h1 = b.finish("can_gio")
    h2 = generate_history(DATA, 13, 80, "can_gio")
    assert [e.text for e in h1.events] == [e.text for e in h2.events]
    assert h1.story == h2.story


def test_start_region_choice():
    s = _world(30, 5, "can_gio")
    assert s.region_id == "can_gio" and s.world.start_region == "can_gio"
    story = s.world.history.story
    near = {"can_gio"} | _neighbors("can_gio")
    assert story.clue_region in near or story.clue_region == story.relic_region


def _neighbors(rid):
    r = DATA.regions[rid]
    return {o for o, d in DATA.regions.items() if max(abs(d["x"] - r["x"]), abs(d["y"] - r["y"])) == 1}


