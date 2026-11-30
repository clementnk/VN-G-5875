import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")   # test giao diện không cần màn hình


class ScriptedRng:
    """RNG trả về đúng chuỗi số cho trước, dùng để ép kết quả xúc xắc."""

    def __init__(self, values):
        self._values = list(values)
        self.calls = 0

    def randint(self, a, b):
        if self.calls >= len(self._values):
            raise AssertionError(f"Hết số định sẵn sau {self.calls} lần gọi")
        value = self._values[self.calls]
        assert a <= value <= b, f"{value} nằm ngoài [{a}, {b}]"
        self.calls += 1
        return value

    @property
    def exhausted(self):
        return self.calls == len(self._values)


@pytest.fixture
def scripted():
    return ScriptedRng


@pytest.fixture(autouse=True)
def no_daily_events(request, monkeypatch):
    """Sự kiện ngẫu nhiên mỗi ngày (events.py) tắt trong test của phần khác, để kết quả không bị
    chen ngang; test nào cần thì đánh dấu `@pytest.mark.daily_events`."""
    if "daily_events" in request.keywords:
        return
    import game.events as ev
    orig = ev.cfg
    monkeypatch.setattr(ev, "cfg", lambda state: {**orig(state), "chance": 0.0})
