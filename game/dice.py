"""Dice engine theo luật Year Zero Engine (Phần 1).

- Gom xúc xắc d6 thành pool gồm 3 màu:
  vàng (base, từ chỉ số), xanh (skill, từ kỹ năng), đen (gear, từ trang bị).
- Mỗi con 6 là một thành công. Cần ít nhất một con 6 để thành công;
  mỗi con 6 thêm cộng 1 sát thương hoặc hiệu ứng phụ.
- Push: tung lại mọi xúc xắc không ra 1 hoặc 6, chỉ được push một lần.
  Sau khi push, mỗi con 1 trên xúc xắc vàng gây 1 trauma cho chỉ số,
  mỗi con 1 trên xúc xắc đen làm trang bị hỏng một bậc.
  Khi chưa push, con 1 không gây hậu quả gì (luật gốc YZE).

Mọi hàm random nhận `rng` từ bên ngoài (vd. `random.Random(seed)`),
để test lặp lại được kết quả.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

SUCCESS_FACE = 6
BANE_FACE = 1
DIE_FACES = 6


class DiceRng(Protocol):
    """Bất kỳ đối tượng nào có `randint(a, b)` như `random.Random`."""

    def randint(self, a: int, b: int) -> int: ...


class PushError(Exception):
    """Push khi kết quả đã được push rồi."""


@dataclass(frozen=True)
class DicePool:
    """Số xúc xắc mỗi màu trước khi tung."""

    base: int = 0
    skill: int = 0
    gear: int = 0

    def __post_init__(self) -> None:
        for name in ("base", "skill", "gear"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} phải là số nguyên, nhận {value!r}")
            if value < 0:
                raise ValueError(f"{name} không được âm, nhận {value}")

    @property
    def size(self) -> int:
        return self.base + self.skill + self.gear


Dice = tuple[int, ...]


def _count(dice: Dice, face: int) -> int:
    return sum(1 for d in dice if d == face)


@dataclass(frozen=True)
class RollResult:
    """Kết quả một lần tung (hoặc sau khi push)."""

    base: Dice
    skill: Dice
    gear: Dice
    pushed: bool = False

    @property
    def all_dice(self) -> Dice:
        return self.base + self.skill + self.gear

    @property
    def successes(self) -> int:
        return _count(self.all_dice, SUCCESS_FACE)

    @property
    def success(self) -> bool:
        return self.successes >= 1

    @property
    def extra_successes(self) -> int:
        """Số con 6 vượt quá con đầu tiên, dùng cộng sát thương."""
        return max(0, self.successes - 1)

    @property
    def base_banes(self) -> int:
        return _count(self.base, BANE_FACE)

    @property
    def gear_banes(self) -> int:
        return _count(self.gear, BANE_FACE)

    @property
    def trauma(self) -> int:
        """Số trauma gây cho chỉ số; chỉ tính khi đã push."""
        return self.base_banes if self.pushed else 0

    @property
    def gear_damage(self) -> int:
        """Số bậc trang bị bị hỏng; chỉ tính khi đã push."""
        return self.gear_banes if self.pushed else 0

    @property
    def can_push(self) -> bool:
        return not self.pushed

    @property
    def rerollable(self) -> int:
        """Số xúc xắc sẽ được tung lại nếu push."""
        return sum(1 for d in self.all_dice if d not in (BANE_FACE, SUCCESS_FACE))


def _roll_dice(count: int, rng: DiceRng) -> Dice:
    return tuple(rng.randint(1, DIE_FACES) for _ in range(count))


def roll(pool: DicePool, rng: DiceRng) -> RollResult:
    """Tung pool. Thứ tự gọi rng: vàng, rồi xanh, rồi đen."""
    return RollResult(
        base=_roll_dice(pool.base, rng),
        skill=_roll_dice(pool.skill, rng),
        gear=_roll_dice(pool.gear, rng),
    )


def _reroll(dice: Dice, rng: DiceRng) -> Dice:
    return tuple(
        d if d in (BANE_FACE, SUCCESS_FACE) else rng.randint(1, DIE_FACES) for d in dice
    )


def push(result: RollResult, rng: DiceRng) -> RollResult:
    """Tung lại mọi xúc xắc không ra 1 hoặc 6. Chỉ được push một lần."""
    if result.pushed:
        raise PushError("Kết quả này đã được push, không thể push lần nữa")
    return RollResult(
        base=_reroll(result.base, rng),
        skill=_reroll(result.skill, rng),
        gear=_reroll(result.gear, rng),
        pushed=True,
    )


@dataclass(frozen=True)
class OpposedResult:
    """Kết quả đối kháng. Hòa thì bên phòng thủ thắng."""

    attacker: RollResult
    defender: RollResult

    @property
    def net_successes(self) -> int:
        return self.attacker.successes - self.defender.successes

    @property
    def attacker_wins(self) -> bool:
        return self.net_successes > 0


def resolve_opposed(attacker: RollResult, defender: RollResult) -> OpposedResult:
    """So hai kết quả đã tung (mỗi bên có thể đã push trước khi so)."""
    return OpposedResult(attacker=attacker, defender=defender)


def opposed(attacker: DicePool, defender: DicePool, rng: DiceRng) -> OpposedResult:
    """Tung cả hai bên rồi so, không push. Bên tấn công tung trước."""
    return resolve_opposed(roll(attacker, rng), roll(defender, rng))


def success_chance(dice_count: int) -> float:
    """Xác suất có ít nhất một con 6 khi tung `dice_count` xúc xắc."""
    if dice_count < 0:
        raise ValueError("dice_count không được âm")
    return 1 - ((DIE_FACES - 1) / DIE_FACES) ** dice_count
