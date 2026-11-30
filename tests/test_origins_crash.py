"""Nhân vật ngẫu nhiên khác các mẫu có sẵn, nhật ký lỗi (crash log), đọc phím an toàn trên Windows."""

import random

import pytest

from game.data import load_game_data
from game.origins import generate_origin
from game.world import GameState

DATA = load_game_data()


@pytest.mark.parametrize("seed", range(0, 300, 11))
def test_random_origin_is_valid_and_unlike_presets(seed):
    cc = DATA.rules["character_creation"]
    o = generate_origin(DATA, random.Random(seed))
    assert sum(o["attributes"].values()) == cc["attribute_total"]
    assert all(cc["attribute_min"] <= v <= cc["attribute_max"] for v in o["attributes"].values())
    assert sum(o["skills"].values()) == cc["skill_points"]
    assert all(1 <= v <= cc["skill_max_at_creation"] for v in o["skills"].values())
    presets = {b["name"] for b in DATA.backgrounds.values()}
    assert o["name"] not in presets
    for b in DATA.backgrounds.values():
        assert (o["attributes"], o["skills"]) != (b["attributes"], {k: v for k, v in b["skills"].items() if v})
    assert len(o["person"].split()) == 3


def test_occupation_pool_has_many_distinct_jobs():
    occs = DATA.origins["occupations"]
    assert len(occs) >= 30
    assert len({o["name"] for o in occs}) == len(occs)
    assert len({o["description"] for o in occs}) == len(occs)
    assert len({o["id"] for o in occs}) == len(occs)


def test_random_origins_draw_from_whole_period_pool():
    from game.origins import eligible
    names = {generate_origin(DATA, random.Random(i))["name"] for i in range(2000)}
    expected = {o["name"] for s in ("male", "female") for o in eligible(DATA, 1858, "", s, 30)}
    assert names == expected


def test_occupations_follow_history_sex_and_age():
    from game.origins import eligible, fits
    names = lambda **kw: {o["name"] for o in eligible(DATA, **kw)}
    assert "Lính tập" not in names(year=1858) and "Lính tập" in names(year=1862)       # lính tập có từ 1861
    assert "Phu kéo xe" not in names(year=1858) and "Phu kéo xe" in names(year=1890)
    assert "Du kích" not in names(year=1900) and "Du kích" in names(year=1950)
    assert "Bà mụ" not in names(sex="male") and "Bà mụ" in names(sex="female", age=40)
    assert "Lý trưởng" not in names(sex="male", age=20) and "Lý trưởng" in names(sex="male", age=45)
    assert "Giặc sông Rừng Sát" not in names(part="bac") and "Giặc sông Rừng Sát" in names(part="nam")
    for age in (18, 30, 45, 60):
        for sex in ("male", "female"):
            o = generate_origin(DATA, random.Random(age), sex=sex, age=age)
            occ = next(x for x in DATA.origins["occupations"] if x["name"] == o["name"])
            assert fits(occ, 1858, "", sex, age) and o["age"] == age


def test_presets_adapt_to_age():
    from game import aging
    from game.origins import adapt_background
    b = DATA.backgrounds["linh_cu"]
    same = adapt_background(DATA, b, 30)
    assert same["attributes"] == b["attributes"] and same["skills"] == b["skills"]
    for age in (18, 45, 60):
        a = adapt_background(DATA, b, age)
        r = aging.creation_rules(DATA, age)
        assert sum(a["attributes"].values()) == r["attribute_total"]
        assert sum(a["skills"].values()) == r["skill_points"]
        assert a == adapt_background(DATA, b, age)                  # cùng tuổi, cùng kết quả
        s = GameState.new_world(DATA, 2, years=20, background=a, name="Thử")
        assert aging.age_of(s) == age


def test_random_origins_vary():
    origins = [generate_origin(DATA, random.Random(i)) for i in range(40)]
    assert len({o["name"] for o in origins}) >= 20
    assert len({o["person"] for o in origins}) >= 30


def test_new_world_accepts_random_origin():
    o = generate_origin(DATA, random.Random(3))
    s = GameState.new_world(DATA, 7, years=30, background=o, name=o["person"])
    c = s.player.character
    assert c.name == o["person"] and s.background_name == o["name"]
    assert c.weapon.id == o["weapon"] and c.armor.id == o["armor"]
    assert all(s.supplies[i] >= n for i, n in o["items"].items()) and s.scrap >= o["scrap"]
    assert {k: v for k, v in c.skills.items() if v} == o["skills"]


def test_crashlog_includes_traceback_and_game(tmp_path):
    from game import crashlog
    s = GameState.new_world(DATA, 11, years=30, name="Thử")
    crashlog.CURRENT_STATE = s
    try:
        try:
            raise ValueError("lỗi thử")
        except ValueError as e:
            path = crashlog.write_crashlog(e, tmp_path)
    finally:
        crashlog.CURRENT_STATE = None
    text = path.read_text(encoding="utf-8")
    assert path.name.startswith("crash-") and "ValueError: lỗi thử" in text and "Traceback" in text
    assert "seed 11" in text and "Thử" in text


def test_main_writes_crashlog_instead_of_dying(tmp_path, monkeypatch, capsys):
    import game.play as play
    from game import crashlog
    monkeypatch.setattr(crashlog, "crash_dir", lambda: tmp_path)

    def boom(argv=None):
        raise RuntimeError("hỏng")
    monkeypatch.setattr(play, "_main", boom)
    assert play.main(["world"]) == 1
    out = capsys.readouterr().out
    assert "gặp lỗi" in out and "crash-" in out
    assert list(tmp_path.glob("crash-*.txt"))


