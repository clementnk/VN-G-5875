"""Lưu và tải game (Phần 11).

Kiểu roguelike: mỗi máy một ván đang chơi. Thoát (Hệ thống → Lưu và thoát) thì ghi
ván vào `saves/current.sav` (bản exe portable: `current.sav` ngay cạnh file exe); lần chạy sau được hỏi chơi tiếp. Nhân vật chết
thì file lưu bị xóa (permadeath), không tải lại được để "chơi lại từ trước
khi chết". Không có lưu giữa chừng hay tự lưu: file chỉ được ghi lúc thoát
(Hệ thống → Lưu và thoát, hoặc đóng cửa sổ game), nên lần sau chơi tiếp đúng chỗ đã thoát.
Game văng giữa chừng thì quay về lần thoát trước đó.

Lưu toàn bộ `GameState` (bản đồ các vùng đã ghé, kẻ địch, đồ, nhiệm vụ, lịch
sử thế giới, khu định cư, cả trạng thái hai bộ sinh số ngẫu nhiên) bằng
pickle, nên tải lại rồi bấm cùng chuỗi phím sẽ ra đúng cùng kết quả. Dữ liệu
game (`GameData`, các file trong data/) KHÔNG nằm trong file lưu: lúc tải nó
được nạp lại từ đĩa và gắn vào. Nhờ vậy file nhỏ (vài chục KB), và sửa số
liệu cân bằng trong data/ vẫn áp dụng cho ván đang lưu.

Định dạng file (phiên bản 5, toàn chữ, mở bằng Notepad được):
  dòng 1  `MAGIC`
  dòng 2  JSON tóm tắt (tên, cấp, vùng, ngày, lượt...) cho màn "chơi tiếp"
  `=== NHÂN VẬT ... ===` rồi một khối JSON dễ đọc: chỉ số của người chơi (save_stats.py).
          Sửa số ở đây rồi lưu file: lần tải sau ván dùng số mới.
  `=== DỮ LIỆU VÁN ... ===` rồi pickle nén zlib, mã hoá base64 (đừng sửa)
Phiên bản 4 (dòng 3 trở đi là pickle nén, nhị phân) vẫn tải được. Ghi qua file tạm rồi đổi
tên nên mất điện giữa chừng không làm hỏng file lưu cũ.

Lưu ý: pickle chỉ an toàn với file do chính game ghi ra. Đừng tải file lưu
lấy từ nguồn lạ.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import io
import json
import os
import pickle
import zlib
from pathlib import Path

from game.data import DATA_DIR, GameData, load_game_data
from game.paths import save_dir

SAVE_DIR = save_dir()      # bản exe: cạnh file exe (xem paths.py)
SAVE_NAME = "current.sav"
MAGIC = b"FO4ASCII-SAVE"
VERSION = 5   # 2: chỗ chứa đồ; 3: hấp hối, đi nhanh, điều tra; 4: tính cách đồng đội; 5: dạng chữ, mục NHÂN VẬT
READABLE = {4, 5}
STATS_MARK = "=== NHÂN VẬT (sửa được: đổi số rồi lưu file, lần sau mở game sẽ áp dụng) ==="
BODY_MARK = "=== DỮ LIỆU VÁN (đừng sửa phần dưới đây) ==="
_DATA_TOKEN = "game-data"


class SaveError(RuntimeError):
    """File lưu hỏng, sai định dạng hoặc của phiên bản khác."""


def default_path() -> Path:
    return SAVE_DIR / SAVE_NAME


def data_fingerprint(data_dir: Path = DATA_DIR) -> str:
    """Băm nội dung các file JSON trong data/ (để báo khi số liệu đã đổi so với lúc lưu)."""
    h = hashlib.sha256()
    for p in sorted(Path(data_dir).rglob("*")):
        if p.is_file():
            h.update(p.relative_to(data_dir).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()[:16]


class _Pickler(pickle.Pickler):
    def persistent_id(self, obj):
        return _DATA_TOKEN if isinstance(obj, GameData) else None


class _Unpickler(pickle.Unpickler):
    def __init__(self, file, data: GameData):
        super().__init__(file)
        self._data = data

    def persistent_load(self, pid):
        if pid == _DATA_TOKEN:
            return self._data
        raise pickle.UnpicklingError(f"không biết tham chiếu {pid!r}")


def dumps_state(state) -> bytes:
    """Trạng thái game thành bytes (không gồm GameData)."""
    buf = io.BytesIO()
    _Pickler(buf, protocol=pickle.HIGHEST_PROTOCOL).dump(state)
    return buf.getvalue()


def loads_state(raw: bytes, data: GameData):
    return _Unpickler(io.BytesIO(raw), data).load()


def summary(state) -> dict:
    """Vài dòng tóm tắt hiện ở màn chơi tiếp."""
    c = state.player.character
    from game.sex import label as sex_label
    info = {"name": c.name, "sex": sex_label(state.data, getattr(c, "sex", "")),
            "background": state.background_name, "level": c.level,
            "turn": state.turn, "map": state.map.name or "", "kills": state.kills,
            "dev": bool(getattr(state, "dev_used", False)), "hardcore": bool(getattr(state, "hardcore", True))}
    if state.world:
        info.update(seed=state.world.seed, years=state.world.years,
                    region=(state.region or {}).get("name", ""),
                    day=state.climate.day, clock=state.climate.clock)
    return info


def save_game(state, path: Path | None = None) -> Path:
    """Ghi ván đang chơi. Trả về đường dẫn file."""
    path = Path(path or default_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    # Những thứ chỉ sống trong một lệnh (hiệu ứng vừa vẽ) thì bỏ, cờ thoát thì tắt.
    events, fresh, quit_flag = state.events, state.fresh_noises, state.quit
    had_lc = hasattr(state, "last_change")
    lc_val = getattr(state, "last_change", None)
    state.events, state.fresh_noises, state.quit = [], [], False
    if had_lc:
        state.last_change = None
    try:
        body = zlib.compress(dumps_state(state), 6)
    finally:
        state.events, state.fresh_noises, state.quit = events, fresh, quit_flag
        if had_lc:
            state.last_change = lc_val
    from game.save_stats import stats_of
    header = {"version": VERSION, "data": data_fingerprint(),
              "saved_at": datetime.datetime.now().isoformat(timespec="seconds"), **summary(state)}
    encoded = base64.b64encode(body).decode("ascii")
    lines = [MAGIC.decode("ascii"), json.dumps(header, ensure_ascii=False), STATS_MARK,
             json.dumps(stats_of(state), ensure_ascii=False, indent=2), BODY_MARK]
    lines += [encoded[i:i + 100] for i in range(0, len(encoded), 100)]
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "wb") as f:
        f.write(("\n".join(lines) + "\n").encode("utf-8"))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    return path


def _parse(path: Path) -> tuple[dict, bytes, dict | str | None]:
    """(tóm tắt, pickle nén, mục NHÂN VẬT). Mục NHÂN VẬT là dict, hoặc chuỗi báo lỗi nếu
    người chơi sửa làm hỏng JSON, hoặc None (file phiên bản 4 không có mục này)."""
    try:
        blob = Path(path).read_bytes()
    except OSError as e:
        raise SaveError(f"không đọc được {path}: {e}") from e
    if blob.startswith(b"\xef\xbb\xbf"):          # Notepad có khi thêm BOM khi lưu
        blob = blob[3:]
    parts = blob.split(b"\n", 2)
    if len(parts) != 3 or parts[0].rstrip(b"\r") != MAGIC:
        raise SaveError(f"{path} không phải file lưu của game")
    try:
        header = json.loads(parts[1].decode("utf-8"))
    except ValueError as e:
        raise SaveError(f"{path}: phần tóm tắt hỏng") from e
    version = header.get("version")
    if version not in READABLE:
        raise SaveError(f"{path}: file lưu phiên bản {version}, game đọc được phiên bản {sorted(READABLE)}")
    if version == 4:
        return header, parts[2], None
    try:
        text = parts[2].decode("utf-8").replace("\r\n", "\n")
        stats_part, body_part = text.split(BODY_MARK, 1)
        body = base64.b64decode("".join(body_part.split()), validate=True)
    except (UnicodeDecodeError, ValueError) as e:
        raise SaveError(f"{path}: phần DỮ LIỆU VÁN hỏng ({e})") from e
    stats_text = stats_part.split(STATS_MARK, 1)[-1].strip()
    try:
        stats = json.loads(stats_text) if stats_text else None
    except ValueError as e:
        stats = f"mục NHÂN VẬT sai cú pháp JSON (dòng {getattr(e, 'lineno', '?')}): giữ số cũ"
    return header, body, stats


def save_info(path: Path | None = None) -> dict | None:
    """Tóm tắt ván đã lưu, None nếu không có hoặc không đọc được."""
    path = Path(path or default_path())
    if not path.exists():
        return None
    try:
        header, _, stats = _parse(path)
    except SaveError:
        return None
    if isinstance(stats, dict):                    # màn chơi tiếp hiện tên, cấp đã sửa trong file
        info = dict(header)
        for key, src in (("name", "tên"), ("level", "cấp")):
            if src in stats and isinstance(stats[src], (str, int)) and not isinstance(stats[src], bool):
                info[key] = stats[src]
        return info
    return header


def load_game(path: Path | None = None, data: GameData | None = None):
    """Tải ván đã lưu. Báo trong nhật ký nếu data/ đã đổi kể từ lúc lưu."""
    path = Path(path or default_path())
    header, body, stats = _parse(path)
    data = data or load_game_data()
    try:
        state = loads_state(zlib.decompress(body), data)
    except Exception as e:   # pickle có thể ném đủ loại lỗi khi code đã đổi
        raise SaveError(f"{path}: không tải được ({type(e).__name__}: {e})") from e
    state.quit = False
    state.events, state.fresh_noises = [], []
    if getattr(state, "world", None) and getattr(state, "climate", None):
        from game import dates
        data.runtime["year"] = dates.year(state)      # đồ, kẻ địch, trang phục theo đúng năm của ván (eras.py)
    state.log(f"Đã tải ván lưu lúc {header.get('saved_at', '?').replace('T', ' ')}.")
    if header.get("data") != data_fingerprint():
        state.log("Lưu ý: số liệu trong data/ đã đổi từ lúc lưu; ván này dùng số liệu mới.")
    if isinstance(stats, str):
        state.log(f"File lưu: {stats}.")
    elif isinstance(stats, dict):
        from game.save_stats import apply_stats
        changed, problems = apply_stats(state, stats)
        if changed:
            state.log("Đã dùng số sửa trong file lưu: " + "; ".join(changed[:8])
                      + (f" (và {len(changed) - 8} chỗ khác)" if len(changed) > 8 else "") + ".")
        for p in problems[:6]:
            state.log(f"File lưu: bỏ qua {p}.")
    return state


def delete_save(path: Path | None = None) -> bool:
    """Xóa file lưu (khi nhân vật chết hoặc bỏ ván). True nếu đã có file để xóa."""
    path = Path(path or default_path())
    try:
        path.unlink()
        return True
    except FileNotFoundError:
        return False
