"""Hàm dùng chung cho các test: nhân vật thử, thế giới mở, đọc chữ của một khung hình.

Mỗi file test vẫn nạp `DATA` riêng (để test này chỉnh dữ liệu không lan sang file khác), rồi
truyền vào đây.
"""

from game.character import Character
from game.gear import Weapon


def veteran(data, weapon: str = "sung_kip") -> Character:
    """Người chơi thử đã quen trận: STR 3 AGI 3 WITS 2 EMP 2, Cận chiến 2, Bắn 2."""
    c = Character(data=data, name="Bạn", attributes={"strength": 3, "agility": 3, "wits": 2, "empathy": 2},
                  skills={"fight": 2, "shoot": 2})
    c.weapon = Weapon.from_data(data, weapon)
    return c


def rookie(data, weapon: str = "sung_kip") -> Character:
    """Người chơi thử mới vào đời: mọi chỉ số 2, không kỹ năng."""
    c = Character(data=data, name="Bạn", attributes={"strength": 2, "agility": 2, "wits": 2, "empathy": 2})
    c.weapon = Weapon.from_data(data, weapon)
    return c


def open_world(data, seed: int = 0, years: int = 60):
    """Thế giới mở với người chơi `veteran`."""
    from game.world import GameState
    return GameState.new_world(data, seed, player_character=veteran(data), years=years)


def frame_text(frame) -> str:
    """Chữ của một khung hình (bỏ màu), các dòng nối bằng xuống dòng."""
    return "\n".join("".join(c.ch for c in r) for r in frame.rows)
