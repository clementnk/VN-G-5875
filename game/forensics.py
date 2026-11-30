"""Phân tích dấu vết ở hiện trường (kỹ năng Phân tích, living.json `forensics`).

Trong lúc chơi, mỗi vùng ghi lại dấu vết (`Trace`): dấu chân người, thú đi qua (hướng đi), chỗ ẩu
đả (ai đánh ai, bằng gì), vết máu, chỗ có người lục đồ, chỗ xảy ra chuyện phạm pháp. Dấu vết cũ
dần mất (`max_age` lượt theo loại), mưa xoá dấu chân nhanh hơn.

Người chơi phân tích quanh chỗ đứng (`analyze`, nút Phân tích dấu vết ở màn Khu vực): tung
WITS + kỹ năng Quan sát (+ talent Óc suy luận; + một nửa Chữa trị khi xem xác).
Số thành công cộng mức hiểu có sẵn (`insight`: mỗi 2 bậc Quan sát +1, WITS từ 4 +1) là mức hiểu (`levels`):
- 0: chỉ thấy lờ mờ;
- 1: biết chuyện gì đã xảy ra (có ẩu đả, có người chết, dấu chân đi về hướng nào);
- 2: biết chi tiết (bằng vũ khí gì, cách đây bao lâu, mấy người, nam hay nữ), để ý thấy ngách ẩn,
  hốc cây quanh đó (chỗ chứa ẩn hiện ra);
- 3+: biết rõ ai (tên, nếu họ còn trong vùng), truy vết được đối tượng (`tracking`: thanh bên chỉ
  hướng và khoảng cách, dấu chân của họ hiện trên bản đồ), tìm ra đồ ai đó đánh rơi hay chôn giấu.
Mỗi ô chỉ tìm đồ giấu được một lần (`searched`).
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from game.dice import DicePool, roll
from game.world_map import Point, distance

DIR_NAMES = {(0, -1): "bắc", (1, -1): "đông bắc", (1, 0): "đông", (1, 1): "đông nam",
             (0, 1): "nam", (-1, 1): "tây nam", (-1, 0): "tây", (-1, -1): "tây bắc"}


@dataclass
class Trace:
    x: int
    y: int
    kind: str            # foot, fight, blood, loot, crime
    turn: int
    who: str             # tên người / thú để lại dấu vết
    what: str            # loại: kind trong enemies.json, "player"...
    sex: str = ""
    detail: str = ""     # vũ khí, nạn nhân, tội...
    dx: int = 0
    dy: int = 0
    ref: object = None   # Actor (để truy vết)
    human: bool = True
    used: bool = False   # đồ đánh rơi đã được tìm thấy

    @property
    def pos(self) -> Point:
        return (self.x, self.y)


def cfg(state) -> dict:
    return state.data.living["forensics"]


def traces(state, region: str | None = None) -> list[Trace]:
    if "traces" not in state.__dict__:
        state.traces = {}
    return state.traces.setdefault(region or state.region_id or "", [])


def _add(state, t: Trace) -> None:
    lst = traces(state)
    lst.append(t)
    cap = cfg(state)["cap"]
    if len(lst) > cap:
        del lst[:len(lst) - cap]


def _person_bits(state, a) -> tuple[str, str, bool]:
    from game.rumors import is_person
    human = is_person(a) or a.is_player
    return ("player" if a.is_player else a.kind or "ally"), getattr(a.character, "sex", ""), human


# --- ghi dấu vết ---------------------------------------------------------------------------------

def footprint(state, a, start: Point) -> None:
    """`a` vừa đi từ `start`: để lại dấu chân ở `start`, hướng theo bước đi (đường, nước thì không in)."""
    if a.pos == start or not getattr(state, "world", None):
        return
    tile = state.map.tile(*start)
    if tile.id in cfg(state)["no_prints"]:
        return
    what, sex, human = _person_bits(state, a)
    dx, dy = (a.x > start[0]) - (a.x < start[0]), (a.y > start[1]) - (a.y < start[1])
    _add(state, Trace(start[0], start[1], "foot", state.turn, a.name, what, sex, "", dx, dy, a, human))


def fight(state, attacker, defender, weapon, damage: int) -> None:
    """Một đòn đánh: chỗ ẩu đả (ai, bằng gì), có máu thì thêm vết máu."""
    if not getattr(state, "world", None):
        return
    what, sex, human = _person_bits(state, attacker)
    _add(state, Trace(defender.x, defender.y, "fight", state.turn, attacker.name, what, sex,
                      f"{weapon.name}|{defender.name}|{weapon.category}", 0, 0, attacker, human))
    if damage > 0:
        dwhat, dsex, dhuman = _person_bits(state, defender)
        _add(state, Trace(defender.x, defender.y, "blood", state.turn, defender.name, dwhat, dsex, "", 0, 0,
                          defender, dhuman))


def looted(state, who, corpse) -> None:
    what, sex, human = _person_bits(state, who)
    _add(state, Trace(corpse.x, corpse.y, "loot", state.turn, who.name, what, sex, corpse.name, 0, 0, who, human))


def crime_scene(state, crime) -> None:
    o = crime.offender
    who = state.player if o is None else o
    what, sex, human = _person_bits(state, who)
    _add(state, Trace(crime.pos[0], crime.pos[1], "crime", state.turn, who.name, what, sex, crime.text, 0, 0, who, human))


def tick(state) -> None:
    """Dấu vết cũ mất dần; mưa xoá dấu chân nhanh hơn. Gọi mỗi lượt (rẻ: chỉ dọn mỗi `clean_every` lượt)."""
    c = cfg(state)
    if not getattr(state, "world", None) or state.turn % c["clean_every"]:
        return
    rain = state.climate.weather["rain"] if getattr(state, "climate", None) else 0
    mult = c["rain_mult"] if rain else 1
    lst = traces(state)
    keep = []
    for t in lst:
        age = (state.turn - t.turn) * (mult if t.kind in ("foot", "blood") else 1)
        if age <= c["max_age"].get(t.kind, 300):
            keep.append(t)
    lst[:] = keep


# --- phân tích -----------------------------------------------------------------------------------

def pool(state, corpse: bool = False) -> DicePool:
    c = state.player.character
    skill = c.effective_skill("scout") + c.perk("analyze_dice") + state.help_dice("scout")
    if corpse:
        skill += c.effective_skill("heal") // 2
    return DicePool(base=c.effective_attribute("wits"), skill=max(0, skill))


def insight(state) -> int:
    """Mức hiểu có sẵn không cần tung: người quan sát giỏi, đầu óc sắc sảo đọc dấu vết chắc tay hơn."""
    c = state.player.character
    cf = cfg(state)
    return (c.effective_skill("scout") // cf["insight_per_skill"]
            + (1 if c.effective_attribute("wits") >= cf["insight_wits"] else 0))


def can_analyze(state, pos: Point) -> str:
    """Lý do không phân tích được ô này ("" = được)."""
    if pos not in state.visible:
        return "không nhìn thấy chỗ đó"
    if distance(pos, state.player.pos) > cfg(state)["reach"]:
        return "phải tới gần (2 ô)"
    return ""


def _ago(state, turns: int) -> str:
    minutes = max(0, turns) * state.data.rules["world"]["minutes_per_turn"]
    if minutes < 60:
        return "vừa mới đây"
    if minutes < 24 * 60:
        return f"khoảng {round(minutes / 60)} giờ trước"
    return f"khoảng {round(minutes / 1440)} ngày trước"


def _dir(dx: int, dy: int) -> str:
    return DIR_NAMES.get((dx, dy), "")


def _who_hint(state, t: Trace, level: int) -> str:
    """Ai để lại dấu vết, rõ dần theo mức hiểu."""
    if not t.human:
        name = state.data.enemies.get(t.what, {}).get("name", "thú")
        return "một con thú" if level < 2 else name.lower()
    if t.what == "player":
        return "chính bạn" if level >= 2 else "một người"
    if level >= 3:
        return t.who
    if level >= 2:
        return {"male": "một người đàn ông", "female": "một người đàn bà"}.get(t.sex, "một người")
    return "một người"


def _shoe(t: Trace) -> str:
    return random.Random(f"{t.who}:shoe").choice(["chân đất", "dép mo", "guốc mộc", "giày da", "dép lốp"])


def analyze(state, pos: Point | None = None) -> bool:
    """Phân tích dấu vết ở ô `pos` (quanh đó `radius` ô), hoặc quanh chỗ đứng nếu `pos` None.
    Kết quả ghi vào `state.analysis` (giao diện hiện bảng) và nhật ký. Tốn 1 lượt."""
    c = cfg(state)
    me = pos is None
    pos = state.player.pos if me else pos
    why = "" if me else can_analyze(state, pos)
    if why:
        state.log(f"Không phân tích được: {why}.")
        return False
    radius = c["radius_self"] if me else c["radius"]
    near = [t for t in traces(state) if distance(t.pos, pos) <= radius]
    corpses = [e for e in state.enemies if not e.active and not e.dying and distance(e.pos, pos) <= radius]
    rng = random.Random(f"{state.world.seed if state.world else 0}:{state.turn}:{pos}:analyze")
    result = roll(pool(state, corpse=bool(corpses)), rng)
    level = min(3, result.successes + insight(state))
    lines = [c["levels"][level]]
    found = _corpses(state, corpses, level) + _fights(state, near, level) + _feet(state, near, level, pos)
    found += _crimes(state, near, level) + _boxes(state, pos, radius, level)
    hidden = _hidden(state, pos, radius, level, near, rng)
    found += hidden
    track = _track(state, near, level) if level >= 3 else ""
    if track:
        found.append(track)
    lines += found or [c["nothing"] if level else c["nothing_low"]]
    state.analysis = lines
    state.log("Phân tích dấu vết: " + " ".join(found[:2] if found else [lines[-1]]))
    if found and level >= 2:
        state.gain_xp(c["xp"], "đọc được dấu vết")
    return True


def _corpses(state, corpses, level: int) -> list[str]:
    out = []
    for e in corpses[:3]:
        name = e.name if level >= 2 or e.famous else ("xác người" if "human" in e.tags else "xác thú")
        if level <= 0:
            out.append(f"Có {name} nằm đây.")
            continue
        cause = ""
        ws = e.character.wounds
        if ws:
            w = ws[-1]
            from game.wounds import wound_def
            cause = wound_def(state.data, w).get("name", "").lower()
        line = f"{name.capitalize()}: chết vì {cause or 'trọng thương'}"
        died = getattr(e, "died_turn", None)
        if level >= 2 and died is not None:
            line += f", {_ago(state, state.turn - died)}"
        killer = getattr(e, "downed_by", "")
        if level >= 3 and killer:
            line += f"; kẻ ra tay: {'chính bạn' if killer == 'player' else killer}"
        looter = getattr(e, "looted_by", "")
        if level >= 2 and looter:
            line += f"; đã có {'người' if level < 3 else looter} lục đồ trên xác"
        out.append(line + ".")
    return out


def _fights(state, near, level: int) -> list[str]:
    if level <= 0:
        return []
    fights = [t for t in near if t.kind == "fight"]
    blood = [t for t in near if t.kind == "blood"]
    out = []
    if fights:
        t = fights[-1]
        weapon, victim, cat = (t.detail.split("|") + ["", "", ""])[:3]
        kind = {"ballistic": "có tiếng súng, vỏ đạn vương vãi", "explosive": "có vụ nổ, đất cháy xém",
                "natural": "có thú vồ người", "melee": "có ẩu đả, đồ đạc xô lệch"}.get(cat, "có ẩu đả")
        line = f"Ở đây {kind}"
        if level >= 2:
            line += f" ({_ago(state, state.turn - t.turn)}, bằng {weapon.lower()})"
        if level >= 3:
            line += f": {_who_hint(state, t, level)} đánh {victim}"
        out.append(line + ".")
    if blood:
        t = blood[-1]
        fresh = state.turn - t.turn < 30
        line = f"Vết máu {'còn tươi' if fresh else 'đã khô'}"
        if level >= 2:
            line += f", máu {'người' if t.human else 'thú'}"
        out.append(line + ".")
    return out


def _feet(state, near, level: int, pos: Point) -> list[str]:
    feet = [t for t in near if t.kind == "foot" and t.what != "player"]
    if not feet or level <= 0:
        return []
    groups: dict[str, list[Trace]] = {}
    for t in feet:
        groups.setdefault(t.who, []).append(t)
    out = []
    people = [g for g in groups.values() if g[-1].human]
    beasts = [g for g in groups.values() if not g[-1].human]
    if level == 1:
        if people:
            t = people[0][-1]
            out.append(f"Có dấu chân người đi về phía {_dir(t.dx, t.dy) or 'đâu đó'}.")
        if beasts:
            out.append("Có dấu chân thú quanh đây.")
        return out
    if people:
        t = people[0][-1]
        n = len(people)
        line = (f"Dấu chân của {n} người" if n > 1 else f"Dấu {_shoe(t)} của {_who_hint(state, t, level)}")
        line += f", đi về phía {_dir(t.dx, t.dy) or 'đâu đó'}, {_ago(state, state.turn - t.turn)}"
        out.append(line + ".")
    for g in beasts[:1]:
        t = g[-1]
        out.append(f"Dấu chân {_who_hint(state, t, level)} đi về phía {_dir(t.dx, t.dy) or 'đâu đó'}.")
    return out


def _crimes(state, near, level: int) -> list[str]:
    out = []
    for t in [t for t in near if t.kind == "crime"][-2:]:
        if level <= 0:
            continue
        line = f"Có kẻ đã {t.detail} ở đây" if level >= 2 else "Có chuyện bất thường xảy ra ở đây"
        if level >= 3:
            line += f": {_who_hint(state, t, level)}"
        out.append(line + ".")
    for t in [t for t in near if t.kind == "loot"][-1:]:
        if level >= 2:
            out.append(f"{_who_hint(state, t, level).capitalize()} đã lục đồ của {t.detail}.")
    return out


def _boxes(state, pos: Point, radius: int, level: int) -> list[str]:
    """Chỗ chứa đã bị lục; mức 2 trở lên thì ngách ẩn, hốc cây quanh đó hiện ra."""
    out = []
    for p, box in sorted(state.containers.items()):
        if distance(p, pos) > radius + (1 if level >= 2 else 0):
            continue
        kind = state.data.containers["kinds"][box.kind]
        if not box.found and level >= 2:
            box.found = True
            out.append(f"Bạn để ý thấy một {kind['name'].lower()} mà người thường dễ bỏ qua.")
        elif box.opened and level >= 1 and box.found:
            out.append(f"{kind['name']} này đã bị lục.")
    return out[:3]


def _hidden(state, pos: Point, radius: int, level: int, near, rng: random.Random) -> list[str]:
    """Mức 3: đồ ai đó đánh rơi lúc ẩu đả, hay đồ chôn giấu dưới đất (mỗi ô một lần)."""
    if level < 3 or not getattr(state, "world", None):
        return []
    from game.loot import Pile, roll_loot
    c = cfg(state)
    done = state.__dict__.setdefault("analyzed", set())
    key = (state.region_id, pos)
    if key in done:
        return []
    done.add(key)
    spot = pos if state.map.walkable(*pos) else state.player.pos
    for t in near:
        if t.kind == "fight" and t.human and not t.used and rng.random() < c["drop_chance"]:
            t.used = True
            pile = roll_loot(state.data, c["drop_table"], rng)
            if not pile.empty:
                state.piles.setdefault(spot, Pile()).merge(pile)
                return [f"Trong bụi cỏ có thứ {t.who if level >= 3 else 'ai đó'} đánh rơi lúc ẩu đả: {pile.describe()}."]
    if rng.random() < c["cache_chance"]:
        pile = roll_loot(state.data, c["cache_table"], rng)
        if not pile.empty:
            state.piles.setdefault(spot, Pile()).merge(pile)
            return [f"Đất chỗ này mới bị xới: bạn đào lên được {pile.describe()}."]
    return []


def _track(state, near, level: int) -> str:
    """Mức 3: chọn đối tượng mới nhất có dấu vết ở đây (không phải bạn, đồng đội) để truy vết."""
    cands = [t for t in near if t.kind in ("foot", "crime", "fight", "loot") and t.what != "player"
             and t.ref is not None and t.ref not in state.allies]
    if not cands:
        return ""
    t = max(cands, key=lambda t: t.turn)
    state.tracking = {"ref": t.ref, "name": t.who, "until": state.turn + cfg(state)["track_turns"],
                      "region": state.region_id}
    return f"Bạn lần theo được dấu vết của {t.who}."


# --- truy vết -----------------------------------------------------------------------------------

def tracking(state) -> dict | None:
    tr = state.__dict__.get("tracking")
    if not tr or state.turn > tr["until"] or tr["region"] != state.region_id:
        return None
    return tr


def track_line(state) -> str:
    """Một dòng cho thanh bên: đối tượng đang truy vết ở hướng nào, cách mấy ô."""
    tr = tracking(state)
    if tr is None:
        return ""
    a = tr["ref"]
    if a in state.enemies and a.active:
        d = distance(a.pos, state.player.pos)
        dx, dy = (a.x > state.player.x) - (a.x < state.player.x), (a.y > state.player.y) - (a.y < state.player.y)
        return f"Truy vết {tr['name']}: phía {_dir(dx, dy) or 'ngay đây'}, {d} ô"
    last = [t for t in traces(state) if t.ref is a and t.kind == "foot"]
    if last:
        t = last[-1]
        return f"Truy vết {tr['name']}: dấu chân cuối đi về phía {_dir(t.dx, t.dy) or 'đâu đó'}"
    return f"Truy vết {tr['name']}: mất dấu"


def track_cells(state) -> set[Point]:
    """Các ô có dấu chân của đối tượng đang truy vết (bản đồ tô lên)."""
    tr = tracking(state)
    if tr is None:
        return set()
    return {t.pos for t in traces(state) if t.ref is tr["ref"] and t.kind == "foot"}
