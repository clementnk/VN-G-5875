"""Dòng thời gian lịch sử 1858–1975 (history.json `timeline`, `historical_factions`).

Mỗi sự kiện có ngày thật. Tới ngày đó (kể cả lúc Sống qua ngày, rest.py), sự kiện xảy ra:
ghi vào biên niên sử và báo tin lớn, rồi áp các hiệu ứng lên phe phái thật:

- `found`: phe có thật xuất hiện (Liên quân Pháp 1858, Cờ Đen 1868, Cần Vương 1885...)
- `take` / `release`: phe chiếm vùng / trả vùng cho phe khác (hoặc bỏ trống)
- `collapse`: phe tan rã (thủ lĩnh có thể lưu lạc, xem politics.collapse)
- `weaken`: phe yếu đi `n`
- `war` / `peace` / `ally`: quan hệ hai phe
- `rename`: phe đổi tên / đổi thủ lĩnh (Đồng Khánh lên ngôi, Việt Minh thành VNDCCH...)

Lịch sử thay đổi được, nhưng rất khó. Sự kiện có `resist` thì người chơi có thể làm nó
rẽ hướng: phe `faction` (phe bị hại) phải còn, đủ mạnh (`strength`), người chơi có uy tín
với họ ít nhất `reputation`, và đã giúp họ tổng cộng ít nhất `aided` lần (nhiệm vụ cho phe,
đoàn buôn tiếp tế... xem politics.support). Đủ cả bốn điều kiện thì sự kiện không xảy ra,
biên niên sử ghi câu `alt` thay vào, và mọi sự kiện có `after` trỏ tới nó cũng bị bỏ qua
(sự kiện sau phụ thuộc sự kiện trước). Đó là cách "xoay chuyển lịch sử".

Trạng thái lưu trong `History.timeline_done` (đã xảy ra hoặc đã bỏ qua) và `History.averted`.
"""

from __future__ import annotations

from game import dates


def events(data) -> list[dict]:
    return sorted(data.history.get("timeline", []), key=lambda e: e["date"])


def definition(data, fid: str) -> dict | None:
    return next((d for d in data.history.get("historical_factions", []) if d["id"] == fid), None)


def _done(h) -> list:
    if not hasattr(h, "timeline_done"):
        h.timeline_done = []
    return h.timeline_done


def _averted(h) -> list:
    if not hasattr(h, "averted"):
        h.averted = []
    return h.averted


def can_resist(state, e: dict) -> bool:
    """Người chơi đã đủ ảnh hưởng để sự kiện `e` không xảy ra chưa."""
    r = e.get("resist")
    if not r:
        return False
    f = state.world.history.factions.get(r["faction"])
    if f is None or not f.alive:
        return False
    return (f.strength >= r["strength"] and state.reputation.get(f.id, 0) >= r["reputation"]
            and getattr(f, "aided", 0) >= r["aided"])


def resist_progress(state, e: dict) -> dict | None:
    """Còn thiếu gì để làm sự kiện rẽ hướng (cho màn lịch sử): None nếu không chống được."""
    r = e.get("resist")
    if not r:
        return None
    f = state.world.history.factions.get(r["faction"])
    return {"faction": f.name if f else r["faction"], "alive": bool(f and f.alive),
            "strength": (f.strength if f else 0, r["strength"]),
            "reputation": (state.reputation.get(r["faction"], 0), r["reputation"]),
            "aided": (getattr(f, "aided", 0) if f else 0, r["aided"])}


def upcoming(state, n: int = 3) -> list[dict]:
    """Vài sự kiện sắp tới (chưa xảy ra), cho tin đồn / màn lịch sử."""
    done = set(_done(state.world.history))
    return [e for e in events(state.data) if e["id"] not in done][:n]


def new_day(state) -> list[str]:
    """Cho mọi sự kiện đã tới ngày xảy ra (theo thứ tự). Trả về id các sự kiện vừa xử lý."""
    if not getattr(state, "world", None):
        return []
    h = state.world.history
    today = dates.today(state).isoformat()
    done, averted = _done(h), _averted(h)
    out = []
    for e in events(state.data):
        if e["date"] > today:
            break
        if e["id"] in done:
            continue
        done.append(e["id"])
        out.append(e["id"])
        if e.get("after") and (e["after"] in averted or e["after"] not in done):
            averted.append(e["id"])          # sự kiện trước không xảy ra: sự kiện này cũng không
            continue
        if can_resist(state, e):
            averted.append(e["id"])
            _chronicle(state, "history_averted", e["resist"]["alt"], True, places(state, e))
            continue
        _chronicle(state, "history", e["text"], e.get("big", True), places(state, e))
        for eff in e["effects"]:
            apply(state, eff)
    if today >= dates.END_DATE.isoformat() and not getattr(h, "ended_1975", False):
        h.ended_1975 = True
        state.pending_ending = True          # giao diện hiện bảng tổng kết dòng tộc (một lần), rồi chơi tiếp
    if out:
        from game import politics
        politics.sync_zone(state)
    return out


def _chronicle(state, kind: str, text: str, big: bool, near: tuple = ()) -> None:
    from game import politics
    politics.chronicle(state, kind, text, near=near, big=big, prefix=f"{dates.short(dates.today(state))}: ")


def places(state, e: dict) -> tuple:
    """Nơi xảy ra sự kiện `e` (để tin lan đi từ đó, news.py): các vùng bị chiếm / trả, vùng gốc
    của phe được lập, tan rã, đổi tên; không có thì kinh đô của thời kỳ."""
    out: list[str] = []
    for eff in e.get("effects", []):
        out += eff.get("regions", [])
        for key in ("found", "collapse", "weaken", "rename", "take", "release"):
            fid = eff.get(key)
            f = state.world.history.factions.get(fid) if fid else None
            d = definition(state.data, fid) if fid else None
            if f is not None:
                out.append(f.home)
            elif d is not None:
                out.append(d["home"])
    if e.get("resist"):
        f = state.world.history.factions.get(e["resist"]["faction"])
        if f is not None:
            out.append(f.home)
    return tuple(dict.fromkeys(r for r in out if r in state.data.regions))


def _faction(state, fid: str):
    return state.world.history.factions.get(fid)


def found(state, fid: str):
    """Lập (hoặc hồi sinh) phe có thật `fid`."""
    from game import politics
    from game.history import Faction, _pair
    h = state.world.history
    d = definition(state.data, fid)
    if d is None:
        raise KeyError(f"timeline: không có phe '{fid}'")
    f = h.factions.get(fid)
    if f is None:
        f = Faction(fid, d["name"], d["kind"], d["home"], d.get("leader") or "", h.years, d["strength"],
                    historical=True)
        f.born_day = dates.day_of_date(state.data, dates.today(state))
        for other in h.factions.values():
            h.relations.setdefault(_pair(fid, other.id), 0)
        h.factions[fid] = f
        kinds = {k["id"]: k for k in state.data.history["faction_kinds"]}
        state.reputation.setdefault(fid, kinds[d["kind"]]["attitude"] + getattr(state, "rep_bonus", 0))
    else:
        f.alive, f.strength = True, max(f.strength, d["strength"])
    politics.take(h, f, d["home"])
    return f


def apply(state, eff: dict) -> None:
    from game import politics
    from game.history import _pair
    h = state.world.history
    if "found" in eff:
        found(state, eff["found"])
    elif "take" in eff:
        f = _faction(state, eff["take"])
        if f is not None and f.alive:
            for rid in eff["regions"]:
                politics.take(h, f, rid)
    elif "release" in eff:
        f = _faction(state, eff["release"])
        to = _faction(state, eff.get("to", ""))
        for rid in eff["regions"]:
            if f is None or rid not in f.regions or len(f.regions) == 1:
                continue                         # phe còn mỗi vùng này thì giữ lại (trả hết = tan rã, dùng collapse)
            f.regions.remove(rid)
            if rid == f.home:                    # mất vùng gốc: dời bản doanh sang vùng khác còn giữ
                f.home = f.regions[0]
            if to is not None and to.alive:
                politics.take(h, to, rid)
    elif "collapse" in eff:
        f = _faction(state, eff["collapse"])
        if f is not None and f.alive:
            politics.collapse(state, f, None)
    elif "weaken" in eff:
        f = _faction(state, eff["weaken"])
        if f is not None and f.alive:
            f.strength = max(1, f.strength - eff.get("n", 1))
            f.drained = getattr(f, "drained", 0) + eff.get("n", 1)     # sức mạnh gốc cũng giảm theo
    elif "war" in eff or "peace" in eff or "ally" in eff:
        kind = "war" if "war" in eff else "peace" if "peace" in eff else "ally"
        a, b = eff[kind]
        if a in h.factions and b in h.factions:
            key = _pair(a, b)
            if kind == "war":
                h.wars.add(key)
                h.relations[key] = min(h.relations.get(key, 0), -70)
            else:
                h.wars.discard(key)
                h.relations[key] = 60 if kind == "ally" else max(h.relations.get(key, 0), 0)
    elif "rename" in eff:
        f = _faction(state, eff["rename"])
        if f is not None:
            f.name = eff.get("name", f.name)
            f.leader = eff.get("leader", f.leader)
    else:
        raise ValueError(f"timeline: hiệu ứng lạ {eff}")


def problems(data) -> list[str]:
    """Kiểm tra dữ liệu: phe, vùng, sự kiện phụ thuộc đều tồn tại; ngày hợp lệ."""
    p = []
    ids = {d["id"] for d in data.history.get("historical_factions", [])}
    kinds = {k["id"] for k in data.history["faction_kinds"]}
    for d in data.history.get("historical_factions", []):
        if d["kind"] not in kinds:
            p.append(f"phe '{d['id']}': kiểu lạ '{d['kind']}'")
        for rid in [d["home"], *d.get("regions", [])]:
            if rid not in data.regions:
                p.append(f"phe '{d['id']}': vùng lạ '{rid}'")
    seen = set()
    for e in events(data):
        if dates.parse(e["date"]) is None:
            p.append(f"sự kiện '{e['id']}': ngày sai '{e['date']}'")
        if e.get("after") and e["after"] not in seen:
            p.append(f"sự kiện '{e['id']}': after '{e['after']}' không có trước đó")
        seen.add(e["id"])
        if e.get("resist") and e["resist"]["faction"] not in ids:
            p.append(f"sự kiện '{e['id']}': resist phe lạ")
        for eff in e["effects"]:
            for key in ("found", "take", "release", "collapse", "weaken", "rename"):
                if key in eff and eff[key] not in ids:
                    p.append(f"sự kiện '{e['id']}': {key} phe lạ '{eff[key]}'")
            for key in ("war", "peace", "ally"):
                if key in eff and not set(eff[key]) <= ids:
                    p.append(f"sự kiện '{e['id']}': {key} phe lạ {eff[key]}")
            for rid in eff.get("regions", []):
                if rid not in data.regions:
                    p.append(f"sự kiện '{e['id']}': vùng lạ '{rid}'")
    return p
