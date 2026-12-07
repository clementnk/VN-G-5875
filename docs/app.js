(() => {
  "use strict";

  const SAVE_KEY = "vn_g_5875_reigns_v4";
  const PILLAR_IDS = ["people", "military", "treasury", "legitimacy"];
  const SURNAMES = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Võ", "Đặng", "Bùi", "Đỗ", "Phan", "Ngô", "Trương"];
  const GIVEN = ["Minh", "Quang", "Hùng", "Kiên", "Thái", "Tâm", "Đức", "Nghĩa", "Trí", "Dũng", "Liên", "Lan", "Hạnh", "Sơn"];

  const PORTRAIT_THEMES = {
    king: ["#ecce94", "#c48a2a", "#a82a2a"],
    mandarin: ["#c4d6e4", "#344e72", "#d4a84c"],
    general: ["#e4c6ba", "#5c6c4a", "#c43e36"],
    rebel: ["#e2ccb6", "#624430", "#bc3830"],
    scholar: ["#d4ded0", "#38423e", "#ba9456"],
    peasant: ["#e0dabc", "#7c583a", "#d6b86c"],
    merchant: ["#eed6ae", "#9a3e34", "#e4b648"],
    healer: ["#cee0d6", "#9c703a", "#68a880"],
    woman: ["#ecd2ce", "#a84452", "#e8c06c"],
    colonial: ["#ccd4e0", "#3e4a60", "#ba4242"],
    warlord: ["#d0c4c4", "#302c30", "#c44238"],
    artisan: ["#e2d4c0", "#704c34", "#c09048"],
    spy: ["#c2c8d4", "#303644", "#a68854"],
    hero: ["#f2daa6", "#867a5c", "#d63a32"],
  };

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
    const k = PORTRAIT_THEMES[kind] ? kind : "scholar";
    const [bg, robe, accent] = PORTRAIT_THEMES[k];
    const skin = "#eeccae";
    const outline = "#2e241e";
    const hair = "#2c221e";

    let rays = "";
    if (k === "king" || k === "hero") {
      for (let i = 0; i < 12; i++) {
        const a = (i * Math.PI) / 6;
        const x2 = 110 + Math.cos(a) * 94;
        const y2 = 104 + Math.sin(a) * 94;
        rays += `<line x1="110" y1="104" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="rgba(255,255,255,0.28)" stroke-width="3"/>`;
      }
    }

    let extraBody = "";
    if (k === "rebel") {
      extraBody = `<rect x="82" y="144" width="56" height="16" rx="6" fill="#ece8e0" stroke="${outline}" stroke-width="1.5"/>
        <path d="M90 144v16M98 144v16M106 144v16M114 144v16M122 144v16M130 144v16" stroke="${outline}" stroke-width="2"/>`;
    } else if (k === "general" || k === "colonial") {
      extraBody = `<rect x="48" y="158" width="28" height="10" rx="4" fill="${accent}"/><rect x="144" y="158" width="28" height="10" rx="4" fill="${accent}"/>`;
    }

    const backHair = k === "woman" ? `<ellipse cx="110" cy="114" rx="46" ry="58" fill="${hair}"/>` : "";

    let eyes = `<circle cx="96" cy="98" r="4" fill="${outline}"/><circle cx="124" cy="98" r="4" fill="${outline}"/>
      <circle cx="95" cy="97" r="1.2" fill="#fff"/><circle cx="123" cy="97" r="1.2" fill="#fff"/>`;
    if (k === "spy") {
      eyes = `<rect x="88" y="96" width="14" height="4" rx="2" fill="${outline}"/><rect x="118" y="96" width="14" height="4" rx="2" fill="${outline}"/>`;
    }

    const smile = ["woman", "peasant", "merchant", "healer", "hero"].includes(k)
      ? `<path d="M100 120 Q110 128 120 120" fill="none" stroke="${outline}" stroke-width="2.2" stroke-linecap="round"/>`
      : `<line x1="101" y1="122" x2="119" y2="122" stroke="${outline}" stroke-width="2.2" stroke-linecap="round"/>`;

    let beard = "";
    if (k === "scholar" || k === "hero") {
      beard = `<polygon points="98,128 122,128 110,152" fill="#dad6ce"/>`;
    } else if (k === "king" || k === "mandarin" || k === "warlord") {
      beard = `<polygon points="102,132 118,132 110,146" fill="${hair}"/>`;
    } else if (k === "colonial") {
      beard = `<path d="M90 120 Q101 112 110 120 Q119 112 130 120" fill="none" stroke="#7c5636" stroke-width="4" stroke-linecap="round"/>`;
    }

    let hat = "";
    if (k === "peasant") {
      hat = `<polygon points="110,18 30,82 190,82" fill="#e2ca88" stroke="${outline}" stroke-width="3"/>
        <line x1="110" y1="18" x2="82" y2="80" stroke="#ba9e60" stroke-width="2"/>
        <line x1="110" y1="18" x2="138" y2="80" stroke="#ba9e60" stroke-width="2"/>`;
    } else if (k === "king") {
      hat = `<rect x="72" y="44" width="76" height="26" rx="6" fill="#e0b242" stroke="${outline}" stroke-width="3"/>
        <rect x="62" y="36" width="96" height="12" rx="4" fill="#ba2e2e"/>
        <circle cx="110" cy="56" r="6" fill="#f6d462"/>`;
    } else if (k === "mandarin") {
      hat = `<ellipse cx="110" cy="58" rx="38" ry="16" fill="#262a34"/>
        <ellipse cx="57" cy="61" rx="21" ry="7" fill="#2e3440"/>
        <ellipse cx="163" cy="61" rx="21" ry="7" fill="#2e3440"/>
        <rect x="104" y="50" width="12" height="12" rx="2" fill="#d8ae4c"/>`;
    } else if (k === "general") {
      hat = `<ellipse cx="110" cy="62" rx="48" ry="20" fill="#4e603e" stroke="${outline}" stroke-width="3"/>
        <rect x="54" y="68" width="112" height="10" rx="5" fill="#3e4e30"/>
        <circle cx="110" cy="58" r="9" fill="#c4342e"/><circle cx="110" cy="58" r="4" fill="#f2ce4e"/>`;
    } else if (k === "scholar") {
      hat = `<ellipse cx="110" cy="60" rx="42" ry="15" fill="#2a2628"/>
        <line x1="76" y1="60" x2="144" y2="60" stroke="#4e484c" stroke-width="2"/>`;
    } else if (k === "rebel" || k === "artisan") {
      hat = `<rect x="72" y="62" width="76" height="12" rx="4" fill="${accent}"/>
        <polygon points="144,66 168,76 160,86 142,74" fill="${accent}"/>`;
    } else if (k === "colonial") {
      hat = `<rect x="74" y="42" width="72" height="26" rx="6" fill="#344056"/>
        <rect x="74" y="58" width="72" height="8" fill="#ba3e3a"/>
        <rect x="66" y="66" width="88" height="8" rx="3" fill="${outline}"/>`;
    } else if (k === "spy") {
      hat = `<ellipse cx="110" cy="70" rx="66" ry="9" fill="#2a2e3a"/>
        <rect x="72" y="40" width="76" height="28" rx="8" fill="#303644"/>
        <rect x="72" y="58" width="76" height="6" fill="${accent}"/>`;
    } else if (k === "merchant") {
      hat = `<ellipse cx="110" cy="60" rx="38" ry="16" fill="#94302c"/><circle cx="110" cy="56" r="6" fill="#eec24e"/>`;
    } else if (k === "warlord") {
      hat = `<rect x="70" y="54" width="80" height="18" rx="5" fill="#242226"/><circle cx="110" cy="63" r="5" fill="${accent}"/>`;
    } else if (k === "woman") {
      hat = `<path d="M74 78 Q110 46 146 78" fill="none" stroke="${hair}" stroke-width="12" stroke-linecap="round"/>
        <circle cx="138" cy="76" r="6" fill="${accent}"/>`;
    } else {
      const tc = k === "hero" ? "#d4d0c8" : "#706054";
      hat = `<path d="M74 76 Q110 48 146 76" fill="none" stroke="${tc}" stroke-width="10" stroke-linecap="round"/>`;
    }

    return `<svg viewBox="0 0 220 220" xmlns="http://www.w3.org/2000/svg">
      <rect width="220" height="220" fill="${bg}"/>
      <circle cx="110" cy="108" r="86" fill="rgba(255,255,255,0.22)" stroke="rgba(46,36,30,0.12)" stroke-width="2"/>
      ${rays}
      <ellipse cx="110" cy="205" rx="72" ry="59" fill="${robe}" stroke="${outline}" stroke-width="3"/>
      <polygon points="84,152 110,188 136,152 124,148 110,168 96,148" fill="${accent}"/>
      ${extraBody}
      <rect x="96" y="128" width="28" height="24" rx="8" fill="#d4ac8e"/>
      ${backHair}
      <circle cx="74" cy="104" r="8" fill="${skin}"/>
      <circle cx="146" cy="104" r="8" fill="${skin}"/>
      <ellipse cx="110" cy="103" rx="36" ry="41" fill="${skin}" stroke="${outline}" stroke-width="3"/>
      <ellipse cx="89" cy="112" rx="7" ry="4" fill="#e8ae9e"/>
      <ellipse cx="131" cy="112" rx="7" ry="4" fill="#e8ae9e"/>
      ${eyes}
      ${smile}
      ${beard}
      ${hat}
    </svg>`;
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
