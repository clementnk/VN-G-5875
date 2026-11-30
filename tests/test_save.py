"""Phần 11: lưu và tải game."""

import random

import pytest

from game import save as saves
from game.data import load_game_data
from game.world import GameState


@pytest.fixture(scope="module")
def data():
    return load_game_data()


def _world(data, seed=42):
    bg = next(iter(data.backgrounds))
    return GameState.new_world(data, seed, years=60, background=bg, name="Thử")


INPUTS = [("move", 1, 0)] * 6 + [("wait",), ("move", 0, 1), ("fire",), ("move", -1, 1), ("rest",)] + \
         [("move", 1, 1)] * 40 + [("target",), ("fire",), ("wait",)] * 5


def _play(state, inputs, seed=7):
    """Chuỗi lệnh cố định; lệnh nào không hợp lệ lúc đó thì bỏ qua."""
    pick = random.Random(seed)
    for cmd in inputs:
        if state.game_over:
            break
        state.command(*cmd)
        if pick.random() < 0.2:
            state.command("move", pick.choice((-1, 0, 1)), pick.choice((-1, 0, 1)))


def canonical(obj, seen=None):
    """Dạng chuẩn để so hai ván: đối tượng thành (tên lớp, các trường), set được sắp xếp,
    vòng tham chiếu thành dấu chỉ lần gặp đầu. Khác bytes pickle ở chỗ không phụ thuộc
    thứ tự lặp của set hay cách pickle chia khung."""
    from game.data import GameData
    seen = {} if seen is None else seen
    if isinstance(obj, float):
        return ("float", repr(obj))   # để NaN so được với NaN
    if obj is None or isinstance(obj, (bool, int, str, bytes)):
        return obj
    if isinstance(obj, GameData):
        return "<data>"
    if isinstance(obj, random.Random):
        return ("Random", obj.getstate())
    if isinstance(obj, tuple):   # bất biến: dùng chung hay không không quan trọng
        return [canonical(x, seen) for x in obj]
    params = getattr(type(obj), "__dataclass_params__", None)
    if params is not None and params.frozen:   # vd. Tile: giá trị bất biến
        return (type(obj).__name__, canonical(dict(vars(obj)), {}))
    if isinstance(obj, (set, frozenset)):
        return sorted(repr(canonical(x, {})) for x in obj)
    if id(obj) in seen:
        return ("<ref>", seen[id(obj)][0])
    seen[id(obj)] = (len(seen), obj)   # giữ obj sống để id không bị dùng lại cho đối tượng khác
    if isinstance(obj, list):
        return [canonical(x, seen) for x in obj]
    if isinstance(obj, dict):
        return sorted(((repr(canonical(k, seen)), canonical(v, seen)) for k, v in obj.items()), key=lambda kv: kv[0])
    fields = dict(getattr(obj, "__dict__", {}))
    for cls in type(obj).__mro__:
        for slot in getattr(cls, "__slots__", ()):
            if hasattr(obj, slot):
                fields[slot] = getattr(obj, slot)
    return (type(obj).__name__, canonical(fields, seen))


def _snapshot(state):
    """Bỏ nhật ký (ván tải có thêm dòng 'Đã tải') và hiệu ứng của lệnh vừa chạy (không lưu)."""
    keep = state.messages, state.events, state.fresh_noises
    state.messages, state.events, state.fresh_noises = [], [], []
    try:
        return canonical(state)
    finally:
        state.messages, state.events, state.fresh_noises = keep


def test_round_trip_identical(data, tmp_path):
    s = _world(data)
    _play(s, INPUTS[:20])
    path = saves.save_game(s, tmp_path / "a.sav")
    t = saves.load_game(path, data)
    assert t is not s
    assert t.data is data
    assert _snapshot(t) == _snapshot(s)
    assert t.player.pos == s.player.pos
    assert t.turn == s.turn
    assert t.rng.getstate() == s.rng.getstate()
    assert t.world_rng.getstate() == s.world_rng.getstate()
    assert t.player.character.health == s.player.character.health
    assert len(t.enemies) == len(s.enemies)
    assert t.world.history.story.step == s.world.history.story.step


def test_same_inputs_after_load_give_same_result(data, tmp_path):
    s = _world(data, seed=9)
    _play(s, INPUTS[:15], seed=1)
    t = saves.load_game(saves.save_game(s, tmp_path / "b.sav"), data)
    _play(s, INPUTS, seed=2)
    _play(t, INPUTS, seed=2)
    assert _snapshot(t) == _snapshot(s)
    assert t.messages[-20:] == s.messages[-20:]


def test_object_identity_kept(data, tmp_path):
    s = _world(data)
    s.command("target")
    if s.target is None and s.enemies:
        s.target = s.enemies[0]
    t = saves.load_game(saves.save_game(s, tmp_path / "c.sav"), data)
    if s.target is not None:
        assert t.target in t.enemies or t.target in t.allies


def test_game_data_not_in_file(data, tmp_path):
    s = _world(data)
    raw = saves.dumps_state(s)
    assert len(raw) < 2_000_000
    # tên một vũ khí chỉ có trong data/weapons.json mà nhân vật không cầm thì không được nằm trong file
    held = {s.player.character.weapon.id if s.player.character.weapon else None}
    other = next(w for k, w in data.weapons.items() if k not in held)
    assert other.get("description", "§§§").encode("utf-8") not in raw or not other.get("description")


def test_transient_cleared_and_quit_reset(data, tmp_path):
    s = _world(data)
    s.quit = True
    path = saves.save_game(s, tmp_path / "d.sav")
    assert s.quit is True   # trạng thái ván đang chạy không bị đổi
    t = saves.load_game(path, data)
    assert t.quit is False and t.events == [] and not t.game_over


def test_info_and_delete(data, tmp_path):
    s = _world(data)
    path = saves.save_game(s, tmp_path / "e.sav")
    info = saves.save_info(path)
    assert info["name"] == "Thử" and info["seed"] == 42 and info["years"] == s.world.years
    assert info["version"] == saves.VERSION and "saved_at" in info
    assert saves.delete_save(path) is True
    assert saves.save_info(path) is None
    assert saves.delete_save(path) is False


def test_bad_files(data, tmp_path):
    junk = tmp_path / "junk.sav"
    junk.write_bytes(b"hello\nworld\n")
    with pytest.raises(saves.SaveError):
        saves.load_game(junk, data)
    assert saves.save_info(junk) is None
    s = _world(data)
    path = saves.save_game(s, tmp_path / "f.sav")
    blob = path.read_bytes()
    path.write_bytes(blob.replace(f'"version": {saves.VERSION}'.encode(), b'"version": 999', 1))
    with pytest.raises(saves.SaveError):
        saves.load_game(path, data)
    path.write_bytes(blob[:len(blob) // 2])   # bị cắt giữa chừng
    with pytest.raises(saves.SaveError):
        saves.load_game(path, data)


def test_overwrite_is_atomic(data, tmp_path):
    s = _world(data)
    path = tmp_path / "g.sav"
    saves.save_game(s, path)
    s.command("wait")
    saves.save_game(s, path)
    assert not path.with_suffix(".sav.tmp").exists()
    assert saves.load_game(path, data).turn == s.turn


def test_hand_drawn_map_saves(data, tmp_path):
    s = GameState.load(data, "ruins", random.Random(5))
    _play(s, INPUTS[:10])
    t = saves.load_game(saves.save_game(s, tmp_path / "h.sav"), data)
    assert _snapshot(t) == _snapshot(s)
    assert saves.save_info(tmp_path / "h.sav")["map"] == s.map.name


def test_data_change_is_reported(data, tmp_path, monkeypatch):
    s = _world(data)
    path = saves.save_game(s, tmp_path / "i.sav")
    monkeypatch.setattr(saves, "data_fingerprint", lambda *a: "changed")
    t = saves.load_game(path, data)
    assert any("data/" in m for m in t.messages[-2:])


@pytest.mark.parametrize("seed", [3, 11, 27])
def test_long_random_play_stays_in_lockstep(data, tmp_path, seed):
    """Lưu giữa chừng một ván chơi ngẫu nhiên dài, tải lại, rồi cho cả hai ván chạy
    cùng 300 lệnh: hai ván phải giống hệt nhau ở cuối."""
    pick = random.Random(seed)
    cmds = []
    for _ in range(300):
        r = pick.random()
        if r < 0.6:
            cmds.append(("move", pick.choice((-1, 0, 1)), pick.choice((-1, 0, 1))))
        elif r < 0.75:
            cmds.append(("fire",))
        elif r < 0.85:
            cmds.append(("target",))
        elif r < 0.9:
            cmds.append(("pickup",))
        elif r < 0.95:
            cmds.append(("interact",))
        else:
            cmds.append(("wait",))
    s = _world(data, seed=seed)
    s.set_dev_mode(True)   # để ván không kết thúc sớm vì chết
    _play(s, cmds[:100], seed=seed)
    t = saves.load_game(saves.save_game(s, tmp_path / "long.sav"), data)
    _play(s, cmds[100:], seed=seed + 1)
    _play(t, cmds[100:], seed=seed + 1)
    assert s.turn > 100
    assert _snapshot(t) == _snapshot(s)
