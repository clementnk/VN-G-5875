"""Vật phẩm và trạng thái (Phần 7).

Vật phẩm dùng được nằm trong data/items.json, chia 4 loại:
- `medicine`: hồi máu, Resolve, trauma, cai nghiện. Món có `skill` (vd. băng
  gạc, skill "heal") tung kỹ năng đó khi dùng: mỗi con 6 hồi thêm
  `heal_bonus_per_success` máu.
- `radmed`: giảm điểm lam chướng ngay, hoặc chặn một phần lam chướng trong vài lượt.
- `chem`: cộng xúc xắc/chỉ số trong vài lượt, mỗi lần dùng có xác suất nghiện
  (`addiction.chance`). Đã nghiện mà `withdrawal_after` lượt không dùng thì bị
  hội chứng cai (trạng thái phạt chỉ số, không hết hạn) cho tới khi dùng lại
  chem đó hoặc uống thuốc cai (`cure_addiction`).
- `collectible`: cộng vĩnh viễn kỹ năng/chỉ số (tới mức trần trong rules), mỗi
  món chỉ có tác dụng một lần.
- `material`: nguyên liệu chế tạo (có `traits`), không dùng trực tiếp được.

Món tự chế (crafting.py) có định nghĩa cùng dạng nhưng không nằm trong
data/items.json; `use_item` nhận thẳng định nghĩa đó (dict) thay cho id.

Trạng thái (`Status`) là một bộ cộng/trừ theo khoá:
  "attribute:<id>", "skill:<id>", "armor" (xúc xắc giáp), "rad_resist" (% chặn xạ).
Cộng dồn: hai trạng thái khác tên thì cộng dồn, nhưng tổng phần CỘNG của mỗi
khoá không vượt `status_bonus_cap` (phần trừ không giới hạn; rad_resist tối
đa 100). Dùng lại đúng món đang có hiệu lực thì chỉ làm mới thời hạn, không
cộng đôi. Thời hạn tính theo lượt của người chơi (`tick_statuses`).

Logic thuần, không in ra màn hình; RNG truyền từ ngoài vào.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from game.data import GameData
from game.dice import roll

if TYPE_CHECKING:
    from game.character import Character

RAD_RESIST = "rad_resist"
ARMOR = "armor"


@dataclass(frozen=True)
class Supply:
    """Một loại vật phẩm dùng được (bất biến, dùng làm khoá đếm số lượng)."""
    id: str
    name: str
    kind: str

    @classmethod
    def from_data(cls, data: GameData, item_id: str) -> "Supply":
        return cls.from_def(data.items[item_id])

    @classmethod
    def from_def(cls, d: dict) -> "Supply":
        return cls(d["id"], d["name"], d["kind"])


@dataclass
class Status:
    id: str                       # thường là id vật phẩm; hội chứng cai: "withdrawal:<id>"
    name: str
    modifiers: dict[str, int]
    turns_left: int | None        # None = không tự hết hạn
    harmful: bool = False


@dataclass
class Addiction:
    item_id: str
    info: dict                    # mục "addiction" của vật phẩm (tên cơn cai, độ trễ, phạt)
    item_name: str = ""
    turns_since_dose: int = 0


@dataclass
class UseOutcome:
    used: bool                    # False: không dùng được, món vẫn còn trong túi
    messages: list[str] = field(default_factory=list)
    rads_removed: int = 0         # GameState trừ vào điểm lam chướng (giữ điểm lam chướng ở GameState)
    addicted: bool = False
    keep: bool = False            # True: dùng xong món vẫn còn (đồ thời trước chiến tranh)


# --- cộng/trừ từ trạng thái ---------------------------------------------------

def take(supplies, item_id: str, n: int = 1) -> None:
    """Bớt `n` món khỏi túi (Counter id -> số lượng); hết thì xoá khỏi túi."""
    supplies[item_id] -= n
    if supplies[item_id] <= 0:
        del supplies[item_id]


def status_modifier(data: GameData, statuses: list[Status], key: str) -> int:
    """Tổng cộng/trừ của khoá `key` từ mọi trạng thái, áp trần cộng dồn."""
    plus = sum(v for s in statuses for k, v in s.modifiers.items() if k == key and v > 0)
    minus = sum(v for s in statuses for k, v in s.modifiers.items() if k == key and v < 0)
    if key == RAD_RESIST:
        return max(0, min(100, plus + minus))
    return min(plus, data.rules["items"]["status_bonus_cap"]) + minus


def add_status(statuses: list[Status], new: Status) -> None:
    """Thêm trạng thái; trùng id thì chỉ làm mới thời hạn (lấy hạn dài hơn)."""
    for s in statuses:
        if s.id == new.id:
            if s.turns_left is not None and (new.turns_left is None or new.turns_left > s.turns_left):
                s.turns_left = new.turns_left
            return
    statuses.append(new)


def tick_statuses(c: "Character") -> list[str]:
    """Qua một lượt: trạng thái giảm hạn, nghiện tích thời gian. Trả về tin nhắn."""
    msgs = []
    for s in c.statuses:
        if s.turns_left is not None:
            s.turns_left -= 1
    for s in [s for s in c.statuses if s.turns_left is not None and s.turns_left <= 0]:
        c.statuses.remove(s)
        msgs.append(f"Hết tác dụng: {s.name}.")
    for a in c.addictions.values():
        a.turns_since_dose += 1
        info = a.info
        wid = withdrawal_id(a.item_id)
        if a.turns_since_dose >= info["withdrawal_after"] and not any(s.id == wid for s in c.statuses):
            c.statuses.append(Status(wid, info["name"], dict(info["modifiers"]), None, harmful=True))
            msgs.append(f"{info['name']}: người bạn run rẩy, bứt rứt.")
    return msgs


def withdrawal_id(item_id: str) -> str:
    return f"withdrawal:{item_id}"


# --- dùng vật phẩm ----------------------------------------------------------------

def _heal_trauma(c: "Character", amount: int) -> int:
    """Hồi `amount` điểm trauma, ưu tiên chỉ số đang bị nặng nhất."""
    healed = 0
    for _ in range(amount):
        worst = max(c.trauma, key=lambda a: c.trauma[a])
        if c.trauma[worst] == 0:
            break
        healed += c.recover_trauma(worst, 1)
    return healed


def _permanent(c: "Character", target: str, value: int) -> int:
    """Cộng vĩnh viễn, không vượt trần. Trả về phần thực cộng."""
    kind, key = target.split(":")
    caps = c.data.rules["items"]
    if kind == "skill":
        room = caps["permanent_skill_max"] - c.skills.get(key, 0)
        gained = max(0, min(value, room))
        if gained:
            c.skills[key] = c.skills.get(key, 0) + gained
        return gained
    room = caps["permanent_attribute_max"] - c.attributes[key]
    gained = max(0, min(value, room))
    if gained:
        old_hmax, old_rmax = c.health_max, c.resolve_max
        c.attributes[key] += gained
        c.health += c.health_max - old_hmax       # thanh tối đa tăng thì phần tăng được cộng luôn
        c.resolve += c.resolve_max - old_rmax
    return gained


def _target_name(data: GameData, target: str) -> str:
    kind, key = target.split(":")
    if kind == "skill":
        return data.skills[key]["name"]
    return {"strength": "STR", "agility": "AGI", "wits": "WITS", "empathy": "EMP"}.get(key, key)


def use_item(c: "Character", item: str | dict, rng: random.Random, rads: int = 0, help: int = 0) -> UseOutcome:
    """Dùng một món lên nhân vật `c`. `item` là id trong items.json hoặc định nghĩa
    của món tự chế. `rads` là điểm lam chướng hiện có (để biết giảm được bao nhiêu)."""
    data = c.data
    item = data.items[item] if isinstance(item, str) else item
    item_id = item["id"]
    out = UseOutcome(used=True)
    if item["kind"] == "material":
        return UseOutcome(used=False, messages=[f"{item['name']} là nguyên liệu, dùng ở bảng chế tạo."])
    if item["kind"] == "ritual":
        return UseOutcome(used=False, messages=[f"{item['name']} dùng để trừ tà: tới khu có vong lúc đêm xuống, bấm Làm lễ trừ tà."])
    if item["kind"] == "quest":
        return UseOutcome(used=False, messages=[f"{item['name']} là đồ nhiệm vụ, cứ giữ trong túi."])

    if item["kind"] == "prewar" and item_id in c.collected:
        return UseOutcome(used=False, messages=[f"Bạn ngắm lại {item['name']}. Ký ức về thế giới cũ đã nhạt."])
    if item["kind"] == "prewar":
        out.keep = True

    if item["kind"] == "collectible" and item_id in c.collected:
        return UseOutcome(used=False, messages=[f"Bạn đã đọc {item['name']} rồi, không học thêm được gì."])

    bonus = 0
    if "skill" in item:
        sixes = roll(c.pool(item["skill"], modifier=help), rng).successes   # đồng đội giúp: +xúc xắc
        bonus = sixes * data.rules["items"]["heal_bonus_per_success"]

    for eff in item["effects"]:
        t = eff["type"]
        if t in ("lose_resolve", "gain_rads") and c.has_special("eat_anything"):
            continue                          # mutation Dạ dày sắt: không sao cả
        if t == "heal_health":
            got = c.restore_health(eff["amount"] + bonus + c.perk("heal_bonus"))
            out.messages.append(f"Hồi {got} máu." if got else "Máu đã đầy.")
        elif t == "heal_resolve":
            got = c.restore_resolve(eff["amount"])
            out.messages.append(f"Hồi {got} Resolve." if got else "Tinh thần đã vững.")
        elif t == "lose_resolve":
            lost = min(eff["amount"], max(0, c.resolve - 1))   # không tự làm mình Broken
            c.resolve -= lost
            if lost:
                out.messages.append(f"Mất {lost} Resolve.")
        elif t == "heal_trauma":
            got = _heal_trauma(c, eff["amount"])
            if got:
                out.messages.append(f"Hồi {got} trauma.")
        elif t == "reduce_rads":
            out.rads_removed = min(eff["amount"], rads)
            out.messages.append(f"Giảm {out.rads_removed} điểm lam chướng.")
        elif t == "gain_rads":            # món tự chế có nguyên liệu nhiễm lam chướng
            out.rads_removed -= eff["amount"]
            out.messages.append(f"Nhiễm thêm {eff['amount']} điểm lam chướng.")
        elif t == "status":
            add_status(c.statuses, Status(item_id, eff["name"], dict(eff["modifiers"]), eff["turns"]))
            out.messages.append(f"{eff['name']} ({eff['turns']} lượt).")
        elif t == "cure_addiction":
            if c.addictions:
                c.addictions.clear()
                c.statuses = [s for s in c.statuses if not s.id.startswith("withdrawal:")]
                out.messages.append("Cơn nghiện dịu hẳn.")
            else:
                out.messages.append("Bạn không nghiện gì cả.")
        elif t == "permanent":
            got = _permanent(c, eff["target"], eff["value"])
            name = _target_name(data, eff["target"])
            out.messages.append(f"{name} +{got} vĩnh viễn." if got else f"{name} đã ở mức cao nhất.")

    if item["kind"] in ("collectible", "prewar"):
        c.collected.add(item_id)

    addiction = item.get("addiction")
    if addiction:
        if item_id in c.addictions:
            c.addictions[item_id].turns_since_dose = 0
            wid = withdrawal_id(item_id)
            if any(s.id == wid for s in c.statuses):
                c.statuses = [s for s in c.statuses if s.id != wid]
                out.messages.append("Cơn thèm tạm lắng.")
        elif rng.random() < addiction["chance"] * (100 - min(100, c.perk("addiction_resist"))) / 100:
            c.addictions[item_id] = Addiction(item_id, addiction, item["name"])
            out.addicted = True
            out.messages.append(f"Bạn bắt đầu nghiện {item['name']}.")
    return out
