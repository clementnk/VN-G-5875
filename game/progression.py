"""Tiến triển (Phần 8): kinh nghiệm, lên cấp, điểm chỉ số/kỹ năng, bảng talent.

Không có thiên bẩm ngẫu nhiên khi lên cấp. Thay vào đó:

- XP: hạ kẻ địch (`threat` x `xp_per_threat`), tới vùng mới, chế tạo
  (rules.json mục `progression`). `level_xp` là tổng XP cần cho cấp 1, 2, 3...;
  qua hết bảng thì mỗi cấp cần thêm `xp_after_table`.
- Mỗi lần lên cấp được cộng điểm (tiêu ở bảng nhân vật, phím @):
  - `attribute_points_per_level` điểm chỉ số: +1 STR/AGI/WITS/EMP, tới trần
    `items.permanent_attribute_max`.
  - `skill_points_per_level` điểm kỹ năng: +1 một kỹ năng, tới trần
    `items.permanent_skill_max`.
  - `talent_points_per_level` điểm talent: mở hoặc nâng bậc một talent.
  Nhân vật mới có sẵn `start_talent_points` điểm talent.
- Bảng talent (data/talents.json), kiểu Fallout 4 nhưng nội dung riêng: mỗi
  talent gắn với một chỉ số và cần chỉ số đó >= `requires`; mỗi talent có
  nhiều bậc, bậc thứ n cần cấp nhân vật >= `ranks[n].level`. Hiệu ứng các bậc
  cộng dồn:
  - `modifier`: cộng vĩnh viễn vào kỹ năng/chỉ số/giáp/rad_resist (không tính
    vào trần cộng dồn của chem).
  - `perk`: móc vào hệ thống khác (heal_bonus, craft_dice, speed, fov_night,
    eat_anything, hold_breath, rad_heal...), đọc bằng `Character.perk()`.

Mọi thao tác là tất định (không có RNG).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from game.data import GameData

if TYPE_CHECKING:
    from game.character import Character

ATTR_SHORT = {"strength": "STR", "agility": "AGI", "wits": "WITS", "empathy": "EMP"}


class ProgressError(ValueError):
    """Tiêu điểm sai luật (không đủ điểm, chạm trần, chưa đủ điều kiện)."""


def xp_for_level(data: GameData, level: int) -> int:
    """Tổng XP cần để đạt `level` (cấp 1 = 0 XP)."""
    rules = data.rules["progression"]
    table = rules["level_xp"]
    if level <= len(table):
        return table[max(1, level) - 1]
    return table[-1] + (level - len(table)) * rules["xp_after_table"]


def level_for_xp(data: GameData, xp: int) -> int:
    level = 1
    while xp >= xp_for_level(data, level + 1):
        level += 1
    return level


# --- lên cấp ---------------------------------------------------------------------

def level_up(c: "Character") -> str:
    r = c.data.rules["progression"]
    c.level += 1
    c.attribute_points += r["attribute_points_per_level"]
    c.skill_points += r["skill_points_per_level"]
    c.talent_points += r["talent_points_per_level"]
    gains = []
    if r["attribute_points_per_level"]:
        gains.append(f"+{r['attribute_points_per_level']} điểm chỉ số")
    if r["skill_points_per_level"]:
        gains.append(f"+{r['skill_points_per_level']} điểm kỹ năng")
    if r["talent_points_per_level"]:
        gains.append(f"+{r['talent_points_per_level']} điểm talent")
    return f"LÊN CẤP {c.level}! " + ", ".join(gains) + ". Dùng điểm ở màn Nhân vật."


def gain_xp(c: "Character", amount: int) -> list[str]:
    """Cộng XP, lên bao nhiêu cấp cũng được trong một lần. Trả về tin nhắn."""
    if amount <= 0:
        return []
    c.xp += amount
    msgs = []
    while level_for_xp(c.data, c.xp) > c.level:
        msgs.append(level_up(c))
    return msgs


def unspent(c: "Character") -> int:
    return c.attribute_points + c.skill_points + c.talent_points


# --- tiêu điểm chỉ số / kỹ năng ------------------------------------------------------

def attribute_block(c: "Character", attr: str) -> str | None:
    """Lý do không cộng được chỉ số `attr`, hoặc None nếu cộng được."""
    if attr not in c.attributes:
        return f"Không có chỉ số '{attr}'"
    if c.attribute_points <= 0:
        return "Hết điểm chỉ số."
    if c.attributes[attr] >= c.data.rules["items"]["permanent_attribute_max"]:
        return f"{ATTR_SHORT.get(attr, attr)} đã ở mức cao nhất."
    return None


def raise_attribute(c: "Character", attr: str) -> str:
    reason = attribute_block(c, attr)
    if reason:
        raise ProgressError(reason)
    old_h, old_r = c.health_max, c.resolve_max
    c.attributes[attr] += 1
    c.attribute_points -= 1
    c.health += c.health_max - old_h        # thanh tối đa tăng thì phần tăng được cộng luôn
    c.resolve += c.resolve_max - old_r
    return f"{ATTR_SHORT.get(attr, attr)} lên {c.attributes[attr]}."


def skill_block(c: "Character", skill: str) -> str | None:
    if skill not in c.data.skills:
        return f"Không có kỹ năng '{skill}'"
    if c.skill_points <= 0:
        return "Hết điểm kỹ năng."
    if c.skills.get(skill, 0) >= c.data.rules["items"]["permanent_skill_max"]:
        return f"{c.data.skills[skill]['name']} đã ở mức cao nhất."
    return None


def raise_skill(c: "Character", skill: str) -> str:
    reason = skill_block(c, skill)
    if reason:
        raise ProgressError(reason)
    c.skills[skill] = c.skills.get(skill, 0) + 1
    c.skill_points -= 1
    return f"{c.data.skills[skill]['name']} lên {c.skills[skill]}."


# --- bảng talent -----------------------------------------------------------------------

def talent_rank(c: "Character", tid: str) -> int:
    return c.talents.get(tid, 0)


def next_rank(c: "Character", tid: str) -> dict | None:
    ranks = c.data.talents[tid]["ranks"]
    r = talent_rank(c, tid)
    return ranks[r] if r < len(ranks) else None


def talent_block(c: "Character", tid: str) -> str | None:
    """Lý do chưa mở/nâng được talent, hoặc None nếu được."""
    if tid not in c.data.talents:
        return f"Không có talent '{tid}'"
    t = c.data.talents[tid]
    nxt = next_rank(c, tid)
    if nxt is None:
        return f"{t['name']} đã đạt bậc cao nhất."
    attr = t["attribute"]
    if c.base_attribute(attr) < t["requires"]:
        return f"Cần {ATTR_SHORT.get(attr, attr)} {t['requires']}."
    if c.level < nxt["level"]:
        return f"Cần cấp {nxt['level']}."
    if c.talent_points <= 0:
        return "Hết điểm talent."
    return None


def unlock_talent(c: "Character", tid: str) -> str:
    """Mở talent hoặc nâng lên bậc kế tiếp. Máu/Resolve tối đa tăng thì phần tăng được cộng luôn."""
    reason = talent_block(c, tid)
    if reason:
        raise ProgressError(reason)
    nxt = next_rank(c, tid)
    old_h, old_r = c.health_max, c.resolve_max
    c.talents[tid] = talent_rank(c, tid) + 1
    c.talent_points -= 1
    c.health += c.health_max - old_h
    c.resolve += c.resolve_max - old_r
    t = c.data.talents[tid]
    return f"{t['name']} bậc {c.talents[tid]}/{len(t['ranks'])}: {nxt['description']}"


def talent_effects(data: GameData, talents: dict[str, int]):
    """Mọi hiệu ứng từ các bậc talent đã mở (các bậc cộng dồn)."""
    for tid, r in talents.items():
        for rank in data.talents[tid]["ranks"][:r]:
            yield from rank["effects"]
