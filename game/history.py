"""Lịch sử, phe phái và cốt truyện sinh ngẫu nhiên cho mỗi lần chơi (Phần 9, nửa sau).

Thế giới tự có lịch sử: trước khi ván bắt đầu (1/9/1858), `generate_history` mô phỏng
vài chục năm tiền sử (1838–1858) từng năm một, rồi trong lúc chơi các phe có thật đi theo
dòng thời gian (timeline.py) và chính trị (politics.py). Năm 0 của mô phỏng là năm `war_year`
trong history.json:

- Những năm đầu (`founding_window`) người sống sót lập ra các phe. Về sau
  thỉnh thoảng có phe mới, tối đa `max_factions` phe còn sống.
- Mỗi phe có kiểu (thương hội, băng cướp, dân quân, giáo phái, hội học giả,
  dân sông nước), tên, thủ lĩnh, vùng gốc, địa bàn, sức mạnh.
- Quan hệ giữa các phe trôi dần theo độ hiếu chiến; quá xấu thì gây chiến,
  đủ tốt thì liên minh. Chiến tranh có trận đánh, phe thua kiệt sức thì bị
  xóa sổ, địa bàn và cổ vật về tay phe thắng.
- Sự kiện khác: thủ lĩnh chết và người kế vị, tìm thấy cổ vật trước chiến
  tranh, cổ vật bị đánh cắp và thất lạc, dịch bệnh, mở rộng địa bàn, chướng khí.
- Mọi sự kiện được ghi vào biên niên sử (`History.events`) bằng chữ.

Từ trạng thái cuối, `make_story` dựng cốt truyện chính: một cổ vật mà hai phe
mạnh và ghét nhau nhất đều muốn. Các bước (bảng cờ, xem `Story`):
  clue (tìm manh mối) -> relic (giành cổ vật) -> choice (ĐIỂM KHÔNG QUAY LẠI:
  trao cho phe A, trao cho phe B, phá hủy, hay giữ lấy) -> final (trận cuối
  tùy lựa chọn) -> ended (một trong các kết thúc, chữ sinh từ lịch sử).

Cùng seed và cùng số năm thì cùng lịch sử. Hàm thuần, RNG riêng theo seed.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from game import regions
from game.data import GameData

STORY_STEPS = ("clue", "relic", "choice", "final", "ended")
CHOICES = ("side_ally", "side_enemy", "destroy", "keep")
ENDING_OF = {"side_ally": "side", "side_enemy": "side", "destroy": "destroy", "keep": "keep"}


@dataclass
class Faction:
    id: str
    name: str
    kind: str
    home: str
    leader: str
    founded: int
    strength: int
    regions: list[str] = field(default_factory=list)
    alive: bool = True
    destroyed_year: int = 0
    # Lúc chơi (politics.py): ngày nổi lên (0 = có từ trong lịch sử), số người bị hạ và số
    # nhiệm vụ người chơi làm cho phe, cộng dồn tới khi đủ để đổi sức mạnh.
    born_day: int = 0
    losses: int = 0
    support: int = 0
    historical: bool = False  # phe có thật (history.json historical_factions): chỉ dòng thời gian mới xóa sổ được
    aided: int = 0            # tổng số lần được người chơi giúp (không trừ đi), xét khi đổi lịch sử (timeline.py)


@dataclass
class Event:
    year: int
    kind: str
    text: str
    day: int = 0              # > 0: xảy ra trong lúc chơi, vào ngày này (politics.py)


@dataclass
class Relic:
    name: str
    region: str
    holder: str = ""          # id phe đang giữ; rỗng = thất lạc / chưa ai tìm thấy
    found: bool = False


@dataclass
class Story:
    relic: str
    relic_region: str
    holder: str
    clue: str
    clue_region: str
    ally: str                 # phe A: phe giữ cổ vật hoặc mạnh nhất
    enemy: str                # phe B: phe ghét A nhất
    step: str = "clue"
    choice: str = ""
    ending: str = ""

    def choose(self, choice: str) -> None:
        """Điểm không quay lại. 'side_enemy' đổi vai: phe được trao trở thành đồng minh."""
        if self.step != "choice":
            raise ValueError("Chưa tới lúc quyết định, hoặc đã quyết định rồi")
        if choice not in CHOICES:
            raise ValueError(f"Lựa chọn không có '{choice}'")
        self.choice = choice
        if choice == "side_enemy":
            self.ally, self.enemy = self.enemy, self.ally
        self.step = "final"

    def advance(self) -> None:
        """Hoàn thành bước hiện tại (trừ bước quyết định)."""
        if self.step == "choice":
            raise ValueError("Bước này cần chọn bằng choose()")
        if self.step == "ended":
            return
        i = STORY_STEPS.index(self.step)
        self.step = STORY_STEPS[i + 1]
        if self.step == "ended":
            self.ending = ENDING_OF[self.choice]


@dataclass
class FamousFate:
    """Số phận một người nổi tiếng (famous.json) trong lần chơi này."""
    id: str
    status: str = "alive"     # "alive", "dead" (qua đời vì tuổi già), "left" (rời Sài Gòn)
    year: int = 0             # năm (của mô phỏng) qua đời hoặc rời đi
    age: int = 0              # tuổi lúc qua đời, hoặc tuổi hiện tại nếu còn sống
    death_year: int = 0       # năm của mô phỏng sẽ qua đời (định sẵn theo seed)
    leave_year: int = 0       # > 0: năm sẽ rời Sài Gòn (trước khi qua đời)


@dataclass
class History:
    years: int
    factions: dict[str, Faction]
    relations: dict[tuple[str, str], int]
    wars: set[tuple[str, str]]
    events: list[Event]
    relics: list[Relic]
    story: Story
    famous: dict[str, "FamousFate"] = field(default_factory=dict)
    timeline_done: list = field(default_factory=list)     # id sự kiện lịch sử đã xảy ra (timeline.py)
    averted: list = field(default_factory=list)           # id sự kiện người chơi đã làm lịch sử rẽ hướng

    def famous_alive(self) -> list[str]:
        """Id những người nổi tiếng còn sống và còn ở quanh Sài Gòn."""
        return [fid for fid, f in getattr(self, "famous", {}).items() if f.status == "alive"]

    def alive(self) -> list[Faction]:
        return [f for f in self.factions.values() if f.alive]

    def relation(self, a: str, b: str) -> int:
        return self.relations.get(_pair(a, b), 0)

    def owner(self, region_id: str) -> str:
        """Phe còn sống đang giữ vùng này (rỗng nếu vùng vô chủ)."""
        for f in self.alive():
            if region_id in f.regions:
                return f.id
        return ""


def _pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


# --- sinh tên -------------------------------------------------------------------------

def calendar_year(data: GameData, years_after: int) -> int:
    """Năm dương lịch: năm 0 của mô phỏng là năm `war_year` trong history.json."""
    return data.history["war_year"] + years_after


def person_name(h: dict, rng: random.Random) -> str:
    return f"{rng.choice(h['surnames'])} {rng.choice(h['given_names'])}"


def _faction_name(h: dict, kind: dict, used: set[str], rng: random.Random) -> str:
    words = h[kind.get("words", "name_words")]        # gia tộc: "Họ" + họ người (Họ Trần, Họ Lê...)
    for _ in range(50):
        name = f"{rng.choice(kind['prefixes'])} {rng.choice(words)}"
        if name not in used:
            return name
    return f"{kind['prefixes'][0]} {len(used) + 1}"


# --- mô phỏng --------------------------------------------------------------------------

class _Sim:
    def __init__(self, data: GameData, seed: int, years: int):
        self.data = data
        self.seed = seed
        self.h = data.history
        self.rng = random.Random(f"{seed}:history:{years}")
        self.years = years
        self.kinds = {k["id"]: k for k in self.h["faction_kinds"]}
        self.factions: dict[str, Faction] = {}
        self.relations: dict[tuple[str, str], int] = {}
        self.wars: set[tuple[str, str]] = set()
        self.events: list[Event] = [Event(0, "war", self.h["events"]["war"])]
        self.relics = [Relic(name, "") for name in self.h["relics"]]
        self.year = 0
        self._historical()
        self.famous = self._famous_fates()
        # RNG riêng cho người nổi tiếng: không làm lệch lịch sử phe phái, và cùng seed thì
        # cùng số phận dù chọn bao nhiêu năm.
        self.frng = random.Random(f"{seed}:famous_deeds")

    def _historical(self) -> None:
        """Các phe có thật từ trước năm bắt đầu (history.json `historical_factions` có `start`)."""
        for d in self.h.get("historical_factions", []):
            if not d.get("start"):
                continue
            f = Faction(d["id"], d["name"], d["kind"], d["home"], d.get("leader") or person_name(self.h, self.rng), 0,
                        d["strength"], historical=True)
            self.factions[f.id] = f
            for rid in [d["home"], *d.get("regions", [])]:
                self.take(f, rid)
        for a, b, v in self.h.get("relations", []):
            if a in self.factions and b in self.factions:
                self.relations[_pair(a, b)] = v
        for a in self.factions:
            for b in self.factions:
                if a < b:
                    self.relations.setdefault(_pair(a, b), 0)

    def _famous_fates(self) -> dict[str, FamousFate]:
        fm = self.data.famous or {"people": []}
        war = self.h["war_year"]
        out = {}
        for p in fm["people"]:
            rng = random.Random(f"{self.seed}:famous:{p['id']}")
            age = (p["died"] - p["born"]) if "died" in p else rng.randint(*fm["death_age"])
            fate = FamousFate(p["id"], age=war - p["born"], death_year=max(1, p["born"] + age - war))
            if "died" not in p and rng.random() < fm["leave_chance"]:
                fate.leave_year = rng.randint(*fm["leave_window"])
            out[p["id"]] = fate
        return out

    def famous_year(self) -> None:
        """Người nổi tiếng: làm việc tốt, rời đi hoặc qua đời trong năm nay."""
        fm = self.data.famous
        if not fm:
            return
        war = self.h["war_year"]
        for p in fm["people"]:
            f = self.famous[p["id"]]
            if f.status != "alive":
                continue
            f.age = war + self.year - p["born"]
            if f.age < 15:                       # chưa ra đời, hoặc còn nhỏ: chưa có chuyện gì để kể
                continue
            region = self.region_name(p["region"])
            who = {"title": p["title"], "name": p["name"], "region": region}
            if f.leave_year and self.year >= f.leave_year and f.leave_year < f.death_year:
                f.status, f.year = "left", self.year
                text = fm["events"]["leave"].format(where=self.frng.choice(fm["leave_where"]), **who)
                self.events.append(Event(self.year, "famous_leave", text))
            elif self.year >= f.death_year:
                f.status, f.year = "dead", self.year
                text = fm["events"]["death"].format(age=f.age, legacy=p["legacy"], **who)
                self.events.append(Event(self.year, "famous_death", text))
            elif self.frng.random() < fm["deed_chance"]:
                deed = self.frng.choice(p["deeds"]).format(region=region, war=self.h["war_name"])
                self.events.append(Event(self.year, "famous_deed", fm["events"]["deed"].format(deed=deed, **who)))

    def log(self, kind: str, **kw) -> None:
        text = self.h["events"][kind].format(**kw)
        self.events.append(Event(self.year, kind, text[:1].upper() + text[1:]))

    def alive(self) -> list[Faction]:
        return [f for f in self.factions.values() if f.alive]

    def region_name(self, rid: str) -> str:
        return self.data.regions[rid]["name"]

    def neighbors(self, rid: str) -> list[str]:
        return regions.neighbors(self.data, rid)

    def owner(self, rid: str) -> Faction | None:
        return next((f for f in self.alive() if rid in f.regions), None)

    def take(self, f: Faction, rid: str) -> None:
        """`f` chiếm vùng `rid`: vùng chỉ thuộc về đúng một phe còn sống."""
        for other in self.alive():
            if other is not f and rid in other.regions:
                other.regions.remove(rid)
        if rid not in f.regions:
            f.regions.append(rid)

    # các sự kiện --------------------------------------------------------------
    def found(self, late: bool = False) -> None:
        all_regions = sorted(self.data.regions)
        homes = {f.home for f in self.alive()}
        # vùng vô chủ; hết thì vùng chưa là vùng gốc của ai (phe mới nổi lên giữa địa bàn kẻ khác)
        free = ([r for r in all_regions if self.owner(r) is None] or [r for r in all_regions if r not in homes]
                or all_regions)
        kind = self.rng.choice(sorted(k for k, v in self.kinds.items() if not v.get("historical_only")))
        fid = f"f{len(self.factions) + 1}"
        f = Faction(fid, _faction_name(self.h, self.kinds[kind], {x.name for x in self.factions.values()}, self.rng),
                    kind, self.rng.choice(free), person_name(self.h, self.rng), self.year, self.rng.randint(4, 8))
        for other in self.alive():
            self.relations[_pair(fid, other.id)] = self.rng.randint(-20, 20)
        self.factions[fid] = f
        self.take(f, f.home)
        self.log("found_late" if late else "found", leader=f.leader, faction=f.name, region=self.region_name(f.home))

    def drift(self) -> None:
        for a in self.alive():
            for b in self.alive():
                if a.id >= b.id:
                    continue
                agg = self.kinds[a.kind]["aggression"] + self.kinds[b.kind]["aggression"]
                key = _pair(a.id, b.id)
                change = self.rng.randint(-6, 6) - round(agg * 4)
                if key in self.wars:
                    change += 2                    # chiến tranh lâu thì mỏi mệt, dần muốn hòa
                self.relations[key] = max(-100, min(100, self.relations.get(key, 0) + change))

    def year_events(self) -> None:
        rng = self.rng
        alive = self.alive()
        for a in alive:
            for b in alive:
                key = _pair(a.id, b.id)
                both = a.historical and b.historical          # chiến tranh giữa hai phe có thật: dòng thời gian quyết
                if a.id < b.id and not both and key not in self.wars and self.relations[key] < -40 and rng.random() < 0.3:
                    self.wars.add(key)
                    self.log("war_start", a=a.name, b=b.name, region=self.region_name(b.home))
                elif a.id < b.id and key not in self.wars and self.relations[key] > 50 and rng.random() < 0.1:
                    self.relations[key] = 100
                    self.log("alliance", a=a.name, b=b.name)
        for key in sorted(self.wars):
            a, b = self.factions[key[0]], self.factions[key[1]]
            if not (a.alive and b.alive):
                self.wars.discard(key)
                continue
            if self.relations[key] > -10:
                self.wars.discard(key)
                self.log("peace", a=a.name, b=b.name)
                continue
            if rng.random() < 0.4:
                win, lose = (a, b) if rng.random() * (a.strength + b.strength) < max(1, a.strength) else (b, a)
                lose.strength -= rng.randint(1, 3)
                region = rng.choice(lose.regions)
                if lose.strength <= 0:
                    self.destroy(win, lose)
                else:
                    self.log("battle", a=win.name, b=lose.name, region=self.region_name(region))
                    if len(lose.regions) > 1 and region != lose.home and rng.random() < 0.5 and not lose.historical:
                        self.take(win, region)
        for f in self.alive():
            roll = rng.random()
            if roll < 0.04:
                old, f.leader = f.leader, person_name(self.h, rng)
                self.log("leader_dies", old=old, a=f.name, cause=rng.choice(self.h["causes"]), new=f.leader)
            elif roll < 0.07:
                hidden = [r for r in self.relics if not r.found]
                if hidden:
                    relic = rng.choice(hidden)
                    relic.found, relic.holder, relic.region = True, f.id, rng.choice(f.regions)
                    self.log("relic_found", a=f.name, relic=relic.name, region=self.region_name(relic.region))
            elif roll < 0.09:
                held = [r for r in self.relics if r.holder == f.id]
                if held:
                    relic = rng.choice(held)
                    relic.holder, relic.region = "", rng.choice(sorted(self.data.regions))
                    self.log("relic_lost", a=f.name, relic=relic.name, region=self.region_name(relic.region))
            elif roll < 0.12:
                f.strength = max(1, f.strength - rng.randint(1, 2))
                self.log("plague", disease=rng.choice(self.h["diseases"]), region=self.region_name(f.home), a=f.name)
            elif roll < 0.18:
                options = [n for r in f.regions for n in self.neighbors(r) if self.owner(n) is None]
                if options:
                    region = rng.choice(sorted(set(options)))
                    self.take(f, region)
                    self.log("expand", a=f.name, region=self.region_name(region))
            if self.year % 3 == 0:
                f.strength = min(15, f.strength + 1)
        if rng.random() < 0.03:
            self.log("storm", region=self.region_name(rng.choice(sorted(self.data.regions))))

    def destroy(self, win: Faction, lose: Faction) -> None:
        if lose.historical:                       # phe có thật: thua trận nhưng không mất (dòng thời gian quyết)
            lose.strength = 1
            self.log("battle", a=win.name, b=lose.name, region=self.region_name(lose.home))
            return
        lose.alive, lose.destroyed_year = False, self.year
        self.log("destroyed", a=win.name, b=lose.name, region=self.region_name(lose.home))
        for r in list(lose.regions):
            self.take(win, r)
        for relic in self.relics:
            if relic.holder == lose.id:
                relic.holder = win.id

    def run(self) -> None:
        for _ in self.steps():
            pass

    def steps(self):
        """Mô phỏng từng năm; sau mỗi năm yield số năm vừa xong (màn sinh thế giới vẽ lại)."""
        lo, hi = self.h["founding_window"]
        n_initial = self.rng.randint(*self.h["initial_factions"])
        found_years = sorted(self.rng.randint(lo, hi) for _ in range(n_initial))
        for year in range(1, self.years + 1):
            self.year = year
            while found_years and found_years[0] == self.year:
                found_years.pop(0)
                self.found()
            if self.year > hi and len(self.alive()) < self.h["max_factions"] and self.rng.random() < 0.04:
                self.found(late=True)
            self.drift()
            self.year_events()
            self.famous_year()
            yield year
        self._finish_factions()

    def _finish_factions(self) -> None:
        for _ in range(5):                        # cốt truyện cần ít nhất hai phe
            if len(self.alive()) >= 2:
                break
            self.found(late=True)


def make_story(data: GameData, sim: _Sim, start: str | None = None) -> Story:
    rng = sim.rng
    alive = sorted(sim.alive(), key=lambda f: (-f.strength, f.id))
    held = [r for r in sim.relics if r.holder and sim.factions[r.holder].alive]
    lost = [r for r in sim.relics if r.found and not r.holder]
    if held:
        relic = rng.choice(held)
    elif lost:
        relic = rng.choice(lost)
    else:
        relic = rng.choice(sim.relics)
        relic.found, relic.region = True, rng.choice(sorted(data.regions))
    ally = sim.factions[relic.holder] if relic.holder else alive[0]
    enemy = min((f for f in alive if f is not ally),
                key=lambda f: (sim.relations.get(_pair(f.id, ally.id), 0), f.id))
    start = start or data.rules["world"]["start_region"]
    near = sorted(r for r in [start, *sim.neighbors(start)] if r != relic.region)
    region = ally.home if relic.holder else relic.region      # phe giữ cổ vật cất nó ở vùng gốc
    return Story(relic.name, region, relic.holder, rng.choice(data.history["clues"]),
                 rng.choice(near), ally.id, enemy.id)


class HistoryBuilder:
    """Sinh lịch sử từng năm để màn hình vẽ lại (kiểu Dwarf Fortress lúc tạo thế giới):

        b = HistoryBuilder(data, seed, years)
        for year in b.steps(): ...vẽ b.sim...
        history = b.finish(start_region)
    """

    def __init__(self, data: GameData, seed: int, years: int):
        h = data.history
        self.data = data
        self.seed = seed
        self.years = max(h["min_years"], min(h["max_years"], years))
        self.sim = _Sim(data, seed, self.years)
        self._steps = self.sim.steps()
        self.done = False

    def steps(self):
        for year in self._steps:
            yield year
        self.done = True

    def finish(self, start: str | None = None) -> History:
        """Chạy nốt những năm còn lại (nếu có), dựng cốt truyện quanh vùng bắt đầu `start`."""
        for _ in self.steps():
            pass
        sim = self.sim
        story = make_story(self.data, sim, start)
        return History(self.years, sim.factions, sim.relations, sim.wars, sim.events, sim.relics, story, sim.famous)


def generate_history(data: GameData, seed: int, years: int, start: str | None = None) -> History:
    """Mô phỏng lịch sử từ năm 0 tới năm thứ `years`. `start`: vùng bắt đầu
    (manh mối đầu tiên của cốt truyện nằm gần đó)."""
    return HistoryBuilder(data, seed, years).finish(start)


def initial_reputation(data: GameData, history: History) -> dict[str, int]:
    """Cảm tình ban đầu của các phe với người chơi, theo kiểu phe."""
    kinds = {k["id"]: k for k in data.history["faction_kinds"]}
    return {fid: kinds[f.kind]["attitude"] for fid, f in history.factions.items()}


def story_problems(data: GameData, history: History) -> list[str]:
    """Kiểm tra cốt truyện dùng được: hai phe khác nhau còn sống, vùng tồn tại."""
    s = history.story
    p = []
    for fid in (s.ally, s.enemy):
        if fid not in history.factions or (not history.factions[fid].alive and s.step != "ended"):
            p.append(f"phe '{fid}' không còn sống")
    if s.ally == s.enemy:
        p.append("hai phe của cốt truyện trùng nhau")
    for rid in (s.relic_region, s.clue_region):
        if rid not in data.regions:
            p.append(f"vùng không tồn tại '{rid}'")
    if s.holder and s.holder != s.ally:
        p.append("phe giữ cổ vật phải là phe A")
    return p
