"""Bảng xếp hạng 1–10.000: những ai thật sự tác động tới thế giới, và chính bạn.

Chỉ xếp hạng NPC có ảnh hưởng thật: thủ lĩnh các phe, thủ lĩnh lưu lạc, chỉ huy các chốt,
chỉ huy các nhóm A-life. Mỗi người có điểm (`score`) tính từ:
- sức mạnh: sức mạnh phe, số vùng (thủ lĩnh); quân số và độ nguy hiểm của nhóm (chỉ huy nhóm);
  số lính và biện pháp phòng thủ của chốt (chỉ huy chốt);
- thành tựu: trận thắng, vùng chiếm được, đột kích thành công, kẻ địch đã hạ (`renown`);
- người chơi: cấp, số kẻ đã hạ, nhiệm vụ đã xong, vùng đã tới, giúp thủ lĩnh lưu lạc khôi phục,
  và một phần điểm của mỗi người có hạng mà bạn hạ được (`kill_share`).

Hạng = 10.000 × e^(−điểm / `curve`), không hai người cùng hạng (hạng càng nhỏ càng nguy hiểm).
Thế giới sống (politics.py, alife.py) nên điểm, và hạng, thay đổi liên tục kể cả khi bạn
đứng yên. Hạ một người có hạng thì hậu quả theo vai của họ: thủ lĩnh chết thì phe rối loạn
(yếu đi, có khi ly khai), chỉ huy chốt chết thì lính hoang mang, chỉ huy nhóm chết thì cả
nhóm tan tác. Người hạng càng cao thì tin càng lan xa.

Lưu `renown` và hạng gần nhất của bạn trong `GameState.ranking` (tạo khi cần).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class Entry:
    key: str
    name: str
    title: str
    score: float
    region: str = ""
    rank: int = 0


@dataclass
class RankState:
    renown: dict = field(default_factory=dict)
    last_player_rank: int = 0


def cfg(state) -> dict:
    return state.data.living["ranking"]


def get(state) -> RankState:
    rs = state.__dict__.get("ranking")
    if rs is None:
        rs = state.ranking = RankState()
    return rs


def add_renown(state, key: str, amount: float) -> None:
    rs = get(state)
    rs.renown[key] = rs.renown.get(key, 0) + amount


def _renown(state, key: str) -> float:
    return get(state).renown.get(key, 0)


def player_score(state) -> float:
    p = cfg(state)["player"]
    c = state.player.character
    done = sum(1 for q in state.quests if q.status == "done")
    regions = len(getattr(state, "zones", {})) + 1
    from game import business
    biz = business.value(state) * state.data.economy["business"]["rank_per_value"] if state.world else 0
    return (p["level"] * c.level + p["kill"] * state.kills + p["quest"] * done + p["region"] * regions
            + _renown(state, "player") + biz)


def entries(state) -> list[Entry]:
    """Mọi người có hạng (chưa xếp)."""
    c = cfg(state)
    name = state.player.character.name
    out = [Entry("player", name if name != "Bạn" else "Bạn", "người chơi", player_score(state), state.region_id or "")]
    if not state.world:
        return out
    h = state.world.history
    for f in h.alive():
        L = c["leader"]
        score = L["base"] + L["strength"] * f.strength + L["region"] * len(f.regions) + _renown(state, f"leader:{f.id}")
        out.append(Entry(f"leader:{f.id}", f.leader, f"thủ lĩnh {f.name}", score, f.home))
    from game import politics, alife, bases
    for ex in politics.exiles(state):
        E = c["exile"]
        out.append(Entry(f"exile:{ex.id}", ex.leader, f"thủ lĩnh lưu lạc ({h.factions[ex.faction].name})",
                         E["base"] + E["stage"] * ex.stage + _renown(state, f"exile:{ex.id}"), ex.region))
    al = alife.get(state)
    for sq in (al.squads if al else []):
        lead = sq.leader
        if lead is None or len(sq.alive()) < 2:
            continue
        S = c["squad"]
        score = (S["threat"] * sum(alife.threat(state, m.kind) for m in sq.alive()) + S["kill"] * sq.kills
                 + S["win"] * sq.wins + _renown(state, f"squad:{sq.id}"))
        out.append(Entry(f"squad:{sq.id}", lead.name, f"chỉ huy {alife.squad_name(state, sq)}", score, sq.region))
    for region, b in sorted(bases.get_map(state).items()):
        if b.kind != "outpost" or b.faction not in h.factions or not h.factions[b.faction].alive:
            continue
        C = c["commander"]
        score = (C["base"] + C["strength"] * h.factions[b.faction].strength + C["guard"] * b.garrison
                 + C["measure"] * sum(b.measures.values()) + _renown(state, f"base:{region}"))
        out.append(Entry(f"base:{region}", b.commander, "chỉ huy " + b.name[:1].lower() + b.name[1:], score, region))
    return out


def curve(state, score: float) -> int:
    c = cfg(state)
    return max(1, min(c["max_rank"], round(c["max_rank"] * math.exp(-max(0.0, score) / c["curve"]))))


def table(state) -> list[Entry]:
    """Mọi người có hạng, xếp từ mạnh nhất. Không ai trùng hạng."""
    rows = sorted(entries(state), key=lambda e: (-e.score, e.key))
    last = 0
    top = cfg(state)["max_rank"]
    for e in rows:
        e.rank = min(top, max(curve(state, e.score), last + 1))
        last = e.rank
    return rows


def rank_of(state, key: str) -> int:
    return next((e.rank for e in table(state) if e.key == key), 0)


def player_rank(state) -> int:
    return rank_of(state, "player")


def key_of(state, e) -> str:
    """Khoá xếp hạng của một actor (rỗng nếu người này không có hạng)."""
    if getattr(e, "exile", ""):
        return f"exile:{e.exile}"
    role = getattr(e, "base_role", "")
    if role == "leader" and e.faction:
        return f"leader:{e.faction}"
    if role == "commander":
        return f"base:{e.base}"
    if getattr(e, "squad", ""):
        from game import alife
        sq = alife.squad_by_id(state, e.squad)
        if sq is not None and sq.leader is not None and 0 <= e.squad_slot < len(sq.members) \
                and sq.members[e.squad_slot] is sq.leader and len(sq.alive()) >= 2:
            return f"squad:{sq.id}"
    return ""


def label(state, e) -> str:
    key = key_of(state, e)
    if not key:
        return ""
    r = rank_of(state, key)
    return f"Hạng #{r:,}".replace(",", ".") if r else ""


def fmt(rank: int) -> str:
    return f"#{rank:,}".replace(",", ".")


def update(state) -> None:
    """Gọi sau mỗi nhịp thế giới: báo khi hạng của bạn đổi đáng kể."""
    rs = get(state)
    now = player_rank(state)
    old = rs.last_player_rank
    if old and now and abs(now - old) >= max(5, old // 20):
        trend = "lên" if now < old else "xuống"
        state.log(f"Hạng của bạn {trend}: {fmt(old)} → {fmt(now)}.")
    rs.last_player_rank = now


def on_death(state, e) -> None:
    """Một người có hạng chết: bạn được tiếng (nếu bạn hạ), hậu quả lan ra theo vai của họ."""
    key = key_of(state, e)
    if not key:
        return
    rows = {r.key: r for r in table(state)}
    victim = rows.get(key)
    if victim is None:
        return
    by_player = getattr(e, "downed_by", "") == "player"
    if by_player:
        add_renown(state, "player", cfg(state)["kill_share"] * victim.score)
        state.log(f"Bạn đã hạ {victim.name}, {victim.title} (hạng {fmt(victim.rank)}).")
        from game import rumors
        rumors.deed(state, "kill_hostile", victim=e, pos=e.pos)
    if victim.rank <= 1000 and not by_player:
        state.log(f"Tin tức: {victim.name}, {victim.title} (hạng {fmt(victim.rank)}), đã chết.")
    kind, _, ident = key.partition(":")
    if kind == "leader":
        from game import politics
        f = state.world.history.factions.get(ident)
        if f is not None:
            politics.leader_killed(state, f, by_player)
    elif kind == "base":
        from game import bases
        bases.commander_killed(state, e, by_player)
    elif kind == "squad":
        from game import alife
        sq = alife.squad_by_id(state, ident)
        if sq is not None:
            state.log(f"Mất chỉ huy, {alife.squad_name(state, sq)} tan tác.")
            alife.scatter(state, sq)
    update(state)
