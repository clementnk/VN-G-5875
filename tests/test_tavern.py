"""Quán rượu và bảng nhiệm vụ lấy từ nhu cầu thật (tavern.py)."""
import random

import pytest

from game.climate import today
from game import regions
from game import alife, tavern
from game.data import load_game_data
from tests.helpers import frame_text, open_world

DATA = load_game_data()


def world(seed=0, years=60):
    return open_world(DATA, seed, years)


text = frame_text


@pytest.fixture(scope="module")
def tavern_seed():
    for seed in range(40):
        s = world(seed)
        camp = s.camps_map().get(s.region_id)
        if camp and camp.tavern:
            return seed
    pytest.skip("không có vùng xuất phát nào có quán")


def town(seed):
    s = world(seed)
    alife.turn(s)
    staff = next(e for e in s.enemies if tavern.is_staff(e))
    x, y = s.player.pos
    s.player.x, s.player.y = next(p for p in sorted(s.zone_cells) if max(abs(p[0] - staff.x), abs(p[1] - staff.y)) == 1
                                  and s.active_actor_at(*p) is None)
    s.update_fov()
    return s, staff


def test_most_camps_have_a_tavern_with_staff(tavern_seed):
    s, staff = town(tavern_seed)
    camp = s.camps_map()[s.region_id]
    assert camp.tavern in staff.name and not s.hostile(staff)


def test_board_posts_real_missing_people_and_rescue_brings_them_home(tavern_seed):
    s, staff = town(tavern_seed)
    al = alife.get(s)
    sq = next(q for q in al.squads if q.faction or q.kind in ("hunters", "scavengers"))
    m = alife.Missing("m900", alife.Member("scavver", "Giặc cỏ Út", "male", 3), sq.id, "nhóm thử",
                      s.region_id, today(s))
    al.missing.append(m)
    s.__dict__.pop("boards", None)
    q = next(q for q in tavern.board(s, s.region_id) if q.template == "rescue")
    before = len(sq.members)
    assert tavern.accept(s, s.region_id, tavern.board(s, s.region_id).index(q))
    person = next(e for e in s.enemies if e.quest == q.id)
    assert person.name == "Giặc cỏ Út" and not s.hostile(person) and tavern.is_rescue(s, person)
    x, y = person.pos
    s.player.x, s.player.y = next(p for p in sorted(s.zone_cells) if max(abs(p[0] - x), abs(p[1] - y)) == 1
                                  and s.active_actor_at(*p) is None)
    s.update_fov()
    s.command("talk", person.pos)
    assert q.status == "done" and m not in al.missing and len(sq.members) == before + 1


def test_hunt_quest_follows_a_real_squad(tavern_seed):
    s, staff = town(tavern_seed)
    alife.get(s)
    nb = regions.neighbors(s.data, s.region_id)[0]
    sq = alife.spawn(s, "beasts", random.Random(1), region=nb)
    s.__dict__.pop("boards", None)
    offers = tavern.board(s, s.region_id)
    q = next((q for q in offers if q.template == "hunt" and q.squad == sq.id), None)
    if q is None:                                     # bảng chỉ dán vài tin: ép tin này lên
        q = tavern._new_quest(s, "hunt", sq.region, random.Random(0), "quán", squad="bầy", count=len(sq.alive()))
        q.squad, q.count = sq.id, len(sq.alive())
        offers.insert(0, q)
    tavern.accept(s, s.region_id, offers.index(q))
    sq.region = regions.neighbors(s.data, nb)[0]
    s.command("wait")
    assert q.region == sq.region                      # chỉ đường theo chỗ chúng đang ở
    for m in sq.members:
        m.alive = False
    s.command("wait")
    assert q.status == "done"


def test_deliver_turn_in_at_the_counter(tavern_seed):
    s, staff = town(tavern_seed)
    offers = tavern.board(s, s.region_id)
    q = next(q for q in offers if q.template == "deliver")
    tavern.accept(s, s.region_id, offers.index(q))
    s.supplies[q.item] = q.count + 1
    s.command("wait")
    assert "có" in q.progress_text()
    scrap = s.scrap
    s.command("talk", staff.pos)
    assert q.status == "done" and s.supplies[q.item] == 1 and s.scrap > scrap


def test_lost_cargo_becomes_a_guarded_fetch(tavern_seed):
    s, staff = town(tavern_seed)
    al = alife.get(s)
    h = s.world.history
    owner = next(iter(h.alive())).id
    al.lost.append(alife.Lost("l900", "bộ đàm quân sự", owner, "đoàn buôn thử", s.region_id, today(s),
                              ["scavver", "quai_xe"]))
    s.__dict__.pop("boards", None)
    offers = tavern.board(s, s.region_id)
    q = next(q for q in offers if q.case_ref == "l900")
    assert q.template == "fetch" and q.guards == ["scavver", "quai_xe"] and q.faction == owner
    tavern.accept(s, s.region_id, offers.index(q))
    guards = [e for e in s.enemies if e.quest == q.id]
    assert len(guards) == 2 and all(s.hostile(g) for g in guards)
    s.supplies[q.item_id] = 1
    s.command("wait")
    assert q.status == "done" and not any(x.id == "l900" for x in al.lost)


def test_offscreen_battles_leave_missing_people(monkeypatch):
    monkeypatch.setitem(DATA.living["tavern"], "missing_chance", 1.0)
    s = world(0)
    alife.turn(s)
    al = alife.get(s)
    sq = next(q for q in al.squads if q.alive() and "human" in DATA.enemies[q.alive()[0].kind]["tags"])
    alife.kill_members(s, sq, 1, random.Random(0), sq.region)
    assert al.missing and al.missing[-1].squad == sq.id


