"""Dòng tộc (family.py): hôn nhân, con cái, học hành, nối dõi, gia tộc đối thủ, tổng kết 1975."""

import random
from datetime import date

from game import aging, camps, dates, family, timeline
from game.data import load_game_data
from tests.helpers import open_world

DATA = load_game_data()


def in_village(seed=1):
    """Thế giới thử, người chơi đứng giữa một làng (bà mối ở đó)."""
    for s_ in range(seed, seed + 30):
        s = open_world(DATA, s_)
        camp = camps.here(s)
        if camp is not None:
            s.player.x, s.player.y = camp.center
            s.scrap = 500
            return s
    raise AssertionError("không tìm được làng")


def grow(s, kid, years):
    kid.birth = date(dates.today(s).year - years, 1, 1).isoformat()


def test_marriage_needs_a_village_and_dowry():
    s = in_village()
    c = family.candidates(s)
    assert len(c) == 3 and all(x["sex"] == "female" for x in c)        # người chơi nam: được giới thiệu vợ
    money = s.scrap
    family.marry(s, c[0])
    assert len(family.spouses(s)) == 1 and s.scrap < money
    assert family.get(s).home == s.region_id
    s.player.x, s.player.y = 0, 0
    assert "làng" in family.can_marry(s) or family.can_marry(s)       # ra khỏi làng: không có bà mối


def test_concubines_only_before_marriage_law():
    s = in_village()
    family.marry(s, family.candidates(s)[0])
    assert family.can_marry(s) == ""                                 # năm 1858: đàn ông lấy thêm vợ lẽ được
    family.marry(s, family.candidates(s)[1])
    assert family.spouses(s)[1].role == "concubine"
    s.climate.minutes = (dates.day_of_date(DATA, date(1960, 1, 1)) - 1) * 1440
    assert "luật" in family.can_marry(s).lower()


def test_female_player_receives_bride_price():
    s = in_village()
    s.player.character.sex = "female"
    c = family.candidates(s)
    assert all(x["sex"] == "male" for x in c)
    money = s.scrap
    family.marry(s, c[0])
    assert s.scrap > money


def test_children_are_born_and_can_be_schooled():
    s = in_village()
    family.marry(s, family.candidates(s)[0])
    fam = family.get(s)
    for d in range(3000):
        s.climate.minutes += 1440
        family.day(s, random.Random(d))
        if family.children(s):
            break
    kids = family.children(s)
    assert kids and kids[0].birth == dates.today(s).isoformat()
    k = kids[0]
    assert "tuổi" in family.educate(s, k.id, "chu")                  # mới sinh: chưa học được
    grow(s, k, 8)
    money = s.scrap
    family.educate(s, k.id, "chu")
    assert k.schooling["chu"] == 1 and s.scrap == money - DATA.rules["family"]["school"]["chu"]["cost"]
    assert fam.next_id > 2


def test_heir_takes_over_with_inheritance():
    s = in_village()
    family.marry(s, family.candidates(s)[0])
    fam = family.get(s)
    fam.members.append(family.Kin("k99", "Nguyễn Văn Út", "male", "1830-01-01", "child", traits=["wits"],
                                  schooling={"chu": 3}))
    money, rep = s.scrap, dict(s.reputation)
    s.player.character.dead = True
    s.death_cause = "tử trận"
    assert s.game_over and family.heirs(s)
    family.succeed(s, "k99")
    me = s.player.character
    assert not s.game_over and me.name == "Nguyễn Văn Út" and fam.generation == 2
    assert aging.age_of(s) == 28 and s.scrap == money
    assert fam.heads[0]["cause"] == "tử trận"
    assert any(me.skills.get(k, 0) for k in ("persuade", "heal", "lead"))           # học chữ: giỏi ăn nói, chữa bệnh
    f = next(iter(rep))
    assert s.reputation[f] == round(rep[f] * DATA.rules["family"]["inherit_reputation"])


def test_no_heir_means_the_line_ends():
    s = in_village()
    assert family.succeed(s) == "" and family.heirs(s) == []


def test_rival_clans_are_named_after_families():
    from game import politics
    s = open_world(DATA, 3)
    f = politics.found_faction(s, random.Random(2), kind="clan")
    assert f.name.startswith("Họ ") and f.name.split()[-1] in DATA.history["surnames"]


def test_inlaw_clan_reputation():
    from game import politics
    s = in_village()
    clan = politics.found_faction(s, random.Random(4), kind="clan")
    before = s.reputation[clan.id]
    cand = {**family.candidates(s)[0], "clan": clan.id, "background": "clan", "note": f"con gái {clan.name}"}
    family.marry(s, cand)
    assert s.reputation[clan.id] == min(100, before + DATA.rules["family"]["inlaw_reputation"])


def test_ending_summary_on_30_april_1975():
    s = open_world(DATA, 6)
    s.climate.minutes = (dates.day_of_date(DATA, date(1975, 4, 30)) - 1) * 1440
    timeline.new_day(s)
    assert getattr(s, "pending_ending", False)
    lines = family.summary_lines(s)
    assert lines[0].startswith("Dòng họ") and any("quan tiền" in x for x in lines)


def test_succession_screen_and_save_keep_the_family(tmp_path):
    from game import save as saves
    s = in_village()
    family.marry(s, family.candidates(s)[0])
    family.get(s).members.append(family.Kin("k7", "Nguyễn Thị Lan", "female", "1835-03-03", "child", traits=["empathy"]))
    t = saves.load_game(saves.save_game(s, tmp_path / "f.sav"), DATA)
    assert [k.name for k in family.spouses(t)] == [k.name for k in family.spouses(s)]
    assert family.heirs(t)[0].name == "Nguyễn Thị Lan"
    t.player.character.dead = True
    family.succeed(t, family.heirs(t)[0].id)
    assert t.player.character.name == "Nguyễn Thị Lan" and t.player.character.sex == "female" and not t.game_over
