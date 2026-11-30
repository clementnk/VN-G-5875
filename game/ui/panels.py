"""Các hàm tiện ích thời gian và màu nhật ký gọn nhẹ cho giao diện Kingdom Two Crowns."""

from __future__ import annotations

from game import dates

BAD_WORDS = ("mất ", "bị ", "chết", "gục", "trúng", "thù địch", "phục kích", "chảy máu", "kẻ địch", "đánh bạn")
GOOD_WORDS = ("được ", "hồi ", "lên cấp", "thành công", "cảm tình +", "lấy:", "nhận ")


def date_line(state) -> str:
    if not state.climate:
        return f"Lượt {state.turn}"
    c = state.climate
    return f"{dates.text(dates.today(state), weekday=True)} · {c.clock} · {c.phase_name.lower()}"


def wait_turns(app, turns: int, why: str = "") -> None:
    """Cho thời gian trôi từng lượt; dừng khi có kẻ địch, bị đánh, có chuyện."""
    from game import areas
    st = app.state
    hp = st.player.character.health
    done = 0
    for _ in range(turns):
        if st.game_over or getattr(st, "pending_event", None) is not None:
            break
        st.command("wait")
        done += 1
        if st.world and areas.in_combat(st):
            st.log("Có kẻ địch!")
            break
        if st.player.character.health < hp:
            break
    minutes = done * st.data.rules["world"]["minutes_per_turn"]
    if done and why:
        st.log(f"{why} {minutes // 60} giờ {minutes % 60} phút." if minutes >= 60 else f"{why} {minutes} phút.")


def log_color(text: str) -> str:
    low = text.lower()
    if text.startswith("Có chuyện"):
        return "warn"
    if any(w in low for w in BAD_WORDS):
        return "bad"
    if any(w in low for w in GOOD_WORDS):
        return "good"
    return "text"
