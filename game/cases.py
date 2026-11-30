"""Nhiệm vụ điều tra (khuôn `investigate`, data/cases.json).

Hai loại vụ, sinh ngẫu nhiên mỗi lần nhận:

- Vụ án đời thường (trộm, đầu độc giếng, mất tích, phóng hoả, án mạng...):
  có vài người bị nghi, mỗi người mang vài đặc điểm (dấu chân, mùi, tay thuận,
  dấu vết trên người, đồ mang theo). Ba manh mối quanh hiện trường, mỗi manh mối
  lộ một đặc điểm của thủ phạm. Kẻ vô tội giống thủ phạm ở một vài điểm nhưng
  không thể giống cả ba, nên đủ manh mối thì suy ra được đúng một người. Mở hồ sơ
  (màn Nhiệm vụ) để chỉ ra thủ phạm; chỉ nhầm là thất bại.

- Vụ tâm linh (tiếng gọi dưới kênh, trường học bỏ hoang, người chết đi lại...):
  ba dấu hiệu quanh nơi bị ám, mỗi dấu hiệu chung cho hai loại vong. Đối chiếu
  với "sổ tay của bà đồng" trong hồ sơ để biết là vong gì, chế đúng đồ trừ tà ở
  bảng chế tạo (nhang siêu độ, hoa đăng, gạo muối, bùa trấn yểm), rồi tới nơi
  bị ám lúc đêm xuống, bấm Làm lễ trừ tà. Dùng sai đồ thì mất đồ và hoảng sợ (mất Resolve).
  Ban đêm đứng gần nơi bị ám sẽ gặp những chuyện rợn người.

Mọi thứ ngẫu nhiên dùng RNG riêng theo id nhiệm vụ nên lưu/tải vẫn như cũ.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from game.data import GameData

Point = tuple[int, int]


@dataclass
class Clue:
    key: str                 # đặc điểm (cat:value) hoặc dấu hiệu tâm linh
    text: str
    pos: Point | None = None
    found: bool = False


@dataclass
class Suspect:
    name: str
    role: str
    traits: dict[str, str]   # nhóm đặc điểm -> giá trị


@dataclass
class Case:
    kind: str                                   # "real" / "spirit"
    scenario: str
    place: str
    clues: list[Clue] = field(default_factory=list)
    suspects: list[Suspect] = field(default_factory=list)
    culprit: int = -1
    categories: list[str] = field(default_factory=list)
    spirit: str = ""                            # loại vong (vụ tâm linh)
    accused: int = -1
    wrong_items: list[str] = field(default_factory=list)
    _creepy_turn: int = -999

    @property
    def found(self) -> int:
        return sum(c.found for c in self.clues)


def generate_case(data: GameData, rng: random.Random, region_name: str) -> tuple[Case, str, str]:
    """(vụ án, tiêu đề, lời giao việc)."""
    cd = data.cases
    n = cd["clues_per_case"]
    if rng.random() < 0.5:
        sp = cd["spirit"]
        sc = rng.choice(sp["scenarios"])
        spirit = rng.choice(sc["types"])
        signs = list(sp["types"][spirit]["signs"])
        rng.shuffle(signs)
        case = Case("spirit", sc["id"], sc["place"], [Clue(s, sp["signs"][s]) for s in signs], spirit=spirit)
    else:
        real = cd["real"]
        sc = rng.choice(real["scenarios"])
        cats = rng.sample(sorted(real["traits"]), n)
        culprit = {c: rng.choice(sorted(real["traits"][c]["values"])) for c in cats}
        people = [culprit]
        while len(people) < real["suspects"]:
            same = set(rng.sample(cats, rng.randint(1, n - 1)))   # giống thủ phạm ở 1-2 điểm, không bao giờ cả 3
            other = {c: culprit[c] if c in same else
                     rng.choice([v for v in sorted(real["traits"][c]["values"]) if v != culprit[c]]) for c in cats}
            if other not in people:
                people.append(other)
        rng.shuffle(people)
        names = rng.sample(real["names"], len(people))
        roles = rng.sample(real["roles"], len(people))
        suspects = [Suspect(nm, rl, t) for nm, rl, t in zip(names, roles, people)]
        clues = [Clue(f"{c}:{culprit[c]}", real["traits"][c]["values"][culprit[c]]["clue"]) for c in cats]
        rng.shuffle(clues)
        case = Case("real", sc["id"], sc["place"], clues, suspects, people.index(culprit), cats)
    title = sc["title"].format(region=region_name)
    text = sc["text"].format(region=region_name, place=sc["place"], n=n)
    return case, title, text


def suspect_text(data: GameData, case: Case, s: Suspect) -> str:
    traits = data.cases["real"]["traits"]
    return ", ".join(traits[c]["values"][s.traits[c]]["suspect"] for c in case.categories)


def matches(case: Case, i: int) -> int:
    """Số manh mối đã tìm khớp với người bị nghi thứ i."""
    s = case.suspects[i]
    return sum(1 for c in case.clues if c.found and s.traits[c.key.split(":")[0]] == c.key.split(":")[1])


def spirit_candidates(data: GameData, case: Case) -> list[str]:
    """Các loại vong còn khớp với mọi dấu hiệu đã tìm thấy."""
    found = {c.key for c in case.clues if c.found}
    return [tid for tid, t in data.cases["spirit"]["types"].items() if found <= set(t["signs"])]


def place_clues(case: Case, anchor: Point, cells: set[Point], rng: random.Random, radius: tuple[int, int],
                busy: set[Point]) -> None:
    """Rải manh mối quanh hiện trường, mỗi manh mối một ô khác nhau."""
    lo, hi = radius
    def dist(p):
        return max(abs(p[0] - anchor[0]), abs(p[1] - anchor[1]))
    cands = sorted(p for p in cells if lo <= dist(p) <= hi and p not in busy)
    if len(cands) < len(case.clues):
        cands = sorted(p for p in cells if p != anchor and p not in busy)
    for clue, p in zip(case.clues, rng.sample(cands, min(len(cands), len(case.clues)))):
        clue.pos = p


def ritual_recipes(data: GameData) -> list[dict]:
    return data.cases["rituals"]
