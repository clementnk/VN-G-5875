"""Phe phái sống trong lúc chơi: chiến tranh, chiếm vùng, sụp đổ, thủ lĩnh lưu lạc, phe mới nổi.

Lịch sử trước khi chơi do history.py mô phỏng theo năm. Từ lúc người chơi đặt chân
vào thế giới, cứ `every_days` ngày (history.json mục `politics`) thế giới chạy một
nhịp chính trị (`step`):

- Quan hệ giữa các phe trôi dần theo độ hiếu chiến; quá xấu thì gây chiến, đủ tốt
  thì liên minh, chiến lâu thì mỏi mệt mà hòa.
- Mỗi cuộc chiến có thể có trận đánh: phe thua mất sức mạnh, có khi mất một vùng
  giáp ranh vào tay phe thắng. Sức mạnh về 0 thì phe sụp đổ, địa bàn về phe thắng.
- Phe đủ mạnh so với địa bàn thì lan sang vùng vô chủ bên cạnh; phe mới nổi lớn nhanh
  hơn, nhưng cũng dễ bị phe lớn bên cạnh kéo quân tới dẹp khi còn non yếu.
- Khi số phe còn sống ít hơn lúc bắt đầu ván, sau một khoảng thời gian (`regrow_days`)
  có một nhóm nhỏ mới nổi lên (sức mạnh 1–2, một vùng); rồi lại chờ một khoảng nữa.
- Phe sụp đổ thì thủ lĩnh có thể trốn thoát (`escape_chance`) và lưu lạc ở vùng
  khác (`Exile`): đi lang thang, có khi bị kẻ thù bắt, lâu quá thì bỏ đi biệt xứ.

Người chơi tác động thật vào cục diện: hạ đủ `kills_per_strength` người của một phe
thì phe đó mất 1 sức mạnh; làm đủ `quests_per_strength` nhiệm vụ cho một phe thì phe đó
mạnh thêm 1. Gặp thủ lĩnh lưu lạc và nói chuyện, họ nhờ giúp lấy lại đất gốc qua ba
bước (`exile.stages`), mỗi bước đánh thẳng vào phe đang chiếm đất:
  1. cắt đường tiếp tế (hạ đoàn áp tải): phe chiếm đất mất sức mạnh;
  2. khởi nghĩa (giữ một điểm trước đợt phản công): phe cũ hồi sinh ở vùng đó;
  3. hạ chỉ huy ở đất gốc: phe cũ lấy lại đất gốc, phe chiếm đất mất thêm sức mạnh.
Phe chiếm đất có thể sụp đổ giữa chừng (do bạn, do chiến tranh): đất gốc bỏ trống thì
thủ lĩnh về luôn.

Phe nào cũng có thể sụp đổ, kể cả hai phe của cốt truyện chính: cốt truyện rẽ sang
hướng khác (story_paths.py). Kết thúc cốt truyện thì hậu quả áp vào phe thật (`story_ended`).

Trạng thái lưu trong `History.politics` (ván lưu cũ chưa có thì tạo khi cần). RNG riêng
theo seed và ngày, không làm lệch xúc xắc.
"""

from __future__ import annotations

from game import regions
from game.climate import today
from game.speech import capfirst

import random
from dataclasses import dataclass, field

from game.history import Event, Faction, _faction_name, _pair, person_name

ACTIVE_EXILE = ("wandering", "met", "campaign")   # còn lưu lạc
SHOWN_EXILE = ACTIVE_EXILE + ("restored",)        # có mặt trên bản đồ


@dataclass
class Exile:
    """Thủ lĩnh của một phe đã sụp đổ, trốn thoát và đang lưu lạc."""
    id: str
    faction: str          # id phe cũ
    leader: str
    region: str           # vùng đang ở
    home: str             # đất gốc muốn lấy lại
    day: int              # ngày bắt đầu lưu lạc
    status: str = "wandering"   # wandering / met / campaign / restored / dead / hunted / gone / fallen
    stage: int = 0              # số bước chiến dịch đã xong
    heard: bool = False         # người chơi đã nghe tin hoặc đã gặp


@dataclass
class Politics:
    baseline: int                 # số phe lúc bắt đầu ván: ít hơn thì phe mới dần nổi lên
    last_step: int = 0            # ngày chạy nhịp gần nhất
    vacancy_day: int = 0          # ngày bắt đầu thiếu phe (0 = không thiếu)
    regrow_wait: int = 0          # số ngày phải chờ trước khi phe mới nổi lên
    exiles: list[Exile] = field(default_factory=list)


# --- tiện ích ----------------------------------------------------------------------------

def cfg(state) -> dict:
    return state.data.history["politics"]


def politics(state) -> Politics | None:
    if not state.world:
        return None
    h = state.world.history
    p = h.__dict__.get("politics")
    if p is None:
        c = cfg(state)
        p = Politics(min(state.data.history["max_factions"], max(len(h.alive()), c["min_factions"])))
        h.politics = p
    return p


def _kinds(state) -> dict:
    return {k["id"]: k for k in state.data.history["faction_kinds"]}


def rname(state, rid: str) -> str:
    return state.data.regions[rid]["name"]


def take(h, f: Faction, rid: str) -> None:
    """`f` chiếm vùng `rid`: mỗi vùng chỉ thuộc về đúng một phe còn sống."""
    for other in h.alive():
        if other is not f and rid in other.regions:
            other.regions.remove(rid)
    if rid not in f.regions:
        f.regions.append(rid)


def _bordering(state, a: Faction, b: Faction) -> list[str]:
    """Các vùng của `b` giáp (hoặc trùng) địa bàn của `a`."""
    mine = set(a.regions)
    return sorted(r for r in b.regions if r in mine or mine.intersection(regions.neighbors(state.data, r)))


def nascent(state, f: Faction) -> bool:
    c = cfg(state)
    return bool(f.born_day) and today(state) - f.born_day <= c["nascent_days"]


def chronicle(state, kind: str, text: str, near: tuple = (), big: bool = False, prefix: str = "Tin tức: ",
              radius: int | None = None) -> str:
    """Ghi một chuyện xảy ra trong lúc chơi vào biên niên sử (dùng chung cho phe phái, A-life,
    cốt truyện, người nổi tiếng). Chuyện lớn, hoặc xảy ra trong `radius` vùng quanh người chơi
    (mặc định `news_radius`), thì báo vào nhật ký với `prefix` (rỗng = không báo)."""
    h = state.world.history
    text = capfirst(text)
    h.events.append(Event(h.years, kind, text, day=today(state)))
    radius = cfg(state)["news_radius"] if radius is None else radius
    close = bool(state.region_id) and any(regions.distance(state.data, r, state.region_id) <= radius for r in near)
    if prefix and close:
        state.log(prefix + text)
        if big:
            state.big_news = text            # Sống qua ngày (rest.py) dừng lại khi có tin lớn
    elif big and prefix and state.region_id:
        from game import news                # ở xa: tin lan dần, người đưa tin mang tới (news.py)
        news.publish(state, text, near, len(h.events) - 1, prefix if prefix != "Tin tức: " else "")
    return text


def news(state, kind: str, near: tuple = (), big: bool = False, **kw) -> str:
    """Sự kiện phe phái theo mẫu câu trong history.json `politics.events`."""
    return chronicle(state, kind, cfg(state)["events"][kind].format(**kw), near, big)


def exile_by_id(state, xid: str) -> Exile | None:
    p = politics(state)
    return next((x for x in p.exiles if x.id == xid), None) if p and xid else None


def exiles(state, statuses=ACTIVE_EXILE) -> list[Exile]:
    p = politics(state)
    return [x for x in p.exiles if x.status in statuses] if p else []


# --- sức mạnh, sụp đổ ----------------------------------------------------------------------

def weaken(state, f: Faction, n: int, by: Faction | None = None) -> bool:
    """Trừ sức mạnh. Về 0 thì phe sụp đổ (địa bàn về `by`, không có thì bỏ trống).
    Trả về True nếu phe sụp đổ."""
    if not f.alive:
        return False
    f.strength -= n
    if f.strength > 0:
        return False
    if getattr(f, "historical", False):        # phe có thật chỉ sụp đổ theo dòng thời gian (timeline.py)
        f.strength = 1
        return False
    collapse(state, f, by)
    return True


def collapse(state, f: Faction, by: Faction | None = None, leader_dies: bool = False) -> Exile | None:
    """Phe `f` sụp đổ. Thủ lĩnh có thể trốn thoát thành người lưu lạc."""
    h = state.world.history
    p = politics(state)
    c = cfg(state)
    rng = random.Random(f"{state.world.seed}:collapse:{f.id}:{today(state)}:{len(h.events)}")
    lost_regions = list(f.regions)
    f.alive, f.destroyed_year, f.strength = False, h.years, 0
    if by is not None and by.alive:
        for r in lost_regions:
            take(h, by, r)
    f.regions = []
    for relic in h.relics:
        if relic.holder == f.id:
            relic.holder = by.id if by is not None and by.alive else ""
    h.wars = {w for w in h.wars if f.id not in w}
    # thủ lĩnh cũ (nếu phe này từng được khôi phục) không còn ở chỗ cũ
    for old in p.exiles:
        if old.faction == f.id and old.status in SHOWN_EXILE:
            old.status = "fallen"
            for q in state.active_quests():
                if q.exile == old.id:
                    state.fail_quest(q, f"{f.name} đã tan rã")
    ex = None
    escape = not leader_dies and len(exiles(state)) < c["max_exiles"] and rng.random() < c["escape_chance"]
    where = ""
    if escape:
        where = _hideout(state, f, by, lost_regions, rng)
        ex = Exile(f"x{len(p.exiles) + 1}", f.id, f.leader, where, f.home, today(state))
        p.exiles.append(ex)
    kind = ("destroyed" if by is not None else "collapse") + ("_escape" if escape else "_killed")
    news(state, kind, big=True, a=by.name if by is not None else "", b=f.name, leader=f.leader,
         where=rname(state, where) if where else "")
    from game import economy, story_paths
    economy.faction_fell(state, f, by)
    story_paths.faction_fell(state, f, by)
    for q in state.active_quests():
        if q.faction == f.id:
            state.fail_quest(q, f"{f.name} đã tan rã")
    sync_zone(state)
    return ex


def _hideout(state, f: Faction, by: Faction | None, lost: list[str], rng: random.Random) -> str:
    bad = set(by.regions) if by is not None else set()
    all_regions = sorted(state.data.regions)
    near = [r for r in all_regions if r not in bad and r not in lost and 1 <= regions.distance(state.data, r, f.home) <= 2]
    options = near or [r for r in all_regions if r not in bad and r != f.home] or all_regions
    return rng.choice(options)


# --- người chơi tác động ---------------------------------------------------------------------

def member_defeated(state, e) -> None:
    """Một người của phe bị hạ (bởi bạn hoặc đồng đội): phe mất người, đủ số thì yếu đi."""
    if not state.world or not e.faction or getattr(e, "exile", ""):
        return
    f = state.world.history.factions.get(e.faction)
    if f is None or not f.alive:
        return
    f.losses += 1
    if f.losses >= cfg(state)["kills_per_strength"]:
        f.losses = 0
        if not weaken(state, f, 1):
            state.log(f"{f.name} mất nhiều người, yếu đi (sức mạnh {f.strength}).")


def quest_supported(state, q) -> None:
    """Làm xong nhiệm vụ cho một phe: đủ số thì phe đó mạnh thêm."""
    if not state.world or not q.faction:
        return
    f = state.world.history.factions.get(q.faction)
    if f is None or not f.alive:
        return
    f.support += 1
    if f.support >= cfg(state)["quests_per_strength"]:
        f.support = 0
        f.strength = min(cfg(state)["strength_cap"], f.strength + 1)
        state.log(f"Nhờ bạn giúp, {f.name} mạnh thêm (sức mạnh {f.strength}).")


def support(state, f: Faction, n: int = 1) -> None:
    """Phe được tiếp tế (đoàn buôn tới nơi...): cộng dồn, đủ `quests_per_strength` thì mạnh thêm 1."""
    f.support += n
    f.aided = getattr(f, "aided", 0) + n           # cộng dồn mãi: xét khi đổi lịch sử (timeline.py)
    while f.support >= cfg(state)["quests_per_strength"]:
        f.support -= cfg(state)["quests_per_strength"]
        f.strength = min(cfg(state)["strength_cap"], f.strength + 1)


def faction_losses(state, fid: str, n: int, per_strength: int) -> None:
    """Phe mất `n` người ngoài màn hình (A-life): cứ `per_strength` người thì yếu đi 1."""
    f = state.world.history.factions.get(fid) if state.world else None
    if f is None or not f.alive or n <= 0:
        return
    f.losses += n
    while f.alive and f.losses >= per_strength:
        f.losses -= per_strength
        weaken(state, f, 1)


def leader_killed(state, f: Faction, by_player: bool) -> None:
    """Thủ lĩnh một phe bị hạ: phe rối loạn, yếu đi, người lên thay; có khi một nhóm ly khai."""
    from game import ranking
    if not f.alive:
        return
    rc = ranking.cfg(state)
    rng = random.Random(f"{state.world.seed}:leader_killed:{f.id}:{today(state)}:{f.leader}")
    old = f.leader
    f.leader = person_name(state.data.history, rng)
    who = "bạn" if by_player else "kẻ thù"
    chronicle(state, "leader_dies", f"Thủ lĩnh {old} của {f.name} bị {who} hạ. {f.leader} lên thay "
                                    f"giữa lúc rối ren.", big=True)
    if weaken(state, f, rc["leader_hit"]):
        return
    others = sorted(r for r in f.regions if r != f.home)
    if others and rng.random() < rc["splinter_chance"]:
        region = rng.choice(others)
        new = found_faction(state, rng, home=region, rival=f, kind=f.kind)
        new.strength = max(new.strength, 2)            # nhóm ly khai mang theo người của phe cũ


# --- nhịp chính trị --------------------------------------------------------------------------

def new_day(state) -> None:
    p = politics(state)
    if p is None:
        return
    day = today(state)
    if not p.last_step:
        p.last_step = day
        return
    if day - p.last_step >= cfg(state)["every_days"]:
        p.last_step = day
        step(state)


def step(state) -> None:
    """Một nhịp chính trị (mặc định 3 ngày một lần)."""
    h = state.world.history
    rng = random.Random(f"{state.world.seed}:politics:{today(state)}")
    before = h.owner(state.region_id) if state.region_id else ""
    _drift(state, rng)
    _diplomacy(state, rng)
    _crush(state, rng)
    _battles(state, rng)
    _grow(state, rng)
    _historical_recover(state)
    _exiles_turn(state, rng)
    _regrow(state, rng)
    from game import bases, ranking
    bases.decay(state)
    ranking.update(state)
    after = h.owner(state.region_id) if state.region_id else ""
    if after != before:
        state.log(f"{rname(state, state.region_id)} giờ do {state.faction_name(after)} kiểm soát."
                  if after else f"{rname(state, state.region_id)} giờ thành vùng vô chủ.")
    sync_zone(state)


def _drift(state, rng) -> None:
    h, c, kinds = state.world.history, cfg(state), _kinds(state)
    alive = sorted(h.alive(), key=lambda f: f.id)
    for i, a in enumerate(alive):
        for b in alive[i + 1:]:
            key = _pair(a.id, b.id)
            agg = kinds[a.kind]["aggression"] + kinds[b.kind]["aggression"]
            change = rng.randint(*c["drift"]) - round(agg * c["aggression_drift"])
            if key in h.wars:
                change += 3                       # chiến lâu thì mỏi mệt, dần muốn hòa
            h.relations[key] = max(-100, min(100, h.relations.get(key, 0) + change))


def _diplomacy(state, rng) -> None:
    h, c = state.world.history, cfg(state)
    alive = sorted(h.alive(), key=lambda f: f.id)
    for i, a in enumerate(alive):
        for b in alive[i + 1:]:
            key = _pair(a.id, b.id)
            rel = h.relations.get(key, 0)
            if getattr(a, "historical", False) and getattr(b, "historical", False):
                continue                     # chiến tranh / hòa bình giữa hai phe có thật: dòng thời gian quyết
            if key in h.wars:
                if rel > c["peace_above"]:
                    h.wars.discard(key)
                    news(state, "peace", near=(a.home, b.home), a=a.name, b=b.name)
            elif rel < c["war_below"] and rng.random() < c["war_chance"]:
                h.wars.add(key)
                news(state, "war_start", big=True, a=a.name, b=b.name, region=rname(state, b.home))
            elif rel > c["alliance_above"] and rel < 100 and rng.random() < c["alliance_chance"]:
                h.relations[key] = 100
                news(state, "alliance", near=(a.home, b.home), a=a.name, b=b.name)


def _crush(state, rng) -> None:
    """Phe lớn bên cạnh kéo quân tới dẹp phe mới nổi khi họ còn non yếu."""
    h, c = state.world.history, cfg(state)
    for small in sorted(h.alive(), key=lambda f: f.id):
        if not nascent(state, small) or small.strength > c["nascent_max"]:
            continue
        for big in sorted(h.alive(), key=lambda f: (-f.strength, f.id)):
            key = _pair(big.id, small.id)
            if big is small or key in h.wars or big.strength <= small.strength * 2:
                continue
            if h.relations.get(key, 0) >= 10 or not _bordering(state, big, small):
                continue
            if rng.random() < c["crush_chance"]:
                h.wars.add(key)
                h.relations[key] = min(h.relations.get(key, 0), -60)
                news(state, "crush", near=(small.home,), a=big.name, b=small.name, region=rname(state, small.home))
                break


def _historical_recover(state) -> None:
    """Phe có thật hồi dần về sức mạnh gốc (history.json): một nhà nước, một đạo quân viễn chinh
    không kiệt quệ vì vài trận lặt vặt. Chỉ dòng thời gian (timeline.py `weaken`) hạ được gốc."""
    from game import timeline
    for f in state.world.history.alive():
        if not getattr(f, "historical", False):
            continue
        d = timeline.definition(state.data, f.id)
        base = d["strength"] - getattr(f, "drained", 0) if d else 0
        if f.strength < base:
            f.strength += 1


def _battles(state, rng) -> None:
    h, c = state.world.history, cfg(state)
    for key in sorted(h.wars):
        a, b = h.factions.get(key[0]), h.factions.get(key[1])
        if a is None or b is None or not (a.alive and b.alive):
            h.wars.discard(key)
            continue
        if rng.random() >= c["battle_chance"]:
            continue
        total = max(1, a.strength) + max(1, b.strength)
        win, lose = (a, b) if rng.random() * total < max(1, a.strength) else (b, a)
        border = _bordering(state, win, lose) or sorted(lose.regions)
        region = rng.choice(border) if border else lose.home
        if weaken(state, lose, rng.randint(*c["battle_loss"]), by=win):
            continue
        news(state, "battle", near=(region,), a=win.name, b=lose.name, region=rname(state, region))
        from game import ranking
        ranking.add_renown(state, f"leader:{win.id}", ranking.cfg(state)["renown"]["battle_win"])
        both = getattr(win, "historical", False) and getattr(lose, "historical", False)
        if not both and len(lose.regions) > 1 and rng.random() < c["capture_chance"]:   # đất giữa hai phe có thật: dòng thời gian quyết
            options = [r for r in border if r in lose.regions and r != lose.home]   # đất gốc giữ tới cùng
            if options:
                r = rng.choice(options)
                take(h, win, r)
                news(state, "take", near=(r,), a=win.name, b=lose.name, region=rname(state, r))
                ranking.add_renown(state, f"leader:{win.id}", ranking.cfg(state)["renown"]["take"])


def _grow(state, rng) -> None:
    h, c = state.world.history, cfg(state)
    for f in sorted(h.alive(), key=lambda f: f.id):
        young = nascent(state, f)
        if rng.random() < (c["nascent_grow_chance"] if young else c["grow_chance"]) and f.strength < c["strength_cap"]:
            f.strength += 1
            if young and f.strength == c["nascent_max"] + 1:
                news(state, "grow", near=(f.home,), a=f.name)
        if f.strength >= 3 * max(1, len(f.regions)) and rng.random() < c["expand_chance"]:
            options = sorted({n for r in f.regions for n in regions.neighbors(state.data, r) if not h.owner(n)})
            if options:
                r = rng.choice(options)
                take(h, f, r)
                news(state, "expand", near=(r,), a=f.name, region=rname(state, r))


def _exiles_turn(state, rng) -> None:
    """Thủ lĩnh lưu lạc đi lang thang, có khi bị kẻ thù bắt, lâu quá thì bỏ đi."""
    h, c = state.world.history, cfg(state)
    for ex in exiles(state, ("wandering", "met")):
        f = h.factions[ex.faction]
        here = ex.region == state.region_id            # đang ở vùng có người chơi: đứng yên
        if ex.status == "wandering" and today(state) - ex.day >= c["exile_give_up_days"] and not here:
            ex.status = "gone"
            news(state, "exile_gone", near=(ex.region,), leader=ex.leader, b=f.name)
            continue
        owner = h.owner(ex.region)
        if owner and not here and h.relation(owner, ex.faction) < 0 and rng.random() < c["exile_hunt_chance"]:
            ex.status = "hunted"
            news(state, "exile_hunted", near=(ex.region,), a=h.factions[owner].name, leader=ex.leader, b=f.name,
                 region=rname(state, ex.region))
            continue
        if not here and rng.random() < c["exile_move_chance"]:
            options = [n for n in regions.neighbors(state.data, ex.region) if n != state.region_id]
            safe = [n for n in options if not h.owner(n) or h.relation(h.owner(n), ex.faction) >= 0]
            if safe or options:
                ex.region = rng.choice(safe or options)


def _regrow(state, rng) -> None:
    """Thiếu phe so với lúc đầu: chờ một thời gian rồi một nhóm nhỏ mới nổi lên."""
    h, c, p = state.world.history, cfg(state), politics(state)
    alive = len(h.alive())
    day = today(state)
    if alive >= p.baseline or alive >= state.data.history["max_factions"]:
        p.vacancy_day = 0
        return
    if not p.vacancy_day:
        p.vacancy_day, p.regrow_wait = day, rng.randint(*c["regrow_days"])
        return
    if day - p.vacancy_day < p.regrow_wait or rng.random() >= c["regrow_chance"]:
        return
    found_faction(state, rng)
    p.vacancy_day, p.regrow_wait = day, rng.randint(*c["regrow_days"])   # phe sau phải chờ thêm


def found_faction(state, rng: random.Random, home: str = "", rival: Faction | None = None,
                  kind: str = "") -> Faction:
    """Một nhóm nhỏ mới nổi lên: một vùng, sức mạnh thấp. Ưu tiên vùng vô chủ; hết thì nổi
    dậy giữa địa bàn của phe lớn nhất (và bị phe đó coi là kẻ thù). `home`, `rival`: ly khai
    từ một phe có sẵn (vùng cụ thể, phe cũ thành kẻ thù)."""
    h, c, kinds = state.world.history, cfg(state), _kinds(state)
    all_regions = sorted(state.data.regions)
    if not home:
        free = [r for r in all_regions if not h.owner(r)]
        if not free and h.alive():
            rival = max(h.alive(), key=lambda f: (len(f.regions), f.strength, f.id))
            free = [r for r in rival.regions if r != rival.home] or list(rival.regions)
        home = rng.choice(sorted(free or all_regions))
    kind = kind or rng.choice(sorted(k for k, v in kinds.items() if not v.get("historical_only")))
    n = len(h.factions) + 1
    while f"f{n}" in h.factions:
        n += 1
    f = Faction(f"f{n}", _faction_name(state.data.history, kinds[kind], {x.name for x in h.factions.values()}, rng),
                kind, home, person_name(state.data.history, rng), h.years, rng.randint(*c["new_strength"]))
    f.born_day = today(state)
    for other in h.factions.values():
        h.relations[_pair(f.id, other.id)] = rng.randint(-20, 20)
    if rival is not None:
        h.relations[_pair(f.id, rival.id)] = -50
        h.wars.add(_pair(f.id, rival.id))
    h.factions[f.id] = f
    take(h, f, home)
    state.reputation[f.id] = kinds[kind]["attitude"]
    news(state, "found", big=True, region=rname(state, home), faction=f.name, leader=f.leader)
    return f


# --- kết thúc cốt truyện ---------------------------------------------------------------------

def story_ended(state) -> None:
    """Kết thúc cốt truyện chính có hậu quả thật lên các phe."""
    if not state.world:
        return
    h = state.world.history
    s = h.story
    ally, enemy = h.factions[s.ally], h.factions[s.enemy]
    if s.ending == "side" and enemy.alive:
        collapse(state, enemy, ally if ally.alive else None)
    elif s.ending == "keep" and enemy.alive:
        collapse(state, enemy, None, leader_dies=True)       # bạn đã hạ thủ lĩnh của họ
    elif s.ending == "destroy":
        for f in (ally, enemy):
            weaken(state, f, 3)


# --- thủ lĩnh lưu lạc trên bản đồ ---------------------------------------------------------------

def sync_zone(state) -> None:
    """Vùng đang đứng: người của phe đã mất vùng đổi theo chủ mới; thủ lĩnh lưu lạc có mặt
    đúng chỗ (đi rồi thì biến mất, mới tới thì xuất hiện ngoài tầm nhìn)."""
    if not state.world or not state.region_id or not state.zone_cells:
        return
    h = state.world.history
    owner = h.owner(state.region_id)
    for e in state.enemies:
        if e.exile or e.quest or e.famous or e.companion or e.rumor_line or e.squad or e.base \
                or "human" not in e.tags:
            continue
        if e.faction and e.faction != owner:
            e.faction = owner
    want = {x.id: x for x in exiles(state, SHOWN_EXILE) if x.region == state.region_id}
    for e in list(state.enemies):
        if e.exile and e.exile not in want and e.active and not e.dying:
            state.enemies.remove(e)
            if state.target is e:
                state.target = None
    present = {e.exile for e in state.enemies if e.exile}
    for ex in want.values():
        if ex.id not in present:
            spawn_exile(state, ex)
    from game import bases
    bases.sync(state, entering=False)


def spawn_exile(state, ex: Exile):
    rng = random.Random(f"{state.world.seed}:{ex.id}:spot:{state.region_id}")
    return state.spawn_special(ex.leader, ex.leader.split()[-1][:1].upper(), ("human", "exile"),
                               cfg(state)["exile"]["glyph_color"], rng, min_dist=6, hidden=True,
                               faction=ex.faction, exile=ex.id)


def describe(state, e) -> str:
    ex = exile_by_id(state, e.exile)
    if ex is None:
        return e.name
    f = state.world.history.factions[ex.faction]
    if ex.status == "restored":
        return f"{ex.leader}, thủ lĩnh {f.name}, vừa lấy lại {rname(state, ex.home)}."
    return f"{ex.leader}, thủ lĩnh cũ của {f.name}, đang lưu lạc."


def rumor(state) -> str | None:
    """Một câu tin đồn về thủ lĩnh lưu lạc ở gần (cho lời chỉ đường khi nói chuyện)."""
    if not state.world:
        return None
    for ex in exiles(state, ("wandering", "met")):
        if regions.distance(state.data, ex.region, state.region_id) <= cfg(state)["news_radius"]:
            ex.heard = True
            f = state.world.history.factions[ex.faction]
            return cfg(state)["exile"]["rumor"].format(leader=ex.leader, faction=f.name,
                                                       region=rname(state, ex.region))
    return None


def _words(state, ex: Exile, **kw) -> dict:
    h = state.world.history
    occ = h.owner(ex.home)
    home = rname(state, ex.home)
    return {"leader": ex.leader, "faction": h.factions[ex.faction].name, "home": home, "Home": capfirst(home),
            "occupier": h.factions[occ].name if occ else "", **kw}


def _plain(text: str, **kw) -> str:
    """Câu nhắn gửi qua người khác (không có người nói trước mặt): xưng tôi / cậu."""
    return text.format(toi="tôi", Toi="Tôi", cau="cậu", Cau="Cậu", **kw)


def talk(state, e) -> bool:
    """Nói chuyện với thủ lĩnh lưu lạc. Chưa nhận lời: họ kể chuyện và nhờ giúp (giao diện
    hỏi y/n qua `pending_exile`). Đang giúp: hỏi tiến độ. Đã khôi phục: cảm ơn."""
    from game import speech
    ex = exile_by_id(state, e.exile)
    if ex is None:
        return False
    x = cfg(state)["exile"]
    w = _words(state, ex)
    ex.heard = True
    e.acquainted = True
    if ex.status in ("wandering", "met"):
        if w["occupier"]:
            speech.say(state, e, x["intro"], **w)
            speech.say(state, e, x["plea"], **w)
        else:
            speech.say(state, e, x["plea_free"], **w)
        ex.status = "met"
        state.pending_exile = e
    elif ex.status == "campaign":
        q = current_quest(state, ex)
        if q is not None:
            speech.say(state, e, x["progress"], quest=q.title, **w)
        else:                                       # nhiệm vụ đã mất (vd. bị bỏ): nhờ lại
            ex.status = "met"
            speech.say(state, e, x["plea"], **w)
            state.pending_exile = e
    else:
        speech.say(state, e, x["thanks"], **w)
    return True


def current_quest(state, ex: Exile):
    return next((q for q in state.active_quests() if q.exile == ex.id), None)


def answer(state, accept: bool) -> None:
    """Trả lời lời nhờ của thủ lĩnh lưu lạc (`pending_exile`)."""
    from game import speech
    e, state.pending_exile = state.pending_exile, None
    ex = exile_by_id(state, getattr(e, "exile", "")) if e is not None else None
    if ex is None or ex.status != "met":
        return
    x = cfg(state)["exile"]
    if not accept:
        speech.say(state, e, x["refuse"])
        return
    if state.quest_slots_full(log=False):
        speech.say(state, e, x["busy"])
        return
    ex.status = "campaign"
    q = make_stage(state, ex)
    if q is None:
        return                                       # đất gốc bỏ trống: về luôn
    speech.say(state, e, x["accept"], quest=q.title[:1].lower() + q.title[1:])
    _give(state, q)


def _give(state, q) -> None:
    state.give_quest(q)


def members(state, fid: str, chiefs: bool = False) -> list[str]:
    """Loại người (enemies.json) của một phe. `chiefs`: tính cả thủ lĩnh băng cướp."""
    kind = _kinds(state)[state.world.history.factions[fid].kind]
    if chiefs:
        return list(kind["members"])
    return [m for m in kind["members"] if m != "bandit_chief"] or list(kind["members"])


def make_stage(state, ex: Exile):
    """Nhiệm vụ cho bước kế tiếp của chiến dịch. Đất gốc không còn ai chiếm thì khôi phục luôn
    (trả về None)."""
    from game.quests import make_quest
    h = state.world.history
    f = h.factions[ex.faction]
    occ_id = h.owner(ex.home)
    if not occ_id or occ_id == f.id:
        restore(state, ex)
        return None
    occ = h.factions[occ_id]
    stages = cfg(state)["exile"]["stages"]
    i = min(ex.stage, len(stages) - 1)
    st = stages[i]
    rng = random.Random(f"{state.world.seed}:{ex.id}:stage{i}:{today(state)}")
    if i == 0:                           # đường tiếp tế: vùng của phe chiếm đất gần thủ lĩnh nhất
        options = sorted(occ.regions, key=lambda r: (r == ex.home and len(occ.regions) > 1,
                                                     regions.distance(state.data, r, ex.region), r))
        region = options[0]
    elif i == 1:                         # khởi nghĩa: vùng bên cạnh đất gốc còn trong tay địch
        near = sorted((r for r in occ.regions if r != ex.home and regions.distance(state.data, r, ex.home) == 1),
                      key=lambda r: (regions.distance(state.data, r, ex.region), r))
        region = near[0] if near else ex.home
    else:
        region = ex.home
    reg = state.data.regions[region]
    state.quest_counter += 1
    q = make_quest(state.data, f"q{state.quest_counter}", st["template"], region, st, rng,
                   enemy_faction=occ_id, exile=ex.id, stage=i)
    names = _words(state, ex, region=reg["name"])
    kinds = members(state, occ_id)
    if st["template"] == "kill":
        q.enemy = st.get("enemy") or rng.choice(kinds)
        q.count = rng.randint(*st["count"])
        q.guards = [rng.choice(kinds) for _ in range(st.get("guards", 0))]
        if st.get("enemy"):
            q.enemy_name = f"Chỉ huy {occ.name}"
        names["count"] = q.count
    else:
        q.turns, q.radius = rng.randint(*st["turns"]), st["radius"]
        q.object_name = rng.choice(st["places"])
        q.waves = [[rng.choice(kinds) for _ in range(4)] for _ in range(2)]
        q.wave_factions = [occ_id, occ_id]
        names |= {"place": q.object_name, "turns": q.turns}
    q.title = capfirst(st["title"].format(**names))
    q.text = st["text"].format(**names)
    return q


def stage_done(state, q) -> None:
    """Một bước chiến dịch xong: đánh thật vào phe chiếm đất, rồi giao bước tiếp."""
    ex = exile_by_id(state, q.exile)
    if ex is None or ex.status != "campaign":
        return
    h = state.world.history
    c = cfg(state)
    f = h.factions[ex.faction]
    occ = h.factions.get(q.enemy_faction)
    dmg = c["stage_damage"][min(q.stage, len(c["stage_damage"]) - 1)]
    if occ is not None and occ.alive:
        state.change_reputation(occ.id, -15, f"bạn giúp {ex.leader} chống lại họ")
    if q.stage == 0:
        if occ is not None and occ.alive:
            news(state, "supply_cut", big=True, a=occ.name, region=rname(state, q.region))
            weaken(state, occ, dmg)
    elif q.stage == 1:
        if q.region == ex.home:
            restore(state, ex, occ)
        else:
            revive(state, ex, q.region, occ)
        if occ is not None:
            weaken(state, occ, dmg, by=f if f.alive else None)
        if ex.status == "restored":
            return
    else:
        restore(state, ex, occ)
        if occ is not None:
            weaken(state, occ, dmg, by=f)
        return
    ex.stage += 1
    if ex.status != "campaign":
        return
    nxt = make_stage(state, ex)
    if nxt is not None:
        state.log(_plain(c["exile"]["next"], leader=ex.leader, quest=nxt.title[:1].lower() + nxt.title[1:]))
        _give(state, nxt)


def stage_failed(state, q) -> None:
    ex = exile_by_id(state, getattr(q, "exile", ""))
    if ex is None or ex.status != "campaign":
        return
    ex.status = "met"
    state.log(f"{ex.leader} nhắn: \"" + _plain(cfg(state)["exile"]["failed"]) + "\"")


def _relight(state, ex: Exile, f: Faction) -> None:
    """Phe cũ sống lại dưới tay thủ lĩnh lưu lạc."""
    f.alive, f.destroyed_year, f.leader = True, 0, ex.leader
    f.strength = max(f.strength, cfg(state)["revive_strength"])
    f.regions, f.losses, f.born_day = [], 0, 0
    state.reputation[f.id] = max(state.reputation.get(f.id, 0), 40)


def revive(state, ex: Exile, region: str, occ: Faction | None) -> None:
    h = state.world.history
    f = h.factions[ex.faction]
    if not f.alive:
        _relight(state, ex, f)
    take(h, f, region)
    ex.region = region
    if occ is not None and occ.alive:
        key = _pair(f.id, occ.id)
        h.relations[key] = -80
        h.wars.add(key)
    news(state, "revived", big=True, leader=ex.leader, b=f.name, region=rname(state, region))
    _landless(state, occ, f)
    sync_zone(state)


def _landless(state, occ: Faction | None, by: Faction) -> None:
    """Phe chiếm đất bị lấy mất vùng cuối cùng thì sụp đổ (trừ phe cốt truyện)."""
    if occ is not None and occ.alive and not occ.regions:
        collapse(state, occ, by)


def restore(state, ex: Exile, occ: Faction | None = None) -> None:
    """Thủ lĩnh lấy lại đất gốc: chiến dịch kết thúc."""
    h = state.world.history
    f = h.factions[ex.faction]
    if not f.alive:
        _relight(state, ex, f)
    had = h.owner(ex.home)
    take(h, f, ex.home)
    f.strength = min(cfg(state)["strength_cap"], f.strength + cfg(state)["restore_bonus"])
    ex.region, ex.status = ex.home, "restored"
    state.reputation[f.id] = max(state.reputation.get(f.id, 0), 60)
    if occ is not None and had == occ.id:
        news(state, "restored", big=True, leader=ex.leader, b=f.name, a=occ.name, region=rname(state, ex.home))
    else:
        news(state, "home_empty", big=True, leader=ex.leader, b=f.name, region=rname(state, ex.home))
    _landless(state, occ, f)
    sync_zone(state)


def actor_died(state, e) -> None:
    """Thủ lĩnh lưu lạc chết: chiến dịch tan; thủ lĩnh của phe đã khôi phục thì có người lên thay."""
    ex = exile_by_id(state, getattr(e, "exile", ""))
    if ex is None or ex.status not in SHOWN_EXILE:
        return
    h = state.world.history
    f = h.factions[ex.faction]
    if ex.status == "restored" and f.alive:
        rng = random.Random(f"{state.world.seed}:{ex.id}:heir")
        old, f.leader = f.leader, person_name(state.data.history, rng)
        chronicle(state, "leader_dies", f"Thủ lĩnh {old} của {f.name} chết ở "
                                        f"{rname(state, state.region_id)}. {f.leader} lên thay.", big=True)
        ex.status = "dead"
        return
    ex.status = "dead"
    news(state, "exile_killed", big=True, leader=ex.leader, b=f.name, region=rname(state, state.region_id))
    for q in state.active_quests():
        if q.exile == ex.id:
            state.fail_quest(q, f"{ex.leader} đã chết")
