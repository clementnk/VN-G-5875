"""Nhân vật (Phần 2).

- 4 chỉ số (STR, AGI, WITS, EMP) và 12 kỹ năng, mỗi kỹ năng gắn với một chỉ số.
- Health tối đa và Resolve tối đa tính từ chỉ số theo `rules.derived`.
- Trauma (từ push) làm giảm tạm thời chỉ số bị ảnh hưởng, hồi lại được.
- Health về 0: Broken về thể chất, tung bảng `physical`.
  Resolve về 0: Broken về tinh thần, tung bảng `mental`.
  Thương tích có số ngày hồi phục và có thể phạt chỉ số hoặc kỹ năng.
- Mutation cộng xúc xắc kỹ năng, cộng chỉ số, hoặc cộng giáp tự nhiên.
- Giáp có agility_penalty làm giảm AGI hiệu dụng khi đang mặc.
- Trạng thái từ vật phẩm (Phần 7, xem items.py) cộng/trừ chỉ số, kỹ năng, giáp
  trong vài lượt; nghiện chem; vật phẩm sưu tầm đã dùng (`collected`).
- Tiến triển (Phần 8, xem progression.py): cấp, XP, điểm chưa dùng, talent
  (id -> bậc). Talent `modifier` cộng vĩnh viễn (ngoài trần cộng dồn của chem);
  talent `perk` đọc bằng `perk()`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from game.data import GameData
from game.dice import DicePool, DiceRng, RollResult, push, roll
from game.gear import REPAIR_SKILL, Armor, GearItem, Weapon, apply_repair
from game.items import ARMOR, Addiction, Status, status_modifier
from game.progression import talent_effects

UNARMED_WEAPON = "fists"
INJURY_DIE = 6


class CharacterError(ValueError):
    """Tạo hoặc thao tác nhân vật sai luật. `problems` liệt kê mọi lỗi."""

    def __init__(self, problems: list[str] | str):
        self.problems = [problems] if isinstance(problems, str) else problems
        super().__init__("; ".join(self.problems))


@dataclass
class Injury:
    table: str
    roll: int
    name: str
    effect: str
    lethal: bool
    days_left: int
    penalty_target: str | None = None
    penalty_value: int = 0


@dataclass
class RepairOutcome:
    result: RollResult
    restored: int


@dataclass(eq=False)
class Character:
    data: GameData = field(repr=False)
    name: str
    attributes: dict[str, int]
    skills: dict[str, int] = field(default_factory=dict)
    mutations: list[str] = field(default_factory=list)
    trauma: dict[str, int] = field(default_factory=dict)
    injuries: list[Injury] = field(default_factory=list)
    weapon: Weapon | None = None
    armor: Armor | None = None
    shield: Armor | None = None
    dying: bool = False
    dead: bool = False
    immortal: bool = False   # chế độ dev: Health và Resolve dừng ở 1, không chết, không Broken
    health: int = -1  # -1 nghĩa là đầy
    resolve: int = -1
    statuses: list[Status] = field(default_factory=list)
    addictions: dict[str, Addiction] = field(default_factory=dict)
    collected: set[str] = field(default_factory=set)
    level: int = 1
    xp: int = 0
    talents: dict[str, int] = field(default_factory=dict)   # id -> bậc đã mở
    attribute_points: int = 0
    skill_points: int = 0
    talent_points: int = 0
    # Vết thương theo bộ phận (wounds.py): vết chưa lành, hậu quả vĩnh viễn, chết ngay vì vết chí mạng.
    wounds: list = field(default_factory=list)
    scars: list = field(default_factory=list)
    killed_outright: bool = False
    anatomy: str = "human"   # "human": có vết thương theo bộ phận; "none": thú, máy móc
    sex: str = ""            # "male" / "female" (game/sex.py); rỗng: thú, máy, chưa gán
    birth: str = ""          # ngày sinh ISO ("1828-03-14", dates.py / aging.py); rỗng: không tính tuổi
    health_bonus: int = 0    # máu tối đa cộng thêm (vd: huấn luyện Thể lực cho hộ vệ)

    def __setstate__(self, state: dict) -> None:
        """Ván lưu cũ (trước khi có vết thương) thiếu vài trường: điền mặc định."""
        self.__dict__.update(state)
        self.__dict__.setdefault("wounds", [])
        self.__dict__.setdefault("scars", [])
        self.__dict__.setdefault("sex", "")
        self.__dict__.setdefault("birth", "")
        self.__dict__.setdefault("health_bonus", 0)

    def __post_init__(self) -> None:
        for a in self.data.rules["attributes"]:
            self.trauma.setdefault(a, 0)
        if self.health == -1:
            self.health = self.health_max
        if self.resolve == -1:
            self.resolve = self.resolve_max

    # --- mutation -----------------------------------------------------------

    def _mutation_effects(self, effect_type: str):
        for mid in self.mutations:
            eff = self.data.mutations[mid]["effect"]
            if eff["type"] == effect_type:
                yield eff

    def add_mutation(self, mutation_id: str) -> None:
        if mutation_id not in self.data.mutations:
            raise CharacterError(f"Không có mutation '{mutation_id}'")
        if mutation_id in self.mutations:
            raise CharacterError(f"Đã có mutation '{mutation_id}'")
        old_hmax, old_rmax = self.health_max, self.resolve_max
        self.mutations.append(mutation_id)
        # Chỉ số tăng thì thanh tối đa tăng, phần tăng thêm được cộng luôn.
        self.health += self.health_max - old_hmax
        self.resolve += self.resolve_max - old_rmax

    # --- chỉ số và kỹ năng --------------------------------------------------

    def skill_attribute(self, skill_id: str) -> str:
        try:
            return self.data.skills[skill_id]["attribute"]
        except KeyError:
            raise CharacterError(f"Không có kỹ năng '{skill_id}'") from None

    def base_attribute(self, attr: str) -> int:
        """Chỉ số gốc cộng mutation, chưa trừ trauma hay thương tích."""
        bonus = sum(e["value"] for e in self._mutation_effects("attribute_bonus") if e["attribute"] == attr)
        return self.attributes[attr] + bonus

    def _injury_penalty(self, target: str) -> int:
        total = sum(i.penalty_value for i in self.injuries if i.penalty_target == target)
        if self.wounds or self.scars:
            from game import wounds
            total += wounds.penalty(self.data, self, target)
        return total

    def _talent_effects(self, effect_type: str):
        return (e for e in talent_effects(self.data, self.talents) if e["type"] == effect_type)

    def perk(self, key: str) -> int:
        """Tổng giá trị perk `key` từ các talent (vd. 'heal_bonus')."""
        return sum(e["value"] for e in self._talent_effects("perk") if e["key"] == key)

    def has_special(self, key: str) -> bool:
        """Có khả năng đặc biệt `key` (vd. 'hold_breath') từ talent hoặc mutation không."""
        return self.perk(key) > 0 or any(e["key"] == key for e in self._mutation_effects("special"))

    def status_modifier(self, key: str) -> int:
        """Cộng/trừ từ trạng thái đang có (thuốc, chem, hội chứng cai) và từ talent."""
        talent = sum(e["value"] for e in self._talent_effects("modifier") if e["key"] == key)
        status = status_modifier(self.data, self.statuses, key) if self.statuses else 0
        total = status + talent
        return min(100, total) if key == "rad_resist" else total

    def effective_attribute(self, attr: str) -> int:
        value = (self.base_attribute(attr) - self.trauma[attr] + self._injury_penalty(attr)
                 + self.status_modifier(f"attribute:{attr}"))
        if attr == "agility":
            for g in (self.armor, self.shield):
                if g is not None:
                    value -= g.agility_penalty
        return max(0, value)

    def skill_level(self, skill_id: str) -> int:
        self.skill_attribute(skill_id)  # kiểm tra kỹ năng tồn tại
        return self.skills.get(skill_id, 0)

    def effective_skill(self, skill_id: str) -> int:
        bonus = sum(e["dice"] for e in self._mutation_effects("skill_bonus") if e["skill"] == skill_id)
        return max(0, self.skill_level(skill_id) + bonus + self._injury_penalty(skill_id)
                   + self.status_modifier(f"skill:{skill_id}"))

    def _derived(self, key: str) -> int:
        return sum(self.base_attribute(a) for a in self.data.rules["derived"][key])

    @property
    def health_max(self) -> int:
        return self._derived("health_max") + self.perk("health_max") + getattr(self, "health_bonus", 0)

    @property
    def resolve_max(self) -> int:
        return self._derived("resolve_max") + self.perk("resolve_max")

    # --- xúc xắc ------------------------------------------------------------

    def pool(self, skill_id: str, gear: int = 0, modifier: int = 0) -> DicePool:
        """Pool cho một lần thử kỹ năng. `modifier` cộng/trừ vào xúc xắc xanh."""
        attr = self.skill_attribute(skill_id)
        return DicePool(
            base=self.effective_attribute(attr),
            skill=max(0, self.effective_skill(skill_id) + modifier),
            gear=max(0, gear),
        )

    def active_weapon(self) -> Weapon:
        """Vũ khí đang cầm, hoặc tay không nếu chưa cầm gì."""
        if self.weapon is not None:
            return self.weapon
        return Weapon.from_data(self.data, UNARMED_WEAPON)

    def attack_pool(self, modifier: int = 0, weapon: Weapon | None = None) -> DicePool:
        """Pool tấn công với `weapon` (mặc định: vũ khí đang cầm hoặc tay không)."""
        weapon = weapon or self.active_weapon()
        if not weapon.usable:
            raise CharacterError(f"{weapon.name} đã hỏng, cần sửa trước khi dùng")
        return self.pool(weapon.skill, gear=weapon.gear_bonus, modifier=modifier)

    @property
    def worn_armor_dice(self) -> int:
        """Xúc xắc từ giáp đang mặc (0 nếu không mặc hoặc giáp hỏng)."""
        if self.armor is None or not self.armor.usable:
            return 0
        return self.armor.armor_value

    @property
    def natural_armor_dice(self) -> int:
        """Xúc xắc giáp tự nhiên từ mutation; không bao giờ hỏng."""
        return sum(e["value"] for e in self._mutation_effects("armor_bonus"))

    @property
    def armor_dice(self) -> int:
        """Số xúc xắc tung khi bị đánh: giáp còn dùng được + giáp tự nhiên + trạng thái."""
        return max(0, self.worn_armor_dice + self.natural_armor_dice + self.status_modifier(ARMOR))

    @property
    def shield_dice(self) -> int:
        return self.shield.armor_value if self.shield is not None and self.shield.usable else 0

    @property
    def can_act(self) -> bool:
        """Còn hành động được: chưa chết và chưa Broken."""
        return not self.dead and self.health != 0 and self.resolve != 0     # = not broken, gọi rất nhiều

    def kill(self) -> None:
        if self.immortal:
            return
        self.dead = True
        self.dying = False

    def apply_roll_consequences(
        self, result: RollResult, skill_id: str, item: GearItem | None = None
    ) -> tuple[int, int]:
        """Áp hậu quả của push: trauma cho chỉ số, hỏng cho trang bị.

        Trả về (số trauma thực nhận, số bậc trang bị thực mất).
        """
        trauma = self.apply_trauma(self.skill_attribute(skill_id), result.trauma)
        lost = item.degrade(result.gear_damage) if item is not None else 0
        return trauma, lost

    # --- trauma -------------------------------------------------------------

    def apply_trauma(self, attr: str, amount: int) -> int:
        """Cộng trauma, không vượt quá chỉ số gốc. Trả về số thực nhận."""
        if amount < 0:
            raise CharacterError("Trauma không được âm")
        room = self.base_attribute(attr) - self.trauma[attr]
        applied = min(amount, max(0, room))
        self.trauma[attr] += applied
        return applied

    def recover_trauma(self, attr: str, amount: int | None = None) -> int:
        """Hồi trauma; `None` là hồi hết. Trả về số thực hồi."""
        current = self.trauma[attr]
        healed = current if amount is None else min(max(0, amount), current)
        self.trauma[attr] -= healed
        return healed

    # --- Health, Resolve, Broken -------------------------------------------

    @property
    def physically_broken(self) -> bool:
        return self.health == 0

    @property
    def mentally_broken(self) -> bool:
        return self.resolve == 0

    @property
    def broken(self) -> bool:
        return self.physically_broken or self.mentally_broken

    def roll_injury(self, table_id: str, rng: DiceRng) -> Injury:
        table = self.data.injury_tables[table_id]
        face = rng.randint(1, INJURY_DIE)
        entry = next(e for e in table["entries"] if e["roll"] == face)
        penalty = entry.get("penalty") or {}
        injury = Injury(
            table=table_id,
            roll=face,
            name=entry["name"],
            effect=entry["effect"],
            lethal=entry["lethal"],
            days_left=entry["recovery_days"],
            penalty_target=penalty.get("target"),
            penalty_value=penalty.get("value", 0),
        )
        self.injuries.append(injury)
        if injury.lethal:
            self.dying = True
        return injury

    def take_damage(self, amount: int, rng: DiceRng, injury_table: bool = True) -> Injury | None:
        """Trừ Health. Vừa chạm 0 thì tung bảng `physical` và trả về thương tích
        (`injury_table=False`: không tung, vì đòn đánh đã để lại vết thương theo bộ phận)."""
        if amount < 0:
            raise CharacterError("Sát thương không được âm")
        if self.immortal:
            self.health = max(min(1, self.health), self.health - amount)
            return None
        was_up = self.health > 0
        self.health = max(0, self.health - amount)
        if was_up and self.health == 0 and injury_table:
            return self.roll_injury("physical", rng)
        return None

    def take_stress(self, amount: int, rng: DiceRng) -> Injury | None:
        """Trừ Resolve. Vừa chạm 0 thì tung bảng `mental` và trả về thương tích."""
        if amount < 0:
            raise CharacterError("Stress không được âm")
        if self.immortal:
            self.resolve = max(min(1, self.resolve), self.resolve - amount)
            return None
        was_up = self.resolve > 0
        self.resolve = max(0, self.resolve - amount)
        if was_up and self.resolve == 0:
            return self.roll_injury("mental", rng)
        return None

    def restore_health(self, amount: int) -> int:
        gained = min(max(0, amount), self.health_max - self.health)
        self.health += gained
        return gained

    def restore_resolve(self, amount: int) -> int:
        gained = min(max(0, amount), self.resolve_max - self.resolve)
        self.resolve += gained
        return gained

    def tick_day(self) -> list[Injury]:
        """Qua một ngày: giảm số ngày hồi của thương tích. Trả về các thương tích đã lành."""
        for injury in self.injuries:
            injury.days_left -= 1
        healed = [i for i in self.injuries if i.days_left <= 0]
        self.injuries = [i for i in self.injuries if i.days_left > 0]
        if not any(i.lethal for i in self.injuries):
            self.dying = False
        return healed

    # --- trang bị -----------------------------------------------------------

    def repair(self, item: GearItem, rng: DiceRng, push_if_failed: bool = False) -> RepairOutcome:
        """Sửa đồ bằng Tech. Có thể push nếu thất bại; hậu quả push được áp luôn."""
        result = roll(self.pool(REPAIR_SKILL), rng)
        if not result.success and push_if_failed:
            result = push(result, rng)
            self.apply_roll_consequences(result, REPAIR_SKILL)
        return RepairOutcome(result=result, restored=apply_repair(item, result))


# --- tạo nhân vật -----------------------------------------------------------

def _creation_problems(
    data: GameData, attributes: dict[str, int], skills: dict[str, int], mutations: list[str],
    age: int | None = None,
) -> list[str]:
    from game.aging import creation_rules
    cc = creation_rules(data, age)
    attrs = data.rules["attributes"]
    p: list[str] = []

    missing = [a for a in attrs if a not in attributes]
    extra = [a for a in attributes if a not in attrs]
    if missing:
        p.append(f"Thiếu chỉ số: {missing}")
    if extra:
        p.append(f"Chỉ số không tồn tại: {extra}")
    for a, v in attributes.items():
        if a in attrs and not (isinstance(v, int) and cc["attribute_min"] <= v <= cc["caps"][a]):
            p.append(f"Chỉ số {a}={v!r} phải trong [{cc['attribute_min']}, {cc['caps'][a]}]")
    if not missing and not extra and sum(attributes.values()) != cc["attribute_total"]:
        p.append(f"Tổng chỉ số là {sum(attributes.values())}, phải bằng {cc['attribute_total']}")

    for s, v in skills.items():
        if s not in data.skills:
            p.append(f"Kỹ năng không tồn tại: '{s}'")
        elif not (isinstance(v, int) and 0 <= v <= cc["skill_max_at_creation"]):
            p.append(f"Kỹ năng {s}={v!r} phải trong [0, {cc['skill_max_at_creation']}]")
    if sum(v for v in skills.values() if isinstance(v, int)) != cc["skill_points"]:
        p.append(f"Tổng điểm kỹ năng phải bằng {cc['skill_points']}")

    for m in mutations:
        if m not in data.mutations:
            p.append(f"Mutation không tồn tại: '{m}'")
    if len(set(mutations)) != len(mutations):
        p.append("Mutation bị trùng")
    return p


def create_character(
    data: GameData,
    name: str,
    attributes: dict[str, int],
    skills: dict[str, int] | None = None,
    mutations: list[str] | tuple[str, ...] = (),
    age: int | None = None,
) -> Character:
    """Tạo nhân vật người chơi theo luật `rules.character_creation`, chỉnh theo bậc tuổi
    (`rules.age`, aging.py). `age` None = tuổi mặc định (luật gốc 14 chỉ số, 10 kỹ năng)."""
    skills = dict(skills or {})
    mutations = list(mutations)
    problems = _creation_problems(data, attributes, skills, mutations, age)
    if problems:
        raise CharacterError(problems)
    return Character(
        data=data,
        name=name,
        attributes=dict(attributes),
        skills={s: v for s, v in skills.items() if v > 0},
        mutations=mutations,
    )


def random_character(data: GameData, rng: DiceRng, name: str = "Kẻ lang thang", age: int | None = None) -> Character:
    """Nhân vật ngẫu nhiên hợp lệ: chia điểm chỉ số và kỹ năng trong giới hạn của tuổi `age`."""
    from game.aging import creation_rules
    cc = creation_rules(data, age)
    attrs = list(data.rules["attributes"])
    attributes = {a: cc["attribute_min"] for a in attrs}
    for _ in range(cc["attribute_total"] - sum(attributes.values())):
        open_attrs = [a for a in attrs if attributes[a] < cc["caps"][a]]
        attributes[open_attrs[rng.randint(0, len(open_attrs) - 1)]] += 1

    skill_ids = list(data.skills)
    skills = {s: 0 for s in skill_ids}
    for _ in range(cc["skill_points"]):
        open_skills = [s for s in skill_ids if skills[s] < cc["skill_max_at_creation"]]
        skills[open_skills[rng.randint(0, len(open_skills) - 1)]] += 1
    return create_character(data, name, attributes, skills, age=age)


def enemy_character(data: GameData, enemy_id: str) -> Character:
    """Dựng kẻ địch từ enemies.json (không áp luật tạo nhân vật)."""
    try:
        e = data.enemies[enemy_id]
    except KeyError:
        raise CharacterError(f"Không có kẻ địch '{enemy_id}'") from None
    from game.eras import current_year, era_name, substitute
    year = current_year(data)
    weapon = substitute(data, "weapon", e["weapon"], year) if e["weapon"] in data.weapons and         data.weapons[e["weapon"]]["category"] != "natural" else e["weapon"]
    armor = substitute(data, "armor", e["armor"], year) if e["armor"] else None
    shield = substitute(data, "armor", e["shield"], year) if e.get("shield") else None
    return Character(                     # đồ và tên đổi theo thời kỳ (eras.substitute, era_names)
        data=data,
        name=era_name(e, year),
        attributes=dict(e["attributes"]),
        skills=dict(e["skills"]),
        weapon=Weapon.from_data(data, weapon),
        armor=Armor.from_data(data, armor) if armor else None,
        shield=Armor.from_data(data, shield) if shield else None,
        anatomy="human" if "human" in e["tags"] else "none",
    )
