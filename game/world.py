"""Trạng thái game (Phần 5): mô phỏng bên dưới giao diện chữ.

Mỗi vùng vẫn có một bản đồ lưới ẩn để luật chạy đúng: tầm bắn, tầm nhìn, người đi lại,
xóm, chốt, chỗ chứa đồ. Người chơi không đi từng ô: giao diện (game/ui) chia bản đồ thành các
khu (areas.py), bấm vào khu nào là tới đó; muốn nói chuyện, lục đồ thì tự đi vài bước tới sát.

Mỗi lệnh tốn lượt (đi, đánh, bắn, chờ, dùng đồ...) là 5 phút. Thời gian chỉ trôi khi người
chơi hành động (kiểu Caves of Qud): mỗi hành động tốn `action_cost` năng lượng; trong lúc đó
mỗi kẻ địch được cộng năng lượng bằng tốc độ của nó (`speed`, mặc định 100) và hành động mỗi
khi đủ. Kẻ địch chưa phát hiện người chơi thì đi lang thang quanh chỗ sinh ra. Sau đó môi
trường (khí độc, gió), đồng hồ ngày/đêm, thời tiết, lam chướng cũng đổi một nhịp.

Thế giới mở (Phần 6, xem overworld.py): `GameState.new_world(data, seed)` bắt đầu ở một vùng;
sang vùng kề bên thì vùng cũ được giữ nguyên để quay lại. Kẻ địch lạ không tự hiện ra mỗi lượt
nữa: chúng phục kích khi đi từ khu này sang khu khác (areas.py) hoặc tới trong sự kiện mỗi ngày
(events.py). Kẻ địch gục rơi đồ theo bảng loot; xác giữ đúng trang bị nó đang dùng. Chế tạo
(lệnh "craft", crafting.py) dùng nguyên liệu và quan tiền trong túi. Nhiệm vụ lặp lại (quests.py)
nhận từ tin ngoài chợ hoặc bảng nhiệm vụ của quán. Người được hộ tống, đồng đội là `allies`.
Vật phẩm dùng được nằm trong `supplies` (id -> số lượng), dùng từ túi đồ, tốn 1 lượt (items.py).
Bản đồ vẽ tay (vd. 'ruins') không có ngày/đêm, thời tiết hay khu vực.

Tầm chiến đấu lấy từ khoảng cách ô (`band_max_distance`); đòn tầm xa cần đường ngắm. Ô có
`cover` che cho người đứng trên nó trước đòn tầm xa.
"""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass

from game.character import Character, enemy_character, random_character
from game.climate import Climate
from game.combat import body_part, describe, is_ranged, reach_modifier, resolve_attack, usable_weapon
from game.data import GameData
from game.environment import Environment
from game.gear import Armor, Weapon
from game.examine import Examination, examine_gear, examine_item, examine_level, examine_scrap
from game.containers import Container, entry_list, entry_turns
from game import companions as comp
from game import famous as famous_mod
from game import speech
from game import sex as sex_mod
from game import camps as camps_mod
from game import crime as crime_mod
from game import forensics
from game import workers as workers_mod
from game import news as news_mod
from game import rumors as rumors_mod
from game import workshop as workshop_mod
from game import politics
from game import alife
from game import bases as bases_mod
from game import ranking
from game import tavern
from game import weather_ai
from game import npc_loot
from game import economy
from game import business
from game import wounds as wound_rules
from game.speech import TALK_GREET_POLITE, TALK_GREET_RUDE, TALK_REFUSE, rng_line
from game.crafting import CRAFT_SKILL, SCRAP, Plan, build_item, craftable, plan_craft
from game.items import RAD_RESIST, Supply, tick_statuses, use_item, take as take_supply
from game.progression import ProgressError, gain_xp, raise_attribute, raise_skill, unlock_talent
from game.history import CHOICES, calendar_year, initial_reputation
from game.vehicles import FUEL_NAMES, Vehicle
from game import settlement as st
from game.quests import Quest, generate_quest
from game.loot import Gear, Pile, gear_label, roll_loot
from game.mapgen import nearest
from game.overworld import DIRECTION_NAMES, World, direction_name, place_group
from game.world_map import (
    GameMap,
    Spawn,
    Point,
    Tile,
    band_for_distance,
    distance,
    field_of_view,
    has_los,
    line,
    next_step,
)

ITEM_KIND_ORDER = ("ammo", "medicine", "chem", "radmed", "collectible", "tool", "material", "ritual",
                   "prewar")
AIM_OVERSHOOT = 4  # đường ngắm kéo dài quá tầm vũ khí bấy nhiêu ô

DIRECTIONS_ALL: list[Point] = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]

START_WEAPON = "sung_kip"
START_ARMOR = "ao_da_trau"
CORPSE_GLYPH = "%"
MAX_MESSAGES = 200


@dataclass(eq=False)
class Actor:
    character: Character
    x: int
    y: int
    glyph: str
    is_player: bool = False
    last_seen_player: Point | None = None
    speed: int = 100
    energy: int = 0
    home: Point = (0, 0)
    tags: tuple[str, ...] = ()
    color: str = "enemy"   # tên màu hoặc vai trò màu trong palette.json
    kind: str = ""         # id trong enemies.json (rỗng với người chơi)
    quest: str = ""        # id nhiệm vụ gắn với actor này (kẻ địch cần hạ, người được hộ tống)
    faction: str = ""      # id phe (chỉ người); rỗng = kẻ địch vô chủ, luôn thù địch
    companion: bool = False  # đồng đội (Phần 10): đi theo và chiến đấu cùng người chơi
    attitude: str = ""       # "neutral": không đánh trừ khi bị đánh; "friendly": đã được cứu; "" = theo phe
    group: int = 0           # các actor sinh cùng nhóm (đánh một người thì cả nhóm nổi giận)
    dying: int = 0           # > 0: đang hấp hối, còn bấy nhiêu lượt trước khi tắt thở
    mind: object = None      # đồng đội: tính cách, thiện cảm, can đảm, lệnh, túi đồ (companions.py)
    acquainted: bool = False # người quen: xưng "tôi", gọi người chơi là "cậu" (speech.py)
    famous: str = ""         # id người nổi tiếng trong famous.json (rỗng = người thường)
    remarked: bool = False   # đã nói câu phản ứng khi mới thấy người chơi (sex.py)
    sized_up: bool = False   # đã đụng độ người chơi: hết khinh địch (sex.py)
    # Khu dân cư (camps.py): id vùng của xóm, vai trò (merchant/resident/guard), gan dạ, chỗ đứng,
    # và với người buôn: loại sạp, hàng, tiền vốn, ngày bày hàng.
    camp: str = ""
    role: str = ""
    brave: bool = False
    post: Point | None = None
    panic: int = 0
    shouted: bool = False
    shop: str = ""
    stock: dict | None = None
    purse: int = 0
    stock_day: int = 0
    called: int = 0          # đã chịu lại khi được gọi/vẫy tay: còn bấy nhiêu lượt để đi tới (call.py)
    ammo: int = 0            # NPC: số đạn cho vũ khí đang cầm (người chơi dùng đạn trong túi đồ)
    named: bool = False      # đã có tên riêng (rumors.setup_person)
    rumor_line: str = ""     # người tìm tới vì tin đồn: câu sẽ nói khi tới nơi (rumors.py)
    gift: bool = False       # người tìm tới vì tin đồn: mang quà cho bạn
    moved: bool = False      # lượt vừa rồi có đi (để vẽ tư thế bước đi)
    exile: str = ""          # thủ lĩnh lưu lạc: id trong politics (rỗng = không phải)
    squad: str = ""          # nhóm A-life (alife.py) và chỗ trong nhóm
    squad_slot: int = -1
    base: str = ""           # lính chốt / trụ sở (bases.py): id vùng, vai trò
    base_role: str = ""
    downed_by: str = ""      # "player" nếu bị bạn hoặc đồng đội hạ (xếp hạng)
    brawl: str = ""          # đang ẩu đả trong quán rượu: id vụ ẩu đả (tavern.py)

    def __post_init__(self) -> None:
        if self.home == (0, 0):
            self.home = (self.x, self.y)

    @property
    def pos(self) -> Point:
        return (self.x, self.y)

    @property
    def active(self) -> bool:
        return self.character.can_act

    @property
    def name(self) -> str:
        return self.character.name


@dataclass(frozen=True)
class Noise:
    """Tiếng động người chơi nghe thấy mà không nhìn thấy nguồn (xem GameState.noise)."""
    pos: Point
    kind: str      # khoá trong rules.json noise.kinds
    turn: int


@dataclass(frozen=True)
class AttackEvent:
    """Một đòn đánh vừa xảy ra, để giao diện vẽ hiệu ứng (xem effects.py).

    Lưu vị trí lúc đánh, vì sau đó kẻ địch có thể đã đi chỗ khác.
    """
    source: Point
    target: Point
    ranged: bool
    hit: bool          # đổ xúc xắc thành công
    damage: int        # máu thật sự mất sau giáp/cover
    killed: bool
    by_player: bool
    kind: str = ""     # loại tiếng động (rules.json noise.categories): gunshot, melee...
    target_tags: tuple = ()   # thẻ của kẻ bị đánh
    serial: int = 0           # số thứ tự đòn đánh trong ván, để hiệu ứng không phát lại


@dataclass
class ZoneState:
    """Một vùng đã ghé, giữ lại khi người chơi đi sang vùng khác."""
    game_map: GameMap
    enemies: list[Actor]
    env: Environment
    explored: set[Point]
    piles: dict[Point, Pile]
    cells: set[Point]
    vehicles: list = None                  # xe đỗ trong vùng
    containers: dict = None                # chỗ chứa đồ (containers.py)


def make_player(data: GameData, rng: random.Random, name: str = "Bạn") -> Character:
    c = random_character(data, rng, name=name)
    c.weapon = Weapon.from_data(data, START_WEAPON)
    c.armor = Armor.from_data(data, START_ARMOR)
    return c


def background_def(data: GameData, background) -> dict:
    """Xuất thân: id trong backgrounds.json, hoặc một dict cùng dạng (nhân vật ngẫu nhiên, origins.py)."""
    return background if isinstance(background, dict) else data.backgrounds[background]


def make_background_character(data: GameData, background, name: str = "Bạn") -> Character:
    """Nhân vật theo xuất thân (chỉ số, kỹ năng, trang bị)."""
    from game.character import create_character
    from game.aging import creation_rules
    b = background_def(data, background)
    age = b.get("age")
    c = create_character(data, name, dict(b["attributes"]), dict(b["skills"]), age=age)
    c.weapon = Weapon.from_data(data, b["weapon"])
    c.armor = Armor.from_data(data, b["armor"])
    c.talent_points += creation_rules(data, age)["talents"]     # người có tuổi: thêm talent lúc đầu
    return c


class GameState:
    # Giá trị mặc định ở mức lớp: ván lưu cũ (trước 0.3) không có các trường này vẫn tải được.
    hardcore: bool = True       # True: chết là mất file lưu; False: bị hạ gục thì tải lại / sống lại (downed.py)
    pending_trade = None        # người buôn vừa được bắt chuyện: giao diện mở màn mua bán (camps.py)
    pending_arrest = None       # lính canh tới bắt bạn: giao diện hỏi nộp phạt / đút lót / chịu tội / chống lại (crime.py)
    pending_exile = None        # thủ lĩnh lưu lạc vừa nhờ giúp: giao diện hỏi y/n (politics.py)
    pending_board = None        # vừa nói chuyện với nhân viên quán: giao diện mở bảng nhiệm vụ (tavern.py)
    pending_event = None        # sự kiện ngẫu nhiên đang chờ người chơi chọn (events.py)
    revives: int = 0            # số lần đã gượng dậy sau khi bị hạ gục
    big_news: str = ""          # tin lớn vừa ghi vào biên niên sử (rest.py dừng Sống qua ngày)

    def __init__(
        self,
        data: GameData,
        game_map: GameMap,
        start: Point,
        spawns: list[Spawn],
        rng: random.Random | None = None,
        player_character: Character | None = None,
        world_rng: random.Random | None = None,
        world: World | None = None,
        region_id: str | None = None,
    ):
        self.data = data
        self.rng = rng or random.Random()
        # RNG riêng cho AI lang thang và môi trường, để không làm lệch xúc xắc
        # chiến đấu. Lấy hạt giống từ trạng thái RNG chính (không tiêu số nào).
        if world_rng is None:
            getstate = getattr(self.rng, "getstate", None)
            world_rng = random.Random(hash(getstate()) if getstate else 0)
        self.world_rng = world_rng
        self.map = game_map
        rules = data.rules["world"]
        pc = player_character or make_player(data, self.rng)
        if pc.level == 1 and pc.xp == 0 and not pc.talents and pc.talent_points == 0:
            pc.talent_points = data.rules["progression"]["start_talent_points"]
        self.player = Actor(pc, start[0], start[1], "@", is_player=True, speed=rules["player_speed"])
        self.enemies = [self._spawn(s) for s in spawns]
        self.env = Environment(game_map, rules["gas"], self.world_rng)
        # Phần 6: thế giới mở, đồ đạc, lam chướng
        self.world = world
        self.region_id = region_id
        self.climate = Climate(data) if world else None
        self.zones: dict[str, ZoneState] = {}
        self.piles: dict[Point, Pile] = {}
        self.containers: dict[Point, Container] = {}   # tủ, xác xe, ngách ẩn... (containers.py)
        self.corpse_boxes: dict[Point, Container] = {}  # tiến độ lục xác, theo ô
        self.zone_cells: set[Point] = set()
        self.scrap = 0
        self.inventory: list[Gear] = []
        self.supplies: Counter[str] = Counter()   # vật phẩm dùng được: id -> số lượng
        self.give_start_ammo()                     # một ít đạn cho súng đang cầm (workshop.json `ammo`)
        self.custom_items: dict[str, dict] = {}    # định nghĩa món tự chế (crafting.py), theo id
        self.crafted = 0                           # số món đã chế (để đặt id)
        # Phần 9: nhiệm vụ
        self.quests: list[Quest] = []              # đã nhận (đang làm, xong, thất bại)
        self.quest_offers: list[Quest] = []        # đài đang phát
        self.quest_day = 0                         # ngày của lượt phát gần nhất
        self.quest_counter = 0
        self.allies: list[Actor] = []              # người đang được hộ tống
        # Phần 9 nửa sau: phe phái và cốt truyện (history.py)
        self.reputation: dict[str, int] = initial_reputation(data, world.history) if world else {}
        self.vehicles: list[Vehicle] = []          # xe đỗ trong vùng đang đứng
        self.vehicle: Vehicle | None = None        # xe đang lái
        self.settlements: list[st.Settlement] = [] # khu định cư của người chơi (Phần 10)
        self.kills = 0                             # số kẻ địch người chơi đã hạ
        self.famous_met: set[str] = set()          # người nổi tiếng đã trò chuyện (famous.py)
        self.death_cause = ""                      # vì sao chết (cho bia mộ)
        self.background_name = "lang thang"
        self._regen = 0                            # đếm lượt yên ổn để hồi máu tự nhiên
        self._groups = 0                           # đếm nhóm actor (Actor.group)
        self.pending_recruit: Actor | None = None  # người vừa được cứu, muốn đi theo (chờ người chơi đồng ý)
        self.last_travel = None                    # báo cáo chuyến đi nhanh gần nhất (fast_travel.py)
        self.ending_text = ""
        self.ending_shown = True
        self._bump_warned: Actor | None = None
        self.rads = 0
        self._exposed = False
        self.messages: list[str] = []
        self.events: list[AttackEvent] = []  # các đòn đánh trong lệnh gần nhất
        self.turn = 0
        self.visible: set[Point] = set()
        self.explored: set[Point] = set()
        self.target: Actor | None = None
        self.aim_part = "torso"
        self.auto_push = False
        self.auto_aim = True
        self.dev_used = False   # ván này từng bật chế độ dev (phím D) chưa
        self.noises: list[Noise] = []          # tiếng động đang hiện dấu trên bản đồ
        self._pending_noises: list[Noise] = []  # phát trong lượt này, xét lúc cuối lượt
        self._noise_logged: dict[str, int] = {}  # loại tiếng -> lượt báo gần nhất
        self.fresh_noises: list[Noise] = []    # tiếng mới nghe trong lệnh gần nhất (để phát hiệu ứng)    # tắt (phím A) thì chỉ nhắm mục tiêu do người chơi chọn
        self.immobilized: set[Actor] = set()
        self.quit = False
        self.update_fov()
        self.log(f"Bạn đặt chân tới {self.map.name or 'vùng đất lạ'}.")

    @classmethod
    def load(
        cls, data: GameData, map_id: str = "ruins", rng: random.Random | None = None,
        player_character: Character | None = None,
    ) -> "GameState":
        """Bắt đầu game trên một bản đồ trong data/maps."""
        return cls(data, *GameMap.load(data, map_id), rng=rng, player_character=player_character)

    @classmethod
    def from_rows(
        cls, data: GameData, rows: list[str], spawn_keys: dict[str, str] | None = None,
        rng: random.Random | None = None, player_character: Character | None = None,
        world_rng: random.Random | None = None,
    ) -> "GameState":
        """Bắt đầu game trên bản đồ vẽ tay (dùng nhiều trong test)."""
        return cls(data, *GameMap.parse(data, rows, spawn_keys or {}), rng=rng,
                   player_character=player_character, world_rng=world_rng)

    @classmethod
    def new_world(
        cls, data: GameData, seed: int, rng: random.Random | None = None,
        player_character: Character | None = None, years: int | None = None,
        background: str | dict | None = None, name: str = "Bạn",
        start_region: str | None = None, history=None, hardcore: bool = True, sex: str | None = None,
    ) -> "GameState":
        """Bắt đầu game trong thế giới mở sinh từ `seed`, `years` năm tiền sử (trước 1858).
        `background`: id xuất thân (None = nhân vật ngẫu nhiên). `start_region`: vùng bắt đầu
        (None = mặc định). `history`: lịch sử đã sinh ở màn sinh thế giới. `sex`: "male" / "female"
        (None = theo nhân vật ngẫu nhiên nếu có, không thì nam)."""
        world = World(data, seed, years, start_region, history)
        if player_character is None and background:
            player_character = make_background_character(data, background, name)
        elif player_character is None:
            player_character = make_player(data, rng or random.Random(seed), name)
        if not player_character.sex or sex:
            player_character.sex = sex or (background.get("sex") if isinstance(background, dict) else None) or "male"
        from game import aging, dates
        data.runtime["year"] = dates.start_date(data).year
        if not player_character.birth:          # ngày sinh theo tuổi đã chọn (aging.py, dates.py)
            age = background.get("age") if isinstance(background, dict) else None
            aging.set_birth(data, player_character, aging.clamp_age(data, age), dates.start_date(data),
                            random.Random(f"{seed}:birth"))
        region_id = world.start_region
        layout = world.build_zone(region_id, Climate(data).phase)
        spawns = [Spawn(p[0], p[1], data.enemies[eid]["glyph"], eid)
                  for group in layout.groups for eid, p in group]
        state = cls(data, layout.game_map, layout.start, spawns, rng=rng or random.Random(seed),
                    player_character=player_character, world_rng=random.Random(f"{seed}:world"),
                    world=world, region_id=region_id)
        state.hardcore = hardcore
        state.piles = layout.piles
        state.zone_cells = layout.cells
        state.vehicles = layout.vehicles
        state.containers = layout.containers
        region = state.region
        for e in state.enemies:
            state._assign_faction(e)
        state._group_layout(state.enemies, layout.groups, f"{seed}:{region_id}")
        camps_mod.spawn_camp(state, layout.camp, region_id)
        state._spawn_famous()
        politics.sync_zone(state)
        bases_mod.sync(state)
        alife.enter_zone(state)
        if background:
            b = background_def(data, background)
            state.background_name = b["name"]
            state.scrap += b["scrap"]
            # Bỏ toàn bộ vật liệu chế tạo khỏi đồ khởi đầu
            for iid, qty in b["items"].items():
                if data.items.get(iid, {}).get("kind") != "material":
                    state.supplies[iid] += qty
            for fid in state.reputation:
                state.reputation[fid] += b["reputation"]
            state.rep_bonus = b["reputation"]         # phe có thật xuất hiện về sau cũng biết tiếng bạn (timeline.py)
        # Bảo đảm người chơi luôn có vốn ban đầu tối thiểu để thuê hộ vệ ngay trong làng (kiểu Kingdom)
        state.scrap = max(state.scrap, 25)
        state.messages = []
        h, story = world.history, world.history.story
        owner = h.owner(region_id)
        from game import dates as dates_mod, timeline
        state.log(
            f"Hôm nay là {dates_mod.text(dates_mod.today(state))}, năm Tự Đức thứ 11. "
            f"Đại Nam vẫn yên giấc, nhưng tàu Tây đã lượn ngoài cửa biển.",
            f"Bạn đang ở {region['name']} (tỉnh {region['province']}). {region['description']}",
        )
        timeline.new_day(state)                 # sự kiện của ngày đầu tiên (1/9/1858: tàu Pháp nổ súng ở Đà Nẵng)
        if owner:
            state.log(f"Vùng này do {h.factions[owner].name} kiểm soát.")
        state.log(data.history["story"]["hook"].format(relic=story.relic),
                  "Dùng A/D đi ngang, [E] tương tác NPC, [Q] công kích, [W] hồi máu đồng đội diện rộng và [T] nâng cấp hộ vệ!")
        state.start_story()
        return state

    def _spawn(self, s: Spawn) -> Actor:
        return self._make_enemy(s.enemy_id, s.x, s.y, s.key)

    def _make_enemy(self, enemy_id: str, x: int, y: int, glyph: str | None = None) -> Actor:
        e = self.data.enemies[enemy_id]
        speed = e.get("speed", self.data.rules["world"]["default_speed"])
        attitude = "neutral" if e.get("attitude") == "neutral" else ""
        a = Actor(enemy_character(self.data, enemy_id), x, y, glyph or e["glyph"],
                  speed=speed, tags=tuple(e["tags"]), color=e.get("color", "enemy"), kind=enemy_id,
                  attitude=attitude)
        if "leader" in e["tags"]:
            self.make_important(a)
        rumors_mod.setup_person(self, a)          # người: tên riêng theo giới tính, việc riêng
        w = a.character.weapon
        if w is not None and w.ammo and w.ammo != "self":
            lo, hi = self.data.workshop["ammo"]["npc_rounds"]
            a.ammo = random.Random(f"{enemy_id}:{x},{y}:{getattr(self, 'turn', 0)}:ammo").randint(lo, hi)
        return a

    def free_cells(self, min_dist: int = 0, hidden: bool = False) -> list[Point]:
        """Ô đi được trong vùng, chưa có ai đứng, xếp theo toạ độ. `min_dist`: cách người chơi ít
        nhất bấy nhiêu ô; `hidden`: ngoài tầm nhìn. Không đủ điều kiện thì trả mọi ô trống."""
        occupied = {a.pos for a in self.actors if a.active}
        cells = sorted(self.zone_cells - occupied)
        if min_dist or hidden:
            far = [p for p in cells if distance(p, self.player.pos) >= min_dist and not (hidden and p in self.visible)]
            return far or cells
        return cells

    def spawn_special(self, name: str, glyph: str, tags: tuple, color: str, rng: random.Random,
                      level: str = "important", min_dist: int = 0, hidden: bool = False, **fields) -> Actor | None:
        """Một người đặc biệt không lấy từ enemies.json (người nổi tiếng, thủ lĩnh lưu lạc):
        chỉ số 3, trung lập, quan trọng (nhiều máu, giáp tốt), đứng ở một ô trống chọn bằng `rng`."""
        cells = self.free_cells(min_dist, hidden)
        if not cells:
            return None
        x, y = rng.choice(cells)
        c = Character(data=self.data, name=name, attributes={a: 3 for a in self.data.rules["attributes"]})
        fields.setdefault("attitude", "neutral")
        e = Actor(c, x, y, glyph, tags=tags, color=color, **fields)
        self.make_important(e, level)
        self.enemies.append(e)
        return e

    def make_important(self, a: Actor, level: str = "important") -> None:
        """Người quan trọng (thủ lĩnh, người trong nhiệm vụ, người hộ tống, người nổi tiếng):
        chỉ số cao hơn nên nhiều máu hơn, và mặc giáp tốt hơn (rules.json mục `important`)."""
        cfg = self.data.rules["important"][level]
        c = a.character
        for attr, bonus in cfg["attributes"].items():
            c.attributes[attr] = c.attributes.get(attr, 0) + bonus
        armor = cfg.get("armor")
        if armor and (c.armor is None or c.armor.armor_value < Armor.from_data(self.data, armor).armor_value):
            c.armor = Armor.from_data(self.data, armor)
        c.health, c.resolve = c.health_max, c.resolve_max

    # --- tiện ích ------------------------------------------------------------

    def log(self, *lines: str) -> None:
        self.messages.extend(lines)
        del self.messages[:-MAX_MESSAGES]

    @property
    def actors(self) -> list[Actor]:
        return [self.player, *self.allies, *self.enemies]

    def active_actor_at(self, x: int, y: int) -> Actor | None:
        for a in self.actors:
            if a.x == x and a.y == y and a.active:       # so toạ độ trước: rẻ hơn kiểm tra còn sống
                return a
        return None

    @property
    def region(self) -> dict | None:
        return self.world.region(self.region_id) if self.world else None

    @property
    def won(self) -> bool:
        """Chỉ bản đồ vẽ tay mới thắng được (dọn sạch kẻ địch); thế giới mở thì chơi tiếp."""
        if self.world:
            return False
        return bool(self.enemies) and all(not e.active for e in self.enemies)

    @property
    def game_over(self) -> bool:
        return self.quit or not self.player.active or self.won

    def update_fov(self) -> None:
        self.visible = field_of_view(self.map, self.player.pos, self.fov_radius(), self.fov_aspect)
        self.explored |= self.visible

    def fov_radius(self) -> int:
        if not self.climate:
            return self.data.rules["world"]["fov_radius"]
        base = self.climate.fov_radius()
        if self.climate.phase != "day":       # đêm, bình minh, chạng vạng
            c = self.player.character
            base += c.perk("fov_night")
            if c.has_special("night_vision"):
                base += self.data.rules["progression"]["night_vision_bonus"]
        return base

    @property
    def fov_aspect(self) -> float:
        """Vùng nhìn rộng gấp `fov_aspect` theo chiều ngang (rules.json)."""
        return self.__dict__.get("cell_aspect") or self.data.rules["world"]["fov_aspect"]

    def enemy_sight_radius(self) -> int:
        if self.climate:
            return self.climate.enemy_sight_radius()
        return self.data.rules["world"]["enemy_sight_radius"]

    def visible_enemies(self) -> list[Actor]:
        found = [e for e in self.enemies if e.active and e.pos in self.visible and self.hostile(e)]
        return sorted(found, key=lambda e: (distance(self.player.pos, e.pos), e.y, e.x))

    def band_between(self, a: Actor, b: Actor) -> str | None:
        return band_for_distance(self.data, distance(a.pos, b.pos))

    # --- tiến triển (Phần 8) ------------------------------------------------------

    def skill(self, skill_id: str) -> int:
        """Bậc kỹ năng hiệu dụng của người chơi (kể cả thuốc, talent, thương tích)."""
        return max(0, self.player.character.effective_skill(skill_id))

    def fx(self, key: str) -> float:
        return self.data.rules["skill_effects"][key]

    def skill_roll(self, skill_id: str, modifier: int = 0) -> bool:
        from game.dice import roll
        pool = self.player.character.pool(skill_id, modifier=modifier + self.help_dice(skill_id))
        return roll(pool, self.rng).success

    def gain_xp(self, amount: int, reason: str = "") -> None:
        for a in self.companions():
            comp.gain_xp(self, a, round(amount * self.data.companions["xp_share"]))
        msgs = gain_xp(self.player.character, amount)
        if amount > 0 and reason:
            self.log(f"+{amount} XP ({reason}).")
        self.log(*msgs)

    def spend_point(self, kind: str, key: str) -> bool:
        """Tiêu một điểm (không tốn lượt): kind là 'attribute', 'skill' hoặc 'talent'."""
        c = self.player.character
        action = {"attribute": raise_attribute, "skill": raise_skill, "talent": unlock_talent}[kind]
        try:
            self.log(action(c, key))
        except ProgressError as e:
            self.log(str(e))
            return False
        self.player.speed = self.data.rules["world"]["player_speed"] + c.perk("speed")
        return True

    # --- nhiệm vụ (Phần 9) ------------------------------------------------------------

    def active_quests(self) -> list[Quest]:
        return [q for q in self.quests if q.status == "active"]

    def side_quests(self) -> list[Quest]:
        """Nhiệm vụ đài đang làm (không tính cốt truyện chính)."""
        return [q for q in self.active_quests() if not q.story]

    # --- phe phái ----------------------------------------------------------------------

    def faction_name(self, fid: str) -> str:
        return self.world.history.factions[fid].name if self.world and fid in self.world.history.factions else "vô chủ"

    def hostile(self, a: Actor) -> bool:
        """Actor này có đánh người chơi không. Người không phe (thú, cướp vô chủ) luôn thù địch;
        lính canh và quân của nhiệm vụ cốt truyện cũng vậy."""
        if a.is_player or a in self.allies:
            return False
        if a.camp:                                   # người trong xóm: thù khi cả xóm giận, hay riêng người bị bạn đánh
            camp = camps_mod.camp_of(self, a)
            return bool(camp and camp.angry) or bool(getattr(a, "grudge", False))
        if a.attitude in ("neutral", "friendly"):
            return False
        if not a.faction or a.quest:
            return True
        return self.reputation.get(a.faction, 0) < self.data.history["hostile_below"]

    def faction_hostile(self, fid: str) -> bool:
        return self.reputation.get(fid, 0) < self.data.history["hostile_below"]

    def change_reputation(self, fid: str, amount: int, reason: str = "") -> None:
        if not fid or not self.world:
            return
        was = self.faction_hostile(fid)
        self.reputation[fid] = max(-100, min(100, self.reputation.get(fid, 0) + amount))
        name = self.faction_name(fid)
        sign = "+" if amount > 0 else ""
        self.log(f"{name}: cảm tình {sign}{amount}" + (f" ({reason})." if reason else "."))
        if not was and self.faction_hostile(fid):
            self.log(f"{name} giờ coi bạn là kẻ thù!")
        elif was and not self.faction_hostile(fid):
            self.log(f"{name} không còn thù địch với bạn.")

    def _assign_faction(self, e: Actor) -> None:
        """Người (tag human) ở vùng có phe kiểm soát thì thuộc phe đó."""
        if self.world and "human" in e.tags and not e.faction and not e.squad:
            e.faction = self.world.history.owner(self.region_id)

    # --- cốt truyện chính --------------------------------------------------------------

    def start_story(self) -> None:
        story = self.world.history.story
        s = self.data.history["story"]
        region = self.data.regions[story.clue_region]
        q = Quest("story_clue", "fetch", s["clue_title"].format(clue=story.clue).capitalize(),
                  s["clue_text"].format(clue=story.clue, relic=story.relic, region=region["name"]),
                  story.clue_region, 5, 10, region["loot"], object_name=story.clue, story=True, status="active")
        self.quests.append(q)
        self._quest_setup(q)

    def _faction_members(self, fid: str, n: int, rng: random.Random) -> list[str]:
        members = politics.members(self, fid, chiefs=True)
        return [rng.choice(members) for _ in range(n)]

    def story_next(self) -> None:
        """Một bước cốt truyện vừa xong: mở bước kế tiếp."""
        h = self.world.history
        story, s = h.story, self.data.history["story"]
        rng = random.Random(f"{self.world.seed}:story:{story.step}")
        story.advance()
        if story.step == "relic":
            region = self.data.regions[story.relic_region]
            if story.holder:
                text = s["relic_text_held"].format(relic=story.relic, holder=h.factions[story.holder].name,
                                                   region=region["name"])
                guards = self._faction_members(story.holder, 3, rng)
            else:
                text = s["relic_text_lost"].format(relic=story.relic, region=region["name"])
                guards = [e for e in [m["enemy"] for e in self.data.encounters[region["encounters"]]["entries"]
                                      for m in e["group"]][:2]]
            q = Quest("story_relic", "fetch", s["relic_title"].format(relic=story.relic).capitalize(), text,
                      story.relic_region, 15, 25, "cache_rare", object_name=story.relic, story=True,
                      status="active", guards=guards, enemy_faction=story.holder)
            self.quests.append(q)
            self.log(f"Cốt truyện: {q.title}. {q.text}")
            self._quest_setup(q)
        elif story.step == "choice":
            if story.holder:
                self.change_reputation(story.holder, -30, f"bạn lấy {story.relic} của họ")
            self.log(s["choice"].format(relic=story.relic) + " Mở màn Nhiệm vụ để quyết định.")

    def story_options(self) -> list[tuple[str, str]]:
        """(lựa chọn, mô tả) ở điểm không quay lại."""
        if not self.world or self.world.history.story.step != "choice":
            return []
        h = self.world.history
        a, b = h.factions[h.story.ally].name, h.factions[h.story.enemy].name
        relic = h.story.relic
        return [("side_ally", f"Trao {relic} cho {a}"), ("side_enemy", f"Trao {relic} cho {b}"),
                ("destroy", f"Phá hủy {relic}, không cho ai cả"), ("keep", f"Giữ {relic} cho riêng mình")]

    def story_choice(self, choice: str) -> bool:
        """Điểm không quay lại: chọn số phận cổ vật, mở trận cuối."""
        options = self.story_options()
        if choice not in CHOICES or not options:
            return False
        h = self.world.history
        story, s = h.story, self.data.history["story"]
        story.choose(choice)
        ally, enemy = story.ally, story.enemy
        rng = random.Random(f"{self.world.seed}:story:final")
        kind = "side" if choice.startswith("side") else choice
        turns = rng.randint(25, 35)
        if kind == "side":
            self.reputation[ally] = max(self.reputation.get(ally, 0), 50)
            self.reputation[enemy] = -100
            region = h.factions[ally].home
        elif kind == "destroy":
            self.reputation[ally] = min(self.reputation.get(ally, 0), -60)
            self.reputation[enemy] = -100
            region = story.relic_region
        else:
            self.reputation[ally] = min(self.reputation.get(ally, 0), -40)
            self.reputation[enemy] = -100
            region = h.factions[enemy].home
        names = {"ally": h.factions[ally].name, "enemy": h.factions[enemy].name, "relic": story.relic,
                 "region": self.data.regions[region]["name"], "turns": turns}
        title = s["final_title"][kind].format(**names)
        text = s["final_text"][kind].format(**names)
        if kind == "keep":
            q = Quest("story_final", "kill", title, text, region, 30, 50, "cache_rare", enemy="bandit_chief",
                      count=1, story=True, status="active", enemy_faction=enemy,
                      enemy_name=f"Thủ lĩnh {h.factions[enemy].leader}")
        else:
            waves = [self._faction_members(enemy, 4, rng),
                     self._faction_members(ally if kind == "destroy" else enemy, 4, rng)]
            q = Quest("story_final", "defend", title, text, region, 30, 50, "cache_rare", turns=turns, radius=3,
                      waves=waves, object_name=f"vị trí ở {names['region']}", story=True, status="active",
                      wave_factions=[enemy, ally if kind == "destroy" else enemy])
        self.quests.append(q)
        label = dict(options)[choice]
        self.log(f"Bạn đã quyết: {label}. Không thể quay lại nữa.", f"Cốt truyện: {q.title}. {q.text}")
        self._quest_setup(q)
        return False

    def story_end(self) -> None:
        h = self.world.history
        story = h.story
        names = {"ally": h.factions[story.ally].name, "enemy": h.factions[story.enemy].name,
                 "relic": story.relic, "year": self.world.years, "war": self.data.history["war_name"],
                 "calendar": calendar_year(self.data, self.world.years),
                 "ally_home": self.data.regions[h.factions[story.ally].home]["name"]}
        self.ending_text = self.data.history["story"]["endings"][story.ending].format(**names)
        self.ending_shown = False
        self.log("KẾT THÚC: " + self.ending_text, "Bạn vẫn có thể tiếp tục khám phá vùng đất này.")
        politics.story_ended(self)

    def quest_by_id(self, qid: str) -> Quest | None:
        return next((q for q in self.quests if q.id == qid), None) if qid else None

    def radio_offers(self) -> list[Quest]:
        """Nhiệm vụ đài đang phát. Mỗi ngày phát lượt mới (sinh từ vùng đang đứng)."""
        if not self.world:
            return []
        day = self.climate.day
        if day != self.quest_day:
            self.quest_day = day
            rng = random.Random(f"{self.world.seed}:radio:{day}")
            self.quest_offers = []
            givers = sorted(f.id for f in self.world.history.alive() if not self.faction_hostile(f.id))
            for _ in range(self.data.quests["offers"]):
                self.quest_counter += 1
                q = generate_quest(self.data, self.world, self.region_id, rng, f"q{self.quest_counter}")
                q.faction = rng.choice(givers) if givers else ""
                self.quest_offers.append(q)
        return self.quest_offers

    def accept_quest(self, index: int) -> bool:
        offers = self.radio_offers()
        if not 0 <= index < len(offers):
            return False
        if self.quest_slots_full():
            return False
        self.give_quest(offers.pop(index))
        return True

    def business_action(self, action: str, *args) -> bool:
        """Quản lý kinh doanh (business.py), không tốn lượt: open(kind, facility), deposit(bid, iid, n),
        withdraw(bid, iid, n), collect(bid), fund(bid, n), route(bid, to_bid, items), close(bid);
        người làm thuê (workers.py): hire(bid, i), hire_actor(bid, pos), fire(wid), bonus(wid), wage(wid, ±n),
        role(wid, role), move(wid, bid)."""
        if action == "open":
            return business.open_here(self, *args) is not None
        if action in ("fire", "bonus", "wage", "role", "move"):
            w = workers_mod.by_id(self, args[0]) if args else None
            if w is None:
                return False
            if action == "fire":
                workers_mod.fire(self, w)
                return True
            if action == "bonus":
                return workers_mod.bonus(self, w)
            if action == "wage":
                return workers_mod.set_wage(self, w, *args[1:])
            if action == "role":
                return workers_mod.set_role(self, w, *args[1:])
            to = business.by_id(self, args[1]) if len(args) > 1 else None
            return to is not None and workers_mod.move(self, w, to)
        b = business.by_id(self, args[0]) if args else None
        if b is None:
            return False
        rest = args[1:]
        if action == "deposit":
            return business.deposit(self, b, *rest)
        if action == "withdraw":
            return business.withdraw(self, b, *rest)
        if action == "collect":
            return business.collect(self, b) > 0
        if action == "fund":
            return business.fund(self, b, *rest)
        if action == "hire":
            return workers_mod.hire(self, b, *rest) is not None
        if action == "hire_actor":
            return workers_mod.hire_actor(self, b, *rest) is not None
        if action == "route":
            to = business.by_id(self, rest[0]) if rest and rest[0] else None
            business.set_route(self, b, to, *rest[1:])
            return True
        if action == "close":
            business.close(self, b, "bạn cho đóng cửa")
            return True
        raise ValueError(f"Việc kinh doanh không có '{action}'")

    def quest_slots_full(self, log: bool = True) -> bool:
        """Đã nhận đủ số nhiệm vụ phụ cho phép (đài, quán rượu, thủ lĩnh lưu lạc dùng chung)."""
        cap = self.data.quests["max_active"]
        full = len(self.side_quests()) >= cap
        if full and log:
            self.log(f"Bạn đang làm {cap} nhiệm vụ rồi. Hoàn thành hoặc bỏ bớt trước.")
        return full

    def give_quest(self, q: Quest) -> None:
        """Nhận một nhiệm vụ (từ đài, quán rượu, thủ lĩnh lưu lạc): ghi, báo, dựng người / đồ."""
        q.status = "active"
        self.quests.append(q)
        self.log(f"Nhận nhiệm vụ: {q.title}. {q.text}")
        if q.template == "escort":
            self._spawn_escort(q)
        self._quest_setup(q)

    def abandon_quest(self, index: int) -> bool:
        active = self.side_quests()
        if not 0 <= index < len(active):
            return False
        self.fail_quest(active[index], "Bạn bỏ nhiệm vụ")
        return True

    def _spawn_escort(self, q: Quest) -> None:
        from game.character import Character
        c = Character(data=self.data, name=q.person[:1].upper() + q.person[1:],
                      attributes={a: 2 for a in self.data.rules["attributes"]})
        occupied = {a.pos for a in self.actors if a.active}
        x, y = nearest(self.zone_cells - occupied, self.player.pos) if self.zone_cells else self.player.pos
        a = Actor(c, x, y, "&", color="ally", quest=q.id, speed=self.player.speed, acquainted=True, tags=("human",))
        self.make_important(a)
        self.allies.append(a)

    def _quest_setup(self, q: Quest) -> None:
        """Vùng đích đang mở: chọn điểm nhiệm vụ và đặt đồ / kẻ địch (một lần)."""
        if q.status != "active" or q.template in ("escort", "hunt", "bounty", "deliver") or q.anchor is not None:
            return
        if self.region_id != q.region or not self.zone_cells:
            return
        rng = random.Random(f"{self.world.seed if self.world else 0}:{q.id}")
        occupied = {a.pos for a in self.actors if a.active}
        far = sorted(p for p in self.zone_cells if distance(p, self.player.pos) >= 12 and p not in occupied)
        q.anchor = rng.choice(far or sorted(self.zone_cells - occupied))
        if q.template == "investigate" and q.case is not None:
            from game.cases import place_clues
            busy = occupied | set(self.containers) | {q.anchor}
            place_clues(q.case, q.anchor, self.zone_cells, rng, tuple(self.data.cases["clue_radius"]), busy)
            what = "dấu hiệu" if q.case.kind == "spirit" else "manh mối"
            self.log(f"Điều tra \"{q.title}\": {q.case.place} cách {distance(self.player.pos, q.anchor)} ô về phía "
                     f"{direction_name(self.player.pos, q.anchor)}. Tìm các {what} {self.data.cases['clue_glyph']} quanh đó, "
                     f"tới khu đó rồi bấm Xem xét.")
            return
        if q.template == "rescue":
            tavern.place_missing(self, q, q.anchor)
        elif q.template == "fetch":
            self.custom_items[q.item_id] = {"id": q.item_id, "name": q.object_name.capitalize(), "kind": "quest",
                                            "description": f"Đồ cho nhiệm vụ \"{q.title}\"."}
            pile = self.piles.setdefault(q.anchor, Pile())
            pile.items[Supply.from_def(self.custom_items[q.item_id])] += 1
            ring = sorted(p for p in self.zone_cells if 1 <= distance(p, q.anchor) <= 3 and p not in occupied)
            for eid, p in zip(q.guards, rng.sample(ring, min(len(q.guards), len(ring)))):
                e = self._make_enemy(eid, *p)
                e.quest, e.faction = q.id, q.enemy_faction
                e.attitude = ""                     # mục tiêu nhiệm vụ: thù địch dù là dân thường, lính lệ
                if "human" in e.tags:
                    self.make_important(e)
                if q.enemy_faction:
                    e.character.name = f"Lính canh {self.faction_name(q.enemy_faction)}"
                self.enemies.append(e)
        elif q.template == "kill":
            spots = place_group(q.count, [q.anchor], self.zone_cells, occupied, rng)
            for p in spots:
                e = self._make_enemy(q.enemy, *p)
                e.quest, e.faction = q.id, q.enemy_faction
                e.attitude = ""                     # mục tiêu nhiệm vụ: thù địch dù là dân thường, lính lệ
                if "human" in e.tags:
                    self.make_important(e)
                if q.enemy_name:
                    e.character.name = q.enemy_name
                self.enemies.append(e)
            ring = sorted(p for p in self.zone_cells if 1 <= distance(p, q.anchor) <= 3
                          and p not in occupied and p not in spots)
            for eid, p in zip(q.guards, rng.sample(ring, min(len(q.guards), len(ring)))):
                e = self._make_enemy(eid, *p)      # hộ vệ: thù địch, không tính vào số cần hạ
                e.quest, e.faction = f"{q.id}:guard", q.enemy_faction
                e.attitude = ""
                if q.enemy_faction:
                    e.character.name = f"Hộ vệ {self.faction_name(q.enemy_faction)}"
                self.enemies.append(e)
        dist = distance(self.player.pos, q.anchor)
        self.log(f"Nhiệm vụ \"{q.title}\": mục tiêu cách {dist} ô về phía {direction_name(self.player.pos, q.anchor)}.")

    def _spawn_wave(self, q: Quest) -> None:
        rng = random.Random(f"{self.world.seed if self.world else 0}:{q.id}:wave{q.wave}")
        occupied = {a.pos for a in self.actors if a.active}
        ring = sorted(p for p in self.zone_cells if 8 <= distance(p, q.anchor) <= 14 and p not in self.visible)
        spots = place_group(len(q.waves[q.wave]), ring, self.zone_cells, occupied, rng)
        for eid, p in zip(q.waves[q.wave], spots):
            e = self._make_enemy(eid, *p)
            e.last_seen_player = q.anchor            # kéo thẳng tới vị trí đang giữ
            if q.wave_factions:
                e.faction, e.quest = q.wave_factions[q.wave], q.id
            self.enemies.append(e)
        q.wave += 1
        if spots:
            self.log(f"Kẻ địch kéo tới {q.object_name} từ phía {direction_name(q.anchor, spots[0])}!")

    def allies_turn(self) -> None:
        """Đồng đội đánh kẻ địch trong tầm; người được hộ tống và đồng đội đi theo người chơi."""
        for a in self.allies:
            if a.companion and not a.active and not a.dying:
                comp.drop_belongings(self, a)
                self.companion_event("ally_down")
        self.allies = [a for a in self.allies if a.active or a.dying or not a.companion]
        for ally in list(self.allies):
            ally.moved = False
            if not ally.active:
                continue
            start = ally.pos
            if ally.companion and ally.mind is not None:
                if comp.turn(self, ally) or not comp.wants_to_follow(ally):
                    continue
            elif ally.companion and self._companion_attack(ally):
                continue
            if distance(ally.pos, self.player.pos) <= 1:
                continue
            blocked = {a.pos for a in self.actors if a.active and a is not ally}
            step = next_step(self.map, ally.pos, self.player.pos, blocked)
            if step is not None and self.active_actor_at(*step) is None and self.map.walkable(*step):
                ally.x, ally.y = step
            ally.moved = ally.pos != start

    def _companion_attack(self, ally: Actor) -> bool:
        """Đồng đội đánh kẻ địch thù địch gần nhất mà nó với tới."""
        targets = sorted((e for e in self.enemies if e.active and self.hostile(e) and e.pos in self.visible),
                         key=lambda e: distance(e.pos, ally.pos))
        for e in targets:
            option = self.attack_option(ally, e)
            if option is not None:
                self.attack(ally, e, *option)
                return True
        return False

    # --- điều tra (cases.py) ---------------------------------------------------------

    def investigations(self) -> list[Quest]:
        return [q for q in self.active_quests() if q.template == "investigate" and q.case is not None]

    def clue_near(self):
        """(nhiệm vụ, manh mối) chưa xem ở ngay dưới chân hoặc cạnh bên, None nếu không có."""
        me = self.player.pos
        for q in self.investigations():
            if q.region != self.region_id:
                continue
            for clue in q.case.clues:
                if clue.pos and not clue.found and max(abs(clue.pos[0] - me[0]), abs(clue.pos[1] - me[1])) <= 1:
                    return q, clue
        return None

    def examine_clue(self) -> bool:
        """Xem xét manh mối cạnh bên: tung Quan sát (+2 xúc xắc vì chịu khó soi kỹ). Tốn 1 lượt."""
        found = self.clue_near()
        if found is None:
            return False
        q, clue = found
        from game.dice import roll
        c = self.player.character
        if not roll(c.pool("scout", modifier=2 + self.help_dice("scout")), self.rng).success:
            self.log("Bạn lục lọi một hồi mà chưa nhận ra điều gì. Thử lại xem.")
            return True
        clue.found = True
        what = "Dấu hiệu" if q.case.kind == "spirit" else "Manh mối"
        self.log(f"{what} ({q.case.found}/{len(q.case.clues)}): {clue.text}")
        if q.case.found == len(q.case.clues):
            self.log("Bạn đã có đủ mọi " + ("dấu hiệu. Mở hồ sơ điều tra, đối chiếu sổ tay để biết là vong gì."
                                           if q.case.kind == "spirit" else "manh mối. Mở hồ sơ điều tra để chỉ ra thủ phạm."))
        return True

    def accuse(self, qid: str, index: int) -> bool:
        """Chỉ ra thủ phạm trong vụ án đời thường. Đúng thì xong nhiệm vụ, sai thì thất bại."""
        q = self.quest_by_id(qid)
        if q is None or q.status != "active" or q.case is None or q.case.kind != "real":
            return False
        case = q.case
        if not 0 <= index < len(case.suspects):
            return False
        case.accused = index
        who = case.suspects[index].name
        real = self.data.cases["real"]
        if index == case.culprit:
            self.log(real["right"].format(name=who))
            self.complete_quest(q)
        else:
            self.log(real["wrong"].format(name=who))
            self.player.character.take_stress(1, self.rng)
            self.fail_quest(q, f"thủ phạm thật là {case.suspects[case.culprit].name}")
        return True

    def haunt_near(self) -> Quest | None:
        """Vụ tâm linh mà người chơi đang đứng sát nơi bị ám."""
        me = self.player.pos
        for q in self.investigations():
            if q.case.kind == "spirit" and q.region == self.region_id and q.anchor is not None \
                    and max(abs(q.anchor[0] - me[0]), abs(q.anchor[1] - me[1])) <= 1:
                return q
        return None

    def ritual_items(self) -> list[str]:
        return [iid for iid, n in sorted(self.supplies.items()) if n > 0 and self.item_def(iid).get("kind") == "ritual"]

    def perform_ritual(self, item_id: str) -> bool:
        """Làm lễ ở nơi bị ám bằng một món trừ tà. Chỉ có tác dụng ban đêm. Tốn 1 lượt."""
        q = self.haunt_near()
        if q is None or self.supplies.get(item_id, 0) <= 0:
            self.log("Ở đây không có gì để trừ.")
            return False
        sp = self.data.cases["spirit"]
        if self.climate and not self.climate.is_night:
            self.log(sp["day"].format(place=q.case.place))
            return False
        take_supply(self.supplies, item_id)
        name = self.item_def(item_id)["name"]
        spirit = sp["types"][q.case.spirit]
        if item_id == spirit["item"]:
            self.log(spirit["finale"], f"Đó là {spirit['name'].lower()}: {spirit['about']}.")
            self.companion_event("ritual_done")
            self.complete_quest(q)
        else:
            q.case.wrong_items.append(item_id)
            self.log(sp["wrong"].format(item=name.lower()))
            self.companion_event("ritual_wrong")
            self.player.character.take_stress(2, self.rng)
        return True

    def haunt_turn(self) -> None:
        """Ban đêm gần nơi bị ám: chuyện rợn người, có khi làm bạn hoảng (mất Resolve)."""
        if not self.climate or not self.climate.is_night:
            return
        sp = self.data.cases["spirit"]
        for q in self.investigations():
            if q.case.kind != "spirit" or q.region != self.region_id or q.anchor is None:
                continue
            d = distance(self.player.pos, q.anchor)
            if d > 10 or self.turn - q.case._creepy_turn < 6:
                continue
            rng = random.Random(f"{self.world.seed if self.world else 0}:{q.id}:{self.turn}:haunt")
            if rng.random() < 0.35:
                q.case._creepy_turn = self.turn
                self.log(rng.choice(sp["creepy"]).format(place=q.case.place))
                self.companion_event("haunt")
                if d <= 4 and rng.random() < 0.3:
                    self.player.character.take_stress(1, self.rng)
                    self.log("Bạn rùng mình, tim đập thình thịch (-1 Resolve).")

    def ghost_at(self) -> Point | None:
        """Chỗ bóng ma thoáng hiện trên bản đồ (chỉ để vẽ): ban đêm, vài lượt một lần, gần nơi bị ám."""
        if not self.climate or not self.climate.is_night or self.turn % 3:
            return None
        for q in self.investigations():
            if q.case.kind != "spirit" or q.region != self.region_id or q.anchor is None:
                continue
            if distance(self.player.pos, q.anchor) > 12:
                continue
            rng = random.Random(f"{q.id}:{self.turn}:ghost")
            spots = [p for p in self.visible if 2 <= distance(p, q.anchor) <= 5 and distance(p, self.player.pos) >= 3
                     and self.map.walkable(*p)]
            if spots:
                return rng.choice(sorted(spots))
        return None


    # --- người trung lập, hấp hối: cứu hay kết liễu ----------------------------------

    def provoke(self, a: Actor) -> None:
        """Người trung lập/biết ơn bị tấn công: người đó và cả nhóm thành thù địch."""
        hit = [e for e in self.enemies if e is a or (a.group and e.group == a.group)]
        for e in hit:
            e.attitude = ""
            e.last_seen_player = self.player.pos
        self.companion_event("attack_neutral")
        self.log(f"{a.name} nổi giận!" if len(hit) == 1 else f"{a.name} và đồng bọn nổi giận!")

    def can_spare(self, e: Actor) -> bool:
        """Người (không phải máy móc, quái thú hay người hoá dại) gục thì hấp hối thay vì chết ngay."""
        return "human" in e.tags and "feral" not in e.tags and not e.character.dead and not e.is_player

    def dying_near(self) -> list[Actor]:
        me = self.player.pos
        return [e for e in [*self.allies, *self.enemies] if e.dying and max(abs(e.x - me[0]), abs(e.y - me[1])) <= 1]

    def dying_at(self, pos: Point) -> Actor | None:
        return next((e for e in [*self.allies, *self.enemies] if e.dying and e.pos == pos), None)

    def dying_turn(self) -> None:
        """Người hấp hối mất dần sức; hết lượt thì tắt thở."""
        for e in [*self.allies, *self.enemies]:
            if not e.dying:
                continue
            e.dying -= 1
            if not e.dying:
                e.character.dead = True
                if e.pos in self.visible:
                    self.log(f"{e.name} đã tắt thở.")
                self._npc_died(e)

    def _npc_died(self, e: Actor, killer: str = "") -> None:
        """Một người chết hẳn: đồng đội để lại đồ, kẻ địch thành xác, người nổi tiếng đi vào lịch sử."""
        if e.famous:
            famous_mod.on_death(self, e, killer)
        if e in self.allies:
            if e.companion:
                self.log(f"Đồng đội của bạn, {e.name}, đã chết.")
            return
        self._enemy_died(e)

    def _medicine_for_spare(self) -> str | None:
        """Thuốc dùng để cứu người: món thuốc hồi máu ít giá trị nhất đang có."""
        best = None
        for iid, n in sorted(self.supplies.items()):
            d = self.item_def(iid)
            if n <= 0 or d.get("kind") != "medicine":
                continue
            heal = sum(ef.get("amount", 0) for ef in d.get("effects", []) if ef.get("type") == "heal_health")
            if heal and (best is None or heal < best[0]):
                best = (heal, iid)
        return best[1] if best else None

    def spare(self, pos: Point) -> bool:
        """Cứu người hấp hối ở `pos`: dùng một món thuốc hồi máu nếu có, không thì tung
        Chữa trị. Cứu được thì người đó biết ơn (không đánh bạn), phe của họ quý bạn hơn,
        và có khi muốn đi theo làm đồng đội (`pending_recruit`, chờ người chơi đồng ý)."""
        e = self.dying_at(pos)
        if e is None or e not in self.dying_near():
            self.log("Không có ai hấp hối cạnh bạn.")
            return False
        med = self._medicine_for_spare()
        if med:
            take_supply(self.supplies, med)
            how = f"Bạn dùng {self.item_def(med)['name']} cầm máu cho {e.name}."
        else:
            from game.dice import roll
            result = roll(self.player.character.pool("heal", modifier=self.help_dice("heal")), self.rng)
            if not result.success:
                e.dying = max(1, e.dying - 5)
                self.log(f"Bạn không có thuốc, cố cầm máu cho {e.name} bằng tay nhưng không được. "
                         f"Họ yếu dần ({e.dying} lượt).")
                return True
            how = f"Không có thuốc, bạn xé áo băng bó cho {e.name}."
        c = e.character
        e.dying = 0
        c.restore_health(max(1, c.health_max // 3))
        c.restore_resolve(max(1, c.resolve_max // 3))
        if e in self.allies:                       # đồng đội, người hộ tống: đứng dậy đi tiếp
            self.log(how + f" {e.name} gượng dậy được.")
            self.companion_event("spare")
            return True
        e.attitude = "friendly"
        e.acquainted = True
        e.last_seen_player = None
        e.home = e.pos
        self.log(how + f" {e.name} tỉnh lại, nhìn bạn bằng ánh mắt biết ơn.")
        rumors_mod.deed(self, "spare", victim=e, pos=e.pos)
        self.companion_event("spare")
        rules = self.data.rules["world"]
        if e.faction:
            self.change_reputation(e.faction, rules["spare_reputation"], f"bạn cứu {e.name}")
        room = len(self.companions()) < self.data.settlements["max_companions"]
        join = rules["spare_join_chance"] + self.fx("persuade_join_per_level") * self.skill("persuade")
        if room and not e.famous and \
                random.Random(f"{self.world.seed if self.world else 0}:{self.turn}:{e.x},{e.y}:join").random() < join:
            self.pending_recruit = e
            speech.say(self, e, "Mạng này là {cau} cho. Cho {toi} đi theo {cau} được không?")
        else:
            self.log(f"{e.name} cảm ơn bạn rồi tập tễnh bỏ đi.")
        return True

    def recruit(self, accept: bool) -> None:
        """Trả lời người vừa được cứu muốn đi theo."""
        e, self.pending_recruit = self.pending_recruit, None
        if e is None or e not in self.enemies:
            return
        if not accept:
            self.log(f"Bạn từ chối. {e.name} gật đầu rồi đi tiếp đường của mình.")
            return
        self.enemies.remove(e)
        e.companion, e.attitude, e.faction, e.quest = True, "", "", ""
        e.speed = self.player.speed
        self.allies.append(e)
        self.log(f"{e.name} giờ là đồng đội của bạn.")
        self.make_companion(e)
        e.mind.affinity = 30          # vừa được cứu mạng: quý bạn từ đầu

    def execute(self, pos: Point) -> bool:
        """Kết liễu người hấp hối ở `pos`."""
        e = self.dying_at(pos)
        if e is None or e not in self.dying_near():
            self.log("Không có ai hấp hối cạnh bạn.")
            return False
        e.dying = 0
        e.character.dead = True
        e.downed_by = "player"
        self.kills += 1
        self.log(f"Bạn kết liễu {e.name}.")
        rumors_mod.deed(self, "execute", victim=e, pos=e.pos)
        if e.famous:
            famous_mod.on_death(self, e, "bạn")
        self.companion_event("execute")
        if e.faction:
            self.change_reputation(e.faction, -10, f"bạn giết {e.name}")
        self._enemy_died(e)
        return True

    def _group_layout(self, enemies: list[Actor], groups: list, key: str) -> None:
        """Gắn số nhóm cho kẻ địch sinh sẵn trong vùng (cùng thứ tự với `groups`) và
        cho một số nhóm người là trung lập."""
        i = 0
        for n, group in enumerate(groups):
            members = enemies[i:i + len(group)]
            i += len(group)
            self._maybe_neutral(members, f"{key}:{n}:neutral")

    def fast_travel(self, dest: str) -> bool:
        """Đi nhanh tới vùng `dest` (xem fast_travel.py). Báo cáo để ở `last_travel`."""
        from game import fast_travel
        self.last_travel = fast_travel.run(self, dest)
        if self.last_travel is not None:
            self.update_fov()
            self.auto_target()
        return self.last_travel is not None

    def talk_targets(self) -> list[Actor]:
        me = self.player.pos
        return [e for e in self.enemies if e.active and "human" in e.tags and "feral" not in e.tags
                and max(abs(e.x - me[0]), abs(e.y - me[1])) <= 2 and has_los(self.map, me, e.pos)]

    def talk(self, pos: Point | None = None) -> bool:
        """Nói chuyện (phím T) với người gần đó. Người thù địch: tung Thuyết phục (khó hơn với kẻ
        mạnh) để họ thôi đánh, cả nhóm thành trung lập; hỏng thì họ đánh tiếp. Người trung lập,
        biết ơn: hỏi chuyện, có khi được chỉ chỗ có đồ hoặc tin về vùng. Tốn 1 lượt."""
        targets = self.talk_targets()
        e = next((t for t in targets if pos is None or t.pos == pos), None)
        if e is None:
            self.log("Không có ai đủ gần để nói chuyện.")
            return False
        if e.quest and tavern.is_rescue(self, e):
            return tavern.rescue_talk(self, e, self.quest_by_id(e.quest))
        if e.quest:
            self.log(f"{e.name} không buồn nghe bạn nói.")
            return True
        if self.hostile(e):
            threat = self.data.enemies[e.kind]["threat"] if e.kind else 2
            penalty = max(0, threat - 2) * int(self.fx("talk_threat_penalty"))
            penalty -= sex_mod.persuade(self, e)        # có loại người dễ/khó nghe tùy giới của bạn
            e.sized_up = True
            if self.skill_roll("persuade", -penalty):
                g = [x for x in self.enemies if x is e or (e.group and x.group == e.group)]
                for x in g:
                    x.attitude, x.last_seen_player = "neutral", None
                camp = camps_mod.camp_of(self, e)
                if camp is not None:
                    camp.angry = False                # dàn hoà được với cả xóm
                self.log(f"Bạn giơ hai tay, nói chuyện phải trái. {e.name} hạ vũ khí xuống. "
                         + ("Cả nhóm thôi gây sự." if len(g) > 1 else ""))
                self.companion_event("talk_peace")
            else:
                self.log(f"{e.name} không thèm nghe: \"" + speech.line(self, e, rng_line(self, e, TALK_REFUSE)) + "\"")
            return True
        if getattr(e, "worker", ""):
            return workers_mod.talk(self, e)        # người làm của bạn: hỏi han
        if e.famous:
            return famous_mod.talk(self, e)
        if e.exile:
            return politics.talk(self, e)
        if tavern.is_staff(e) and not self.hostile(e):
            return tavern.staff_talk(self, e)
        if e.role == camps_mod.MERCHANT:
            why = camps_mod.can_trade(self, e)
            if why:
                self.log(why)
            else:
                speech.say(self, e, "{Cau} cần gì cứ coi, giá phải chăng thôi.")
                self.pending_trade = e         # giao diện mở màn mua bán
            return True
        if e.squad and tavern.patron_talk(self, e):
            return True
        rng = random.Random(f"{self.world.seed if self.world else 0}:{self.turn}:{e.x},{e.y}:talk")
        stranger = not speech.familiar(e)
        if stranger and sex_mod.remark(self, e):
            pass                             # câu phản ứng theo giới tính thay cho lời chào
        elif stranger:
            speech.say(self, e, rng.choice(TALK_GREET_POLITE if speech.polite(self, e) else TALK_GREET_RUDE))
        if news_mod.talk_line(self, e):           # tin lớn đã lan tới vùng: kể cho bạn nghe
            pass
        elif rumors_mod.talk_line(self, e) is None:  # đã nghe chuyện về bạn thì kể lại, không thì chỉ đường
            hint = self._talk_hint(rng)
            speech.say(self, e, hint)
        if stranger and speech.polite(self, e) and self.data.rules.get("speech", {}).get("know_after_talk", True):
            e.acquainted = True          # nói chuyện tử tế rồi thì thành người quen
        return True

    def _talk_hint(self, rng: random.Random) -> str:
        """Một câu có ích: chỉ chỗ chứa chưa lục, nơi có manh mối, hay mức nguy hiểm vùng kề bên."""
        me = self.player.pos
        boxes = sorted((b for b in self.containers.values() if not b.opened),
                       key=lambda b: distance(b.pos, me))
        options = []
        if boxes:
            b = boxes[0]
            b.found = True
            name = self.data.containers["kinds"][b.kind]["name"].lower()
            options.append(f"Phía {direction_name(me, b.pos)} có {name}, chưa ai đụng tới đâu. {{Cau}} tới mà lục.")
        for q in self.investigations():
            if q.region == self.region_id and q.anchor:
                options.append(f"Tối qua {{toi}} thấy có gì lạ ở phía {direction_name(me, q.anchor)}. {{Toi}} không dám lại gần.")
        exile_news = politics.rumor(self)
        if exile_news:
            options.append(exile_news)
        if self.world:
            for dx, dy in rng.sample([(1, 0), (-1, 0), (0, 1), (0, -1)], 4):
                nb = self.world.neighbor(self.region_id, dx, dy)
                if nb:
                    words = ["yên ổn", "cũng tạm", "khá nguy hiểm", "nguy hiểm lắm", "đừng có dại mà tới"][min(4, nb["danger"])]
                    options.append(f"{nb['name']} à? Dạo này {words}. {{Cau}} liệu mà đi.")
                    break
        return rng.choice(options) if options else "Sống được qua ngày là may rồi."

    def camps_map(self) -> dict:
        """Khu dân cư đã dựng, theo id vùng (camps.py). Ván lưu cũ chưa có thì tạo rỗng."""
        if "camps" not in self.__dict__:
            self.camps = {}
        return self.camps

    def new_group(self) -> int:
        self._groups += 1
        return self._groups

    def _maybe_neutral(self, members: list[Actor], key: str) -> None:
        """Nhóm toàn người (không hoá dại) có `neutral_chance` là trung lập. RNG riêng theo khoá,
        không làm lệch RNG của thế giới."""
        g = self.new_group()
        for e in members:
            e.group = g
        people = members and all("human" in e.tags and "feral" not in e.tags for e in members)
        if people and random.Random(key).random() < self.data.rules["world"]["neutral_chance"]:
            for e in members:
                e.attitude = "neutral"

    # --- định cư và đồng đội (Phần 10) --------------------------------------------------

    def companion_event(self, name: str) -> None:
        """Báo cho đồng đội biết chuyện vừa xảy ra (họ phản ứng theo tính cách, xem companions.py)."""
        comp.event(self, name)

    def companion_attack_bonus(self, a: Actor) -> int:
        return comp.attack_bonus(self, a)

    def make_companion(self, a: Actor) -> None:
        """Biến một actor thành đồng đội có tính cách (nếu chưa có)."""
        a.companion = True
        if a.mind is None:
            comp.make_mind(self, a, random.Random(f"{self.world.seed if self.world else 0}:{a.name}:{self.turn}:mind"))
        self.log(f"Tính cách của {a.name}: {comp.trait_names(self, a.mind)}.")

    def order_companion(self, index: int, order: str) -> bool:
        team = self.companions()
        if not 0 <= index < len(team) or order not in comp.ORDERS:
            return False
        return comp.give_order(self, team[index], order)

    def hire_companion(self, actor: Actor) -> bool:
        return comp.hire(self, actor)

    def upgrade_companion(self, index: int, kind: str) -> bool:
        team = self.companions()
        if not 0 <= index < len(team):
            return False
        return comp.upgrade(self, team[index], kind)

    def dismiss_companion(self, index: int) -> bool:
        team = self.companions()
        if not 0 <= index < len(team):
            return False
        return comp.dismiss(self, team[index])

    def give_to_companion(self, index: int, what: str, key) -> bool:
        """Đưa đồ cho đồng đội: what = 'gear' (chỉ số trong túi) hoặc 'item' (id vật phẩm)."""
        team = self.companions()
        if not 0 <= index < len(team):
            return False
        a = team[index]
        if what == "gear" and 0 <= key < len(self.inventory):
            g = self.inventory.pop(key)
            a.mind.inventory.append(g)
            name = g.name
        elif what == "item" and self.supplies.get(key, 0) > 0:
            take_supply(self.supplies, key)
            a.mind.supplies[key] += 1
            name = self.item_def(key)["name"]
        else:
            return False
        self.log(f"Bạn đưa {name} cho {a.name}.")
        comp.event_one(self, a, "give_gift")
        changed = comp.best_equipment(self, a)
        if changed:
            self.log(f"{a.name} dùng luôn {', '.join(changed)}.")
        return True

    def take_from_companion(self, index: int, what: str, key) -> bool:
        team = self.companions()
        if not 0 <= index < len(team):
            return False
        m = team[index].mind
        if what == "gear" and 0 <= key < len(m.inventory):
            g = m.inventory.pop(key)
            self.inventory.append(g)
            name = g.name
        elif what == "item" and m.supplies.get(key, 0) > 0:
            take_supply(m.supplies, key)
            self.supplies[key] += 1
            name = self.item_def(key)["name"]
        elif what == "scrap" and m.scrap:
            self.scrap += m.scrap
            name, m.scrap = f"{m.scrap} quan tiền", 0
        else:
            return False
        self.log(f"Bạn lấy {name} của {team[index].name}.")
        return True

    def companions(self) -> list[Actor]:
        return [a for a in self.allies if a.companion and a.active]

    def help_dice(self, skill: str) -> int:
        """Đồng đội đứng gần (`help_radius`) có kỹ năng này: mỗi người +1 xúc xắc, tối đa `help_max`."""
        r = self.data.settlements
        helpers = [a for a in self.companions() if distance(a.pos, self.player.pos) <= r["help_radius"]
                   and a.character.skill_level(skill) > 0]
        return min(len(helpers), r["help_max"])

    def settlement_here(self) -> st.Settlement | None:
        return self.settlement_here_at(self.region_id)

    def settlement_here_at(self, region: str) -> st.Settlement | None:
        """Khu định cư của bạn ở vùng `region` (nếu có)."""
        return next((s for s in self.settlements if s.region == region), None) if self.world else None

    def found_settlement(self) -> bool:
        r = self.data.settlements
        if not self.world:
            self.log("Chỉ lập được khu định cư trong thế giới mở.")
            return False
        if self.settlement_here():
            self.log("Vùng này đã có khu định cư của bạn.")
            return False
        if len(self.settlements) >= r["max_settlements"]:
            self.log(f"Bạn đã có {r['max_settlements']} khu định cư, không lo xuể thêm.")
            return False
        if self.scrap < r["found_cost"]:
            self.log(f"Cần {r['found_cost']} quan tiền để dựng lán, đang có {self.scrap}.")
            return False
        if self.visible_enemies():
            self.log("Không thể dựng trại khi kẻ địch đang ở gần.")
            return False
        self.scrap -= r["found_cost"]
        rng = random.Random(f"{self.world.seed}:settle:{self.region_id}:{self.turn}")
        s = st.found_settlement(self.data, f"s{len(self.settlements) + 1}", self.region_id, self.player.pos,
                                self.climate.day, rng)
        self.settlements.append(s)
        self.map.set_tile(*self.player.pos, Tile.from_data(self.data.tiles["settlement"]))
        self.log(f"Bạn dựng {s.name}. {', '.join(p.name for p in s.settlers)} tới ở. Quản lý ở màn Định cư.")
        return True

    def settle_action(self, action: str, *args) -> bool:
        """Thao tác ở khu định cư vùng này (không tốn lượt): job, upgrade, deposit, withdraw, food,
        recruit, dismiss."""
        s = self.settlement_here()
        if s is None:
            self.log("Vùng này chưa có khu định cư của bạn.")
            return False
        r = self.data.settlements
        try:
            if action == "job":
                p = s.settlers[args[0]]
                job = st.cycle_job(self.data, p)
                self.log(f"{p.name} chuyển sang {r['jobs'][job]['name'].lower()}.")
            elif action == "upgrade":
                self.log(st.upgrade(self.data, s, args[0]))
            elif action == "deposit":
                room = st.storage(self.data, s) - s.materials
                n = min(args[0], self.scrap, room)
                if n <= 0:
                    raise ValueError("Không có quan tiền để gửi, hoặc kho đã đầy.")
                self.scrap -= n
                s.materials += n
                self.log(f"Gửi {n} quan tiền vào kho ({s.materials} vật liệu).")
            elif action == "withdraw":
                n = min(args[0], s.materials)
                if n <= 0:
                    raise ValueError("Kho không còn vật liệu.")
                s.materials -= n
                self.scrap += n
                self.log(f"Rút {n} vật liệu thành quan tiền.")
            elif action == "food":
                room = st.storage(self.data, s) - s.food
                given = 0
                for iid, value in r["food_items"].items():
                    while self.supplies.get(iid, 0) > 0 and room >= value:
                        take_supply(self.supplies, iid)
                        s.food += value
                        room -= value
                        given += value
                for iid, d in list(self.custom_items.items()):    # đồ ăn tự chế
                    while d.get("kind") == "medicine" and self.supplies.get(iid, 0) > 0 and room >= 2 \
                            and any(e["type"] == "heal_resolve" for e in d.get("effects", [])):
                        take_supply(self.supplies, iid)
                        s.food += 2
                        room -= 2
                        given += 2
                if not given:
                    raise ValueError("Không có đồ ăn để gửi (thịt sống, thảo mộc, đồ ăn tự nấu), hoặc kho đầy.")
                self.log(f"Gửi {given} thức ăn vào kho ({s.food}).")
            elif action == "recruit":
                if len(self.companions()) >= r["max_companions"]:
                    raise ValueError(f"Đã có {r['max_companions']} đồng đội đi cùng.")
                if not 0 <= args[0] < len(s.settlers) or s.population <= 1:
                    raise ValueError("Khu định cư cần ít nhất một người ở lại.")
                p = s.settlers.pop(args[0])
                c = st.settler_character(self.data, p)
                occupied = {a.pos for a in self.actors if a.active}
                x, y = nearest(self.zone_cells - occupied, self.player.pos)
                mate = Actor(c, x, y, "&", color="companion", companion=True, speed=self.player.speed)
                self.allies.append(mate)
                self.make_companion(mate)
                self.log(f"{p.name} đi theo bạn. Đồng đội giúp sức: +1 xúc xắc cho kỹ năng họ biết khi đứng gần.")
            elif action == "dismiss":
                back = self.companions()
                if not back:
                    raise ValueError("Không có đồng đội nào đi cùng.")
                for a in back:
                    c = a.character
                    s.settlers.append(st.Settler(c.name, dict(c.attributes),
                                                 {k: c.skills.get(k, 0) for k in ("survival", "tech", "fight")},
                                                 sex=sex_mod.of(self, a)))
                self.allies = [a for a in self.allies if not a.companion]
                self.log(f"{', '.join(a.name for a in back)} ở lại {s.name}.")
            else:
                raise ValueError(f"Không có thao tác '{action}'")
        except ValueError as e:
            self.log(str(e))
            return False
        return False

    def settlements_day(self) -> None:
        for s in self.settlements:
            rng = random.Random(f"{self.world.seed}:{s.id}:day{self.climate.day}")
            danger = self.data.regions[s.region]["danger"]
            for e in st.settlement_day(self.data, s, rng, self.climate.day, danger):
                self.log(f"[{s.name}] {e}")

    def quests_turn(self) -> None:
        self.haunt_turn()
        for q in self.active_quests():
            if q.faction and self.faction_hostile(q.faction):
                self.fail_quest(q, f"{self.faction_name(q.faction)} đã thành kẻ thù của bạn")
                continue
            if q.template == "fetch":
                if self.supplies.get(q.item_id, 0) > 0:
                    del self.supplies[q.item_id]
                    self.complete_quest(q)
            elif q.template == "defend" and q.anchor is not None and self.region_id == q.region:
                inside = distance(self.player.pos, q.anchor) <= q.radius
                if not q.started and inside:
                    q.started = True
                    self.log(f"Bạn tới {q.object_name}. Giữ chỗ trong {q.turns} lượt!")
                    self._spawn_wave(q)
                if not q.started:
                    continue
                if inside:
                    q.progress += 1
                    q.warned = False
                    if q.wave == 1 and q.progress >= q.turns // 2:
                        self._spawn_wave(q)
                    if q.progress >= q.turns:
                        self.complete_quest(q)
                elif not q.warned:
                    q.warned = True
                    self.log(f"Bạn rời {q.object_name}. Quay lại trong vòng {q.radius} ô để giữ chỗ tiếp.")
            elif q.template in tavern.TEMPLATES:
                tavern.quest_turn(self, q)
            elif q.template == "escort":
                ally = next((a for a in self.allies if a.quest == q.id), None)
                if ally is None or (not ally.active and not ally.dying):
                    self.fail_quest(q, f"{q.person[:1].upper() + q.person[1:]} đã chết")
                elif self.region_id == q.dest:
                    self.complete_quest(q)

    def _escort_settles(self, q: Quest) -> None:
        """Hộ tống xong mà bạn có khu định cư: người đó xin về ở."""
        if q.template != "escort" or not self.settlements:
            return
        s = min(self.settlements, key=lambda x: x.population)
        if s.population < st.beds(self.data, s):
            rng = random.Random(f"{q.id}:settle")
            p = st.make_settler(self.data, rng)
            p.name = q.person[:1].upper() + q.person[1:]
            s.settlers.append(p)
            self.log(f"{p.name} cảm ơn bạn và xin về ở {s.name}.")

    def _remove_escort(self, q: Quest) -> None:
        self.allies = [a for a in self.allies if a.quest != q.id]

    def complete_quest(self, q: Quest) -> None:
        q.status = "done"
        rumors_mod.deed(self, "quest", what=q.title)
        bonus = int(q.reward_scrap * self.fx("persuade_reward_per_level") * self.skill("persuade"))
        if bonus:
            q.reward_scrap += bonus
            self.log(f"Bạn khéo mặc cả, được thêm {bonus} quan tiền.")
        self._escort_settles(q)
        self._remove_escort(q)
        reward = roll_loot(self.data, q.reward_loot, self.world_rng)
        self.scrap += q.reward_scrap + reward.scrap
        self.inventory += reward.gear
        for supply, n in reward.items.items():
            self.supplies[supply.id] += n
        got = [f"{q.reward_scrap + reward.scrap} quan tiền"] + ([reward.describe()] if reward.gear or reward.items else [])
        self.log(f"HOÀN THÀNH: {q.title}. Phần thưởng: {', '.join(got)}.")
        self.companion_event("quest_done")
        self.gain_xp(q.reward_xp, "nhiệm vụ")
        if q.faction:
            self.change_reputation(q.faction, 10, "hoàn thành nhiệm vụ")
            politics.quest_supported(self, q)
        if q.exile:
            politics.stage_done(self, q)
        if q.giver:
            tavern.quest_done(self, q)
        if q.story:
            if q.id == "story_final":
                self.world.history.story.advance()
                self.story_end()
            else:
                self.story_next()

    def fail_quest(self, q: Quest, reason: str) -> None:
        q.status = "failed"
        self._remove_escort(q)
        self.log(f"THẤT BẠI: {q.title}. {reason}.")
        self.companion_event("quest_failed")
        politics.stage_failed(self, q)

    def auto_target(self) -> None:
        """Mục tiêu cũ không còn thấy (gục, khuất) thì tự nhắm kẻ địch gần nhất
        (nếu đang bật tự nhắm; tắt thì bỏ mục tiêu, chờ người chơi chọn)."""
        if self._target_valid():
            return
        seen = self.visible_enemies() if self.auto_aim else []
        self.target = seen[0] if seen else None

    @property
    def dev_mode(self) -> bool:
        return self.player.character.immortal

    def set_dev_mode(self, on: bool) -> None:
        """Chế độ dev: nhân vật không chết. Health (và Resolve) rút tới 1 thì dừng,
        chỉ hồi lên được. Ván đã bật dev mode thì bia mộ và bảng điểm ghi chú [dev]."""
        c = self.player.character
        c.immortal = on
        if on:
            self.dev_used = True
            c.dying = False
            c.health, c.resolve = max(1, c.health), max(1, c.resolve)
        self.log("Chế độ dev: " + ("BẬT. Nhân vật không thể chết, HP dừng ở 1." if on else "TẮT."))

    def toggle_dev_mode(self) -> None:
        self.set_dev_mode(not self.dev_mode)

    def toggle_auto_aim(self) -> None:
        self.auto_aim = not self.auto_aim
        self.log("Tự chọn mục tiêu: " + ("BẬT." if self.auto_aim else "TẮT. Bấm Đánh trên người mình muốn đánh."))
        self.auto_target()

    def aimable_at(self, pos: Point) -> Actor | None:
        """Người/vật bắn được ở ô `pos`: còn sống, đang thấy, không phải chính mình."""
        a = self.active_actor_at(*pos)
        return a if a is not None and a is not self.player and pos in self.visible else None

    def aim_info(self, pos: Point) -> tuple[Actor | None, int, str]:
        """(người ở ô đó, khoảng cách, tình trạng) cho màn ngắm. Tình trạng là một
        trong: 'self', 'in', 'out', 'blocked', 'melee_only'."""
        d = distance(self.player.pos, pos)
        actor = self.aimable_at(pos)
        if d == 0:
            return None, 0, "self"
        weapon = usable_weapon(self.player.character)
        band = band_for_distance(self.data, d)
        if band is None or reach_modifier(self.player.character, weapon, band) is None:
            return actor, d, "melee_only" if not is_ranged(weapon) else "out"
        if not has_los(self.map, self.player.pos, pos):
            return actor, d, "blocked"
        return actor, d, "in"

    def fire_at(self, pos: Point) -> bool:
        """Ngắm tay: chọn người ở ô `pos` làm mục tiêu rồi bắn/đánh ngay."""
        actor = self.aimable_at(pos)
        if actor is None:
            self.log("Không có ai ở chỗ đó để bắn.")
            return False
        if self.target is not actor:
            self.target = actor
            self.log(f"Mục tiêu: {actor.name}.")
        return self.try_attack(self.player, actor)

    def _target_valid(self) -> bool:
        return self.target is not None and self.target.active and self.target.pos in self.visible

    def aim_path(self, to: Point | None = None) -> list[tuple[Point, str]]:
        """Đường ngắm từ người chơi qua mục tiêu, kéo dài quá tầm vũ khí vài ô.

        Mỗi ô kèm loại đoạn: tên nấc tầm ('melee', 'near', 'far') nếu vũ khí
        đang cầm với tới ô đó, 'out' nếu ngoài tầm, 'block' ở ô chắn đầu tiên
        (đường dừng tại đó). Không tính ô người chơi. `to` là ô đang ngắm tay
        (mặc định: mục tiêu hiện tại). Rỗng nếu không có gì để ngắm hoặc đang
        cầm vũ khí cận chiến.
        """
        if to is None and not self._target_valid():
            return []
        me, char = self.player.pos, self.player.character
        weapon = usable_weapon(char)
        tx, ty = to if to is not None else self.target.pos
        if not is_ranged(weapon) or (tx, ty) == me:
            return []
        reach = self.data.rules["combat"]["band_max_distance"][weapon.range]
        length = max(reach, distance(me, (tx, ty))) + AIM_OVERSHOOT
        dx, dy = tx - me[0], ty - me[1]
        k = -(-length // max(abs(dx), abs(dy)))  # làm tròn lên
        points = line(me, (tx, ty)) + line((tx, ty), (me[0] + dx * k, me[1] + dy * k))[1:]
        path = []
        for p in points[1:]:
            d = distance(me, p)
            if d > length or not self.map.in_bounds(*p):
                break
            if not self.map.transparent(*p):
                path.append((p, "block"))
                break
            band = band_for_distance(self.data, d)
            ok = band is not None and reach_modifier(char, weapon, band) is not None
            path.append((p, band if ok else "out"))
        return path

    # --- lệnh không tốn lượt -----------------------------------------------

    def cycle_target(self) -> None:
        seen = self.visible_enemies()
        if not seen:
            self.target = None
            self.log("Không thấy kẻ địch nào.")
            return
        if self.target in seen:
            self.target = seen[(seen.index(self.target) + 1) % len(seen)]
        else:
            self.target = seen[0]
        self.log(f"Mục tiêu: {self.target.name}.")

    def set_aim(self, part: str) -> None:
        bp = body_part(self.player.character, part)
        self.aim_part = part
        self.log(f"Nhắm vào: {bp['name'].lower()}.")

    def toggle_push(self) -> None:
        self.auto_push = not self.auto_push
        self.log("Tự push khi trượt: " + ("BẬT." if self.auto_push else "TẮT."))

    # --- lệnh tốn lượt ------------------------------------------------------

    def move_player(self, dx: int, dy: int) -> bool:
        if dx == 0 and dy == 0:            # "đi" tại chỗ: không làm gì (đứng chờ dùng lệnh wait)
            return False
        if self.vehicle is not None:
            return self.drive(dx, dy)
        p = self.player
        slow = wound_rules.speed_percent(self.data, p.character) if p.character.wounds or p.character.scars else 0
        if slow < 0:                       # chân bị thương: có lượt chỉ lê được tại chỗ
            stumble = min(0.9, -slow / 150)
            if random.Random(f"{self.world.seed if self.world else 0}:{self.turn}:limp").random() < stumble:
                self.log("Bạn lê lết" + (" bằng hai tay, gần như không nhích được." if slow <= -100
                                          else " vì vết thương ở chân, lượt này không đi được bước nào."))
                return True
        nx, ny = p.x + dx, p.y + dy
        if self.world and not self.map.in_bounds(nx, ny):
            if p in self.immobilized:
                self.log("Chân bị thương, lượt này không di chuyển được.")
                return False
            ox = dx if not 0 <= nx < self.map.width else 0
            oy = dy if not 0 <= ny < self.map.height else 0
            return self.travel(ox, oy)
        enemy = self.active_actor_at(nx, ny)
        if enemy is not None and enemy in self.allies:
            if p in self.immobilized:
                self.log("Chân bị thương, lượt này không di chuyển được.")
                return False
            enemy.x, enemy.y, p.x, p.y = p.x, p.y, nx, ny
            return True
        if enemy is not None and not self.hostile(enemy) and self._bump_warned is not enemy:
            self._bump_warned = enemy
            who = f"{enemy.name} thuộc {self.faction_name(enemy.faction)}" if enemy.faction and not enemy.attitude \
                else enemy.name
            mood = "biết ơn bạn" if enemy.attitude == "friendly" else "đang trung lập"
            self.log(f"{who} {mood}. Bấm Tấn công nếu thật sự muốn đánh.")
            return False
        if enemy is not None:
            self.target = enemy
            return self.try_attack(p, enemy)
        if p in self.immobilized:
            self.log("Chân bị thương, lượt này không di chuyển được.")
            return False
        if not self.map.walkable(nx, ny):
            name = self.map.tile(nx, ny).name if self.map.in_bounds(nx, ny) else "Rìa bản đồ"
            self.log(f"{name} chắn đường.")
            return False
        p.x, p.y = nx, ny
        pile = self.piles.get(p.pos)
        corpse = self.corpse_at(p.pos)
        if corpse:
            self.log(f"Xác {corpse.name} nằm đây.")
        elif pile and not pile.empty:
            self.log(f"Ở đây có: {pile.describe()}.")
        return True

    # --- phương tiện, năng lượng --------------------------------------------------------

    def drive(self, dx: int, dy: int) -> bool:
        """Lái xe: tiến tối đa `tiles` ô theo hướng (dx, dy), mỗi ô tốn nhiên liệu."""
        v, p = self.vehicle, self.player
        moved = 0
        for _ in range(v.tiles):
            if v.fuel < v.cost:
                self.log(f"{v.name} hết {FUEL_NAMES[v.fuel_kind]}. Nạp thêm (túi đồ) hoặc xuống xe.")
                break
            nx, ny = p.x + dx, p.y + dy
            if self.world and not self.map.in_bounds(nx, ny):
                ox = dx if not 0 <= nx < self.map.width else 0
                oy = dy if not 0 <= ny < self.map.height else 0
                if self.travel(ox, oy):
                    v.fuel -= v.cost
                    return True
                return moved > 0
            other = self.active_actor_at(nx, ny)
            if other is not None:
                if moved == 0 and other not in self.allies:
                    if not self.hostile(other) and self._bump_warned is not other:
                        self._bump_warned = other
                        self.log(f"{other.name} đang trung lập. Bấm Tấn công nếu thật sự muốn đánh.")
                        return False
                    self.target = other
                    return self.try_attack(p, other)
                break
            if not self.map.walkable(nx, ny):
                if moved == 0:
                    self.log(f"{self.map.tile(nx, ny).name if self.map.in_bounds(nx, ny) else 'Rìa bản đồ'} chắn đường.")
                break
            p.x, p.y = nx, ny
            v.x, v.y = nx, ny
            v.fuel -= v.cost
            moved += 1
        return moved > 0

    def vehicle_near(self) -> Vehicle | None:
        """Xe đỗ ở ô người chơi đứng hoặc ô kề bên."""
        return next((v for v in self.vehicles if distance(v.pos, self.player.pos) <= 1), None)

    def interact(self) -> bool:
        """Phím e: xem xét manh mối, làm lễ trừ tà, lên/xuống xe."""
        if self.vehicle is None and self.clue_near() is not None:
            return self.examine_clue()
        if self.vehicle is None and self.haunt_near() is not None:
            items = self.ritual_items()
            if not items:
                self.log(self.data.cases["spirit"]["no_item"])
                return False
            return self.perform_ritual(items[0])
        if self.vehicle is not None:
            v = self.vehicle
            self.vehicle = None
            self.vehicles.append(v)
            c = self.player.character
            c.statuses = [s for s in c.statuses if s.id != "vehicle"]
            self.log(f"Bạn xuống {v.name} ({v.fuel_text()}).")
            return True
        v = self.vehicle_near()
        if v is not None:
            if self.active_actor_at(*v.pos) not in (None, self.player):
                self.log("Có người đứng chắn chỗ xe.")
                return False
            self.vehicles.remove(v)
            self.vehicle = v
            self.player.x, self.player.y = v.pos
            if v.armor:
                from game.items import Status
                self.player.character.statuses.append(Status("vehicle", f"Trong {v.name}", {"armor": v.armor}, None))
            self.log(f"Bạn lên {v.name} ({v.fuel_text()}). Đi nhanh gấp {v.tiles} lần.")
            return True
        self.log("Ở đây không có gì để dùng. (e: lên/xuống xe cạnh bên)")
        return False

    def energy_of(self, item_id: str, fuel_kind: str) -> int:
        """Một món nạp được bao nhiêu nhiên liệu loại `fuel_kind`."""
        return self.data.vehicles["fuels"].get(fuel_kind, {}).get(item_id, 0)

    def refuel_with(self, item_id: str) -> bool | None:
        """Dùng món làm nhiên liệu nếu được. None = món này không phải nhiên liệu cho thứ gì."""
        targets = [v for v in [self.vehicle, self.vehicle_near()] if v is not None]
        name = self.item_def(item_id)["name"]
        for kind in self.data.vehicles["fuels"]:          # xăng dầu, thức ăn cho ngựa trâu...
            amount = self.energy_of(item_id, kind)
            v = next((v for v in targets if v.fuel_kind == kind and v.fuel < v.fuel_max), None) if amount else None
            if v:
                v.fuel = min(v.fuel_max, v.fuel + amount)
                verb = "cho" if kind == "fodder" else "đổ"
                self.log(f"Bạn {verb} {name} vào {v.name}: {v.fuel_text()}." if kind != "fodder"
                         else f"Bạn cho {v.name} ăn {name}: {v.fuel_text()}.")
                return True
        return None

    def corpse_at(self, pos: Point) -> Actor | None:
        return next((e for e in self.enemies if not e.active and not e.dying and e.pos == pos), None)

    # --- lục đồ ------------------------------------------------------------------

    def pile_entries(self, pos: Point | None = None) -> list[tuple[str, object]]:
        """Các món trong đống đồ/xác ở `pos` (mặc định: dưới chân), theo thứ tự hiện
        trong màn lục đồ: trang bị, vật phẩm (theo tên), rồi quan tiền."""
        pile = self.piles.get(pos or self.player.pos)
        return [] if pile is None else entry_list(pile)

    def _transfer(self, pile: Pile, chosen: list[tuple[str, object]]) -> list[str]:
        """Chuyển các món từ `pile` vào túi người chơi. Trả về tên các món đã lấy."""
        taken = []
        for kind, ref in chosen:
            if kind == "gear":
                pile.gear.remove(ref)
                self.inventory.append(ref)
                taken.append(gear_label(ref))
            elif kind == "item":
                n = pile.items.pop(ref)
                self.supplies[ref.id] += n
                taken.append(ref.name + (f" x{n}" if n > 1 else ""))
            else:
                bonus = pile.scrap * self.player.character.perk("scrap_bonus") // 100
                self.scrap += pile.scrap + bonus
                taken.append(f"{pile.scrap + bonus} quan tiền")
                pile.scrap = 0
        return taken

    def loot(self, picks: list[int] | None = None) -> bool:
        """Lấy các món số `picks` (theo pile_entries) hoặc tất cả (None). Tốn 1 lượt."""
        pos = self.player.pos
        pile = self.piles.get(pos)
        entries = self.pile_entries(pos)
        if pile is None or not entries:
            self.log("Ở đây không có gì để lục.")
            return False
        chosen = [entries[i] for i in sorted(set(range(len(entries)) if picks is None else picks))
                  if 0 <= i < len(entries)]
        if not chosen:
            return False
        taken = self._transfer(pile, chosen)
        if pile.empty:
            del self.piles[pos]
        self.log("Bạn lấy: " + ", ".join(taken) + ".")
        return True

    # --- lục chỗ chứa và xác (containers.py) -------------------------------------

    def search_box(self, pos: Point) -> Container | None:
        """Chỗ chứa đã phát hiện ở `pos`, hoặc 'hộp' theo dõi việc lục xác ở `pos`."""
        box = self.containers.get(pos)
        if box is not None:
            return box if box.found else None
        if self.corpse_at(pos) is None:
            return None
        pile = self.piles.get(pos)
        box = self.corpse_boxes.get(pos)
        if box is None or box.pile is not pile:
            box = Container("corpse", pos[0], pos[1], "", pile=pile if pile is not None else Pile())
            self.corpse_boxes[pos] = box
        return box

    def search_name(self, pos: Point) -> str:
        box = self.search_box(pos)
        if box is None:
            return ""
        if box.kind == "corpse":
            return "Xác " + self.corpse_at(pos).name
        return self.data.containers["kinds"][box.kind]["name"]

    def search_done(self, pos: Point) -> bool:
        """Đã lục hết (mọi món đã hiện ra)."""
        box = self.search_box(pos)
        return box is not None and box.opened and box.revealed >= len(entry_list(box.pile))

    def searchable_near(self) -> list[Point]:
        """Các chỗ lục được trong tầm tay (dưới chân và 8 ô quanh): chỗ còn món chưa
        lấy hoặc chưa lục xong đứng trước, theo thứ tự dưới chân rồi các hướng."""
        me = self.player.pos
        spots = [me] + [(me[0] + dx, me[1] + dy) for dx, dy in DIRECTIONS_ALL if (dx, dy) != (0, 0)]
        todo, done = [], []
        for p in spots:
            box = self.search_box(p)
            if box is None:
                continue
            (done if self.search_done(p) and box.pile.empty else todo).append(p)
        return todo + done

    def search_entries(self, pos: Point) -> tuple[list[tuple[str, object]], int, int]:
        """(mọi món, số món đã hiện, số lượt cần cho món kế tiếp; 0 nếu đã lục xong).
        Lần đầu gọi thì đồ bên trong mới được sinh ra."""
        box = self.search_box(pos)
        if box is None:
            return [], 0, 0
        entries = entry_list(box.fill(self.data))
        box.revealed = min(box.revealed, len(entries))
        if box.revealed >= len(entries):
            return entries, box.revealed, 0
        c = self.player.character
        need = entry_turns(self.data, box.kind, entries[box.revealed], c.attributes["wits"], c.effective_skill("force"))
        return entries, box.revealed, need

    def search_step(self, pos: Point) -> bool:
        """Lục thêm một lượt ở `pos`; đủ lượt thì món kế tiếp hiện ra. Tốn 1 lượt."""
        box = self.search_box(pos)
        if box is None or max(abs(pos[0] - self.player.x), abs(pos[1] - self.player.y)) > 1:
            self.log("Không có gì để lục ở đó.")
            return False
        first = not box.opened
        entries, revealed, need = self.search_entries(pos)
        if first and box.kind != "corpse":
            self.log(self.data.containers["kinds"][box.kind]["verb"] + ".")
            camp = camps_mod.here(self)
            if camp is not None and camp.contains(pos) and not camp.angry:   # lục đồ nhà người ta trong xóm
                name = self.data.containers["kinds"][box.kind]["name"].lower()
                if rumors_mod.deed(self, "theft", pos=pos, what=name):
                    self.log("Có người trong xóm nhìn thấy bạn lục đồ...")
        if not need:
            return False
        box.progress += 1
        if box.progress >= need:
            box.revealed += 1
            box.progress = 0
        return True

    def take_found(self, pos: Point, picks: list[int] | None = None) -> bool:
        """Lấy các món đã hiện ra (số thứ tự trong search_entries) hoặc mọi món đã hiện. Tốn 1 lượt."""
        box = self.search_box(pos)
        if box is None or not box.opened:
            return False
        entries = entry_list(box.pile)[:box.revealed]
        idx = sorted(set(range(len(entries)) if picks is None else picks))
        chosen = [entries[i] for i in idx if 0 <= i < len(entries)]
        if not chosen:
            return False
        taken = self._transfer(box.pile, chosen)
        box.revealed -= len(chosen)
        self.companion_event("loot_corpse" if box.kind == "corpse" else "loot_container")
        if box.kind == "corpse" and box.pile.empty and self.piles.get(pos) is box.pile:
            del self.piles[pos]
        self.log("Bạn lấy: " + ", ".join(taken) + ".")
        return True

    def notice_containers(self) -> None:
        """Chỗ chứa ẩn (ngách tường, hốc cây) ở gần: có thể để ý thấy (theo WITS)."""
        rules = self.data.containers["search"]
        wits = self.player.character.attributes["wits"]
        chance = rules["notice_chance"] + rules["notice_per_wits"] * wits
        for box in self.containers.values():
            if box.found or distance(box.pos, self.player.pos) > rules["notice_radius"]:
                continue
            if box.pos not in self.visible:
                continue
            # RNG riêng theo chỗ chứa + lượt: không làm lệch RNG của trận đánh hay thế giới
            if random.Random(f"{box.seed}:{self.turn}").random() < chance:
                box.found = True
                name = self.data.containers["kinds"][box.kind]["name"].lower()
                self.log(f"Bạn để ý thấy {name} ở phía {direction_name(self.player.pos, box.pos)}! "
                         f"Lục ở mục Đồ vật của khu.")

    def corpse_loot(self, e: Actor) -> Pile:
        """Đồ trên xác: chỉ gồm trang bị đang mang và tiền (`scrap`), không rơi vật liệu chế tạo."""
        c, rng = e.character, self.world_rng
        pile = Pile()
        weapon = c.weapon
        if weapon is not None and weapon.category != "natural" and weapon.id != "fists":
            pile.gear.append(weapon)
        pile.gear += [g for g in (c.armor, c.shield) if g is not None]
        tags = self.data.enemies[e.kind]["tags"] if e.kind else []
        for tag in tags:
            rule = self.data.corpses.get(tag)
            if rule is None:
                continue
            if "scrap" in rule:
                pile.scrap += rng.randint(*rule["scrap"])
            elif rule.get("drops"):
                # Quy đổi chiến lợi phẩm xác thành tiền ngẫu nhiên (tăng theo perk loot_bonus)
                bonus = max(0, int(self.player.character.perk("loot_bonus")))
                pile.scrap += rng.randint(2, 10) + (rng.randint(1, 4) if rng.random() < bonus / 100 else 0)
        return pile

    def dismantle_gear(self, index: int) -> int:
        """Rã một món trang bị trong túi đồ để đổi lấy số lượng tiền ngẫu nhiên."""
        from game import currency
        if not (0 <= index < len(self.inventory)):
            return 0
        g = self.inventory.pop(index)
        tier = max(1, g.rating or g.max_rating or 1)
        power = getattr(g, "damage", 0) + getattr(g, "armor_dice", 0) + getattr(g, "bonus", 0)
        lo = max(3, tier * 3 + power)
        hi = max(lo + 5, tier * 9 + power * 3)
        gain = self.world_rng.randint(lo, hi)
        self.scrap += gain
        self.log(f"Rã {g.name}, thu được {currency.fmt(gain)}!")
        return gain

    # --- chế tạo -----------------------------------------------------------------

    def craft_materials(self) -> Counter:
        """Nguyên liệu dùng được để chế: vật phẩm loại 'material' và quan tiền."""
        avail = Counter({iid: n for iid, n in self.supplies.items()
                         if n > 0 and self.item_def(iid)["kind"] == "material"})
        if self.scrap:
            avail[SCRAP] = self.scrap
        return avail

    def plan_craft(self, text: str) -> Plan:
        return plan_craft(self.data, text, self.craft_materials())

    def craftable(self) -> list[Plan]:
        """Mọi món chế được từ nguyên liệu trong túi (xem crafting.craftable)."""
        avail = self.craft_materials()
        return craftable(self.data, avail) + self.workshop_plans(avail) + self.ritual_plans(avail)

    def workshop_plans(self, avail: Counter) -> list[Plan]:
        """Đạn và dụng cụ (workshop.json `recipes`): công thức cố định, hiện khi đủ nguyên liệu."""
        plans = []
        for r in self.data.workshop["recipes"]:
            parts = Counter(r["needs"])
            if r["scrap"]:
                parts[SCRAP] = r["scrap"]
            if all(avail.get(m, 0) >= n for m, n in parts.items()):
                d = self.data.items[r["item"]]
                kind = "đạn" if d["kind"] == "ammo" else "dụng cụ"
                name = d["name"] + (f" x{r['count']}" if r["count"] > 1 else "")
                plans.append(Plan(name, name, "workshop", kind, True, [r["text"], d["description"]], parts,
                                  result={"type": "fixed", "id": r["item"], "count": r["count"]}, turns=r["turns"]))
        return plans

    def ritual_plans(self, avail: Counter) -> list[Plan]:
        """Đồ trừ tà (cases.json `rituals`): công thức cố định, hiện khi đủ nguyên liệu."""
        plans = []
        for r in self.data.cases["rituals"]:
            if all(avail.get(m, 0) >= n for m, n in r["needs"].items()):
                d = self.data.items[r["item"]]
                plans.append(Plan(d["name"], d["name"], "ritual", "đồ trừ tà", True, [d["description"]],
                                  Counter(r["needs"]), result={"type": "fixed", "id": r["item"]}, turns=r["turns"]))
        return plans

    def craft(self, plan: Plan) -> bool:
        """Chế theo kế hoạch: mất `plan.turns` lượt; bị kẻ địch quấy thì bỏ dở, không
        mất nguyên liệu. Xong thì trừ nguyên liệu, tung Kỹ thuật, cất món vào túi."""
        if not plan.ok:
            self.log(plan.missing or "Không chế được món này.")
            return False
        avail = self.craft_materials()
        if any(avail[m] < n for m, n in plan.parts.items()):
            self.log("Không còn đủ nguyên liệu.")
            return False
        if self.visible_enemies():
            self.log("Không thể chế tạo khi kẻ địch đang ở gần.")
            return False
        for _ in range(plan.turns - 1):         # lượt cuối do command() tính
            self.end_turn()
            if self.game_over:
                return False
            if self.visible_enemies():
                self.log(f"Kẻ địch xuất hiện! Bạn bỏ dở việc chế {plan.name}.")
                return False
        for mid, n in plan.parts.items():
            if mid == SCRAP:
                self.scrap -= n
            else:
                take_supply(self.supplies, mid, n)
        self.crafted += 1
        c = self.player.character
        if plan.result.get("type") == "fixed":
            self.supplies[plan.result["id"]] += plan.result.get("count", 1)
            self.log(f"Bạn làm xong {plan.name}. Đã cất vào túi.")
            self.gain_xp(self.data.rules["progression"]["xp_craft"], "chế tạo")
            return True
        made, good = build_item(self.data, plan, f"craft_{self.crafted}", self.rng,
                                c.pool(CRAFT_SKILL, modifier=c.perk("craft_dice") + self.help_dice(CRAFT_SKILL)))
        if isinstance(made, dict):
            same = next((iid for iid, d in self.custom_items.items()
                         if {**d, "id": ""} == {**made, "id": ""}), None)
            iid = same or made["id"]
            self.custom_items.setdefault(iid, made)
            self.supplies[iid] += 1
        else:
            self.inventory.append(made)
        note = " Tay nghề tốt, món này chắc chắn hơn." if good else ""
        self.log(f"Bạn chế xong {plan.name}.{note} Đã cất vào túi.")
        self.companion_event("craft")
        self.gain_xp(self.data.rules["progression"]["xp_craft"], "chế tạo")
        return True

    def pickup(self) -> bool:
        """Lấy hết đồ dưới chân (như lục rồi chọn tất cả)."""
        return self.loot(None)

    def item_def(self, item_id: str) -> dict:
        """Định nghĩa vật phẩm: trong items.json hoặc món tự chế."""
        return self.custom_items.get(item_id) or self.data.items[item_id]

    def inventory_entries(self) -> list[tuple[str, int | str]]:
        """Thứ tự các món trong màn túi đồ: trang bị ("gear", chỉ số trong
        `inventory`; vũ khí trước, giáp sau) rồi vật phẩm ("item", id), xếp theo
        nhóm (thuốc, rượu, thuốc giải chướng, sách, nguyên liệu, đồ cổ
        tranh) rồi theo tên. Màn túi đồ gán
        chữ cái a, b, c... theo đúng thứ tự này."""
        gear = sorted(range(len(self.inventory)), key=lambda i: (not isinstance(self.inventory[i], Weapon), i))

        def item_key(iid: str) -> tuple[int, str]:
            d = self.item_def(iid)
            rank = ITEM_KIND_ORDER.index(d["kind"]) if d["kind"] in ITEM_KIND_ORDER else len(ITEM_KIND_ORDER)
            return rank, d["name"]

        items = sorted(
            (iid for iid, n in self.supplies.items() if n > 0 and self.item_def(iid).get("kind") != "material"),
            key=item_key,
        )
        return [("gear", i) for i in gear] + [("item", iid) for iid in items]

    def examine_entries(self) -> list[tuple[str, str, object]]:
        """Những thứ xem kỹ được (phím v): (nhóm, tên hiện trong danh sách, món).
        Gồm đồ đang dùng, đồ trong túi, rồi đồ dưới chân. Món là Weapon/Armor,
        id vật phẩm (str), hoặc số quan tiền (int)."""
        c = self.player.character
        out: list[tuple[str, str, object]] = []
        for g in (c.weapon, c.armor, c.shield):
            if g is not None and g.id != "fists":
                out.append(("Đang dùng", gear_label(g), g))
        out += [("Trong túi", gear_label(g), g) for g in self.inventory]
        out += [("Trong túi", self.item_def(iid)["name"], iid) for kind, iid in self.inventory_entries() if kind == "item"]
        for kind, ref in self.pile_entries():
            if kind == "gear":
                out.append(("Dưới chân", gear_label(ref), ref))
            elif kind == "item":
                out.append(("Dưới chân", ref.name, ref.id))
            else:
                out.append(("Dưới chân", f"{ref} quan tiền", int(ref)))
        return out

    def examine(self, thing: object) -> Examination:
        """Nhân vật xem kỹ một món (không tốn lượt). Hiểu tới đâu tùy trí thông minh."""
        level = examine_level(self.data, self.player.character)
        if isinstance(thing, (Weapon, Armor)):
            return examine_gear(self.data, thing, level)
        if isinstance(thing, int):
            return examine_scrap(self.data, thing, level)
        return examine_item(self.data, self.item_def(thing), level)

    def use_supply(self, item_id: str) -> bool:
        """Dùng một vật phẩm trong túi (tốn 1 lượt nếu dùng được)."""
        if self.supplies.get(item_id, 0) <= 0:
            self.log("Trong túi không có món đó.")
            return False
        fueled = self.refuel_with(item_id)
        if fueled is not None:
            if fueled:
                take_supply(self.supplies, item_id)
            return fueled
        item = self.item_def(item_id)
        name = item["name"]
        out = use_item(self.player.character, item, self.rng, self.rads,
                       help=self.help_dice(item["skill"]) if "skill" in item else 0)
        if not out.used:
            self.log(*out.messages)
            return False
        if out.keep:      # đồ thời trước chiến tranh: ngắm nghía, nhớ về thế giới cũ, vẫn giữ lại
            self.log(f"Bạn ngắm {name} hồi lâu, nghĩ về thế giới trước {self.data.history['war_name']}. "
                     + " ".join(out.messages))
            return True
        take_supply(self.supplies, item_id)
        self.rads -= out.rads_removed
        self.log(f"Bạn dùng {name}. " + " ".join(out.messages))
        return True

    def equip(self, index: int) -> bool:
        """Cầm/mặc món thứ `index` trong túi; món đang dùng cất vào túi."""
        if not 0 <= index < len(self.inventory):
            self.log("Trong túi không có món đó.")
            return False
        item = self.inventory.pop(index)
        c = self.player.character
        if isinstance(item, Weapon):
            old, c.weapon = c.weapon, item
        elif item.slot == "shield":
            old, c.shield = c.shield, item
        else:
            old, c.armor = c.armor, item
        if old is not None:
            self.inventory.insert(index, old)
        self.log(f"Bạn dùng {gear_label(item)}." + (f" Cất {old.name} vào túi." if old else ""))
        return True

    # --- đi sang vùng khác -----------------------------------------------------

    def travel(self, dx: int, dy: int) -> bool:
        """Bước ra mép bản đồ: sang vùng kề bên theo hướng (dx, dy)."""
        assert self.world is not None
        nb = self.world.neighbor(self.region_id, dx, dy)
        if nb is None and dx and dy:  # đi chéo ở góc: thử từng trục
            if self.world.neighbor(self.region_id, dx, 0):
                dy, nb = 0, self.world.neighbor(self.region_id, dx, 0)
            elif self.world.neighbor(self.region_id, 0, dy):
                dx, nb = 0, self.world.neighbor(self.region_id, 0, dy)
        if nb is None:
            self.log(f"Phía {DIRECTION_NAMES[(dx, dy)]} là vùng hoang chưa ai dám đặt chân. Bạn quay lại.")
            return False
        px, py = self.player.pos
        first = nb["id"] not in self.zones
        self._store_zone()
        self._enter_zone(nb["id"])
        w, h = self.map.width, self.map.height
        tx = 0 if dx > 0 else w - 1 if dx < 0 else min(px, w - 1)
        ty = 0 if dy > 0 else h - 1 if dy < 0 else min(py, h - 1)
        occupied = {e.pos for e in self.enemies if e.active}
        self.player.x, self.player.y = nearest(self.zone_cells - occupied, (tx, ty))
        for ally in self.allies:
            occupied |= {self.player.pos} | {a.pos for a in self.allies if a is not ally}
            ally.x, ally.y = nearest(self.zone_cells - occupied, self.player.pos)
        if self.vehicle:
            self.vehicle.x, self.vehicle.y = self.player.pos
        self.update_fov()
        self.log(f"Bạn đi về phía {DIRECTION_NAMES[(dx, dy)]}, tới {nb['name']} ({nb['province']}).")
        if first:
            self.log(nb["description"])
            self.gain_xp(self.data.rules["progression"]["xp_new_region"], f"tới {nb['name']}")
        return True

    def _store_zone(self) -> None:
        crime_mod.leave_zone(self)          # bỏ đi khi đang bị báo quan: bị truy nã ở vùng này
        workers_mod.strip_zone(self)        # người làm thuê: vào lại vùng thì dựng lại
        alife.leave_zone(self)              # nhóm A-life đi tiếp ngoài màn hình
        bases_mod.leave_zone(self)          # chốt rút kinh nghiệm sau vụ vừa rồi
        self.zones[self.region_id] = ZoneState(self.map, self.enemies, self.env, self.explored,
                                               self.piles, self.zone_cells, self.vehicles, self.containers)

    def _enter_zone(self, region_id: str) -> None:
        zone = self.zones.get(region_id)
        if zone is None:
            layout = self.world.build_zone(region_id, self.climate.phase)
            enemies = [self._make_enemy(eid, *p) for group in layout.groups for eid, p in group]
            self._group_layout(enemies, layout.groups, f"{self.world.seed}:{region_id}")
            env = Environment(layout.game_map, self.data.rules["world"]["gas"], self.world_rng)
            zone = ZoneState(layout.game_map, enemies, env, set(), layout.piles, layout.cells, layout.vehicles,
                             layout.containers)
            fresh = True
            camp_plan = layout.camp
        else:
            fresh = False
        self.region_id = region_id
        self.map, self.enemies, self.env = zone.game_map, zone.enemies, zone.env
        self.explored, self.piles, self.zone_cells = zone.explored, zone.piles, zone.cells
        self.vehicles = zone.vehicles or []
        self.containers = zone.containers if zone.containers is not None else {}
        self.corpse_boxes = {}
        self.target = None
        self.immobilized = set()
        self.noises, self._pending_noises = [], []
        for e in self.enemies:
            e.energy = 0
            e.last_seen_player = None
        for e in self.enemies:
            if not e.faction and e.quest == "":
                self._assign_faction(e)
        for q in self.active_quests():
            self._quest_setup(q)
        if fresh:
            camps_mod.spawn_camp(self, camp_plan, region_id)
            self._spawn_famous()
        politics.sync_zone(self)
        bases_mod.sync(self)
        alife.enter_zone(self)
        workers_mod.sync_zone(self)          # người làm thuê ở vùng này có mặt trên bản đồ

    def _spawn_famous(self) -> None:
        """Người nổi tiếng còn sống ở vùng này (lần đầu vùng được dựng). Xem famous.py."""
        famous_mod.spawn(self)

    def fire(self) -> bool:
        if not self._target_valid():
            seen = self.visible_enemies() if self.auto_aim else []
            self.target = seen[0] if seen else None
        if self.target is None:
            self.log("Không có mục tiêu trong tầm nhìn." if self.auto_aim
                     else "Chưa chọn mục tiêu.")
            return False
        return self.try_attack(self.player, self.target)

    def wait(self) -> bool:
        return True

    def rest(self) -> bool:
        """Nghỉ tới buổi kế tiếp (bình minh, ban ngày, chạng vạng, đêm).

        Dừng sớm khi thấy kẻ địch, bị mất máu, hoặc sau `rest_max_turns` lượt.
        Trả về True nếu đã nghỉ được ít nhất một lượt.
        """
        if not self.climate:
            self.log("Ở đây không có ngày đêm để chờ.")
            return False
        if self.visible_enemies():
            self.log("Không thể nghỉ khi kẻ địch đang ở gần.")
            return False
        phase, hp = self.climate.phase, self.player.character.health
        turns = 0
        for _ in range(self.data.rules["world"]["rest_max_turns"]):
            self.command("wait")
            turns += 1
            if self.game_over or self.climate.phase != phase or self.pending_event is not None:
                break
            if self.visible_enemies():
                self.log("Bạn giật mình tỉnh dậy: có kẻ địch!")
                break
            if self.player.character.health < hp:
                self.log("Bạn bị đánh thức vì đau.")
                break
        minutes = turns * self.data.rules["world"]["minutes_per_turn"]
        self.log(f"Bạn nghỉ {minutes // 60} giờ {minutes % 60} phút. Bây giờ là {self.climate.clock}.")
        if turns >= 12:
            self.companion_event("rest")
        if turns >= 12 and self.player.active and self.skill("survival") and self.skill_roll("survival"):
            found = random.Random(f"{self.world.seed if self.world else 0}:{self.turn}:forage").choice(
                ["thao_moc", "thao_moc", "than_tre", "gao", "muoi_hot"])
            self.supplies[found] += 1
            self.log(f"Lúc nghỉ, bạn kiếm quanh đó được {self.item_def(found)['name']}.")
        return True

    # --- chiến đấu -----------------------------------------------------------

    def attack_option(self, attacker: Actor, defender: Actor) -> tuple[Weapon, str] | None:
        """(vũ khí, tầm) nếu `attacker` đánh được `defender` lúc này, không thì None."""
        weapon = usable_weapon(attacker.character)
        if tavern.bare_hands(self, attacker, defender):
            weapon = Weapon.from_data(self.data, "fists")          # ẩu đả trong quán: tay không
        elif weapon.ammo and weapon.ammo != "self" and self.ammo_left(attacker, weapon) <= 0:
            weapon = Weapon.from_data(self.data, "fists")          # hết đạn: đánh bằng tay không
        band = self.band_between(attacker, defender)
        if band is None or reach_modifier(attacker.character, weapon, band) is None:
            return None
        if not has_los(self.map, attacker.pos, defender.pos):
            return None
        return weapon, band

    def try_attack(self, attacker: Actor, defender: Actor) -> bool:
        option = self.attack_option(attacker, defender)
        if option is None:
            weapon = usable_weapon(attacker.character)
            if not has_los(self.map, attacker.pos, defender.pos):
                self.log(f"Không có đường ngắm tới {defender.name}.")
            else:
                self.log(f"{weapon.name} không với tới {defender.name}.")
            return False
        self.attack(attacker, defender, *option)
        return True

    # --- đạn --------------------------------------------------------------------------

    def ammo_left(self, actor: Actor, weapon: Weapon | None = None) -> int:
        """Số đạn còn cho vũ khí (đang cầm). Vũ khí không cần đạn: rất lớn."""
        weapon = weapon or actor.character.active_weapon()
        if not weapon.ammo or weapon.ammo == "self":
            return 10 ** 6
        if actor.is_player:
            return self.supplies.get(weapon.ammo, 0)
        n = actor.ammo
        if actor.mind is not None:
            n += actor.mind.supplies.get(weapon.ammo, 0)
        return n

    def _use_ammo(self, actor: Actor, weapon: Weapon) -> None:
        """Bắn một phát: trừ một viên; vật ném dùng một lần thì mất khỏi tay (cầm món cùng loại nếu còn)."""
        if not weapon.ammo:
            return
        c = actor.character
        if weapon.ammo == "self":
            if c.weapon is weapon:
                c.weapon = None
                if actor.is_player:
                    spare = next((g for g in self.inventory if isinstance(g, Weapon) and g.id == weapon.id), None)
                    if spare is not None:
                        self.inventory.remove(spare)
                        c.weapon = spare
                        self.log(f"Bạn lấy thêm một {spare.name} ra cầm.")
            return
        if actor.is_player:
            take_supply(self.supplies, weapon.ammo)
            if not self.supplies.get(weapon.ammo):
                self.log(f"Hết {self.item_def(weapon.ammo)['name']}! Chế hoặc tìm thêm đạn.")
        elif actor.ammo > 0:
            actor.ammo -= 1
        elif actor.mind is not None and actor.mind.supplies.get(weapon.ammo, 0) > 0:
            actor.mind.supplies[weapon.ammo] -= 1

    def give_start_ammo(self) -> None:
        """Người chơi bắt đầu ván với một ít đạn cho súng đang cầm."""
        w = self.player.character.weapon
        if w is not None and w.ammo and w.ammo != "self" and w.ammo in self.data.items:
            self.supplies[w.ammo] += self.data.workshop["ammo"]["start_rounds"]

    # --- ném -------------------------------------------------------------------------

    def thrown_weapon(self, weapon: Weapon) -> Weapon:
        """Món đang cầm khi ném đi: tung Bắn (workshop.json `throw`), tầm gần, không cộng xúc xắc trang bị.
        Dao, rựa ném vẫn đau; súng ném chỉ như cục sắt; búa tạ nặng thì khó ném."""
        from dataclasses import replace
        t = self.data.workshop["throw"]
        if weapon.category == "explosive":
            return weapon
        dmg = t["gun_damage"] if weapon.category == "ballistic" else weapon.damage
        dmg = max(1, dmg + t["heavy"].get(weapon.id, 0))
        return replace(weapon, id=weapon.id, category="thrown", skill=t["skill"], damage=dmg, range=t["range"],
                       special=(), ammo="", max_rating=0, rating=0,
                       wound_type=weapon.wound_type or ("blunt" if weapon.category != "melee" else "cut"))

    def throw_at(self, pos: Point) -> bool:
        """Ném món đang cầm vào người/thú ở ô `pos`. Món rơi lại chỗ đó (vật nổ thì mất). Tốn 1 lượt."""
        c = self.player.character
        held = c.weapon
        if held is None or held.id == "fists":
            self.log("Bạn không cầm gì trên tay để ném.")
            return False
        target = self.aimable_at(pos)
        if target is None:
            self.log("Không có ai ở chỗ đó để ném.")
            return False
        thrown = self.thrown_weapon(held)
        band = self.band_between(self.player, target)
        if band is None or reach_modifier(c, thrown, band) is None or not has_los(self.map, self.player.pos, pos):
            self.log(f"{held.name} ném không tới {target.name}.")
            return False
        self.log(f"Bạn ném {held.name} về phía {target.name}!")
        self.target = target
        if thrown is held:                          # vật nổ: ném như bình thường (rồi mất)
            self.attack(self.player, target, held, band)
            return True
        c.weapon = None
        self.attack(self.player, target, thrown, band)
        self.piles.setdefault(target.pos, Pile()).gear.append(held)
        return True

    def attack(self, attacker: Actor, defender: Actor, weapon: Weapon, band: str) -> None:
        held = attacker.character.active_weapon()
        if attacker.is_player and weapon.id == "fists" and held.ammo and held.ammo != "self" \
                and self.ammo_left(attacker, held) <= 0:
            self.log(f"{held.name} hết đạn ({self.item_def(held.ammo)['name']}). Bạn đánh bằng tay không.")
        self._use_ammo(attacker, weapon)
        was_neutral = not self.hostile(defender) and not defender.is_player and defender not in self.allies
        if attacker.is_player and was_neutral and rumors_mod.is_person(defender) and not defender.sized_up:
            rumors_mod.deed(self, "attack_neutral", victim=defender)
        if defender.camp:
            camps_mod.on_member_attacked(self, attacker, defender)
        crime_mod.npc_attack(self, attacker, defender)   # NPC cướp, ẩu đả: người thấy đi báo quan
        if attacker.is_player and getattr(defender, "worker", ""):
            workers_mod.attacked_by_player(self, defender)   # đánh người làm của mình
        if (attacker.is_player or attacker in self.allies) and defender.attitude:
            self.provoke(defender)
        if attacker.is_player and defender.faction and not self.hostile(defender):
            self.change_reputation(defender.faction, -40, f"bạn tấn công {defender.name}")
        tile = self.map.tile(*defender.pos)
        if attacker.is_player:
            part, push_policy = self.aim_part, self.auto_push
        else:
            attr = attacker.character.skill_attribute(weapon.skill)
            part, push_policy = "torso", attacker.character.effective_attribute(attr) >= 2
        help = self.help_dice(weapon.skill) if attacker.is_player else 0
        sneak = attacker.is_player and defender.last_seen_player is None and defender.active
        bases_mod.record(self, attacker, defender, weapon, part, sneak)
        if defender.base and bases_mod.helmet_saves(self, defender, part, self.world_rng):
            self.log(f"Mũ sắt của {defender.name} đỡ được phát nhắm vào đầu.")
            part = "torso"
        if attacker.is_player and defender.last_seen_player is None and self.hostile(defender) and defender.active:
            help += int(self.fx("sneak_attack_dice")) + self.skill("sneak") // 2
            self.log(f"Đánh lén! {defender.name} chưa kịp biết bạn ở đó.")
        if attacker.is_player and self.hostile(defender) and defender.active:
            extra = sex_mod.underestimate(self, defender)
            if extra:
                help += extra
                self.log(f"{defender.name} khinh địch, không kịp thủ thế (+{extra} xúc xắc).")
        if attacker.is_player or defender.is_player:
            (defender if attacker.is_player else attacker).sized_up = True
        if defender.is_player and not attacker.is_player:   # Di chuyển: né, kẻ địch bớt xúc xắc
            help -= self.skill("move") // int(self.fx("move_dodge_per"))
        if attacker.companion:
            help += self.companion_attack_bonus(attacker)
        wound_rng = random.Random(f"{self.world.seed if self.world else 0}:{self.turn}:{attacker.pos}:"
                                  f"{defender.pos}:{defender.character.health}:{len(self.events)}:wound")
        out = resolve_attack(
            attacker.character, defender.character, self.rng, band=band, part=part,
            cover=tile.cover, push_if_failed=push_policy, weapon=weapon, help=help, wound_rng=wound_rng,
        )
        if attacker.is_player and defender.last_seen_player is None and defender.active:
            defender.last_seen_player = attacker.pos
        self.log(*describe(out))
        forensics.fight(self, attacker, defender, weapon, out.damage)   # chỗ ẩu đả, vết máu
        if not defender.active and not defender.is_player and not defender.downed_by:
            defender.downed_by = "player" if attacker.is_player or attacker in self.allies else attacker.name
        kind = self.data.rules["noise"]["categories"].get(weapon.category, "melee")
        if attacker.is_player:
            self.alert_enemies(defender.pos if kind == "explosion" else attacker.pos, kind)
        else:
            self.make_noise(defender.pos if kind == "explosion" else attacker.pos, kind)
        self.events.append(AttackEvent(
            attacker.pos, defender.pos, is_ranged(weapon), out.hit, out.damage,
            not defender.active, attacker.is_player, kind, tuple(defender.tags), self._next_attack_serial(),
        ))
        if out.cover_left < tile.cover:
            self.map.set_tile(*defender.pos, Tile.from_data(self.data.tiles["floor"]))
            self.log(f"{tile.name} chỗ {defender.name} bị phá tan.")
        if out.effect == "immobilize":
            self.immobilized.add(defender)
        if out.wound is not None:
            self._after_wound(defender, out.wound)
        if defender.is_player and out.killed_outright:
            self.death_cause = (f"chết ngay vì {wound_rules.wound_def(self.data, out.wound)['name'].lower()} "
                                f"do {attacker.name} gây ra bằng {weapon.name}")
        if defender.is_player and not defender.active and not self.death_cause:
            self.death_cause = f"bị {attacker.name} hạ bằng {weapon.name}"
        if not defender.active and defender in self.allies and self.can_spare(defender):
            defender.dying = self.data.rules["world"]["dying_turns"]
            self.log(f"{defender.name} gục xuống, đang hấp hối! Bấm Cứu trên dòng của họ.")
        elif not defender.active and defender in self.allies:
            self.log(f"{defender.name} đã gục!" + (" Đồng đội của bạn đã chết." if defender.companion else ""))
        elif not defender.active and not defender.is_player and self.can_spare(defender):
            defender.dying = self.data.rules["world"]["dying_turns"]
            self.log(f"{defender.name} gục xuống, đang hấp hối. Bấm Cứu hoặc Kết liễu trên dòng của họ.")
            self._enemy_defeated(defender)
            if attacker.is_player and defender.kind:
                threat = self.data.enemies[defender.kind]["threat"]
                self.gain_xp(threat * self.data.rules["progression"]["xp_per_threat"], f"hạ {defender.name}")
            self._after_defeat(attacker, defender)
        elif not defender.active and not defender.is_player:
            self.log(f"{defender.name} đã bị hạ.")
            if attacker.is_player:
                self._kill_deed(defender, was_neutral)
            if defender.famous:
                famous_mod.on_death(self, defender, "bạn" if attacker.is_player else attacker.name)
            self._enemy_down(defender)
            if attacker.is_player:
                self.kills += 1
            if attacker.is_player and defender.faction:
                self.change_reputation(defender.faction, -10, f"bạn giết {defender.name}")
            if attacker.is_player and defender.kind:
                threat = self.data.enemies[defender.kind]["threat"]
                self.gain_xp(threat * self.data.rules["progression"]["xp_per_threat"], f"hạ {defender.name}")
            self._after_defeat(attacker, defender)

    def _kill_deed(self, e: Actor, was_neutral: bool) -> None:
        """Người chơi vừa hạ `e`: ai thấy thì thành tin đồn (giết người vô tội, hạ kẻ thù, giúp xóm)."""
        camp = camps_mod.here(self)
        if e.famous:
            rumors_mod.deed(self, "kill_famous", victim=e, pos=e.pos)
        elif was_neutral and rumors_mod.is_person(e):
            rumors_mod.deed(self, "kill_neutral", victim=e, pos=e.pos)
        elif camp is not None and camps_mod.is_threat(self, camp, e) and camp.contains(e.pos, 3):
            rumors_mod.deed(self, "camp_defense", victim=e, pos=e.pos)
        elif self.data.enemies.get(e.kind, {}).get("threat", 0) >= 2:
            rumors_mod.deed(self, "kill_hostile", victim=e, pos=e.pos)

    def _after_wound(self, a: Actor, w) -> None:
        """Vết thương vừa có: đứt lìa tay cầm vũ khí thì vũ khí rơi xuống đất."""
        d = wound_rules.wound_def(self.data, w)
        c = a.character
        hand = wound_rules.rules(self.data)["weapon_hand"]
        if d.get("sever") and w.location == hand and c.weapon is not None and c.weapon.id != "fists":
            weapon, c.weapon = c.weapon, None
            self.piles.setdefault(a.pos, Pile()).gear.append(weapon)
            self.log(f"{weapon.name} của {a.name} rơi xuống đất.")

    def wounds_treatable(self) -> list:
        """Vết thương của người chơi cần chữa (theo thứ tự trong danh sách vết thương)."""
        return [w for w in self.player.character.wounds if wound_rules.needs_treatment(self.data, w)]

    def treat_wound(self, index: int) -> bool:
        """Chữa một vết thương của người chơi (phím W). Cần vật phẩm theo vết thương, tốn nhiều
        lượt, tung Chữa trị cộng độ khó. Thành công: cầm máu, bắt đầu lành theo ngày. Thất bại:
        mất một phần thời gian và một món vật phẩm, vết thương vẫn như cũ."""
        todo = self.wounds_treatable()
        if not 0 <= index < len(todo):
            self.log("Không có vết thương đó để chữa.")
            return False
        w = todo[index]
        d = wound_rules.wound_def(self.data, w)
        missing = wound_rules.missing_items(self.data, w, self.supplies)
        if missing:
            need = ", ".join(f"{n} {self.item_def(i)['name']}" for i, n in missing.items())
            self.log(f"Chữa {d['name'].lower()} còn thiếu: {need}.")
            return False
        if self.visible_enemies():
            self.log("Không thể chữa vết thương khi kẻ địch đang ở gần.")
            return False
        t = d["treat"]
        ok = self.skill_roll("heal", t["diff"] + self.help_dice("heal"))
        if ok:
            for iid, n in t["items"].items():
                take_supply(self.supplies, iid, n)
            wound_rules.mark_treated(self.data, w)
            turns = t["turns"]
            self.log(f"Bạn chữa {wound_rules.describe(self.data, w).lower()}: xong. "
                     f"Vết thương sẽ lành sau khoảng {d['days']} ngày.")
        else:
            if t["items"]:
                first = next(iter(t["items"]))
                take_supply(self.supplies, first)
                lost = f" Phí mất một {self.item_def(first)['name']}."
            else:
                lost = ""
            turns = max(1, int(t["turns"] * wound_rules.rules(self.data)["fail_turns_frac"]))
            self.log(f"Bạn loay hoay chữa {d['name'].lower()} nhưng không được.{lost}")
        for _ in range(turns):
            self.command("wait")
            if self.game_over or self.visible_enemies():
                if self.visible_enemies():
                    self.log("Có kẻ địch! Bạn phải dừng tay.")
                break
        return True

    def bleed_turn(self) -> None:
        """Vết thương chưa sơ cứu làm mất máu dần, cả người chơi lẫn NPC."""
        rng = random.Random(f"{self.world.seed if self.world else 0}:{self.turn}:bleed")
        for a in [self.player, *self.allies, *self.enemies]:
            c = a.character
            if not a.active or not c.wounds:
                continue
            lost = wound_rules.bleed_tick(self.data, c, rng)
            if not lost:
                continue
            if a.is_player:
                c.take_damage(lost, rng, injury_table=False)
                self.log("Bạn mất máu vì vết thương chưa băng bó." if c.health else "Bạn gục xuống vì mất quá nhiều máu.")
                if not a.active and not self.death_cause:
                    self.death_cause = "mất quá nhiều máu"
            else:
                self.hurt_npc(a, lost, " vì mất máu", rng)

    def hurt_npc(self, a: Actor, amount: int, why: str, rng: random.Random) -> None:
        """NPC mất máu không qua đòn đánh (chảy máu, thời tiết): gục thì người hấp hối (cứu được),
        còn thú / máy chết luôn và rơi đồ. `why`: vd. " vì mất máu" (rỗng nếu đã có lời kể riêng)."""
        a.character.take_damage(amount, rng, injury_table=False)
        if a.active:
            return
        if self.can_spare(a):
            a.dying = self.data.rules["world"]["dying_turns"]
            if a.pos in self.visible:
                self.log(f"{a.name} gục xuống{why}, đang hấp hối.")
        elif a in self.enemies:
            if a.pos in self.visible:
                self.log(f"{a.name} gục chết{why}.")
            self._enemy_down(a)

    def _after_defeat(self, attacker: Actor, defender: Actor) -> None:
        """Đồng đội hạ địch được XP; người chơi hạ thì đồng đội phản ứng; hết địch là thắng trận."""
        if attacker.companion and defender.kind:
            threat = self.data.enemies[defender.kind]["threat"]
            comp.gain_xp(self, attacker, threat * self.data.rules["progression"]["xp_per_threat"])
        if attacker.is_player:
            self.companion_event("kill_enemy")
        if not self.visible_enemies() and self.companions():
            self.companion_event("won_fight")

    def _enemy_down(self, e: Actor) -> None:
        """Kẻ địch vừa gục hẳn: bỏ chọn mục tiêu, tính nhiệm vụ, rơi đồ theo bảng loot."""
        self._enemy_defeated(e)
        self._enemy_died(e)

    def _enemy_defeated(self, e: Actor) -> None:
        """Bị đánh bại (chết hoặc hấp hối): bỏ chọn mục tiêu, tính nhiệm vụ tiêu diệt."""
        if self.target is e:
            self.target = None
        politics.member_defeated(self, e)
        q = self.quest_by_id(e.quest)
        if q is not None and q.status == "active" and q.template == "kill":
            q.progress += 1
            self.log(f"Nhiệm vụ \"{q.title}\": {q.progress_text()}.")
            if q.progress >= q.count:
                self.complete_quest(q)

    def _enemy_died(self, e: Actor) -> None:
        """Chết hẳn: thành xác, rơi đồ."""
        e.died_turn = self.turn                      # phân tích xác: chết cách đây bao lâu
        workers_mod.actor_died(self, e)              # người làm thuê của bạn chết
        ranking.on_death(self, e)
        politics.actor_died(self, e)
        alife.actor_died(self, e)
        bases_mod.actor_died(self, e)
        tavern.actor_died(self, e)
        if not e.kind:
            return
        pile = self.corpse_loot(e)
        pile.merge(roll_loot(self.data, self.data.enemies[e.kind]["loot_table"], self.world_rng))
        npc_loot.drop_bag(e, pile)                   # đồ đã lục từ xác khác
        w = e.character.weapon
        if e.ammo > 0 and w is not None and w.ammo in self.data.items and self.data.workshop["ammo"]["drop_leftover"]:
            pile.items[Supply.from_data(self.data, w.ammo)] += e.ammo
            e.ammo = 0
        if not pile.empty:
            self.piles.setdefault(e.pos, Pile()).merge(pile)

    # --- lượt kẻ địch -------------------------------------------------------

    # --- tiếng động ------------------------------------------------------------

    def _next_attack_serial(self) -> int:
        n = self.__dict__.get("_attack_serial", 0) + 1
        self._attack_serial = n
        return n

    def make_noise(self, pos: Point, kind: str) -> None:
        """Ghi một tiếng động ở `pos`. Cuối lượt (`hear_noises`), tiếng nào người chơi
        nghe được (trong bán kính của loại tiếng) mà không thấy nguồn thì hiện dấu."""
        self._pending_noises.append(Noise(pos, kind, self.turn))

    def alert_enemies(self, pos: Point, kind: str) -> list[Actor]:
        """Người chơi gây tiếng động ở `pos` (bắn, nổ, đánh nhau): kẻ địch thù địch
        trong bán kính nghe (bán kính của loại tiếng × `enemy_hearing`) lần tới chỗ
        người chơi đang đứng, kể cả khi chưa thấy. Trả về những kẻ vừa bị kéo tới."""
        rules = self.data.rules["noise"]
        reach = rules["kinds"][kind]["radius"] * rules["enemy_hearing"]
        drawn = []
        for e in self.enemies:
            if e.active and self.hostile(e) and distance(e.pos, pos) <= reach:
                e.last_seen_player = self.player.pos
                drawn.append(e)
        return drawn

    def hear_noises(self) -> list[Noise]:
        """Xét các tiếng trong lượt vừa rồi; trả về tiếng mới nghe được."""
        rules = self.data.rules["noise"]
        me = self.player.pos
        heard: list[Noise] = []
        for n in self._pending_noises:
            d = distance(me, n.pos)
            if n.pos in self.visible or d == 0 or d > rules["kinds"][n.kind]["radius"]:
                continue
            if any(h.kind == n.kind and distance(h.pos, n.pos) <= 2 for h in heard):
                continue          # cùng một chỗ ồn: chỉ tính một lần
            heard.append(n)
        self._pending_noises = []
        linger = rules["linger_turns"]
        self.noises = [n for n in self.noises if self.turn - n.turn <= linger] + heard
        self.fresh_noises += heard
        for n in heard:
            quiet = rules["linger_turns"] * 2 if n.kind == "footsteps" else 0
            if self.turn - self._noise_logged.get(n.kind, -999) <= quiet:
                continue
            self._noise_logged[n.kind] = self.turn
            d = distance(me, n.pos)
            how_far = "rất gần" if d <= 6 else "gần đây" if d <= 12 else "vọng lại từ xa"
            self.log(f"{rules['kinds'][n.kind]['text']} ở phía {direction_name(me, n.pos)}, {how_far}.")
        return heard

    def enemy_turn(self, e: Actor) -> None:
        if crime_mod.busy(e) and not self.hostile(e) and crime_mod.act(self, e):
            return                                  # đang đi báo quan / lính canh đang lo một vụ (crime.py)
        if e.camp:
            camps_mod.member_turn(self, e)            # người trong xóm: chạy, đánh, về chỗ (camps.py)
            return
        if (e.last_seen_player is None or not self.hostile(e)) and alife.fight_rivals(self, e):
            return                                  # đánh nhau với nhóm / phe thù địch (A-life)
        if not self.hostile(e):
            if not e.remarked and e.pos in self.visible and distance(e.pos, self.player.pos) <= 3                     and sex_mod.matching(self, e):
                sex_mod.remark(self, e)      # người trung lập tới gần: phản ứng theo giới tính
            self._idle_turn(e)
            return
        sight = bases_mod.sight(self, e, self.enemy_sight_radius())
        if e.last_seen_player is None and not bases_mod.vigilant(self, e):   # Lén lút làm nó nhìn kém đi
            sight = max(int(self.fx("sneak_min_sight")), sight - self.skill("sneak") * int(self.fx("sneak_sight_per_level")))
        player = self.player
        sees = distance(e.pos, player.pos) <= sight and has_los(self.map, e.pos, player.pos)
        if sees:
            if e.last_seen_player is None and e.pos in self.visible:
                sex_mod.remark(self, e)      # câu nói khi mới thấy bạn, tùy giới tính (sex.py)
            e.last_seen_player = player.pos
        prey = camps_mod.prey_for(self, e, sight)    # kẻ thù chung vào xóm: đánh cả dân trong xóm
        if prey is not None and (not sees or distance(e.pos, prey.pos) < distance(e.pos, player.pos)):
            option = self.attack_option(e, prey)
            if option is not None:
                self.attack(e, prey, *option)
                return
            if e not in self.immobilized:
                camps_mod._step(self, e, prey.pos)
            return
        if e.last_seen_player is None:
            self._idle_turn(e)
            return
        if sees:
            option = self.attack_option(e, player)
            if option is not None:
                self.attack(e, player, *option)
                return
        for ally in self.allies:
            if ally.active and distance(e.pos, ally.pos) <= sight and has_los(self.map, e.pos, ally.pos):
                option = self.attack_option(e, ally)
                if option is not None:
                    self.attack(e, ally, *option)
                    return
        if e in self.immobilized:
            return
        goal = player.pos if sees else e.last_seen_player
        blocked = {a.pos for a in self.actors if a.active and a is not e}
        step = next_step(self.map, e.pos, goal, blocked)
        if step is not None and self.active_actor_at(*step) is None and self.map.walkable(*step):
            e.x, e.y = step
        if not sees and e.pos == e.last_seen_player:
            e.last_seen_player = None  # tới nơi mà không thấy ai: mất dấu

    def _idle_turn(self, e: Actor) -> None:
        """NPC không có việc gì gấp: trú mưa, lục xác, đi tiếp đường của nhóm, hoặc lang thang."""
        if weather_ai.seek(self, e) or npc_loot.scavenge(self, e):
            return
        if e.squad and alife.squad_step(self, e):
            return
        self.wander(e)

    def wander(self, e: Actor) -> None:
        """Kẻ địch chưa phát hiện ai: thỉnh thoảng bước ngẫu nhiên, không đi xa chỗ sinh ra."""
        world = self.data.rules["world"]
        if e in self.immobilized or self.world_rng.random() >= world["wander_chance"]:
            return
        options = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                p = (e.x + dx, e.y + dy)
                if (dx or dy) and self.map.walkable(*p) and self.active_actor_at(*p) is None                         and distance(p, e.home) <= world["wander_radius"]:
                    options.append(p)
        if options:
            e.x, e.y = self.world_rng.choice(options)

    def environment_turn(self) -> None:
        """Môi trường đổi một nhịp, rồi khí độc làm hại ai đứng trong khí đặc."""
        self.env.tick()
        for a in self.actors:
            if a.is_player and a.character.has_special("hold_breath"):
                continue                      # mutation Phổi kép: khí độc không làm hại
            if a.active and self.env.harms(a.pos, list(a.tags)):
                if a.is_player and self.world_rng.random() < self.fx("endure_gas_per_level") * self.skill("endure"):
                    self.log("Bạn nín thở, gồng mình chịu được làn khí độc.")
                    continue
                a.character.take_damage(1, self.world_rng)
                if a.is_player:
                    self.log("Khí độc xộc vào phổi, bạn mất 1 máu.")
                    if not a.active and not self.death_cause:
                        self.death_cause = "chết ngạt trong khí độc"
                elif a.pos in self.visible:
                    self.log(f"{a.name} ho sặc sụa trong làn khí độc.")
                if not a.active and not a.is_player:
                    self.log(f"{a.name} gục xuống vì khí độc.")
                    self._enemy_down(a)

    # --- Phần 6: thời gian, gặp gỡ, lam chướng -------------------------------------

    def wounds_day(self) -> None:
        """Qua một ngày: vết thương đã chữa lành dần; đồng đội tự băng bó cho nhau."""
        healed, scars = wound_rules.tick_day(self.data, self.player.character)
        for w in healed:
            self.log(f"Vết thương đã lành: {wound_rules.describe(self.data, w)}.")
        for s in scars:
            fx = wound_rules.fx_text(self.data, s.fx)
            self.log(f"Vết thương để lại di chứng vĩnh viễn: {s.name}" + (f" ({fx})." if fx else "."))
        for a in self.companions():
            wound_rules.auto_treat(self.data, a.character)
            wound_rules.tick_day(self.data, a.character)

    def natural_recovery(self) -> None:
        """Không thấy kẻ địch thì cứ `regen_every` lượt hồi 1 máu và 1 Resolve
        (không hồi khi còn vết thương đang chảy máu)."""
        if wound_rules.bleeding(self.data, self.player.character):
            self._regen = 0
            return
        if self.visible_enemies():
            self._regen = 0
            return
        self._regen += 1
        from game.aging import heal_mult
        if self._regen >= self.data.rules["world"]["regen_every"] / heal_mult(self):   # trẻ hồi nhanh, già hồi chậm
            self._regen = 0
            c = self.player.character
            c.restore_health(1)
            c.restore_resolve(1)

    def climate_turn(self) -> None:
        day, sky = self.climate.day, self.climate.weather_id
        for msg in self.climate.tick(self.world_rng):
            self.log(msg)
        if self.climate.weather_id != sky:
            weather_ai.weather_changed(self)
        if self.climate.day != day:            # qua ngày mới: thương tích lành dần, khu định cư làm việc
            self.day_hooks()
        if self.world:
            from game import events
            events.check(self)                 # mỗi ngày hai cơ hội có chuyện bất ngờ (events.py)
        self.env.decay_bonus = self.climate.weather["gas_decay_bonus"]
        alife.turn(self)                       # các nhóm sống ngoài màn hình

    def day_hooks(self) -> None:
        """Mọi việc của một ngày mới (gọi khi đồng hồ sang ngày, kể cả lúc Sống qua ngày, rest.py)."""
        from game import aging, dates
        self.data.runtime["year"] = dates.year(self)   # đồ theo thời kỳ (eras.py)
        for injury in self.player.character.tick_day():
            self.log(f"Thương tích đã lành: {injury.name}.")
        self.wounds_day()
        self.settlements_day()
        camps_mod.new_day(self)            # người buôn bày hàng mới
        rumors_mod.new_day(self)           # tin đồn lan sang vùng bên cạnh
        news_mod.new_day(self)             # tin lớn (lịch sử, phe phái) lan dần từng vùng
        crime_mod.new_day(self)            # hết hạn truy nã
        politics.new_day(self)             # phe phái đánh nhau, chiếm vùng, nổi lên, sụp đổ
        economy.new_day(self)              # chợ, xưởng, tiêu thụ, ngân khố, nhóm A-life mua bán, kinh doanh
        bases_mod.new_day(self)            # chốt khép vụ việc hôm trước, đổi cách phòng thủ
        if self.world:
            from game import timeline
            timeline.new_day(self)          # sự kiện lịch sử đúng ngày (hoặc rẽ hướng nếu người chơi đủ ảnh hưởng)
        for msg in aging.birthday(self):   # sinh nhật: già đi, có thể qua đời vì tuổi già
            self.log(msg)
        from game import family
        family.day(self)                   # có mang, sinh nở, con cái lớn lên (dòng tộc)
        workers_mod.sync_zone(self)        # người làm thuê mới thuê / vừa bỏ việc / đi áp tải về

    def encounter_turn(self) -> None:
        """Chuyện cũ kéo theo người tìm tới (tin đồn). Kẻ địch lạ không tự hiện ra mỗi lượt nữa:
        chúng phục kích khi bạn đi từ khu này sang khu khác (areas.py) hoặc tới trong sự kiện
        mỗi ngày (events.py)."""
        rumors_mod.maybe_event(self)

    def radiation_level(self, p: Point) -> int:
        """Mức lam chướng ở ô `p`: ô nóng nhất trong vòng 1 ô, cộng lam chướng nền của
        vùng và mưa chướng khí nếu đứng ngoài trời."""
        level = max(self.map.tile(p[0] + dx, p[1] + dy).radiation
                    for dx, dy in DIRECTIONS_ALL if self.map.in_bounds(p[0] + dx, p[1] + dy))
        if self.climate and not self.map.tile(*p).roof:
            level += self.world.radiation(self.region_id) + self.climate.weather["radiation"]
        return level

    def radiation_turn(self, level: int | None = None) -> None:
        """Mỗi mức lam chướng có `rad_gain_chance` cho 1 điểm lam chướng; cứ đủ `rads_per_damage`
        điểm thì mất 1 máu. Trạng thái `rad_resist` (vd. viên i-ốt) giảm xác suất đó
        theo phần trăm."""
        w = self.data.rules["world"]
        if level is None:
            level = self.radiation_level(self.player.pos)
        if level and not self._exposed:
            self.log("Máy đếm Geiger kêu lách tách. Nơi này nhiễm lam chướng.")
        self._exposed = level > 0
        chance = w["rad_gain_chance"] * (100 - self.player.character.status_modifier(RAD_RESIST)) / 100
        chance *= max(self.fx("endure_min_factor"), 1 - self.fx("endure_rad_per_level") * self.skill("endure"))
        gained = sum(self.world_rng.random() < chance for _ in range(level))
        if not gained:
            return
        before, self.rads = self.rads, self.rads + gained
        hits = self.rads // w["rads_per_damage"] - before // w["rads_per_damage"]
        if hits and self.player.character.has_special("rad_heal"):
            got = self.player.character.restore_health(hits)
            if got:
                self.log(f"Lam chướng ngấm vào người (chướng {self.rads}). Cơ thể quen thủy thổ, lại khỏe ra: hồi {got} máu.")
        elif hits:
            self.player.character.take_damage(hits, self.world_rng)
            if not self.player.active and not self.death_cause:
                self.death_cause = "nhiễm lam chướng"
            self.log(f"Lam chướng ngấm vào người (chướng {self.rads}). Bạn sốt rét run, mất {hits} máu.")

    def end_turn(self) -> None:
        """Thời gian trôi một hành động của người chơi: kẻ địch tích năng lượng
        theo tốc độ và hành động mỗi khi đủ, rồi tới lượt môi trường."""
        cost = self.data.rules["world"]["action_cost"]
        self.immobilized.discard(self.player)
        camps_mod.camp_turn(self)                    # xóm có kẻ thù chung vào thì báo động
        crime_mod.zone_turn(self)                    # đang bị truy nã: lính canh thấy mặt là tới bắt
        news_mod.zone_turn(self)                     # tin mới tới vùng: người đưa tin tìm tới
        self.allies_turn()
        for e in list(self.enemies):             # có người rời vùng giữa lượt (A-life)
            if not e.active or e not in self.enemies:
                continue
            start = e.pos
            slow = max(-90, wound_rules.speed_percent(self.data, e.character)) if e.character.wounds else 0
            e.energy += e.speed * (100 + slow) // 100 * cost // self.player.speed
            while e.energy >= cost and e.active and self.player.active and e in self.enemies:
                e.energy -= cost
                self.enemy_turn(e)
                self.immobilized.discard(e)
            e.moved = e.pos != start
            if e.moved:
                forensics.footprint(self, e, start)      # dấu chân để phân tích, truy vết
            if e.active and e.pos != start and self.hostile(e):
                self.make_noise(e.pos, "footsteps")
        if self.player.active:
            for msg in tick_statuses(self.player.character):
                self.log(msg)
            self.natural_recovery()
            if self.climate:
                self.climate_turn()
            self.environment_turn()
            self.radiation_turn()
            if self.world and self.player.active:
                self.encounter_turn()
            self.quests_turn()
        self.dying_turn()
        self.bleed_turn()
        weather_ai.hazard_turn(self)                 # ngoài trời giữa giông bão / mưa xạ
        tavern.brawl_turn(self)                      # khách thù nhau trong quán: có khi ẩu đả
        forensics.tick(self)                         # dấu vết cũ mất dần, mưa xoá dấu chân
        if self.companions() and self.turn % 20 == 0:
            if self.climate and self.climate.weather["rain"]:
                self.companion_event("rain")
            if self.radiation_level(self.player.pos):
                self.companion_event("radiation")
            c = self.player.character
            if c.health <= c.health_max // 3:
                self.companion_event("low_health")
        self.turn += 1
        self.update_fov()
        if self.player.active:
            self.notice_containers()
        self.hear_noises()
        self.auto_target()
        if not self.player.active:
            self.log("Bạn đã gục ngã. Hết game.")
        elif self.won:
            self.log("Bạn đã dọn sạch khu vực!")

    # --- điều phối lệnh -----------------------------------------------------

    def command(self, name: str, *args) -> bool:
        """Thực hiện lệnh. Trả về True nếu lệnh tốn lượt (kẻ địch đã hành động)."""
        self.events = []
        self.fresh_noises = []
        if self.game_over:
            return False
        turn_actions = {"move": self.move_player, "fire": self.fire, "wait": self.wait,
                        "pickup": self.pickup, "equip": self.equip, "use": self.use_supply,
                        "loot": self.loot, "craft": self.craft, "interact": self.interact,
                        "found": self.found_settlement, "fire_at": self.fire_at,
                        "search": self.search_step, "take": self.take_found,
                        "spare": self.spare, "execute": self.execute, "talk": self.talk, "ritual": self.perform_ritual,
                        "clue": self.examine_clue,
                        "throw": self.throw_at,
                        "analyze": lambda pos=None: forensics.analyze(self, pos),
                        "salvage": lambda pos, smash=False: workshop_mod.salvage_object(self, pos, smash),
                        "salvage_bag": lambda kind, ref, smash=False: workshop_mod.salvage_bag(self, kind, ref, smash)}
        free_actions = {"target": self.cycle_target, "aim": self.set_aim, "push": self.toggle_push,
                        "spend": self.spend_point, "accept_quest": self.accept_quest,
                        "abandon_quest": self.abandon_quest, "story_choice": self.story_choice,
                        "settle": self.settle_action, "autoaim": self.toggle_auto_aim,
                        "dev": self.toggle_dev_mode, "recruit": self.recruit, "order": self.order_companion,
                        "hire": self.hire_companion, "upgrade_companion": self.upgrade_companion,
                        "dismiss_companion": self.dismiss_companion,
                        "give": self.give_to_companion, "take_back": self.take_from_companion,
                        "fast_travel": self.fast_travel, "accuse": self.accuse,
                        "exile_answer": lambda accept: politics.answer(self, accept),
                        "board_accept": lambda region, index: tavern.accept(self, region, index),
                        "biz": self.business_action,
                        "dismantle": self.dismantle_gear}
        if name == "quit":
            self.quit = True
            return False
        if name == "rest":   # nhiều lượt liền, mỗi lượt tự gọi end_turn qua lệnh "wait"
            return self.rest()
        if name == "live":   # Sống qua ngày (rest.py): nhiều ngày liền, không chạy từng lượt
            from game import rest as rest_mod
            return rest_mod.live(self, *args).days > 0
        if name == "arrest":  # bị lính canh bắt: nộp phạt / đút lót / chịu tội / chống lại (crime.py)
            done = crime_mod.resolve_arrest(self, *args)
            if done and self.player.active and not self.pending_arrest:
                self.end_turn()
            return done
        if name == "treat":  # chữa vết thương: nhiều lượt liền như nghỉ
            return self.treat_wound(*args)
        if name in free_actions:
            free_actions[name](*args)
            return False
        if name not in turn_actions:
            raise ValueError(f"Lệnh không tồn tại '{name}'")
        before = self.player.pos
        self.player_moved = False
        if turn_actions[name](*args):
            self.player_moved = self.player.pos != before
            self.end_turn()
            return True
        return False
