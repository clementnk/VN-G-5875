"""Nhân vật lịch sử có thật trong thế giới game (data/famous.json).

Mỗi người sống đúng năm sinh, năm mất thật (`born`, `died`) và ở đúng nơi theo từng giai
đoạn (`places`: [năm tới, vùng, (năm rời đi)]). Ví dụ Nguyễn Tri Phương ở Đà Nẵng năm 1858,
Chí Hòa năm 1860, Hà Nội năm 1873. Người bị giết trong lúc chơi thì không xuất hiện nữa.

Họ rất khó gặp, như ngoài đời: phải có uy tín với phe của họ (`faction`) ít nhất
`meet.reputation`, rồi mỗi lần tới vùng chỉ có `meet.chance` gặp được (tính theo ngày, vùng).
Không gặp được thì tin đồn vẫn nói họ đang ở đây. Khi gặp: luôn trung lập và không thể bị tấn
công. Nói chuyện (T) lần đầu: họ kể chuyện và tặng một món quà nhỏ
(kinh nghiệm, hồi tinh thần, quan tiền hoặc vật phẩm); những lần sau chỉ trò chuyện.
Cách xưng hô theo speech.py: lần đầu là người lạ, sau đó thành người quen.
"""

from __future__ import annotations

import random

from game import speech


def person(data, fid: str) -> dict | None:
    return next((p for p in (data.famous or {}).get("people", []) if p["id"] == fid), None)


def place(p: dict, year: int) -> str:
    """Vùng người này đang ở vào năm `year` ("" nếu chưa tới tuổi ra đời làm việc, đã rời đi hoặc đã mất)."""
    if not (p["born"] <= year <= p.get("died", 9999)):         # năm mất vẫn tính (mất vào cuối năm)
        return ""
    where = ""
    for spot in p.get("places") or [[p["born"], p["region"]]]:
        since, rid, until = (list(spot) + [9999])[:3]
        if since <= year:
            where = rid if year < until else ""
    return where


def alive_here(state) -> list[dict]:
    """Nhân vật lịch sử còn sống, đang ở vùng người chơi đứng (chưa xét gặp được hay không)."""
    if not state.world:
        return []
    from game import dates
    year = dates.year(state)
    fates = getattr(state.world.history, "famous", {})
    return [p for p in (state.data.famous or {}).get("people", [])
            if place(p, year) == state.region_id and getattr(fates.get(p["id"]), "status", "alive") != "dead"]


def can_meet(state, p: dict) -> bool:
    """Đủ uy tín với phe của họ và gặp may hôm nay ở vùng này."""
    need = p.get("meet", {"reputation": -100, "chance": 1.0})
    if p.get("faction") and state.reputation.get(p["faction"], 0) < need["reputation"]:
        return False
    from game.climate import today
    rng = random.Random(f"{state.world.seed}:{p['id']}:{state.region_id}:{today(state)}:meet")
    return rng.random() < need["chance"]


def spawn(state) -> None:
    present = {e.famous for e in state.enemies if getattr(e, "famous", "")}
    color = state.data.famous["glyph_color"] if state.data.famous else "ally"
    for p in alive_here(state):
        if p["id"] in present or not state.zone_cells or not can_meet(state, p):
            continue
        rng = random.Random(f"{state.world.seed}:{p['id']}:spot")
        state.spawn_special(p["name"], p["name"][0].upper(), ("human", "famous"), color, rng, level="famous",
                            speed=80, famous=p["id"])


def on_death(state, e, killer: str = "") -> None:
    """Người nổi tiếng chết trong lúc chơi: ghi vào lịch sử, không xuất hiện lại nữa."""
    p = person(state.data, e.famous)
    if p is None or not state.world:
        return
    h = state.world.history
    fate = getattr(h, "famous", {}).get(p["id"])
    if fate is not None:
        fate.status, fate.year = "dead", h.years
    region = state.region["name"]
    how = f", chết dưới tay {state.player.character.name}" if killer == "bạn" else ""
    from game import politics
    politics.chronicle(state, "famous_death", f"{p['title']} {p['name']} qua đời ở {region}{how}. {p['legacy']}",
                       prefix="")
    state.log(f"{p['title']} {p['name']} đã qua đời.")


def describe(state, e) -> str:
    """Một dòng giới thiệu khi nhìn (look) hoặc gặp."""
    p = person(state.data, e.famous)
    if not p:
        return e.name
    from game import dates
    age = f", {dates.year(state) - p['born']} tuổi" if state.world else ""
    return f"{p['title']} {p['name']}{age}: {p['about']}."


def talk(state, e) -> bool:
    """Nói chuyện với người nổi tiếng. Lần đầu: giới thiệu và quà. Tốn 1 lượt."""
    p = person(state.data, e.famous)
    if p is None:
        return False
    met = getattr(state, "famous_met", None)
    if met is None:
        met = state.famous_met = set()
    rng = random.Random(f"{state.world.seed if state.world else 0}:{state.turn}:{p['id']}:talk")
    if p["id"] not in met:
        state.log(describe(state, e))
        speech.say(state, e, p["lines"][0])
        _gift(state, p)
        met.add(p["id"])
        e.acquainted = True
    else:
        speech.say(state, e, rng.choice(p["lines"]))
    return True


def _gift(state, p: dict) -> None:
    g = p["gift"]
    state.log(g["text"])
    if g.get("xp"):
        state.gain_xp(g["xp"], f"trò chuyện với {p['name']}")
    if g.get("resolve"):
        c = state.player.character
        c.restore_resolve(c.resolve_max)
    if g.get("scrap"):
        state.scrap += g["scrap"]
    if g.get("item"):
        state.supplies[g["item"]] = state.supplies.get(g["item"], 0) + g.get("n", 1)
