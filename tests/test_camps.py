"""Khu dân cư (camps.py): người buôn đứng sạp, báo động, chạy trốn, lính an ninh, mua bán."""

import json
import shutil


from game import camps
from game.data import DATA_DIR, load_game_data, validate
from game.world import GameState
from game.world_map import distance, has_los

DATA = load_game_data()


def _state(seed=0):
    s = GameState.new_world(DATA, seed, years=20, name="T")
    assert camps.here(s) is not None, "seed này phải có khu dân cư"
    s.player.character.immortal = True
    return s


def _role(s, role):
    return [e for e in camps.members(s, camps.here(s)) if e.role == role]


def _spot_near(s, target, lo=2, hi=4):
    """Ô trống trong xóm, cách `target` lo..hi ô, nhìn thấy nhau."""
    camp = camps.here(s)
    for p in sorted(s.zone_cells):
        if lo <= distance(p, target.pos) <= hi and camp.contains(p) and s.active_actor_at(*p) is None \
                and has_los(s.map, p, target.pos):
            return p
    raise AssertionError("không tìm được chỗ")


def _hound_near(s, target, lo=2, hi=4):
    h = s._make_enemy("feral_hound", *_spot_near(s, target, lo, hi))
    s.enemies.append(h)
    return h


def _move_player_away(s):
    camp = camps.here(s)
    far = max(s.zone_cells, key=lambda p: distance(p, camp.center))
    s.player.x, s.player.y = far
    s.update_fov()


# --- sinh xóm -------------------------------------------------------------------------------

def test_camp_is_deterministic_and_inside_radius():
    a, b = _state(), _state()
    ca, cb = camps.here(a), camps.here(b)
    assert (ca.name, ca.center, ca.radius) == (cb.name, cb.center, cb.radius)
    ma, mb = camps.members(a, ca), camps.members(b, cb)
    assert [(e.name, e.pos, e.role) for e in ma] == [(e.name, e.pos, e.role) for e in mb]
    assert all(ca.contains(e.pos) for e in ma)
    assert distance(ca.center, a.player.pos) >= DATA.camps["start_gap"]


def test_camp_has_every_role_and_merchants_have_wares():
    s = _state()
    assert _role(s, camps.MERCHANT) and _role(s, camps.GUARD) and _role(s, camps.RESIDENT)
    from game import economy
    market = economy.market(s)
    for m in _role(s, camps.MERCHANT):
        assert m.post == m.pos and m.shop in DATA.camps["shops"] and m.purse > 0
        assert "bán" in m.name and m.character.sex in ("male", "female")
        assert all(market.stock[i] == n for i, n in m.stock.items())      # bày đúng hàng chợ đang có
    assert any(m.stock for m in _role(s, camps.MERCHANT))                   # sạp thuốc có thể trống nếu chợ hết thuốc


def test_safer_regions_have_camps_more_often():
    from game.overworld import World
    counts = {}
    for seed in range(40):
        w = World(DATA, seed)
        for rid in ("hoc_mon", "quan_1"):
            z = w.build_zone(rid)
            d = DATA.regions[rid]["danger"]
            counts.setdefault(d, []).append(z.camp is not None)
    rates = {d: sum(v) / len(v) for d, v in counts.items()}
    lo, hi = min(rates), max(rates)
    assert rates[lo] >= rates[hi]


# --- yên ổn: người buôn đứng cố định ---------------------------------------------------------

def test_merchants_and_guards_stay_put_when_calm():
    s = _state()
    _move_player_away(s)
    fixed = _role(s, camps.MERCHANT) + _role(s, camps.GUARD)
    for _ in range(40):
        s.end_turn()
    assert all(e.pos == e.post for e in fixed)
    assert not camps.here(s).alarmed


def test_residents_wander_but_stay_in_camp(monkeypatch):
    s = _state()
    monkeypatch.setitem(DATA.regions[s.region_id], "encounter_rate", 0.0)   # không có kẻ thù vào xóm
    _move_player_away(s)
    camp = camps.here(s)
    for _ in range(80):
        s.end_turn()
    assert all(camp.contains(e.pos) for e in _role(s, camps.RESIDENT))


# --- kẻ thù chung vào xóm ---------------------------------------------------------------------

def test_common_enemy_raises_alarm_and_merchant_flees_then_returns():
    s = _state()
    m = _role(s, camps.MERCHANT)[0]
    camp = camps.here(s)
    near = [p for p in sorted(s.zone_cells) if camp.radius + 4 <= distance(p, camp.center) <= camp.radius + 6
            and distance(p, m.pos) <= 12 and s.active_actor_at(*p) is None]
    s.player.x, s.player.y = near[0]         # đứng ngoài xóm nhưng đủ gần để nghe tiếng la
    s.update_fov()
    for g in _role(s, camps.GUARD):          # không cho lính đánh, để xem người buôn chạy
        g.character.dead = True
    h = _hound_near(s, m)
    h.speed = 1                              # chó đứng gần như yên
    start = distance(m.pos, h.pos)
    s.messages = []
    for _ in range(4):
        s.end_turn()
    camp = camps.here(s)
    assert camp.alarmed
    assert m.pos != m.post and distance(m.pos, h.pos) > start
    assert any("vào làng" in x or "Có chó" in x for x in s.messages)
    h.character.dead = True                  # chó đi rồi
    for _ in range(DATA.camps["calm_turns"] * 3 + 30):
        s.end_turn()
    assert not camp.alarmed and m.pos == m.post


def test_guards_attack_common_enemy():
    s = _state()
    _move_player_away(s)
    g = _role(s, camps.GUARD)[0]
    _hound_near(s, g, 1, 1)
    s.messages = []
    for _ in range(14):                     # lính lệ cầm giáo: phải áp sát mới đâm được
        s.end_turn()
    assert any(x.startswith(f"{g.name} dùng") for x in s.messages)


def test_timid_residents_flee_brave_ones_fight():
    s = _state()
    _move_player_away(s)
    for g in _role(s, camps.GUARD):
        g.character.dead = True
    timid, brave = _role(s, camps.RESIDENT)[:2]
    timid.brave, brave.brave = False, True
    h = _hound_near(s, timid)
    h.speed = 1
    start = distance(timid.pos, h.pos)
    s.messages = []
    for _ in range(4):
        s.end_turn()
    assert distance(timid.pos, h.pos) > start
    assert not any(x.startswith(f"{timid.name} dùng") for x in s.messages)
    assert camps.fighter(brave) and not camps.fighter(timid)


def test_common_enemy_hunts_camp_people():
    s = _state()
    _move_player_away(s)
    r = _role(s, camps.RESIDENT)[0]
    h = _hound_near(s, r, 2, 3)
    assert camps.prey_for(s, h, s.enemy_sight_radius()) is not None


def test_neutral_faction_people_are_not_threats():
    s = _state()
    camp = camps.here(s)
    t = s._make_enemy("lu_khach", *_spot_near(s, _role(s, camps.RESIDENT)[0]))
    s.enemies.append(t)
    assert not camps.is_threat(s, camp, t)
    assert not camps.is_threat(s, camp, s.player)


# --- người chơi gây sự ----------------------------------------------------------------------

def test_attacking_a_resident_turns_whole_camp_against_you():
    s = _state()
    camp = camps.here(s)
    r = _role(s, camps.RESIDENT)[0]
    s.player.x, s.player.y = _spot_near(s, r, 1, 1)
    s.update_fov()
    s.attack(s.player, r, *s.attack_option(s.player, r))
    assert camp.angry and camp.alarmed
    assert all(s.hostile(e) for e in camps.members(s, camp))
    assert camps.is_threat(s, camp, s.player)
    assert camps.can_trade(s, _role(s, camps.MERCHANT)[0]) is not None


def test_making_peace_calms_the_camp(monkeypatch):
    s = _state()
    camp = camps.here(s)
    r = _role(s, camps.RESIDENT)[0]
    camp.angry = True
    s.player.x, s.player.y = _spot_near(s, r, 1, 2)
    s.update_fov()
    monkeypatch.setattr(s, "skill_roll", lambda *a, **k: True)
    s.talk(r.pos)
    assert not camp.angry and not s.hostile(r)


# --- mua bán --------------------------------------------------------------------------------

def _at_merchant(s):
    m = next(x for x in _role(s, camps.MERCHANT) if x.stock)      # sạp có hàng (sách vở có khi chưa có)
    s.player.x, s.player.y = _spot_near(s, m, 1, 1)
    s.update_fov()
    return m


def test_talking_to_merchant_opens_trade():
    s = _state()
    m = _at_merchant(s)
    s.talk(m.pos)
    assert s.pending_trade is m


def test_buy_and_sell():
    s = _state()
    m = _at_merchant(s)
    iid = sorted(m.stock)[0]
    price = camps.buy_price(s, m, iid)
    s.scrap, have, left, purse = price, s.supplies.get(iid, 0), m.stock[iid], m.purse
    assert camps.buy(s, m, iid)
    assert s.scrap == 0 and s.supplies[iid] == have + 1 and m.stock.get(iid, 0) == left - 1 and m.purse == purse + price
    assert not camps.buy(s, m, iid) or s.scrap >= 0          # hết tiền thì không mua được
    gain = camps.sell_price(s, m, iid)
    assert gain < price or price == 1                        # bán rẻ hơn mua
    assert camps.sell(s, m, iid) and s.scrap == gain


def test_cannot_buy_without_scrap_or_during_alarm():
    s = _state()
    m = _at_merchant(s)
    iid = sorted(m.stock)[0]
    s.scrap = 0
    assert not camps.buy(s, m, iid)
    s.scrap = 999
    camps.here(s).alarmed = True
    assert not camps.buy(s, m, iid)


def test_persuade_lowers_price(monkeypatch):
    s = _state()
    m = _at_merchant(s)
    iid = max(m.stock, key=lambda i: camps.base_price(s, i))
    monkeypatch.setattr(s, "skill", lambda k: 0)
    cheap_off = camps.buy_price(s, m, iid)
    monkeypatch.setattr(s, "skill", lambda k: 5)
    assert camps.buy_price(s, m, iid) <= cheap_off


def test_merchant_restocks_each_day():
    s = _state()
    m = next(x for x in _role(s, camps.MERCHANT) if x.shop != "sach_cu")
    m.stock, m.purse = {}, 0
    camps.new_day(s)
    assert m.stock and m.purse > 0


# --- dữ liệu, lưu ---------------------------------------------------------------------------

def test_camp_survives_save_and_load(tmp_path):
    from game import save
    s = _state()
    camps.here(s).angry = True
    path = save.save_game(s, tmp_path / "s.sav")
    t = save.load_game(path, DATA)
    c = camps.here(t)
    assert c.angry and c.name == camps.here(s).name
    assert [e.name for e in camps.members(t, c)] == [e.name for e in camps.members(s, camps.here(s))]


def test_old_state_without_camps_has_none():
    s = _state()
    del s.__dict__["camps"]
    assert s.camps_map() == {} and camps.here(s) is None


def test_shop_item_must_exist(tmp_path):
    d = tmp_path / "data"
    shutil.copytree(DATA_DIR, d)
    raw = json.loads((d / "camps.json").read_text(encoding="utf-8"))
    raw["shops"]["tap_hoa"]["stock"]["khong_co"] = [1, 2]
    (d / "camps.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    assert any("khong_co" in p for p in validate(d))
