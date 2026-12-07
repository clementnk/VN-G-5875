(() => {
  "use strict";

  const SAVE_KEY = "vn_g_5875_reigns_v4";
  const PILLAR_IDS = ["people", "military", "treasury", "legitimacy"];
  const SURNAMES = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Võ", "Đặng", "Bùi", "Đỗ", "Phan", "Ngô", "Trương"];
  const GIVEN = ["Minh", "Quang", "Hùng", "Kiên", "Thái", "Tâm", "Đức", "Nghĩa", "Trí", "Dũng", "Liên", "Lan", "Hạnh", "Sơn"];

  // Bảng màu tranh sơn dầu trừu tượng phong cách Disco Elysium (nền trầm, mảng sáng chiaroscuro, vệt cọ nhấn)
  const PORTRAIT_THEMES = {
    // kind: [bgDark, bgMid, aura, robe, accent, skinLit, skinShadow]
    king:     ["#241614", "#5c3420", "#e2ad42", "#9e6820", "#c9382e", "#e9c496", "#7a4d34"],
    mandarin: ["#14202c", "#2d4c63", "#d4a652", "#263c54", "#dfb256", "#e4c29a", "#5f4940"],
    general:  ["#1d2118", "#4a4e36", "#d4543e", "#495439", "#d64838", "#e2ba90", "#694836"],
    rebel:    ["#241715", "#613224", "#e36c3e", "#523728", "#cc3b30", "#e0b388", "#6b4030"],
    scholar:  ["#172322", "#35524e", "#c9a662", "#2b3634", "#d4a85c", "#e4c49c", "#645042"],
    peasant:  ["#211c14", "#5a492e", "#e0be6e", "#63442c", "#d9b458", "#dfa97e", "#66402c"],
    merchant: ["#281416", "#66282a", "#ebb54a", "#7c2c28", "#eab94e", "#e8c094", "#784838"],
    healer:   ["#152420", "#2f574b", "#82c49c", "#7c562c", "#78bf94", "#e6c49a", "#5e4c40"],
    woman:    ["#261620", "#633144", "#ebb86e", "#8f3448", "#eab86a", "#eed0b2", "#7d4f4a"],
    colonial: ["#181f2a", "#3a4b63", "#c9584e", "#344156", "#c4443c", "#ebd0b6", "#65585e"],
    warlord:  ["#181518", "#3d2c30", "#d44638", "#242026", "#d44638", "#ddb088", "#613f36"],
    artisan:  ["#241812", "#5e3820", "#e69442", "#593b28", "#e39844", "#dfa980", "#6c422e"],
    spy:      ["#121620", "#293347", "#c49c56", "#232938", "#c8a058", "#d6b898", "#4c464a"],
    hero:     ["#261914", "#6e3d24", "#f0bf52", "#6e6448", "#d93d32", "#ecd0a6", "#7a5238"],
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
    const [bgDark, bgMid, aura, robe, accent, skinLit, skinShadow] = PORTRAIT_THEMES[k];
    const gid = `de_${k}`;
    const ink = "#191311";

    // Hào quang trừu tượng & vệt dao bay sơn dầu phía sau nhân vật (đặc trưng Disco Elysium)
    let bgStrokes = `
      <polygon points="0,0 135,0 82,220 0,220" fill="${bgMid}" opacity="0.52"/>
      <polygon points="150,0 220,0 220,155 112,86" fill="${aura}" opacity="0.16"/>
      <polygon points="0,152 220,96 220,220 0,220" fill="${ink}" opacity="0.34"/>
      <path d="M18 46 Q96 14 196 58" fill="none" stroke="${aura}" stroke-width="14" stroke-linecap="square" opacity="0.22"/>
      <path d="M12 170 Q112 118 208 152" fill="none" stroke="${accent}" stroke-width="18" opacity="0.18"/>
      <polygon points="56,34 166,24 184,116 44,126" fill="${aura}" opacity="0.15"/>
    `;
    if (k === "king" || k === "hero") {
      bgStrokes += `
        <polygon points="110,92 18,10 66,0" fill="${aura}" opacity="0.32"/>
        <polygon points="110,92 156,0 212,18" fill="${aura}" opacity="0.28"/>
        <polygon points="110,92 220,76 220,124" fill="${accent}" opacity="0.24"/>
      `;
    } else if (k === "healer" || k === "scholar") {
      bgStrokes += `
        <circle cx="112" cy="96" r="76" fill="none" stroke="${aura}" stroke-width="6" stroke-dasharray="28 14" opacity="0.32"/>
      `;
    }

    // Vai & trang phục khối góc cạnh kiểu sơn dầu biểu hiện
    let attire = `
      <polygon points="22,220 44,156 88,144 134,146 182,162 204,220" fill="${robe}"/>
      <polygon points="110,145 182,162 204,220 118,220" fill="${ink}" opacity="0.42"/>
      <polygon points="44,156 88,144 96,220 26,220" fill="${aura}" opacity="0.16"/>
      <polygon points="82,148 112,194 140,148 124,144 110,174 96,144" fill="${accent}"/>
      <path d="M46 164 L84 152 M138 154 L178 172" stroke="${aura}" stroke-width="3" opacity="0.45"/>
    `;
    if (k === "rebel") {
      attire += `
        <polygon points="78,142 142,146 136,168 82,164" fill="#e6dfd0"/>
        <path d="M88 143 L85 164 M100 144 L98 165 M112 144 L111 166 M124 145 L123 167 M134 146 L132 167" stroke="${ink}" stroke-width="3"/>
      `;
    } else if (k === "general" || k === "colonial") {
      attire += `
        <polygon points="40,156 76,148 72,162 36,168" fill="${accent}"/>
        <polygon points="146,150 182,160 176,172 144,162" fill="${accent}"/>
      `;
    } else if (k === "merchant") {
      attire += `<polygon points="88,166 132,166 124,186 96,186" fill="${aura}" opacity="0.85"/>`;
    }

    // Tóc dài / khối nền sau đầu cho nhân vật nữ
    const backHair = k === "woman"
      ? `<polygon points="62,62 158,56 168,164 134,174 68,164 54,110" fill="${ink}" opacity="0.92"/>
         <path d="M62 84 L54 152 M156 80 L166 148" stroke="${accent}" stroke-width="4" opacity="0.5"/>`
      : "";

    // Khuôn mặt điêu khắc chiaroscuro (mảng sáng gò má trái + mảng tối sâu bên phải)
    const face = `
      <polygon points="94,126 126,126 122,154 98,154" fill="${skinShadow}"/>
      <polygon points="74,70 112,56 146,72 142,118 112,144 78,120" fill="${skinLit}"/>
      <polygon points="111,56 146,72 142,118 112,144 106,112 114,88" fill="${skinShadow}" opacity="0.88"/>
      <polygon points="76,86 106,82 98,118 80,114" fill="${aura}" opacity="0.22"/>
      <polygon points="110,82 116,110 105,112" fill="${ink}" opacity="0.28"/>
      <path d="M74 70 L78 120 L112 144 L142 118" fill="none" stroke="${ink}" stroke-width="3.2" stroke-linejoin="miter"/>
    `;

    // Hốc mắt sâu & ánh nhìn biểu cảm kiểu Disco Elysium
    let eyes = `
      <polygon points="82,91 105,89 102,102 84,100" fill="${ink}" opacity="0.72"/>
      <polygon points="116,89 138,91 136,101 118,102" fill="${ink}" opacity="0.82"/>
      <rect x="91" y="94" width="6" height="4" fill="#f7efe0"/>
      <rect x="123" y="94" width="6" height="4" fill="#f7efe0" opacity="0.82"/>
      <rect x="93" y="95" width="2.5" height="3" fill="${ink}"/>
      <rect x="125" y="95" width="2.5" height="3" fill="${ink}"/>
      <path d="M80 86 L106 84 M115 84 L140 87" stroke="${ink}" stroke-width="3.2"/>
    `;
    if (k === "spy" || k === "peasant") {
      // Bóng vành nón lá / mũ phớt đổ chéo che nửa trên gương mặt đầy kịch tính
      eyes = `
        <polygon points="74,78 146,78 144,104 76,100" fill="${ink}" opacity="0.76"/>
        <rect x="91" y="94" width="7" height="2.5" fill="${aura}" opacity="0.9"/>
        <rect x="122" y="94" width="7" height="2.5" fill="${aura}" opacity="0.75"/>
      `;
    }

    // Miệng & râu nét cọ phóng khoáng
    let mouthBeard = `<path d="M98 122 L112 124 L123 121" fill="none" stroke="${ink}" stroke-width="2.8"/>`;
    if (k === "scholar" || k === "hero") {
      mouthBeard += `
        <polygon points="94,124 128,124 114,158 102,148" fill="#e6dfd0" opacity="0.92"/>
        <path d="M96 126 L108 154 M114 126 L118 152" stroke="${ink}" stroke-width="1.8" opacity="0.4"/>
      `;
    } else if (k === "colonial") {
      mouthBeard += `<polygon points="88,118 110,114 134,119 124,125 110,121 96,125" fill="#6b4428"/>`;
    } else if (k === "king" || k === "mandarin" || k === "warlord") {
      mouthBeard += `<polygon points="100,128 122,128 111,148" fill="${ink}" opacity="0.88"/>`;
    } else if (k === "woman") {
      mouthBeard = `<polygon points="100,121 112,119 122,121 112,126" fill="${accent}"/>`;
    }

    // Mũ / nón lịch sử Việt Nam vẽ theo mảng khối sơn dầu sắc nét
    let hat = "";
    if (k === "peasant") {
      hat = `
        <polygon points="110,14 18,82 202,82" fill="#d8b566" stroke="${ink}" stroke-width="3"/>
        <polygon points="110,14 202,82 116,82" fill="#825e2c" opacity="0.65"/>
        <path d="M110 18 L66 80 M110 18 L152 80" stroke="${ink}" stroke-width="2" opacity="0.35"/>
      `;
    } else if (k === "king") {
      hat = `
        <polygon points="68,46 152,44 148,74 72,74" fill="#d8a238" stroke="${ink}" stroke-width="3"/>
        <polygon points="56,34 164,34 158,48 62,48" fill="${accent}" stroke="${ink}" stroke-width="2.5"/>
        <polygon points="102,52 118,52 110,66" fill="#f7e2a0"/>
      `;
    } else if (k === "mandarin") {
      hat = `
        <polygon points="72,40 148,40 152,72 68,72" fill="#1e2430" stroke="${ink}" stroke-width="2.5"/>
        <polygon points="28,56 72,50 70,66 32,68" fill="#2c3648" stroke="${ink}" stroke-width="2"/>
        <polygon points="148,50 192,56 188,68 150,66" fill="#181e28" stroke="${ink}" stroke-width="2"/>
        <rect x="103" y="49" width="14" height="14" fill="${aura}"/>
      `;
    } else if (k === "general") {
      hat = `
        <polygon points="58,66 78,38 142,38 164,68 110,76" fill="#4f5e3e" stroke="${ink}" stroke-width="3"/>
        <polygon points="110,38 142,38 164,68 110,76" fill="${ink}" opacity="0.4"/>
        <polygon points="110,46 113,54 121,54 115,59 117,67 110,62 103,67 105,59 99,54 107,54" fill="${aura}"/>
      `;
    } else if (k === "scholar") {
      hat = `
        <polygon points="66,54 88,40 134,40 154,56 146,74 74,74" fill="#242224" stroke="${ink}" stroke-width="2.5"/>
        <path d="M72 58 L148 54 M74 66 L146 62" stroke="${aura}" stroke-width="2" opacity="0.45"/>
      `;
    } else if (k === "rebel" || k === "artisan") {
      hat = `
        <polygon points="68,52 152,52 148,72 72,72" fill="${ink}"/>
        <polygon points="70,60 150,58 148,72 72,74" fill="${accent}"/>
        <polygon points="146,62 178,74 166,86 144,72" fill="${accent}"/>
      `;
    } else if (k === "colonial") {
      hat = `
        <polygon points="72,38 146,38 150,68 70,68" fill="#2d3b52" stroke="${ink}" stroke-width="2.5"/>
        <polygon points="70,56 150,56 150,66 70,66" fill="${accent}"/>
        <polygon points="62,66 158,66 152,75 66,75" fill="${ink}"/>
      `;
    } else if (k === "spy") {
      hat = `
        <polygon points="34,68 186,62 176,78 44,80" fill="#1d222e" stroke="${ink}" stroke-width="2.5"/>
        <polygon points="68,36 146,34 152,66 66,68" fill="#283042" stroke="${ink}" stroke-width="2.5"/>
        <polygon points="66,56 152,54 152,62 66,64" fill="${aura}"/>
      `;
    } else if (k === "merchant") {
      hat = `
        <polygon points="72,44 148,44 154,70 66,70" fill="#822824" stroke="${ink}" stroke-width="2.5"/>
        <polygon points="103,50 117,50 110,64" fill="${aura}"/>
      `;
    } else if (k === "warlord") {
      hat = `
        <polygon points="68,48 152,48 150,72 70,72" fill="#1c1a1e"/>
        <polygon points="70,56 150,56 150,65 70,65" fill="${accent}"/>
      `;
    } else if (k === "woman") {
      hat = `
        <polygon points="68,54 110,40 152,54 146,74 110,62 74,74" fill="${ink}"/>
        <polygon points="134,64 148,60 144,74" fill="${aura}"/>
      `;
    } else {
      const hc = k === "hero" ? "#ddd6c8" : "#66584a";
      hat = `<polygon points="70,56 110,40 150,56 146,74 110,60 74,74" fill="${hc}" stroke="${ink}" stroke-width="2"/>`;
    }

    // Vệt sơn nhấn cuối cùng + khung tối góc kiểu tranh sơn dầu
    const impasto = `
      <path d="M16 14 L52 14 M16 14 L16 44" stroke="${aura}" stroke-width="2.5" opacity="0.55"/>
      <path d="M204 206 L168 206 M204 206 L204 176" stroke="${aura}" stroke-width="2.5" opacity="0.55"/>
      <rect width="220" height="220" fill="url(#${gid}_vig)"/>
    `;

    return `<svg viewBox="0 0 220 220" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="${gid}_bg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="${bgMid}"/>
          <stop offset="100%" stop-color="${bgDark}"/>
        </linearGradient>
        <radialGradient id="${gid}_vig" cx="50%" cy="46%" r="68%">
          <stop offset="55%" stop-color="rgba(0,0,0,0)"/>
          <stop offset="100%" stop-color="rgba(12,8,6,0.52)"/>
        </radialGradient>
      </defs>
      <rect width="220" height="220" fill="url(#${gid}_bg)"/>
      ${bgStrokes}
      ${attire}
      ${backHair}
      ${face}
      ${eyes}
      ${mouthBeard}
      ${hat}
      ${impasto}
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
