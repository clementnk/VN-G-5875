"""Nhiệm vụ lặp lại (Phần 9, phần "làm trước").

Nhận qua đài phát thanh (phím r). Mỗi ngày đài phát `offers` nhiệm vụ mới,
sinh từ 4 khuôn trong data/quests.json, điền địa điểm và kẻ địch ngẫu nhiên:

- `fetch` (tìm đồ): một món đồ nhiệm vụ nằm ở một điểm trong vùng đích. Nhặt
  được là xong.
- `kill` (tiêu diệt): một nhóm `count` kẻ địch lấy từ bảng gặp gỡ của vùng
  đích, đứng quanh một điểm. Hạ đủ số là xong.
- `defend` (bảo vệ): tới một điểm trong vùng đích và đứng trong bán kính
  `radius` đủ `turns` lượt (ra khỏi vòng thì đồng hồ dừng). Kẻ địch kéo tới
  hai đợt: lúc bắt đầu và giữa chừng.
- `escort` (hộ tống): một người đi theo bạn từ vùng đang đứng sang vùng kề
  bên `dest`. Kẻ địch có thể đánh họ; họ gục thì nhiệm vụ thất bại.

Điểm nhiệm vụ (`anchor`) chỉ được chọn khi vùng đích đã sinh bản đồ (lúc bạn
tới đó), bằng RNG riêng của nhiệm vụ, nên vẫn lặp lại được theo seed.
Phần thưởng: quan tiền, XP, và một lần tung bảng loot (nguy hiểm >= 3 thì dùng
bảng hiếm). `quest_problems` kiểm tra một nhiệm vụ có hợp lệ không.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

from game import regions
from game.data import GameData
from game.loot import weighted_choice
from game.overworld import World, encounter_entries

RARE_LOOT = "cache_rare"
RARE_DANGER = 3


@dataclass
class Quest:
    id: str
    template: str
    title: str
    text: str
    region: str                      # vùng đích (hộ tống: vùng xuất phát)
    reward_scrap: int
    reward_xp: int
    reward_loot: str
    enemy: str = ""                  # kill / defend
    count: int = 0                   # kill: số cần hạ
    waves: list[list[str]] = field(default_factory=list)   # defend: 2 đợt kẻ địch
    turns: int = 0                   # defend: số lượt cần giữ
    radius: int = 0
    object_name: str = ""            # fetch
    person: str = ""                 # escort
    dest: str = ""                   # escort: vùng đích
    anchor: tuple[int, int] | None = None
    progress: int = 0
    started: bool = False            # defend: đã tới vị trí
    wave: int = 0                    # defend: số đợt kẻ địch đã kéo tới
    faction: str = ""                # phe giao nhiệm vụ (rỗng: tin tự do trên đài)
    story: bool = False              # bước của cốt truyện chính
    guards: list[str] = field(default_factory=list)          # fetch: kẻ canh giữ món đồ
    enemy_faction: str = ""          # phe của kẻ địch sinh ra cho nhiệm vụ
    wave_factions: list[str] = field(default_factory=list)   # defend: phe của từng đợt
    enemy_name: str = ""             # kill: tên riêng của mục tiêu (vd. thủ lĩnh)
    warned: bool = False             # defend: đã nhắc khi rời vị trí
    status: str = "offered"          # offered / active / done / failed
    case: object = None              # investigate: vụ án (game/cases.py)
    exile: str = ""                  # id thủ lĩnh lưu lạc nhờ việc này (politics.py)
    stage: int = 0                   # bước thứ mấy của chiến dịch khôi phục
    giver: str = ""                  # quán rượu đăng tin (tavern.py)
    squad: str = ""                  # săn / truy nã: id nhóm A-life có thật
    item: str = ""                   # giao hàng: id vật phẩm (số lượng ở `count`)
    case_ref: str = ""               # tin thật gốc: người mất tích / hàng bị cướp (alife.Missing/Lost)

    @property
    def item_id(self) -> str:
        return f"quest_{self.id}"

    @property
    def target_region(self) -> str:
        return self.dest if self.template == "escort" else self.region

    def progress_text(self) -> str:
        if self.template == "kill":
            return f"đã hạ {self.progress}/{self.count}"
        if self.template == "defend":
            return f"đã giữ {self.progress}/{self.turns} lượt" if self.started else "chưa tới vị trí"
        if self.template == "fetch":
            return "chưa tìm thấy"
        if self.template == "rescue":
            return "chưa tìm thấy người"
        if self.template == "hunt":
            return f"đã hạ {self.progress}/{self.count}"
        if self.template == "bounty":
            return "chưa hạ được"
        if self.template == "deliver":
            return f"có {self.progress}/{self.count}, đưa nhân viên quán"
        if self.template == "investigate" and self.case is not None:
            c = self.case
            what = "dấu hiệu" if c.kind == "spirit" else "manh mối"
            done = f"{what} {c.found}/{len(c.clues)}"
            if c.found == len(c.clues):
                done += ", mở hồ sơ điều tra" if c.kind == "real" else ", chế đồ trừ tà rồi tới đó lúc đêm"
            return done
        return "đang đi"


def make_quest(data: GameData, qid: str, template: str, region: str, tpl: dict, rng: random.Random,
               reward_region: str | None = None, **fields) -> Quest:
    """Nhiệm vụ trống chữ với phần thưởng tính theo khuôn `tpl` (`scrap`, `xp`) và độ nguy hiểm
    của vùng thưởng (mặc định là vùng đích): dùng chung cho đài, quán rượu, thủ lĩnh lưu lạc."""
    target = data.regions[reward_region or region]
    scrap = rng.randint(*tpl["scrap"]) + 2 * target["danger"]
    xp = tpl["xp"] + 2 * target["danger"]
    loot = RARE_LOOT if target["danger"] >= RARE_DANGER else target["loot"]
    return Quest(qid, template, "", "", region, scrap, xp, loot, **fields)


def _fill(text: str, **kw) -> str:
    return text.format(**kw)


def generate_quest(data: GameData, world: World, origin: str, rng: random.Random, qid: str) -> Quest:
    """Sinh một nhiệm vụ cho người đang đứng ở vùng `origin`."""
    q_data = data.quests
    tpl = weighted_choice(q_data["templates"], rng)
    here = data.regions[origin]
    near = sorted(r for r, d in data.regions.items() if regions.distance(data, here, d) <= q_data["search_radius"])
    if tpl["id"] == "escort":
        options = sorted(r["id"] for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx or dy)
                         for r in [world.neighbor(origin, dx, dy)] if r)
        dest = rng.choice(options)
        region = origin
    else:
        region = rng.choice(near)
        dest = ""
    reg = data.regions[region]
    q = make_quest(data, qid, tpl["id"], region, tpl, rng, reward_region=dest or region)
    names = {"region": reg["name"]}
    if tpl["id"] == "fetch":
        q.object_name = rng.choice(tpl["objects"])
        names["object"] = q.object_name
    elif tpl["id"] == "kill":
        entries = [e for e in encounter_entries(data, reg["encounters"], "day")]
        entry = weighted_choice(entries, rng)
        q.enemy = entry["group"][0]["enemy"]
        enemy = data.enemies[q.enemy]
        q.count = 1 if enemy["threat"] >= 4 else rng.randint(*tpl["count"])
        names |= {"enemy": enemy["name"].lower(), "count": q.count}
    elif tpl["id"] == "defend":
        q.object_name = rng.choice(tpl["places"])
        q.turns = rng.randint(*tpl["turns"])
        q.radius = tpl["radius"]
        entries = encounter_entries(data, reg["encounters"], "day")
        for _ in range(2):
            entry = weighted_choice(entries, rng)
            wave = []
            for m in entry["group"]:
                wave += [m["enemy"]] * rng.randint(*m["count"])
            q.waves.append(wave)
        names |= {"place": q.object_name, "turns": q.turns}
    elif tpl["id"] == "investigate":
        from game.cases import generate_case
        q.case, title, text = generate_case(data, rng, reg["name"])
        q.object_name = q.case.place
        q.title, q.text = title[:1].upper() + title[1:], text
        return q
    else:
        q.person = rng.choice(tpl["people"])
        q.dest = dest
        names |= {"person": q.person, "person_cap": q.person[:1].upper() + q.person[1:],
                  "dest": data.regions[dest]["name"]}
    title = _fill(tpl["title"], **names)
    q.title = title[:1].upper() + title[1:]
    q.text = _fill(tpl["text"], **names)
    return q


def quest_problems(data: GameData, world: World, q: Quest) -> list[str]:
    """Các lỗi của một nhiệm vụ (rỗng = hợp lệ)."""
    p = []
    if q.template not in {t["id"] for t in data.quests["templates"]}:
        p.append(f"khuôn không tồn tại '{q.template}'")
    if q.region not in data.regions:
        p.append(f"vùng không tồn tại '{q.region}'")
    if re.search(r"[{}]", q.title + q.text) or not q.title or not q.text:
        p.append("chữ chưa điền hết chỗ trống")
    if q.reward_scrap <= 0 or q.reward_xp <= 0 or q.reward_loot not in data.loot_tables:
        p.append("phần thưởng sai")
    if q.template in ("kill", "defend"):
        table = data.regions[q.region]["encounters"] if q.region in data.regions else ""
        allowed = {m["enemy"] for e in data.encounters.get(table, {"entries": []})["entries"] for m in e["group"]}
        enemies = [q.enemy] if q.template == "kill" else [e for w in q.waves for e in w]
        if not enemies or any(e not in data.enemies or e not in allowed for e in enemies):
            p.append("kẻ địch không thuộc vùng")
    if q.template == "kill" and q.count < 1:
        p.append("số cần hạ phải >= 1")
    if q.template == "defend" and (q.turns < 1 or q.radius < 1 or len(q.waves) != 2):
        p.append("thông số bảo vệ sai")
    if q.template == "investigate" and (q.case is None or len(q.case.clues) != data.cases["clues_per_case"]):
        p.append("thiếu vụ án")
    if q.template == "fetch" and not q.object_name:
        p.append("thiếu tên đồ cần tìm")
    if q.template == "escort":
        if not q.person or q.dest not in data.regions or q.dest == q.region:
            p.append("thông số hộ tống sai")
        elif q.region in data.regions and regions.distance(data, q.region, q.dest) != 1:
            p.append("vùng đến phải kề vùng đi")
    return p
