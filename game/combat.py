"""Chiến đấu (Phần 4).

Một đòn tấn công:
1. Kiểm tra tầm: vũ khí cận chiến chỉ đánh ở 'melee'; vũ khí tầm xa đánh được
   tới tầm của nó, bắn ở 'melee' bị trừ xúc xắc (`ranged_in_melee_modifier`).
2. Tung pool tấn công, cộng/trừ theo bộ phận nhắm (`body_parts`).
   Có thể push; hậu quả push (trauma, hỏng vũ khí) áp ngay.
3. Trượt: hết. Trúng mục tiêu đang Broken: kết liễu (chết).
4. Trúng: sát thương = sát thương vũ khí + số 6 thừa + thưởng bộ phận.
   Lần lượt trừ qua các lớp: cover (chỉ với đòn tầm xa) -> khiên -> giáp.
   Mỗi lớp tung xúc xắc, mỗi con 6 chặn 1 sát thương, mỗi con 1 trên
   xúc xắc đen làm lớp đó mất 1 bậc. Sát thương về 0 thì dừng.
   Xuyên giáp (`armor_piercing`) chia số xúc xắc giáp cho `armor_piercing_divisor`.
5. Sát thương còn lại trừ vào Health; trúng tay làm hỏng vũ khí địch 1 bậc,
   trúng chân làm địch không di chuyển được ở lượt kế tiếp.

`Duel` chạy trận 1v1 theo vòng, mỗi vòng xếp lượt ngẫu nhiên; mỗi lượt
được di chuyển một nấc tầm rồi làm một hành động.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from game import wounds as wound_rules
from game.character import Character, CharacterError, Injury
from game.dice import DicePool, DiceRng, RollResult, push, roll
from game.gear import GearItem, Weapon

BANDS = ("melee", "near", "far")
MELEE_CATEGORIES = {"melee", "natural"}
DEFAULT_PART = "torso"

PushDecider = Callable[[RollResult], bool]


class CombatError(ValueError):
    """Hành động chiến đấu không hợp lệ."""


def body_part(character: Character, part_id: str) -> dict:
    for part in character.data.rules["combat"]["body_parts"]:
        if part["id"] == part_id:
            return part
    raise CombatError(f"Không có bộ phận '{part_id}'")


def reach_modifier(character: Character, weapon: Weapon, band: str) -> int | None:
    """None nếu vũ khí không với tới tầm `band`; ngược lại là số xúc xắc cộng/trừ."""
    if band not in BANDS:
        raise CombatError(f"Tầm không hợp lệ '{band}'")
    if weapon.range == "melee":
        return 0 if band == "melee" else None
    if BANDS.index(band) > BANDS.index(weapon.range):
        return None
    if band == "melee":
        return character.data.rules["combat"]["ranged_in_melee_modifier"]
    return 0


def is_ranged(weapon: Weapon) -> bool:
    return weapon.category not in MELEE_CATEGORIES


@dataclass
class DefenseRoll:
    layer: str  # "cover", "shield", "armor"
    result: RollResult
    blocked: int
    degraded: int


@dataclass
class AttackOutcome:
    attacker: Character
    defender: Character
    weapon: Weapon
    part: dict
    band: str
    roll: RollResult
    trauma: int = 0
    weapon_lost: int = 0
    raw_damage: int = 0
    defenses: list[DefenseRoll] = field(default_factory=list)
    damage: int = 0
    injury: Injury | None = None
    wound: object = None          # wounds.Wound để lại ở bộ phận bị trúng (None nếu không)
    location: str = ""            # bộ phận trúng thật sự: head, torso, arm_l...
    killed_outright: bool = False # vết thương chí mạng: chết ngay
    coup_de_grace: bool = False
    effect: str | None = None
    cover_left: int = 0

    @property
    def hit(self) -> bool:
        return self.roll.success


def _decide_push(result: RollResult, push_if_failed: bool | PushDecider) -> bool:
    if callable(push_if_failed):
        return push_if_failed(result)
    return push_if_failed and not result.success


def resolve_attack(
    attacker: Character,
    defender: Character,
    rng: DiceRng,
    *,
    band: str = "melee",
    part: str = DEFAULT_PART,
    cover: int = 0,
    push_if_failed: bool | PushDecider = False,
    weapon: Weapon | None = None,
    help: int = 0,
    wound_rng=None,
) -> AttackOutcome:
    """Giải quyết một đòn tấn công. `push_if_failed` có thể là hàm tự quyết push.
    `wound_rng` (random.Random): có thì đòn trúng người để lại vết thương theo bộ phận
    (wounds.py), dùng bộ sinh số riêng để không xáo trộn xúc xắc; None = không có vết thương."""
    if not attacker.can_act:
        raise CombatError(f"{attacker.name} không thể hành động")
    if defender.dead:
        raise CombatError(f"{defender.name} đã chết")
    rules = attacker.data.rules
    weapon = weapon or attacker.active_weapon()
    modifier = reach_modifier(attacker, weapon, band)
    if modifier is None:
        raise CombatError(f"{weapon.name} không với tới tầm '{band}'")
    bp = body_part(attacker, part)
    try:
        pool = attacker.attack_pool(modifier=modifier + bp["dice_modifier"] + help, weapon=weapon)
    except CharacterError as e:
        raise CombatError(str(e)) from None

    result = roll(pool, rng)
    if result.can_push and _decide_push(result, push_if_failed):
        result = push(result, rng)
    trauma, lost = attacker.apply_roll_consequences(result, weapon.skill, weapon)
    out = AttackOutcome(
        attacker=attacker, defender=defender, weapon=weapon, part=bp, band=band,
        roll=result, trauma=trauma, weapon_lost=lost, cover_left=cover,
    )
    if not result.success:
        return out

    if defender.broken:
        defender.kill()
        out.coup_de_grace = True
        return out

    damage = (
        weapon.damage
        + result.extra_successes * rules["dice"]["damage_per_extra_success"]
        + bp["damage_bonus"]
    )
    out.raw_damage = damage

    worn, natural = defender.worn_armor_dice, defender.natural_armor_dice
    if "armor_piercing" in weapon.special:
        total = (worn + natural) // rules["combat"]["armor_piercing_divisor"]
        worn, natural = min(worn, total), total - min(worn, total)

    layers: list[tuple[str, DicePool, GearItem | None]] = []
    if cover > 0 and is_ranged(weapon):
        layers.append(("cover", DicePool(gear=cover), None))
    if defender.shield_dice > 0:
        layers.append(("shield", DicePool(gear=defender.shield_dice), defender.shield))
    if worn + natural > 0:
        # Giáp tự nhiên tung như xúc xắc xanh: ra 1 không hỏng gì.
        layers.append(("armor", DicePool(skill=natural, gear=worn), defender.armor))

    for layer, pool, item in layers:
        if damage <= 0:
            break
        r = roll(pool, rng)
        blocked = min(damage, r.successes)
        damage -= blocked
        if layer == "cover":
            degraded = min(r.gear_banes, out.cover_left)
            out.cover_left -= degraded
        else:
            degraded = item.degrade(r.gear_banes) if item is not None else 0
        out.defenses.append(DefenseRoll(layer, r, blocked, degraded))

    out.damage = damage
    if damage > 0:
        flesh = wound_rng is not None and getattr(defender, "anatomy", "human") == "human" \
            and bool(defender.data.wounds)
        was_up = defender.health > 0
        out.injury = defender.take_damage(damage, rng, injury_table=not flesh)
        if flesh:
            out.location = wound_rules.hit_location(defender.data, bp["id"], defender, wound_rng)
            zero = was_up and defender.health == 0
            w = wound_rules.roll_wound(defender.data, defender, out.location,
                                       wound_rules.weapon_type(defender.data, weapon), damage, zero, wound_rng)
            if w is not None:
                out.wound = w
                out.killed_outright = wound_rules.apply(defender.data, defender, w)
        if bp["effect"] == "weapon_damage" and defender.weapon is not None:
            defender.weapon.degrade(1)
            out.effect = "weapon_damage"
        elif bp["effect"] == "immobilize":
            out.effect = "immobilize"
    return out


# --- mô tả bằng chữ ---------------------------------------------------------

def format_roll(result: RollResult) -> str:
    def fmt(dice):
        return " ".join(f"[{d}]" if d in (1, 6) else str(d) for d in dice) or "-"
    tag = " (push)" if result.pushed else ""
    return f"vàng {fmt(result.base)} | xanh {fmt(result.skill)} | đen {fmt(result.gear)}{tag}"


LAYER_NAMES = {"cover": "chướng ngại", "shield": "khiên", "armor": "giáp"}


def describe(out: AttackOutcome) -> list[str]:
    a, d = out.attacker.name, out.defender.name
    lines = [f"{a} dùng {out.weapon.name} nhắm {out.part['name'].lower()} {d}: {format_roll(out.roll)}"]
    if out.trauma:
        lines.append(f"  {a} chịu {out.trauma} trauma vì push.")
    if out.weapon_lost:
        lines.append(f"  {out.weapon.name} hỏng {out.weapon_lost} bậc.")
    if not out.hit:
        lines.append("  Trượt.")
        return lines
    if out.coup_de_grace:
        lines.append(f"  {d} đang gục, bị kết liễu!")
        return lines
    lines.append(f"  Trúng! Sát thương {out.raw_damage}.")
    for dr in out.defenses:
        extra = f", {LAYER_NAMES[dr.layer]} mất {dr.degraded} bậc" if dr.degraded else ""
        lines.append(f"  {LAYER_NAMES[dr.layer].capitalize()} chặn {dr.blocked}{extra}.")
    if out.damage == 0:
        lines.append(f"  {d} không hề hấn gì.")
        return lines
    lines.append(f"  {d} mất {out.damage} Health, còn {out.defender.health}/{out.defender.health_max}.")
    if out.effect == "weapon_damage":
        lines.append(f"  Vũ khí của {d} bị hỏng 1 bậc.")
    if out.effect == "immobilize":
        lines.append(f"  {d} bị thương ở chân, lượt tới không di chuyển được.")
    if out.injury:
        lines.append(f"  {d} gục ngã: {out.injury.name}. {out.injury.effect}")
    if out.wound is not None:
        data = out.defender.data
        wd = wound_rules.wound_def(data, out.wound)
        sev = wound_rules.rules(data)["severity_names"][wd["sev"]]
        lines.append(f"  {d} bị thương ở {wound_rules.location_name(data, out.wound.location)}: "
                     f"{wd['name']} ({sev})" + (", máu chảy nhiều!" if wd["bleed"] >= 2 else "."))
        if out.killed_outright:
            lines.append(f"  {d} chết ngay tức khắc!")
    return lines


# --- trận 1v1 ---------------------------------------------------------------

@dataclass
class DuelResult:
    winner: Character | None
    rounds: int
    log: list[str]


TurnFn = Callable[["Duel", Character], None]


@dataclass(eq=False)
class Duel:
    a: Character
    b: Character
    rng: DiceRng
    band: str = "near"
    cover: dict = field(default_factory=dict)  # Character -> số xúc xắc cover
    round: int = 0
    log: list[str] = field(default_factory=list)
    immobilized: set = field(default_factory=set)

    def __post_init__(self) -> None:
        if self.band not in BANDS:
            raise CombatError(f"Tầm không hợp lệ '{self.band}'")

    def other(self, c: Character) -> Character:
        return self.b if c is self.a else self.a

    @property
    def over(self) -> bool:
        return not (self.a.can_act and self.b.can_act)

    @property
    def winner(self) -> Character | None:
        if self.a.can_act and not self.b.can_act:
            return self.a
        if self.b.can_act and not self.a.can_act:
            return self.b
        return None

    def initiative(self) -> list[Character]:
        """Xếp lượt ngẫu nhiên (thay cho rút bài)."""
        order = [self.a, self.b]
        for i in range(len(order) - 1, 0, -1):
            j = self.rng.randint(0, i)
            order[i], order[j] = order[j], order[i]
        return order

    def move(self, actor: Character, direction: str) -> None:
        if actor in self.immobilized:
            raise CombatError(f"{actor.name} bị thương ở chân, không di chuyển được")
        idx = BANDS.index(self.band)
        if direction == "closer":
            if idx == 0:
                raise CombatError("Đã ở tầm cận chiến")
            self.band = BANDS[idx - 1]
        elif direction == "away":
            if idx == len(BANDS) - 1:
                raise CombatError("Đã ở tầm xa nhất")
            self.band = BANDS[idx + 1]
        else:
            raise CombatError(f"Hướng không hợp lệ '{direction}'")
        verb = "tiến lại gần" if direction == "closer" else "lùi ra xa"
        self.log.append(f"{actor.name} {verb}. Tầm hiện tại: {self.band}.")

    def attack(
        self,
        actor: Character,
        part: str = DEFAULT_PART,
        push_if_failed: bool | PushDecider = False,
        weapon: Weapon | None = None,
    ) -> AttackOutcome:
        target = self.other(actor)
        out = resolve_attack(
            actor, target, self.rng, band=self.band, part=part,
            cover=self.cover.get(target, 0), push_if_failed=push_if_failed, weapon=weapon,
        )
        self.cover[target] = out.cover_left
        if out.effect == "immobilize":
            self.immobilized.add(target)
        self.log.extend(describe(out))
        return out

    def play_round(self, turn_fns: dict | None = None) -> None:
        """Chơi một vòng. `turn_fns` map nhân vật -> hàm lượt; mặc định dùng AI."""
        self.round += 1
        self.log.append(f"--- Vòng {self.round} ---")
        for actor in self.initiative():
            if self.over:
                break
            if not actor.can_act:
                continue
            fn = (turn_fns or {}).get(actor, ai_turn)
            fn(self, actor)
            self.immobilized.discard(actor)

    def run(self, turn_fns: dict | None = None, max_rounds: int | None = None) -> DuelResult:
        limit = max_rounds or self.a.data.rules["combat"]["max_rounds"]
        while not self.over and self.round < limit:
            self.play_round(turn_fns)
        w = self.winner
        self.log.append(f"Kết thúc sau {self.round} vòng. " + (f"{w.name} thắng." if w else "Hòa."))
        return DuelResult(winner=w, rounds=self.round, log=self.log)


def usable_weapon(actor: Character) -> Weapon:
    """Vũ khí đang cầm nếu còn dùng được, không thì tay không."""
    weapon = actor.active_weapon()
    if weapon.usable:
        return weapon
    return Weapon.from_data(actor.data, "fists")


def ai_turn(duel: Duel, actor: Character) -> None:
    """AI đơn giản: tiến/lùi về tầm ưa thích của vũ khí rồi đánh vào thân.

    Push khi trượt nếu chỉ số dùng để đánh còn từ 2 trở lên.
    """
    weapon = usable_weapon(actor)
    preferred = "melee" if weapon.range == "melee" else "near"
    current, target_idx = BANDS.index(duel.band), BANDS.index(preferred)
    if current != target_idx and actor not in duel.immobilized:
        duel.move(actor, "closer" if current > target_idx else "away")
    if reach_modifier(actor, weapon, duel.band) is None:
        return
    attr = actor.skill_attribute(weapon.skill)
    duel.attack(actor, push_if_failed=actor.effective_attribute(attr) >= 2, weapon=weapon)
