"""Trang bị: vũ khí và giáp (Phần 3).

Mỗi món có một "bậc" (rating) giảm dần khi hỏng:
- Vũ khí: bậc là Gear Bonus, tức số xúc xắc đen cộng khi tấn công.
- Giáp: bậc là Armor Value, tức số xúc xắc đen tung khi bị đánh.

Bậc về 0 (từ trên 0) thì món đồ hỏng hẳn, không dùng được cho tới khi sửa.
Món có bậc gốc bằng 0 (vd. tay không) không bao giờ hỏng.
Sửa bằng kỹ năng Tech: mỗi con 6 hồi 1 bậc, tối đa bằng bậc gốc.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from game.data import GameData
from game.dice import RollResult

REPAIR_SKILL = "tech"


class GearError(ValueError):
    """Thao tác sai với trang bị (id không tồn tại, số bậc âm...)."""


@dataclass(kw_only=True)
class GearItem:
    id: str
    name: str
    max_rating: int
    rating: int = -1  # -1 nghĩa là lấy bằng max_rating
    broken: bool = False

    def __post_init__(self) -> None:
        if self.rating == -1:
            self.rating = self.max_rating
        if not 0 <= self.rating <= self.max_rating:
            raise GearError(f"{self.id}: rating {self.rating} ngoài [0, {self.max_rating}]")

    @property
    def usable(self) -> bool:
        return not self.broken

    @property
    def needs_repair(self) -> bool:
        return self.rating < self.max_rating

    def degrade(self, steps: int) -> int:
        """Giảm `steps` bậc. Trả về số bậc thực sự mất."""
        if steps < 0:
            raise GearError("Số bậc hỏng không được âm")
        if self.max_rating == 0 or steps == 0:
            return 0
        lost = min(steps, self.rating)
        self.rating -= lost
        if self.rating == 0:
            self.broken = True
        return lost

    def restore(self, steps: int) -> int:
        """Hồi `steps` bậc, tối đa bằng bậc gốc. Trả về số bậc thực sự hồi."""
        if steps < 0:
            raise GearError("Số bậc hồi không được âm")
        gained = min(steps, self.max_rating - self.rating)
        self.rating += gained
        if self.rating > 0:
            self.broken = False
        return gained


@dataclass(kw_only=True)
class Weapon(GearItem):
    category: str
    skill: str
    damage: int
    range: str
    special: tuple[str, ...] = field(default_factory=tuple)
    wound_type: str = ""        # loại vết thương gây ra (wounds.py); rỗng = theo nhóm vũ khí
    ammo: str = ""              # id đạn (vật phẩm loại ammo); "self" = vật ném dùng một lần; "" = không cần đạn

    def __setstate__(self, state: dict) -> None:
        """Ván lưu cũ (trước khi có đạn): vũ khí chưa có trường ammo."""
        self.__dict__.update(state)
        self.__dict__.setdefault("ammo", "")

    @property
    def gear_bonus(self) -> int:
        return self.rating

    @classmethod
    def from_data(cls, data: GameData, weapon_id: str) -> "Weapon":
        try:
            w = data.weapons[weapon_id]
        except KeyError:
            raise GearError(f"Không có vũ khí '{weapon_id}'") from None
        return cls(
            id=w["id"],
            name=w["name"],
            max_rating=w["gear_bonus"],
            category=w["category"],
            skill=w["skill"],
            damage=w["damage"],
            range=w["range"],
            special=tuple(w["special"]),
            wound_type=w.get("wound_type", ""),
            ammo=w.get("ammo", ""),
        )


@dataclass(kw_only=True)
class Armor(GearItem):
    """Giáp mặc (slot 'body') hoặc khiên (slot 'shield')."""

    agility_penalty: int = 0
    slot: str = "body"
    covers: tuple[str, ...] = ()    # bộ phận được bao bọc: head, torso, arm, leg (wounds.py)

    @property
    def armor_value(self) -> int:
        return self.rating

    @classmethod
    def from_data(cls, data: GameData, armor_id: str) -> "Armor":
        try:
            a = data.armor[armor_id]
        except KeyError:
            raise GearError(f"Không có giáp '{armor_id}'") from None
        return cls(
            id=a["id"],
            name=a["name"],
            max_rating=a["armor_value"],
            agility_penalty=a["agility_penalty"],
            slot=a["slot"],
            covers=tuple(a.get("covers", ())),
        )


def repair_amount(result: RollResult) -> int:
    """Số bậc hồi được từ một lần tung Tech: mỗi con 6 hồi 1 bậc."""
    return result.successes


def apply_repair(item: GearItem, result: RollResult) -> int:
    """Áp kết quả tung Tech lên món đồ. Trả về số bậc thực sự hồi."""
    return item.restore(repair_amount(result))
