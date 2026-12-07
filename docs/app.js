(() => {
  "use strict";

  const SAVE_KEY = "vn_g_5875_reigns_v4";
  const PILLAR_IDS = ["people", "military", "treasury", "legitimacy"];
  const SURNAMES = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Võ", "Đặng", "Bùi", "Đỗ", "Phan", "Ngô", "Trương"];
  const GIVEN = ["Minh", "Quang", "Hùng", "Kiên", "Thái", "Tâm", "Đức", "Nghĩa", "Trí", "Dũng", "Liên", "Lan", "Hạnh", "Sơn"];

  const VALID_PORTRAITS = new Set([
    "king", "mandarin", "general", "rebel", "scholar", "peasant", "merchant",
    "healer", "woman", "colonial", "warlord", "artisan", "spy", "hero",
  ]);

  // Tải trước nhẹ bộ 14 tranh chân dung Studio Ghibli để lật thẻ không bị chớp
  VALID_PORTRAITS.forEach((k) => {
    const im = new Image();
    im.src = `assets/portraits/${k}.jpg`;
  });

  function pillarIconSVG(id, color) {
    if (id === "people") {
      return `<svg viewBox="0 0 24 24" width="20" height="20" fill="${color}"><path d="M12 21s-7-4.5-9-9.2C1.6 8.3 3.8 5 7.2 5c2 0 3.6 1.1 4.8 2.7C13.2 6.1 14.8 5 16.8 5c3.4 0 5.6 3.3 4.2 6.8C19 16.5 12 21 12 21z"/></svg>`;
    }
    if (id === "military") {
      return `<svg viewBox="0 0 24 24" width="20" height="20" fill="${color}"><path d="M12 2l8 4v6c0 5-3.5 8.8-8 10-4.5-1.2-8-5-8-10V6l8-4zm-1 5v4H7v2h4v4h2v-4h4v-2h-4V7h-2z"/></svg>`;
    }
    if (id === "treasury") {
      return `<svg viewBox="0 0 24 24" width="20" height="20"><circle cx="12" cy="12" r="9" fill="${color}"/><circle cx="12" cy="12" r="6.5" fill="none" stroke="#1e1815" stroke-width="1.8"/><rect x="9.5" y="9.5" width="5" height="5" fill="#1e1815"/></svg>`;
    }
    return `<svg viewBox="0 0 24 24" width="20" height="20" fill="${color}"><path d="M12 2l2.9 6.3 6.9.8-5.1 4.7 1.4 6.8L12 17.3 5.9 20.6l1.4-6.8L2.2 9.1l6.9-.8z"/></svg>`;
  }

  function portraitSVG(kind) {
    const k = VALID_PORTRAITS.has(kind) ? kind : "scholar";
    return `<img src="assets/portraits/${k}.jpg" alt="${k}" draggable="false" />`;
  }

  const DATA = window.VN_REIGNS_DATA;
  const CARDS_BY_ID = Object.fromEntries(DATA.cards.map((c) => [c.id, c]));

  function pickRandom(arr) {
    return arr[Math.floor(Math.random() * arr.length)];
  }

  function eraForYear(year) {
    return DATA.eras.find((e) => year >= e.start_year && year <= e.end_year) || DATA.eras[DATA.eras.length - 1];
  }

  function createFreshState(keepProgressFrom = null) {
    const era = eraForYear(1858);
    const st = {
      reignNumber: keepProgressFrom ? keepProgressFrom.reignNumber + 1 : 1,
      rulerName: `${pickRandom(SURNAMES)} ${pickRandom(GIVEN)}`,
      rulerTitle: pickRandom(era.ruler_titles),
      startYear: 1858,
      year: 1858,
      turn: 0,
      pillars: { people: 50, military: 50, treasury: 50, legitimacy: 50 },
      flags: [],
      usedUnique: [],
      recentCards: [],
      queuedCardId: "",
      currentCardId: "",
      endingId: "",
      chronicle: keepProgressFrom ? [...keepProgressFrom.chronicle] : [],
      unlockedEndings: keepProgressFrom ? [...keepProgressFrom.unlockedEndings] : [],
      bestYears: keepProgressFrom ? keepProgressFrom.bestYears : 0,
      bestTurns: keepProgressFrom ? keepProgressFrom.bestTurns : 0,
    };
    st.currentCardId = drawCard(st).id;
    return st;
  }

  function cardEligible(st, card, eraId) {
    if (!card.eras.includes(eraId)) return false;
    if (card.unique && st.usedUnique.includes(card.id)) return false;
    if (card.require_flags.length && !card.require_flags.every((f) => st.flags.includes(f))) return false;
    if (card.forbid_flags.length && card.forbid_flags.some((f) => st.flags.includes(f))) return false;
    return true;
  }

  function drawCard(st) {
    if (st.queuedCardId && CARDS_BY_ID[st.queuedCardId]) {
      const nxt = CARDS_BY_ID[st.queuedCardId];
      st.queuedCardId = "";
      if (!(nxt.unique && st.usedUnique.includes(nxt.id))) return nxt;
    }
    const eraId = eraForYear(st.year).id;
    let pool = DATA.cards.filter((c) => cardEligible(st, c, eraId));
    if (!pool.length) pool = DATA.cards.filter((c) => c.eras.includes(eraId));
    if (!pool.length) pool = DATA.cards;
    const recent = st.recentCards.slice(-6);
    const fresh = pool.filter((c) => !recent.includes(c.id));
    const candidates = fresh.length ? fresh : pool;

    let total = 0;
    const weights = candidates.map((c) => {
      let w = Math.max(1, c.weight || 10);
      if (c.year_hint && Math.abs(c.year_hint - st.year) <= 5) w *= 2.4;
      total += w;
      return w;
    });
    let r = Math.random() * total;
    for (let i = 0; i < candidates.length; i++) {
      r -= weights[i];
      if (r <= 0) return candidates[i];
    }
    return candidates[candidates.length - 1];
  }

  function checkEnding(st) {
    for (const pid of PILLAR_IDS) {
      if (st.pillars[pid] <= 0) return DATA.endings[`${pid}_low`];
      if (st.pillars[pid] >= 100) return DATA.endings[`${pid}_high`];
    }
    if (st.year >= 1975) return DATA.endings.victory_1975;
    return null;
  }

  function loadSavedState() {
    try {
      const raw = localStorage.getItem(SAVE_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (!parsed || !parsed.pillars) return null;
      return parsed;
    } catch {
      return null;
    }
  }

  function saveState(st) {
    try {
      localStorage.setItem(SAVE_KEY, JSON.stringify(st));
    } catch {
      /* ignore private mode quota */
    }
  }

  // --- DOM refs ---
  const elBackdrop = document.getElementById("backdrop");
  const elScreenTitle = document.getElementById("screen-title");
  const elScreenPlay = document.getElementById("screen-play");
  const elBtnContinue = document.getElementById("btn-continue");
  const elBtnNew = document.getElementById("btn-new");
  const elBtnTitleChron = document.getElementById("btn-title-chronicle");
  const elBtnTitleHelp = document.getElementById("btn-title-help");

  const elPillarsBar = document.getElementById("pillars-bar");
  const elEraYear = document.getElementById("era-year");
  const elEraName = document.getElementById("era-name");
  const elEraFill = document.getElementById("era-progress-fill");
  const elEraDot = document.getElementById("era-progress-dot");
  const elEraToast = document.getElementById("era-toast");

  const elPlayActive = document.getElementById("play-active");
  const elDilemmaText = document.getElementById("dilemma-text");
  const elSwipeCard = document.getElementById("swipe-card");
  const elCardBanner = document.getElementById("card-choice-banner");
  const elCardPortrait = document.getElementById("card-portrait");
  const elCardSpeaker = document.getElementById("card-speaker");
  const elCardRole = document.getElementById("card-role");
  const elBtnLeft = document.getElementById("btn-left");
  const elBtnRight = document.getElementById("btn-right");

  const elPlayEnding = document.getElementById("play-ending");
  const elEndingTag = document.getElementById("ending-tag");
  const elEndingTitle = document.getElementById("ending-title");
  const elEndingPortrait = document.getElementById("ending-portrait");
  const elEndingText = document.getElementById("ending-text");
  const elEndingStats = document.getElementById("ending-stats");
  const elBtnSuccessor = document.getElementById("btn-successor");

  const elRulerInfo = document.getElementById("ruler-info");
  const elModalChron = document.getElementById("modal-chronicle");
  const elModalHelp = document.getElementById("modal-help");

  let saved = loadSavedState();
  let state = saved || createFreshState();
  let hasSave = Boolean(saved);
  let busySwipe = false;
  let toastTimer = null;

  // Khởi tạo 4 trụ cột DOM
  const pillarNodes = {};
  DATA.pillars.forEach((p) => {
    const col = `rgb(${p.color.join(",")})`;
    const item = document.createElement("div");
    item.className = "pillar-item";
    item.innerHTML = `
      <div class="pillar-dot-slot"><div class="pillar-dot"></div></div>
      <div class="pillar-icon-ring" style="--pillar-color:${col}">${pillarIconSVG(p.id, col)}</div>
      <div class="pillar-gauge">
        <div class="pillar-gauge-fill" style="width:50%;background:${col}"></div>
        <div class="pillar-gauge-mid"></div>
      </div>
      <div class="pillar-name">${p.short} <span>50</span></div>
    `;
    elPillarsBar.appendChild(item);
    pillarNodes[p.id] = {
      item,
      dot: item.querySelector(".pillar-dot"),
      ring: item.querySelector(".pillar-icon-ring"),
      fill: item.querySelector(".pillar-gauge-fill"),
      val: item.querySelector(".pillar-name span"),
      color: col,
    };
  });

  function updateBackdrop() {
    const era = eraForYear(state.year);
    elBackdrop.style.backgroundImage = `url('${era.backdrop}')`;
  }

  function renderTitle() {
    updateBackdrop();
    elScreenTitle.classList.remove("hidden");
    elScreenPlay.classList.add("hidden");
    elBtnTitleChron.textContent = `Biên Niên Sử (${state.unlockedEndings.length}/${Object.keys(DATA.endings).length})`;
    if (hasSave) {
      elBtnContinue.classList.remove("hidden");
      elBtnContinue.textContent = `Tiếp tục (Triều đại #${state.reignNumber} · Năm ${state.year})`;
      elBtnNew.classList.remove("btn-primary");
    } else {
      elBtnContinue.classList.add("hidden");
      elBtnNew.classList.add("btn-primary");
    }
  }

  function renderPillars() {
    for (const pid of PILLAR_IDS) {
      const v = state.pillars[pid];
      const n = pillarNodes[pid];
      const danger = v <= 15 || v >= 85;
      n.fill.style.width = `${v}%`;
      n.fill.style.background = danger ? "var(--bad)" : n.color;
      n.ring.classList.toggle("danger", danger);
      n.val.textContent = String(v);
    }
  }

  function showPreview(side) {
    const card = CARDS_BY_ID[state.currentCardId];
    for (const pid of PILLAR_IDS) {
      const dot = pillarNodes[pid].dot;
      dot.classList.remove("lvl-1", "lvl-2");
      if (side && card && !state.endingId) {
        const eff = (side === "left" ? card.left : card.right).effects[pid] || 0;
        const mag = Math.abs(eff);
        if (mag >= 15) dot.classList.add("lvl-2");
        else if (mag > 0) dot.classList.add("lvl-1");
      }
    }
    if (side && card && !state.endingId) {
      const choice = side === "left" ? card.left : card.right;
      elCardBanner.textContent = choice.label;
      elCardBanner.className = `card-choice-banner ${side}`;
      elCardBanner.style.opacity = "1";
    } else {
      elCardBanner.style.opacity = "0";
    }
  }

  function spawnDeltaFlash(deltas) {
    for (const [pid, d] of Object.entries(deltas)) {
      if (!d) continue;
      const el = document.createElement("div");
      el.className = `pillar-delta ${d > 0 ? "pos" : "neg"}`;
      el.textContent = d > 0 ? `+${d}` : String(d);
      pillarNodes[pid].item.appendChild(el);
      setTimeout(() => el.remove(), 1200);
    }
  }

  function renderPlay(animateDeal = false) {
    updateBackdrop();
    elScreenTitle.classList.add("hidden");
    elScreenPlay.classList.remove("hidden");
    renderPillars();

    const era = eraForYear(state.year);
    elEraYear.textContent = `Năm ${state.year}`;
    elEraName.textContent = era.name;
    const pct = Math.max(0, Math.min(100, ((state.year - 1858) / (1975 - 1858)) * 100));
    elEraFill.style.width = `${pct}%`;
    elEraDot.style.left = `${pct}%`;
    elRulerInfo.textContent = `#${state.reignNumber} · ${state.rulerTitle} ${state.rulerName} · ${state.turn} lượt`;

    if (state.endingId) {
      const end = DATA.endings[state.endingId];
      const isWin = state.endingId === "victory_1975";
      elPlayActive.classList.add("hidden");
      elPlayEnding.classList.remove("hidden");
      elPlayEnding.classList.toggle("victory", isWin);
      elEndingTag.textContent = isWin ? "CHIẾN THẮNG LỊCH SỬ" : "TRIỀU ĐẠI KHÉP LẠI";
      elEndingTitle.textContent = end.title;
      elEndingPortrait.innerHTML = portraitSVG(end.portrait);
      elEndingText.textContent = end.text;
      const yrs = Math.max(1, state.year - state.startYear);
      elEndingStats.textContent = `${state.startYear}–${state.year} (${yrs} năm, ${state.turn} quyết định) · ${state.unlockedEndings.length}/${Object.keys(DATA.endings).length} kết cục`;
      elBtnSuccessor.textContent = isWin ? "Chơi lại hành trình mới" : "Đón Người Kế Nhiệm";
      showPreview("");
      return;
    }

    elPlayEnding.classList.add("hidden");
    elPlayActive.classList.remove("hidden");
    const card = CARDS_BY_ID[state.currentCardId] || drawCard(state);
    state.currentCardId = card.id;

    elDilemmaText.textContent = card.text;
    elCardPortrait.innerHTML = portraitSVG(card.portrait);
    elCardSpeaker.textContent = card.speaker;
    elCardRole.textContent = card.role;
    elBtnLeft.textContent = `← ${card.left.label}`;
    elBtnRight.textContent = `${card.right.label} →`;

    elSwipeCard.classList.remove("spring", "deal-in");
    elSwipeCard.style.transform = "";
    elSwipeCard.style.opacity = "1";
    showPreview("");
    if (animateDeal) {
      void elSwipeCard.offsetWidth;
      elSwipeCard.classList.add("deal-in");
    }
  }

  function commitChoice(side) {
    if (busySwipe || state.endingId) return;
    const card = CARDS_BY_ID[state.currentCardId];
    if (!card) return;
    busySwipe = true;
    showPreview(side);

    const dir = side === "left" ? -1 : 1;
    elSwipeCard.classList.add("spring");
    elSwipeCard.style.transform = `translate(${dir * 380}px, 28px) rotate(${dir * 22}deg)`;
    elSwipeCard.style.opacity = "0";

    setTimeout(() => {
      const choice = side === "left" ? card.left : card.right;
      const oldEra = eraForYear(state.year);

      if (card.unique && !state.usedUnique.includes(card.id)) state.usedUnique.push(card.id);
      state.recentCards.push(card.id);
      if (state.recentCards.length > 16) state.recentCards = state.recentCards.slice(-16);

      const deltas = {};
      for (const pid of PILLAR_IDS) {
        const d = choice.effects[pid] || 0;
        if (d !== 0) {
          const before = state.pillars[pid];
          state.pillars[pid] = Math.max(0, Math.min(100, before + d));
          deltas[pid] = state.pillars[pid] - before;
        }
      }
      choice.set_flags.forEach((f) => {
        if (!state.flags.includes(f)) state.flags.push(f);
      });
      if (choice.next_card) state.queuedCardId = choice.next_card;

      state.turn += 1;
      state.year = Math.min(1975, state.year + pickRandom([2, 2, 3]));

      const ending = checkEnding(state);
      const newEra = eraForYear(state.year);

      if (ending) {
        state.endingId = ending.id;
        state.currentCardId = "";
        const yrs = Math.max(1, state.year - state.startYear);
        state.chronicle.unshift({
          reignNumber: state.reignNumber,
          rulerName: state.rulerName,
          rulerTitle: state.rulerTitle,
          startYear: state.startYear,
          endYear: state.year,
          turns: state.turn,
          endingTitle: ending.title,
          victory: ending.id === "victory_1975",
        });
        state.chronicle = state.chronicle.slice(0, 25);
        if (!state.unlockedEndings.includes(ending.id)) state.unlockedEndings.push(ending.id);
        state.bestYears = Math.max(state.bestYears, yrs);
        state.bestTurns = Math.max(state.bestTurns, state.turn);
      } else {
        state.currentCardId = drawCard(state).id;
        if (newEra.id !== oldEra.id) {
          elEraToast.textContent = `Kỷ nguyên mới: ${newEra.name} (${newEra.start_year}–${newEra.end_year})`;
          elEraToast.classList.remove("hidden");
          clearTimeout(toastTimer);
          toastTimer = setTimeout(() => elEraToast.classList.add("hidden"), 3000);
        }
      }

      hasSave = true;
      saveState(state);
      spawnDeltaFlash(deltas);
      busySwipe = false;
      renderPlay(true);
    }, 230);
  }

  // --- Kéo thả cảm ứng mượt mà (Pointer Events cho iPhone 13, Honor Play & PC) ---
  let dragActive = false;
  let startX = 0;
  let curDX = 0;

  elSwipeCard.addEventListener("pointerdown", (e) => {
    if (busySwipe || state.endingId) return;
    dragActive = true;
    startX = e.clientX;
    curDX = 0;
    elSwipeCard.classList.remove("spring", "deal-in");
    elSwipeCard.setPointerCapture(e.pointerId);
  });

  elSwipeCard.addEventListener("pointermove", (e) => {
    if (!dragActive) return;
    curDX = Math.max(-220, Math.min(220, e.clientX - startX));
    const tilt = Math.max(-18, Math.min(18, curDX * 0.08));
    elSwipeCard.style.transform = `translate(${curDX}px, ${Math.abs(curDX) * 0.06}px) rotate(${tilt}deg)`;
    if (curDX <= -20) showPreview("left");
    else if (curDX >= 20) showPreview("right");
    else showPreview("");
  });

  function endDrag() {
    if (!dragActive) return;
    dragActive = false;
    if (curDX <= -76) {
      commitChoice("left");
    } else if (curDX >= 76) {
      commitChoice("right");
    } else {
      elSwipeCard.classList.add("spring");
      elSwipeCard.style.transform = "";
      showPreview("");
    }
  }

  elSwipeCard.addEventListener("pointerup", endDrag);
  elSwipeCard.addEventListener("pointercancel", endDrag);

  // Nút chọn Trái / Phải + xem trước khi rê chuột
  elBtnLeft.addEventListener("click", () => commitChoice("left"));
  elBtnRight.addEventListener("click", () => commitChoice("right"));
  elBtnLeft.addEventListener("pointerenter", () => { if (!dragActive && !busySwipe) showPreview("left"); });
  elBtnRight.addEventListener("pointerenter", () => { if (!dragActive && !busySwipe) showPreview("right"); });
  elBtnLeft.addEventListener("pointerleave", () => { if (!dragActive && !busySwipe) showPreview(""); });
  elBtnRight.addEventListener("pointerleave", () => { if (!dragActive && !busySwipe) showPreview(""); });

  // Phím tắt trên PC
  window.addEventListener("keydown", (e) => {
    if (!elModalChron.classList.contains("hidden")) {
      if (e.key === "Escape") elModalChron.classList.add("hidden");
      return;
    }
    if (!elModalHelp.classList.contains("hidden")) {
      if (e.key === "Escape") elModalHelp.classList.add("hidden");
      return;
    }
    if (elScreenPlay.classList.contains("hidden")) return;
    if (state.endingId) {
      if (e.key === "Enter" || e.key === " ") {
        state = createFreshState(state);
        saveState(state);
        renderPlay(true);
      }
      return;
    }
    if (e.key === "ArrowLeft" || e.key === "a" || e.key === "A") commitChoice("left");
    if (e.key === "ArrowRight" || e.key === "d" || e.key === "D") commitChoice("right");
  });

  // Điều hướng & Modal
  function openChronicle() {
    const total = Object.keys(DATA.endings).length;
    document.getElementById("chronicle-summary").textContent =
      `Kỷ lục trị vì: ${state.bestYears} năm (${state.bestTurns} lượt) · Đã mở ${state.unlockedEndings.length}/${total} kết cục`;
    const grid = document.getElementById("endings-grid");
    grid.innerHTML = "";
    Object.values(DATA.endings).forEach((ed) => {
      const ok = state.unlockedEndings.includes(ed.id);
      const div = document.createElement("div");
      div.className = `ending-badge${ok ? " unlocked" : ""}${ok && ed.id === "victory_1975" ? " win" : ""}`;
      div.textContent = ok ? ed.title : "??? (Chưa mở khóa)";
      grid.appendChild(div);
    });
    const list = document.getElementById("chronicle-list");
    list.innerHTML = "";
    if (!state.chronicle.length) {
      list.innerHTML = `<div class="chronicle-row">Chưa có triều đại nào khép lại. Hãy bắt đầu viết trang sử đầu tiên!</div>`;
    } else {
      state.chronicle.slice(0, 10).forEach((r) => {
        const row = document.createElement("div");
        row.className = `chronicle-row${r.victory ? " win" : ""}`;
        row.textContent = `#${r.reignNumber} · ${r.rulerTitle} ${r.rulerName} (${r.startYear}–${r.endYear}, ${r.turns} lượt) — ${r.endingTitle}`;
        list.appendChild(row);
      });
    }
    elModalChron.classList.remove("hidden");
  }

  elBtnContinue.addEventListener("click", () => renderPlay(true));
  elBtnNew.addEventListener("click", () => {
    state = createFreshState({ ...state, reignNumber: 0 });
    hasSave = true;
    saveState(state);
    renderPlay(true);
  });
  elBtnSuccessor.addEventListener("click", () => {
    state = createFreshState(state);
    hasSave = true;
    saveState(state);
    renderPlay(true);
  });
  elBtnTitleChron.addEventListener("click", openChronicle);
  document.getElementById("btn-play-chronicle").addEventListener("click", openChronicle);
  document.getElementById("btn-close-chronicle").addEventListener("click", () => elModalChron.classList.add("hidden"));
  elBtnTitleHelp.addEventListener("click", () => elModalHelp.classList.remove("hidden"));
  document.getElementById("btn-close-help").addEventListener("click", () => elModalHelp.classList.add("hidden"));
  document.getElementById("btn-play-menu").addEventListener("click", renderTitle);

  renderTitle();
})();
