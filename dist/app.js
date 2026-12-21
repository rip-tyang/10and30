(() => {
  "use strict";

  const PURE_COLOR_ID = "__pure_color__";

  const state = {
    manifest: null,
    activeStyle: null,
    compiledMonths: [],
    lightboxMonth: null,
    lightboxStyle: null,
  };

  const els = {
    bgCanvas: document.getElementById("bg-canvas"),
    heroCanvas: document.getElementById("hero-canvas"),
    grid: document.getElementById("life-grid"),
    switcher: document.getElementById("style-switcher"),
    stats: document.getElementById("grid-stats"),
    styleDesc: document.getElementById("active-style-desc"),
    tooltip: document.getElementById("tooltip"),
    tooltipMonth: document.getElementById("tooltip-month"),
    tooltipSub: document.getElementById("tooltip-sub"),
    dialog: document.getElementById("lightbox"),
    lbTitle: document.getElementById("lightbox-title"),
    lbMeta: document.getElementById("lightbox-meta"),
    lbFrame: document.getElementById("lightbox-frame"),
    lbImg: document.getElementById("lightbox-img"),
    lbStyles: document.getElementById("lightbox-styles"),
    lbPrev: document.getElementById("lb-prev"),
    lbNext: document.getElementById("lb-next"),
  };

  function parseYM(ym) {
    const [y, m] = ym.split("-").map(Number);
    return { y, m };
  }

  function addMonths(startYM, offset) {
    const { y, m } = parseYM(startYM);
    const total = y * 12 + (m - 1) + offset;
    const ny = Math.floor(total / 12);
    const nm = (total % 12) + 1;
    return `${ny}-${String(nm).padStart(2, "0")}`;
  }

  function ymToInt(ym) {
    const { y, m } = parseYM(ym);
    return y * 12 + (m - 1);
  }

  function currentYM() {
    const now = new Date();
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
  }

  function formatElapsed(offset) {
    const years = Math.floor(offset / 12);
    const months = offset % 12;
    if (years === 0) return `Month ${months + 1}`;
    return `${years}y ${months}m`;
  }

  function findEra(ym, eras) {
    if (!eras || !eras.length) return null;
    const target = ymToInt(ym);
    for (const era of eras) {
      if (target >= ymToInt(era.from) && target <= ymToInt(era.to)) {
        return era;
      }
    }
    return null;
  }

  function getStyleById(id) {
    return state.manifest.styles.find((s) => s.id === id) || null;
  }

  function spriteBgPosition(pos, cols, rows) {
    const [col, row] = pos;
    const xPct = cols > 1 ? (col / (cols - 1)) * 100 : 0;
    const yPct = rows > 1 ? (row / (rows - 1)) * 100 : 0;
    return `${xPct.toFixed(4)}% ${yPct.toFixed(4)}%`;
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function mixRgb(c1, c2, t) {
    return [
      Math.round(lerp(c1[0], c2[0], t)),
      Math.round(lerp(c1[1], c2[1], t)),
      Math.round(lerp(c1[2], c2[2], t)),
    ];
  }

  function hexToRgb(hex) {
    const clean = (hex || "").replace("#", "");
    if (clean.length !== 6) return [124, 146, 158];
    return [
      parseInt(clean.slice(0, 2), 16),
      parseInt(clean.slice(2, 4), 16),
      parseInt(clean.slice(4, 6), 16),
    ];
  }

  /* =========================================================================
     Whimsical Constantly-Moving Zen Grid Background
     Gentle swaying infinite grid + soft floating memory-squares drifting in
     harmonic waves across the viewport.
     ========================================================================= */
  function startBackgroundGrid() {
    const canvas = els.bgCanvas;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const months = state.manifest?.months || {};
    const compiledColors = Object.values(months)
      .map((m) => m.color)
      .filter(Boolean)
      .map(hexToRgb);

    const zenTints = [
      [126, 150, 166], // mineral mist blue
      [152, 168, 148], // soft sage
      [212, 174, 124], // warm amber sand
      [188, 144, 128], // muted terracotta
      [148, 142, 168], // twilight lavender
      ...compiledColors,
    ];

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const cellSize = 40;
    let width = 0;
    let height = 0;
    let dpr = 1;

    // Seed whimsical floating cells that drift with the grid and breathe in/out
    const floaters = Array.from({ length: 28 }, (_, i) => ({
      gx: (i * 17 + 5) % 41,
      gy: (i * 23 + 11) % 31,
      phase: i * 0.93,
      speed: 0.35 + (i % 7) * 0.08,
      color: zenTints[i % zenTints.length],
    }));

    function resize() {
      dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    resize();
    window.addEventListener("resize", resize, { passive: true });

    function draw(timeMs) {
      const t = reducedMotion ? 0 : timeMs * 0.001;
      ctx.clearRect(0, 0, width, height);

      // Gentle whimsical drift: steady slow diagonal glide + subtle organic sway
      const driftX = t * 5.2 + Math.sin(t * 0.28) * 14;
      const driftY = t * 3.6 + Math.cos(t * 0.22) * 10;
      const ox = ((driftX % cellSize) + cellSize) % cellSize;
      const oy = ((driftY % cellSize) + cellSize) % cellSize;

      // 1. Soft breathing tinted squares locked to the drifting grid
      const colsVis = Math.ceil(width / cellSize) + 2;
      const rowsVis = Math.ceil(height / cellSize) + 2;
      const baseCol = Math.floor(driftX / cellSize);
      const baseRow = Math.floor(driftY / cellSize);

      for (const fl of floaters) {
        const pulse = Math.sin(t * fl.speed + fl.phase) * 0.5 + 0.5;
        const alpha = 0.025 + Math.pow(pulse, 2.2) * 0.11;
        // Wrap floater smoothly inside visible viewport grid
        const localC = (((fl.gx + baseCol) % colsVis) + colsVis) % colsVis - 1;
        const localR = (((fl.gy + baseRow) % rowsVis) + rowsVis) % rowsVis - 1;
        const x = localC * cellSize + ox + 2;
        const y = localR * cellSize + oy + 2;
        const [r, g, b] = fl.color;
        ctx.fillStyle = `rgba(${r}, ${g}, ${b}, ${alpha.toFixed(3)})`;
        ctx.fillRect(x, y, cellSize - 4, cellSize - 4);
      }

      // 2. Hairline Zen grid lines with subtle breathing opacity
      const lineAlpha = 0.042 + Math.sin(t * 0.45) * 0.01;
      ctx.strokeStyle = `rgba(44, 45, 48, ${lineAlpha.toFixed(3)})`;
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (let x = ox; x <= width; x += cellSize) {
        const px = Math.round(x) + 0.5;
        ctx.moveTo(px, 0);
        ctx.lineTo(px, height);
      }
      for (let y = oy; y <= height; y += cellSize) {
        const py = Math.round(y) + 0.5;
        ctx.moveTo(0, py);
        ctx.lineTo(width, py);
      }
      ctx.stroke();

      // 3. Tiny glowing intersection sparkles riding a slow diagonal breeze
      const dotAlpha = 0.075 + Math.cos(t * 0.6) * 0.02;
      ctx.fillStyle = `rgba(44, 45, 48, ${dotAlpha.toFixed(3)})`;
      for (let x = ox; x <= width; x += cellSize * 3) {
        for (let y = oy; y <= height; y += cellSize * 3) {
          ctx.fillRect(Math.round(x) - 1, Math.round(y) - 1, 2, 2);
        }
      }

      if (!reducedMotion) {
        window.requestAnimationFrame(draw);
      }
    }

    if (reducedMotion) {
      draw(0);
    } else {
      window.requestAnimationFrame(draw);
    }
  }

  /* =========================================================================
     Zen Hero Visualization: Luminous 30x30 gradient-colored breathing grid
     ========================================================================= */
  function startHeroVisual() {
    const canvas = els.heroCanvas;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const cssSize = 262;
    canvas.width = cssSize * dpr;
    canvas.height = cssSize * dpr;
    ctx.scale(dpr, dpr);

    const cols = 30;
    const rows = 30;
    const pad = 6;
    const step = (cssSize - pad * 2) / cols;
    const dotSize = Math.max(3.2, step * 0.52);

    const months = state.manifest.months || {};
    const compiledByIdx = new Map();
    for (const entry of Object.values(months)) {
      compiledByIdx.set(entry.index, entry.color || "#c28d5b");
    }

    const startMonth = state.manifest.grid.startMonth;
    const nowInt = ymToInt(currentYM());
    const startInt = ymToInt(startMonth);
    const elapsedCount = Math.max(0, Math.min(cols * rows, nowInt - startInt + 1));

    // Serene 3-stop Zen mineral gradient across the 30x30 field:
    // top-left: mineral indigo-slate -> center: calm sage-teal -> bottom-right: warm ochre-terracotta
    const gradA = [74, 102, 134];
    const gradB = [108, 146, 138];
    const gradC = [204, 136, 92];

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    let rafId = null;

    function draw(timeMs) {
      const t = reducedMotion ? 0 : timeMs * 0.00075;
      ctx.clearRect(0, 0, cssSize, cssSize);

      const cx = (cols - 1) / 2;
      const cy = (rows - 1) / 2;

      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          const idx = r * cols + c;
          const x = pad + c * step + (step - dotSize) / 2;
          const y = pad + r * step + (step - dotSize) / 2;

          const dist = Math.hypot(c - cx, r - cy);
          const wave = Math.sin(t - dist * 0.26) * 0.5 + 0.5;

          // Diagonal gradient position gently shifting with time
          const gPos = Math.max(0, Math.min(1, (c + r) / (cols + rows - 2) + Math.sin(t * 0.6) * 0.08));
          const [gr, gg, gb] =
            gPos < 0.5 ? mixRgb(gradA, gradB, gPos * 2) : mixRgb(gradB, gradC, (gPos - 0.5) * 2);

          const compiledColor = compiledByIdx.get(idx);
          if (compiledColor) {
            ctx.globalAlpha = 0.85 + wave * 0.15;
            ctx.fillStyle = compiledColor;
            ctx.fillRect(x - 0.7, y - 0.7, dotSize + 1.4, dotSize + 1.4);
          } else if (idx < elapsedCount) {
            ctx.globalAlpha = 0.55 + wave * 0.30;
            ctx.fillStyle = `rgb(${gr}, ${gg}, ${gb})`;
            ctx.fillRect(x, y, dotSize, dotSize);
          } else {
            ctx.globalAlpha = 0.18 + wave * 0.16;
            ctx.fillStyle = `rgb(${gr}, ${gg}, ${gb})`;
            ctx.fillRect(x, y, dotSize, dotSize);
          }
        }
      }
      ctx.globalAlpha = 1;

      if (!reducedMotion) {
        rafId = window.requestAnimationFrame(draw);
      }
    }

    if (reducedMotion) {
      draw(0);
    } else {
      // Pause animation when hero scrolls offscreen to save CPU/battery
      const io = new IntersectionObserver((entries) => {
        const visible = entries[0]?.isIntersecting;
        if (visible && rafId === null) {
          rafId = window.requestAnimationFrame(draw);
        } else if (!visible && rafId !== null) {
          window.cancelAnimationFrame(rafId);
          rafId = null;
        }
      });
      io.observe(canvas);
    }
  }

  function buildGroupedButtons(container, onSelect, activeId, includePureColor, allowedStyles) {
    container.innerHTML = "";
    const groups = [
      { label: "Abstract", items: state.manifest.styles.filter((s) => s.track === "abstract") },
      { label: "Illustrative", items: state.manifest.styles.filter((s) => s.track === "narrative") },
    ];
    if (includePureColor) {
      groups.push({
        label: "Color",
        items: [{ id: PURE_COLOR_ID, label: "Pure Color", description: "Dominant hex palette per month" }],
      });
    }

    for (const group of groups) {
      const items = allowedStyles
        ? group.items.filter((s) => allowedStyles.includes(s.id))
        : group.items;
      if (!items.length) continue;

      const wrap = document.createElement("div");
      wrap.className = "style-group";

      const heading = document.createElement("span");
      heading.className = "style-group-label";
      heading.textContent = group.label;
      wrap.appendChild(heading);

      for (const st of items) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "style-pill";
        btn.dataset.styleId = st.id;
        btn.textContent = st.label;
        btn.setAttribute("aria-pressed", String(st.id === activeId));
        btn.addEventListener("click", () => onSelect(st.id));
        wrap.appendChild(btn);
      }

      container.appendChild(wrap);
    }
  }

  function updateStyleDescription() {
    if (state.activeStyle === PURE_COLOR_ID) {
      els.styleDesc.textContent = "Dominant palette extracted from each month";
      return;
    }
    const st = getStyleById(state.activeStyle);
    els.styleDesc.textContent = st ? st.description : "";
  }

  function applyGlobalStyleToGrid(styleId) {
    const isPure = styleId === PURE_COLOR_ID;
    const st = isPure ? null : getStyleById(styleId);
    const months = state.manifest.months || {};

    const cells = els.grid.querySelectorAll(".cell.is-compiled");
    for (const cell of cells) {
      const ym = cell.dataset.month;
      const entry = months[ym];
      if (!entry) continue;

      cell.style.backgroundColor = entry.color || "";

      if (isPure || !st || !entry.styles.includes(st.id)) {
        cell.style.backgroundImage = "none";
        cell.style.backgroundSize = "";
        cell.style.backgroundPosition = "";
      } else {
        const cols = st.spriteCols || 30;
        const rows = st.spriteRows || 1;
        cell.style.backgroundImage = `url("${st.sprite}")`;
        cell.style.backgroundSize = `${cols * 100}% ${rows * 100}%`;
        cell.style.backgroundPosition = spriteBgPosition(entry.spritePos, cols, rows);
      }
    }
  }

  function setGlobalStyle(styleId, animate = true) {
    if (state.activeStyle === styleId) return;
    state.activeStyle = styleId;

    for (const btn of els.switcher.querySelectorAll(".style-pill")) {
      btn.setAttribute("aria-pressed", String(btn.dataset.styleId === styleId));
    }
    updateStyleDescription();

    if (animate) {
      els.grid.classList.add("is-fading");
      window.setTimeout(() => {
        applyGlobalStyleToGrid(styleId);
        els.grid.classList.remove("is-fading");
      }, 140);
    } else {
      applyGlobalStyleToGrid(styleId);
    }
  }

  function showTooltip(cell, clientX, clientY) {
    const ym = cell.dataset.month;
    const offset = Number(cell.dataset.index);
    const era = cell.dataset.era;
    const compiled = cell.classList.contains("is-compiled");

    els.tooltipMonth.textContent = ym;
    const parts = [formatElapsed(offset)];
    if (era) parts.push(era);
    if (compiled) parts.push("Open");
    els.tooltipSub.textContent = parts.join(" · ");

    els.tooltip.hidden = false;
    const pad = 14;
    const rect = els.tooltip.getBoundingClientRect();
    let x = clientX + pad;
    let y = clientY + pad;
    if (x + rect.width > window.innerWidth - 8) x = clientX - rect.width - pad;
    if (y + rect.height > window.innerHeight - 8) y = clientY - rect.height - pad;
    els.tooltip.style.left = `${Math.max(8, x)}px`;
    els.tooltip.style.top = `${Math.max(8, y)}px`;
  }

  function hideTooltip() {
    els.tooltip.hidden = true;
  }

  function renderGrid() {
    const { grid, eras, months } = state.manifest;
    const cols = grid.columns || 30;
    const baseRows = grid.rows || 30;
    const startMonth = grid.startMonth;
    const nowInt = ymToInt(currentYM());

    let maxIndex = cols * baseRows - 1;
    if (grid.allowBonusRows) {
      for (const entry of Object.values(months || {})) {
        if (entry.index > maxIndex) {
          maxIndex = entry.index;
        }
      }
    }
    const totalRows = Math.ceil((maxIndex + 1) / cols);
    const totalCells = totalRows * cols;

    els.grid.style.setProperty("--cols", String(cols));
    const frag = document.createDocumentFragment();

    for (let i = 0; i < totalCells; i++) {
      const ym = addMonths(startMonth, i);
      const entry = months[ym];
      const era = findEra(ym, eras);
      const isPast = ymToInt(ym) <= nowInt;

      const el = document.createElement(entry ? "button" : "div");
      if (entry) el.type = "button";
      el.className = "cell";
      el.dataset.month = ym;
      el.dataset.index = String(i);
      if (era) el.dataset.era = era.label;

      if (entry) {
        el.classList.add("is-compiled");
        el.setAttribute("aria-label", `${ym} (${formatElapsed(i)}) — open artwork`);
        el.addEventListener("click", () => openLightbox(ym));
      } else if (era && isPast) {
        el.classList.add("is-era");
        el.style.setProperty("--era-color", era.color || "#d8dce3");
      } else if (isPast) {
        el.classList.add("is-past");
      }

      el.addEventListener("pointerenter", (e) => showTooltip(el, e.clientX, e.clientY));
      el.addEventListener("pointermove", (e) => showTooltip(el, e.clientX, e.clientY));
      el.addEventListener("pointerleave", hideTooltip);
      if (entry) {
        el.addEventListener("focus", () => {
          const r = el.getBoundingClientRect();
          showTooltip(el, r.right, r.bottom);
        });
        el.addEventListener("blur", hideTooltip);
      }

      frag.appendChild(el);
    }

    els.grid.innerHTML = "";
    els.grid.appendChild(frag);

    const compiledCount = state.compiledMonths.length;
    els.stats.textContent = `${compiledCount} of ${totalCells} months distilled · since ${startMonth}`;
  }

  function updateLightboxContent() {
    const ym = state.lightboxMonth;
    const entry = state.manifest.months[ym];
    if (!entry) return;

    if (!entry.styles.includes(state.lightboxStyle)) {
      state.lightboxStyle = entry.styles[0];
    }
    const styleObj = getStyleById(state.lightboxStyle);
    const era = findEra(ym, state.manifest.eras);

    els.lbTitle.textContent = ym;
    const metaParts = [formatElapsed(entry.index)];
    if (era) metaParts.push(era.label);
    if (styleObj) metaParts.push(styleObj.label);
    els.lbMeta.textContent = metaParts.join(" · ");

    els.lbFrame.style.backgroundColor = entry.color || "";
    els.lbImg.classList.add("is-loading");
    els.lbImg.alt = `${ym} — ${styleObj ? styleObj.label : state.lightboxStyle}`;
    els.lbImg.src = `tiles/${state.lightboxStyle}/${ym}.webp`;

    const pos = state.compiledMonths.indexOf(ym);
    els.lbPrev.disabled = pos <= 0;
    els.lbNext.disabled = pos < 0 || pos >= state.compiledMonths.length - 1;

    buildGroupedButtons(
      els.lbStyles,
      (sid) => {
        state.lightboxStyle = sid;
        updateLightboxContent();
      },
      state.lightboxStyle,
      false,
      entry.styles
    );
  }

  function openLightbox(ym) {
    hideTooltip();
    state.lightboxMonth = ym;
    const entry = state.manifest.months[ym];
    const preferred =
      state.activeStyle !== PURE_COLOR_ID && entry.styles.includes(state.activeStyle)
        ? state.activeStyle
        : entry.styles[0];
    state.lightboxStyle = preferred;
    updateLightboxContent();
    if (!els.dialog.open) {
      els.dialog.showModal();
    }
  }

  function stepLightbox(delta) {
    if (!els.dialog.open || !state.lightboxMonth) return;
    const pos = state.compiledMonths.indexOf(state.lightboxMonth);
    const nextPos = pos + delta;
    if (nextPos >= 0 && nextPos < state.compiledMonths.length) {
      state.lightboxMonth = state.compiledMonths[nextPos];
      updateLightboxContent();
    }
  }

  function setupDialogControls() {
    els.lbImg.addEventListener("load", () => els.lbImg.classList.remove("is-loading"));
    els.lbPrev.addEventListener("click", () => stepLightbox(-1));
    els.lbNext.addEventListener("click", () => stepLightbox(1));

    els.dialog.addEventListener("close", () => {
      els.dialog.returnValue = "";
    });

    // Fallback for browsers without <dialog closedby="any"> (e.g. Safari)
    if (!("closedBy" in HTMLDialogElement.prototype)) {
      const outside = (e) => {
        const r = els.dialog.getBoundingClientRect();
        return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
      };
      let pressedOutside = false;
      els.dialog.addEventListener("pointerdown", (e) => {
        pressedOutside = outside(e);
      });
      els.dialog.addEventListener("pointerup", (e) => {
        if (pressedOutside && outside(e)) els.dialog.close();
      });
    }

    // Keyboard shortcuts when lightbox is open (Esc is handled natively by <dialog>)
    document.addEventListener("keydown", (e) => {
      if (!els.dialog.open) return;
      if (e.key === "ArrowLeft") {
        e.preventDefault();
        stepLightbox(-1);
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        stepLightbox(1);
      } else if (e.key >= "1" && e.key <= "9") {
        const idx = Number(e.key) - 1;
        const st = state.manifest.styles[idx];
        const entry = state.manifest.months[state.lightboxMonth];
        if (st && entry && entry.styles.includes(st.id)) {
          state.lightboxStyle = st.id;
          updateLightboxContent();
        }
      }
    });
  }

  async function init() {
    setupDialogControls();
    const res = await fetch("manifest.json", { cache: "no-cache" });
    if (!res.ok) throw new Error(`Failed to load manifest.json (${res.status})`);
    state.manifest = await res.json();
    state.compiledMonths = Object.keys(state.manifest.months || {}).sort();

    const defaultStyle = state.manifest.defaultStyle || state.manifest.styles[0]?.id || PURE_COLOR_ID;
    buildGroupedButtons(els.switcher, (sid) => setGlobalStyle(sid, true), defaultStyle, true, null);
    renderGrid();
    setGlobalStyle(defaultStyle, false);
    startBackgroundGrid();
    startHeroVisual();
  }

  init().catch((err) => {
    console.error(err);
    els.stats.textContent = "Failed to load manifest.json";
  });
})();
