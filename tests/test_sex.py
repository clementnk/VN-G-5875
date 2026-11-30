"""Giới tính sinh học (sex.py): tên hợp giới, xưng hô, NPC phản ứng tùy giới tính."""

import json
import pickle
import random
import shutil

import pytest

from game import sex, speech
from game.data import DATA_DIR, load_game_data, validate
from game.origins import generate_origin
from game.world import GameState

DATA = load_game_data()
SEXES = DATA.sex["sexes"]


def _world(player_sex="male", seed=7):
    return GameState.new_world(DATA, seed, years=20, name="T", start_region="quan_1", sex=player_sex)


def _npc(s, kind, npc_sex=None, dx=1):
    e = s._make_enemy(kind, *s.player.pos)
    e.x += dx
    e.home = e.pos
    if npc_sex:
        e.character.sex = npc_sex
    s.enemies.append(e)
    return e


# --- tạo nhân vật --------------------------------------------------------------------------

def test_new_world_sets_player_sex():
    assert _world("female").player.character.sex == "female"
    assert _world("male").player.character.sex == "male"
    assert GameState.new_world(DATA, 1, years=20, name="T").player.character.sex == "male"   # mặc định


def test_random_origin_has_sex_and_matching_name():
    seen = set()
    for i in range(200):
        o = generate_origin(DATA, random.Random(i))
        seen.add(o["sex"])
        _, middle, given = o["person"].split()
        assert middle in SEXES[o["sex"]]["middle"] and given in SEXES[o["sex"]]["given"]
    assert seen == {"male", "female"}


def test_random_origin_with_forced_sex_and_new_world_keeps_it():
    o = generate_origin(DATA, random.Random(3), sex="female")
    assert o["sex"] == "female"
    s = GameState.new_world(DATA, 7, years=30, background=o, name=o["person"])
    assert s.player.character.sex == "female"


def test_female_names_use_thi_not_van():
    assert "Thị" in SEXES["female"]["middle"] and "Thị" not in SEXES["male"]["middle"]
    assert "Văn" in SEXES["male"]["middle"] and "Văn" not in SEXES["female"]["middle"]


# --- xưng hô -------------------------------------------------------------------------------

def test_polite_address_depends_on_player_sex():
    for psx, word in (("male", "cậu"), ("female", "cô")):
        s = _world(psx)
        e = _npc(s, "lu_khach")
        e.acquainted = True
        assert speech.line(s, e, "{Toi} chờ {cau}") == f"Tôi chờ {word}"


def test_rude_noun_depends_on_player_sex():
    for psx, noun in (("male", "thằng kia"), ("female", "con kia")):
        s = _world(psx)
        e = _npc(s, "scavver")
        e.attitude, e.faction = "", ""
        assert speech.line(s, e, "Ê {ke}, {cau} đứng lại") == f"Ê {noun}, mày đứng lại"


# --- NPC có giới tính hay không ------------------------------------------------------------

def test_only_people_have_sex():
    s = _world()
    assert sex.of(s, _npc(s, "feral_hound")) == ""
    assert sex.of(s, _npc(s, "doi_quy", dx=2)) == ""
    assert sex.of(s, _npc(s, "scrap_drone", dx=-2)) == "male"          # lính thủy quân Pháp năm 1858
    assert sex.of(s, _npc(s, "nguoi_hoa_dai", dx=-1)) == ""
    assert sex.of(s, _npc(s, "scavver", dx=3)) in ("male", "female")


def test_npc_sex_is_stable_and_both_occur():
    s = _world()
    got = set()
    for i in range(40):
        e = _npc(s, "lu_khach")
        e.home = (i, 0)
        first = sex.of(s, e)
        assert sex.of(s, e) == first == e.character.sex
        got.add(first)
    assert got == {"male", "female"}


def test_animals_machines_feral_never_react():
    for psx in ("male", "female"):
        s = _world(psx)
        for kind in ("glow_rat", "feral_hound", "doi_quy", "ca_sau", "nguoi_hoa_dai"):
            e = _npc(s, kind)
            assert sex.matching(s, e) == [] and sex.underestimate(s, e) == 0 and sex.goodwill(s, e) == 0


# --- phản ứng từng loại NPC ----------------------------------------------------------------

def test_scavver_underestimates_women_and_is_wary_of_men():
    f, m = _world("female"), _world("male")
    assert sex.underestimate(f, _npc(f, "scavver")) == 1
    assert sex.underestimate(m, _npc(m, "scavver")) == 0
    assert sex.persuade(m, _npc(m, "scavver", dx=2)) == -1


def test_bandit_chief_looks_down_on_women():
    s = _world("female")
    e = _npc(s, "bandit_chief")
    assert sex.underestimate(s, e) == 2 and sex.persuade(s, e) == -1


def test_traveller_reacts_to_both_sexes():
    """Lữ khách nữ tin phụ nữ, dè chừng đàn ông lạ; lữ khách nam chỉ hơi dễ tính với phụ nữ."""
    f, m = _world("female"), _world("male")
    assert sex.goodwill(f, _npc(f, "lu_khach", "female")) == 20
    assert sex.goodwill(f, _npc(f, "lu_khach", "male", dx=2)) == 5
    assert sex.goodwill(m, _npc(m, "lu_khach", "female")) == -15
    assert sex.goodwill(m, _npc(m, "lu_khach", "male", dx=2)) == 0


def test_goodwill_from_sex_changes_politeness():
    """Cùng một lữ khách nữ hơi khó tính: với người chơi nữ thì lịch sự, với nam thì gọi mày tao."""
    def politeness(psx):
        s = _world(psx)
        e = _npc(s, "lu_khach", "female")
        e.attitude, e.faction = "neutral", ""
        base = speech.goodwill(s, e) - sex.goodwill(s, e)
        s.data.rules["speech"]["polite_min"] = base + 1     # chỉ thiện cảm theo giới mới đẩy qua ngưỡng
        try:
            return speech.polite(s, e)
        finally:
            s.data.rules["speech"]["polite_min"] = 0
    assert politeness("female") is True
    assert politeness("male") is False


def test_famous_people_treat_everyone_the_same():
    s = _world("female")
    e = _npc(s, "lu_khach")
    e.famous = "my_tam"
    assert sex.matching(s, e) == []


def test_underestimate_bonus_applies_once_in_combat():
    s = _world("female")
    e = _npc(s, "scavver")
    e.attitude, e.faction = "", ""
    e.last_seen_player = s.player.pos           # đã thấy bạn: không tính đánh lén
    s.messages = []
    s.attack(s.player, e, *s.attack_option(s.player, e))
    assert any("khinh địch" in m for m in s.messages)
    assert e.sized_up and sex.underestimate(s, e) == 0
    s.messages = []
    if e.active:
        s.attack(s.player, e, *s.attack_option(s.player, e))
        assert not any("khinh địch" in m for m in s.messages)


def test_enemy_hitting_you_first_stops_underestimating():
    s = _world("female")
    e = _npc(s, "scavver")
    e.attitude, e.faction = "", ""
    s.attack(e, s.player, *s.attack_option(e, s.player))
    assert sex.underestimate(s, e) == 0


def test_remark_said_once_with_right_words():
    s = _world("female")
    e = _npc(s, "scavver")
    e.attitude, e.faction = "", ""
    s.messages = []
    text = sex.remark(s, e)
    assert text and "{" not in text
    assert sex.remark(s, e) is None
    m = _world("male")
    hound = _npc(m, "feral_hound")
    assert sex.remark(m, hound) is None


def test_neutral_traveller_greets_by_sex_when_talked_to():
    s = _world("female")
    e = _npc(s, "lu_khach", "female")
    e.attitude, e.faction = "neutral", ""
    s.messages = []
    s.talk(e.pos)
    assert any("Cũng đi một mình" in m for m in s.messages)


# --- dữ liệu, lưu, định cư -----------------------------------------------------------------

def test_reaction_for_unknown_npc_kind_is_rejected(tmp_path):
    d = tmp_path / "data"
    shutil.copytree(DATA_DIR, d)
    raw = json.loads((d / "sex.json").read_text(encoding="utf-8"))
    raw["reactions"]["khong_co"] = {"about": "x", "rules": []}
    (d / "sex.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    assert any("khong_co" in p for p in validate(d))


def test_old_character_without_sex_loads():
    s = _world("female")
    c = s.player.character
    state = dict(c.__dict__)
    del state["sex"]
    old = object.__new__(type(c))
    old.__setstate__(state)
    assert old.sex == ""
    assert speech.words(s, _npc(s, "lu_khach"))["cau"] in ("cô", "mày")   # người chơi vẫn là nữ
    assert pickle.loads(pickle.dumps(c)).sex == "female"


def test_settlers_get_sex_and_matching_names():
    from game.settlement import make_settler, settler_character
    got = set()
    for i in range(60):
        st = make_settler(DATA, random.Random(i))
        assert st.name.split()[-1] in SEXES[st.sex]["given"]
        assert settler_character(DATA, st).sex == st.sex
        got.add(st.sex)
    assert got == {"male", "female"}


@pytest.mark.parametrize("psx", ["male", "female"])
def test_every_reaction_line_fills_cleanly(psx):
    s = _world(psx)
    for kind, r in DATA.sex["reactions"].items():
        if kind == "famous":
            continue
        e = _npc(s, kind)
        for rule in r["rules"]:
            for ln in rule.get("lines", []):
                assert "{" not in speech.line(s, e, ln)
