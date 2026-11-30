"""Dòng thời gian lịch sử (timeline.py), phe có thật, đổi lịch sử, nhân vật lịch sử (famous.py)."""

from datetime import date

from game import dates, famous, politics, timeline
from game.data import load_game_data
from tests.helpers import open_world

DATA = load_game_data()


def jump(s, d: date) -> None:
    """Nhảy đồng hồ tới ngày `d` rồi cho dòng thời gian chạy (không mô phỏng từng ngày)."""
    s.climate.minutes = (dates.day_of_date(DATA, d) - 1) * 24 * 60 + 6 * 60
    timeline.new_day(s)


def test_timeline_data_is_consistent():
    assert timeline.problems(DATA) == []
    evs = timeline.events(DATA)
    assert evs[0]["date"] == "1858-09-01" and evs[-1]["date"] == "1975-04-30"
    assert len(evs) >= 40


def test_first_day_french_attack_da_nang():
    s = open_world(DATA, 1)
    h = s.world.history
    assert "phap_da_nang" in h.timeline_done
    assert h.owner("da_nang") == "h_phap" and h.factions["h_phap"].historical
    assert any("Đà Nẵng" in m for m in s.messages)
    assert ("h_nguyen", "h_phap") in h.wars or ("h_phap", "h_nguyen") in h.wars


def test_events_fire_in_order_and_change_territory():
    s = open_world(DATA, 2)
    h = s.world.history
    jump(s, date(1862, 6, 6))                               # sau Hòa ước Nhâm Tuất
    done = h.timeline_done
    assert done.index("phap_gia_dinh") < done.index("ky_hoa") < done.index("nham_tuat")
    assert all(h.owner(r) == "h_phap" for r in ("quan_1", "my_tho", "bien_hoa"))
    assert h.owner("vinh_long") == "h_nguyen"               # Pháp trả Vĩnh Long
    assert h.factions["h_truong_dinh"].alive and h.owner("go_cong") == "h_truong_dinh"
    jump(s, date(1864, 8, 21))
    assert not h.factions["h_truong_dinh"].alive            # Trương Định hy sinh


def test_historical_factions_do_not_fall_by_random_war():
    s = open_world(DATA, 3)
    court = s.world.history.factions["h_nguyen"]
    assert not politics.weaken(s, court, 99)
    assert court.alive and court.strength >= 1


def test_player_influence_can_avert_history_and_its_followups():
    s = open_world(DATA, 4)
    h = s.world.history
    court = h.factions["h_nguyen"]
    e = next(x for x in timeline.events(DATA) if x["id"] == "phap_gia_dinh")
    r = e["resist"]
    assert not timeline.can_resist(s, e)                    # mặc định: lịch sử diễn ra như thật
    s.reputation["h_nguyen"] = r["reputation"]
    court.strength = r["strength"]
    for _ in range(r["aided"]):
        politics.support(s, court)
    court.strength = max(court.strength, r["strength"])
    assert timeline.can_resist(s, e)
    jump(s, date(1861, 3, 1))
    assert "phap_gia_dinh" in h.averted and "ky_hoa" in h.averted   # Kỳ Hòa phụ thuộc Gia Định thất thủ
    assert h.owner("quan_1") == "h_nguyen"
    assert any("đứng vững" in ev.text for ev in h.events)
    progress = timeline.resist_progress(s, e)
    assert progress["reputation"][0] >= progress["reputation"][1]


def test_famous_people_live_real_years_in_real_places():
    ntp = famous.person(DATA, "nguyen_tri_phuong")
    assert famous.place(ntp, 1858) == "da_nang" and famous.place(ntp, 1861) == "tan_son_nhat"
    assert famous.place(ntp, 1873) == "ha_noi" and famous.place(ntp, 1874) == ""
    hcm = famous.person(DATA, "ho_chi_minh")
    assert famous.place(hcm, 1858) == "" and famous.place(hcm, 1950) == "ha_noi"
    lvp = famous.person(DATA, "luu_vinh_phuc")
    assert famous.place(lvp, 1870) == "lao_cai" and famous.place(lvp, 1890) == ""   # đã về Tàu


def test_great_figures_are_hard_to_meet():
    s = open_world(DATA, 5)
    tu_duc = famous.person(DATA, "tu_duc")
    s.reputation["h_nguyen"] = 0
    assert not famous.can_meet(s, tu_duc)                   # thiếu uy tín: không bao giờ gặp
    s.reputation["h_nguyen"] = 100
    met = 0
    for day in range(200):
        s.climate.minutes = day * 24 * 60
        met += famous.can_meet(s, tu_duc)
    assert 0 < met < 40                                      # đủ uy tín vẫn hiếm khi được gặp
